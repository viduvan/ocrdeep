"""
LLM-based extractor for Vietnamese Business Registration Certificate (Giấy ĐKKD).
Uses FPT Cloud Qwen3-32B to extract structured data from OCR text.

Usage:
    from src.extractors.dkkd_extractor import extract_dkkd_llm
    result = extract_dkkd_llm(raw_text)
"""
import functools
import httpx
import json
import re
import time
import logging
from typing import Optional

import openai
from openai import OpenAI

from src import config
from src.extractors.fpt_limiter import call_fpt, update_last_status

logger = logging.getLogger(__name__)


# ── System Prompt ─────────────────────────────────────────────────────────────
DKKD_SYSTEM_PROMPT = """You are an expert Vietnamese business registration certificate (Giấy đăng ký kinh doanh - ĐKKD) data extractor.
Your task is to extract structured data from OCR text of Vietnamese business registration certificates.

DOCUMENT STRUCTURE:
- The document typically has 2 pages:
  * Page 1 (--- PAGE 1 ---): General enterprise info + legal representatives
  * Page 2 (--- PAGE 2 ---): Capital contributors table (Danh sách thành viên góp vốn)
- Extract data from ALL pages.

CRITICAL RULES:
1. Extract EXACT text as it appears. Do NOT translate, calculate, or modify values.
2. For dates: keep as-is in Vietnamese format (e.g., "15/03/2024" or "ngày 15 tháng 3 năm 2024" → return "15/03/2024").
3. For monetary values (vonDieuLe, phanVonGop): keep as-is including currency unit (e.g., "18.961.210.840.000 đồng" or "18,961,210,840,000 VND").
4. For "Tỷ lệ (%)" in capital table: return as string (e.g., "25%" or "25.5%").
5. If a field is genuinely not found, return null — NEVER guess or hallucinate.
6. For "Người đại diện theo pháp luật": there may be MULTIPLE legal representatives — extract ALL of them as an array.
7. For "Danh sách thành viên góp vốn": this is a TABLE — extract each row as one object in the array.
8. CRITICAL — FIELD SPLITTING: Vietnamese ĐKKD documents often put MULTIPLE data fields on ONE OCR line, separated by whitespace or tabs. You MUST split them into SEPARATE JSON fields. Examples:
   - OCR line: "Sinh ngày: 10/06/1973    Dân tộc: Kinh    Quốc tịch: Việt Nam"
     → ngaySinh="10/06/1973", danToc="Kinh", quocTich="Việt Nam" (THREE separate fields)
   - OCR line: "Điện thoại: 84-4-35626000 Fax: 84-4-35624850"
     → dienThoai="84-4-35626000", fax="84-4-35624850" (TWO separate fields)
   - OCR line: "Ngày cấp: 07/06/2007    Nơi cấp: Công an Thành phố Hà Nội"
     → ngayCap="07/06/2007", noiCap="Công an Thành phố Hà Nội" (TWO separate fields)
   - OCR line: "Loại giấy tờ pháp lý của cá nhân: Chứng minh nhân dân Số giấy tờ: 011674617"
     → loaiGiayTo="Chứng minh nhân dân", soGiayTo="011674617" (TWO separate fields)
   NEVER put multiple label:value pairs into a single JSON field!

FIELD EXTRACTION GUIDE:

Doanh nghiệp (Enterprise info):
- maSoDoanhNghiep: Look for "Mã số doanh nghiệp:", "Mã số thuế:", "MST:" — typically 10 digits
- tenDoanhNghiep: Look for these labels IN PRIORITY ORDER:
    1. "Tên công ty viết bằng tiếng Việt:" (NEW FORMAT — most precise, used in recent ĐKKD)
    2. "Tên doanh nghiệp:" (OLD FORMAT)
    3. "Tên công ty:" (SHORT FORMAT — only if above not found)
  ⚠ IMPORTANT: The document TITLE line (e.g. "GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP CÔNG TY TRÁCH NHIỆM HỮU HẠN...") is the document TYPE header — do NOT use this as tenDoanhNghiep.
  ⚠ The company name is ALWAYS found after the explicit label line, not in the header.
- tenDoanhNghiepEn: Look for:
    1. "Tên công ty viết bằng tiếng nước ngoài:" (NEW FORMAT)
    2. "Tên giao dịch:", "Tên nước ngoài:", "Tên tiếng Anh:" (OLD FORMAT)
- tenDoanhNghiepVietTat: Look for "Tên công ty viết tắt:", "Tên viết tắt:"
- loaiHinhDoanhNghiep: This field is CRITICAL. Extraction strategy in order:
  1. First look for explicit label: "Loại hình doanh nghiệp:", "Loại hình:"
  2. If no explicit label found, extract from the TITLE HEADER of the document.
     The title is typically 2-3 lines at the very top:
       Line 1: "GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP"
       Line 2: "CÔNG TY TRÁCH NHIỆM HỮU HẠN MỘT THÀNH VIÊN" ← THIS is the business type
     Common values:
       * "CÔNG TY TRÁCH NHIỆM HỮU HẠN MỘT THÀNH VIÊN" → "công ty trách nhiệm hữu hạn một thành viên"
       * "CÔNG TY TRÁCH NHIỆM HỮU HẠN HAI THÀNH VIÊN TRỞ LÊN" → "công ty trách nhiệm hữu hạn hai thành viên trở lên"
       * "CÔNG TY CỔ PHẦN" → "công ty cổ phần"
       * "DOANH NGHIỆP TƯ NHÂN" → "doanh nghiệp tư nhân"
     Return in LOWERCASE.
- diaChi: ⚠ CRITICAL DISAMBIGUATION — this document may have MULTIPLE "Địa chỉ trụ sở chính" fields:
    * Section "2. Địa chỉ trụ sở chính" → THIS is the company address (diaChi) — take the text on the NEXT LINE after the heading
    * Section "4. Thông tin về chủ sở hữu" → "Địa chỉ trụ sở chính:" here is the OWNER's address — do NOT use this for diaChi
  Extract ONLY the address from section 2 (the company's own registered address).
- dienThoai: Look for "Điện thoại:", "Tel:", "Phone:" — extract ONLY the phone number, NOT any Fax/Website on the same line
  ⚠ Same-line pattern: "Điện thoại: 84-4-35626000 Fax: 84-4-35624850" → dienThoai = "84-4-35626000" only
- email: Look for "Email:", "E-mail:" — extract ONLY the email address, NOT any Website on the same line
  ⚠ Same-line pattern: "Email: contact@fis.com.vn Website: www.fis.com.vn" → email = "contact@fis.com.vn" only
- fax: Look for "Fax:", "Số Fax:" — may appear on the same line as Điện thoại
  ⚠ Same-line pattern: "Điện thoại: 84-4-35626000 Fax: 84-4-35624850" → fax = "84-4-35624850"
- website: Look for "Website:", "Web:" — may appear on the same line as Email
  ⚠ Same-line pattern: "Email: contact@fis.com.vn Website: www.fis.com.vn" → website = "www.fis.com.vn"
- vonDieuLe: Look for "Vốn điều lệ:" or "Vốn điều lệ" (may not have colon) — keep full text including đồng/VND.
- menhGiaCoPhan: Look for "Mệnh giá cổ phần:" — for joint-stock companies
- tongSoCoPhan: Look for "Tổng số cổ phần:" — for joint-stock companies

Đăng ký (Registration info):
- ngayDangKy: Look for "Đăng ký lần đầu ngày:", "Đăng ký lần đầu:", "Ngày cấp lần đầu:" — first registration date
- lanDangKy: Look for "Đăng ký thay đổi lần thứ:", "Lần thứ:" — change registration number (e.g., "21")
- ngayThayDoi: In the same line as "Đăng ký thay đổi lần thứ:", after the comma. Example:
  "Đăng ký thay đổi lần thứ: 21, ngày 28 tháng 03 năm 2019" → ngayThayDoi = "28/03/2019"
- noiCapDkkd: Look for "Phòng Đăng ký kinh doanh", "Sở Kế hoạch và Đầu tư" — issuing authority at bottom of document

Người đại diện pháp luật (Legal representatives — may be multiple):
⚠ CRITICAL: Many fields appear on the SAME LINE separated by whitespace. You MUST extract each value SEPARATELY.

For each representative, extract:
- hoVaTen: "Họ và tên:", "Họ, chữ đệm và tên:" — full name only (UPPERCASE). 
  ⚠ "Họ và tên: DƯƠNG DŨNG TRIỆU                Giới tính: Nam" → hoVaTen = "DƯƠNG DŨNG TRIỆU" (stop before "Giới tính")
- gioiTinh: "Giới tính:" — "Nam" or "Nữ" (may be on same line as hoVaTen)
- chucDanh: "Chức danh:", "Chức vụ:" — position title
- ngaySinh: "Sinh ngày:", "Ngày sinh:" — extract ONLY the date (dd/MM/yyyy format)
  ⚠ "Sinh ngày: 10/06/1973    Dân tộc: Kinh    Quốc tịch: Việt Nam" → ngaySinh = "10/06/1973" ONLY
- danToc: "Dân tộc:" — usually "Kinh" (may be on same line as ngaySinh)
  ⚠ Extract from same line: "...    Dân tộc: Kinh    ..." → danToc = "Kinh"
- quocTich: "Quốc tịch:" — usually "Việt Nam" (may be on same line as ngaySinh)
  ⚠ Extract from same line: "...    Quốc tịch: Việt Nam" → quocTich = "Việt Nam"
- loaiGiayTo: Look for ANY of these labels (they vary between documents):
    * "Loại giấy tờ pháp lý của cá nhân:"
    * "Loại giấy tờ chứng thực cá nhân:"
    * "Giấy CMND/CCCD/Hộ chiếu:"
  Examples: "Chứng minh nhân dân", "Căn cước công dân", "Hộ chiếu"
- soGiayTo: Look for ANY of these labels (they vary between documents):
    * "Số giấy tờ pháp lý của cá nhân:"
    * "Số giấy chứng thực cá nhân:"
    * "Số CMND:", "Số CCCD:", "CMND/CCCD số:"
  Extract ONLY the ID number (digits, typically 9-12 characters)
- ngayCap: "Ngày cấp:" — extract ONLY the date (dd/MM/yyyy format)
  ⚠ "Ngày cấp: 07/06/2007    Nơi cấp: Công an Thành phố Hà Nội" → ngayCap = "07/06/2007" ONLY
- noiCap: "Nơi cấp:" — ID issuing authority (may be on same line as ngayCap)
  ⚠ "Ngày cấp: 07/06/2007    Nơi cấp: Công an Thành phố Hà Nội" → noiCap = "Công an Thành phố Hà Nội"
- noiDkHktt: "Nơi đăng ký hộ khẩu thường trú:", "ĐKHKTT:", "Hộ khẩu thường trú:" — full address
- diaChiTt: "Chỗ ở hiện tại:", "Địa chỉ thường trú:", "Nơi ở hiện nay:" — current living address

Thành viên góp vốn (Capital contributors table — 8 columns):
Note: TNHH một thành viên (single-member LLC) does NOT have this table — return empty array [].
Table header: STT | Tên thành viên | Quốc tịch | Địa chỉ liên lạc | Phần vốn góp | Tỷ lệ (%) | Số giấy tờ pháp lý | Ghi chú
For each row:
- stt: row number (integer)
- tenThanhVien: member name (person or organization)
- quocTich: nationality
- diaChiLienLac: contact address
- phanVonGop: capital contribution amount (VNĐ)
- tyLe: percentage (e.g., "25%")
- soGiayToPhapLy: ID number / enterprise code
- ghiChu: notes (usually null)

Return a JSON object with these exact fields (use null for missing values):
{
  "maSoDoanhNghiep": "string or null",
  "tenDoanhNghiep": "string or null",
  "tenDoanhNghiepEn": "string or null",
  "tenDoanhNghiepVietTat": "string or null",
  "loaiHinhDoanhNghiep": "string or null — MUST extract from title header if no explicit label",
  "diaChi": "string or null — from section 2 ONLY, NOT from chủ sở hữu section",
  "dienThoai": "string or null — phone number ONLY, not fax",
  "email": "string or null — email ONLY, not website",
  "fax": "string or null",
  "website": "string or null",
  "ngayDangKy": "dd/MM/yyyy",
  "lanDangKy": "string number e.g. '21'",
  "ngayThayDoi": "dd/MM/yyyy",
  "noiCapDkkd": "string or null",
  "vonDieuLe": "string or null - keep full text",
  "menhGiaCoPhan": "string or null",
  "tongSoCoPhan": "string or null",
  "nguoiDaiDienPhapLuat": [
    {
      "hoVaTen": "NAME ONLY — stop before Giới tính",
      "gioiTinh": "Nam or Nữ",
      "chucDanh": "string or null",
      "ngaySinh": "dd/MM/yyyy ONLY — NOT danToc or quocTich",
      "quocTich": "string or null — extract separately",
      "danToc": "string or null — extract separately",
      "loaiGiayTo": "string or null — label may be chứng thực or pháp lý",
      "soGiayTo": "string or null — label may be chứng thực or pháp lý",
      "ngayCap": "dd/MM/yyyy ONLY — NOT noiCap",
      "noiCap": "string or null — extract separately",
      "noiDkHktt": "string or null",
      "diaChiTt": "string or null"
    }
  ],
  "chiTietDiaChi": null,
  "thanhVienGopVon": [
    {
      "stt": "integer or null",
      "tenThanhVien": "string or null",
      "quocTich": "string or null",
      "diaChiLienLac": "string or null",
      "phanVonGop": "string or null",
      "tyLe": "string or null",
      "soGiayToPhapLy": "string or null",
      "ghiChu": "string or null"
    }
  ]
}

/no_think
IMPORTANT: Return ONLY the JSON object. No markdown, no code fences, no explanation."""


@functools.lru_cache(maxsize=1)
def _get_fpt_client() -> OpenAI:
    """Create OpenAI-compatible client for FPT Cloud."""
    api_key = config.FPT_API_KEY
    if not api_key:
        raise ValueError(
            "FPT_API_KEY not set. Export it or add to .env file: FPT_API_KEY='your-key'"
        )
    return OpenAI(
        base_url=config.FPT_API_BASE,
        api_key=api_key,
        timeout=httpx.Timeout(config.FPT_TIMEOUT, connect=config.FPT_CONNECT_TIMEOUT),
        max_retries=config.FPT_MAX_RETRIES,
    )


def _clean_json_response(text: str) -> str:
    """Strip markdown fences and thinking tags from LLM response."""
    # Remove <think>...</think> blocks (Qwen3 thinking mode)
    text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL)
    text = text.strip()

    # Remove markdown code fences
    if text.startswith("```"):
        text = re.sub(r'^```(?:json)?\s*\n?', '', text)
        text = re.sub(r'\n?```\s*$', '', text)

    return text.strip()


def _parse_llm_json(raw_response: str) -> Optional[dict]:
    """Parse LLM response into dict, handling common issues."""
    cleaned = _clean_json_response(raw_response)

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as e:
        logger.warning(f"[DKKD-LLM] JSON parse failed: {e}")
        logger.debug(f"Raw response (first 500 chars): {cleaned[:500]}")

        # Try to extract JSON object from the response
        match = re.search(r'\{[\s\S]*\}', cleaned)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass

        return None


def extract_dkkd_llm(
    raw_text: str,
    model: str = None,
    temperature: float = 0.0,
    max_tokens: int = 4096,
) -> Optional[dict]:
    """
    Extract business registration fields from OCR text using FPT Cloud LLM.

    Args:
        raw_text: OCR text from DeepSeek-OCR (all pages combined, with --- PAGE N --- markers)
        model: Override model name (default: FPT_MODEL from config)
        temperature: LLM temperature (0.0 = deterministic)
        max_tokens: Max output tokens

    Returns:
        dict with BusinessRegistration fields, or None if extraction failed.
        Returns None on ANY error — caller should fallback to regex parser.
    """
    model = model or config.FPT_MODEL
    text_len = len(raw_text)

    user_content = (
        "Extract business registration data from this Vietnamese ĐKKD OCR text:\n\n"
        f"{raw_text}"
    )

    raw_response = call_fpt(
        _get_fpt_client,
        model=model,
        system_prompt=DKKD_SYSTEM_PROMPT,
        user_content=user_content,
        temperature=temperature,
        max_tokens=max_tokens,
        tag="[DKKD-LLM]",
    )
    if raw_response is None:
        return None  # status (timeout / rate_limit / ...) already recorded

    result = _parse_llm_json(raw_response)
    if result is None:
        update_last_status(llm_status="json_parse_failed")
        logger.warning(f"[DKKD-LLM] JSON parse failed — model={model}, input={text_len} chars, "
                       f"response_preview={raw_response[:200]}")
        return None

    logger.info(
        f"[DKKD-LLM] Extraction OK — model={model}, "
        f"maSoDN={result.get('maSoDoanhNghiep')}, "
        f"tenDN={result.get('tenDoanhNghiep')}, "
        f"nguoiDDPL={len(result.get('nguoiDaiDienPhapLuat', []) or [])}, "
        f"thanhVienGV={len(result.get('thanhVienGopVon', []) or [])}"
    )
    return result


def extract_dkkd_llm_to_pydantic(raw_text: str, **kwargs):
    """
    Extract business registration data and return as Pydantic BusinessRegistration model.
    Falls back to None if extraction or validation fails.
    """
    from src.schemas.business_registration import BusinessRegistration

    result = extract_dkkd_llm(raw_text, **kwargs)
    if result is None:
        return None

    try:
        return BusinessRegistration(**result)
    except Exception as e:
        logger.warning(f"[DKKD-LLM] Pydantic validation failed: {e}")
        return None

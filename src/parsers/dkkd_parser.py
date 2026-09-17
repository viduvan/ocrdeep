# src/parsers/dkkd_parser.py
"""
Regex-based fallback parser for Vietnamese Business Registration Certificate (Giấy ĐKKD).
Used when LLM extraction fails or returns None.

Pattern: follows cccd_parser.py structure.

Known OCR format quirks handled:
- Markdown bold/italic wrappers: **text**, *text*
- Markdown links: [label](url) embedding value in label
- Pipe-delimited tables with separator rows (---|--- lines)
- Table header rows bắt nhầm "Mã số doanh nghiệp đối với doanh nghiệp"
- Loại giấy tờ / Số giấy tờ với label dư: "pháp lý của cá nhân: value"
- Vốn điều lệ bị merge vào dòng Email/Website
- noiCapDkkd bắt nhầm "Nơi cấp" của CCCD người ĐDPL
"""

import re
from typing import List, Optional

from src.schemas.business_registration import (
    BusinessRegistration,
    LegalRepresentative,
    ThanhVienGopVon,
    TableEntry,
)


# ── Helper utilities ───────────────────────────────────────────────────────────

def _strip_markdown(text: str) -> str:
    """Remove common markdown formatting artifacts from OCR output."""
    if not text:
        return text
    # Remove **bold** and *italic*
    text = re.sub(r'\*{1,2}([^*]+)\*{1,2}', r'\1', text)
    # Remove _italic_
    text = re.sub(r'_{1,2}([^_]+)_{1,2}', r'\1', text)
    # Extract text from markdown links [label](url) → label
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
    # Remove leading # heading markers
    text = re.sub(r'^#+\s*', '', text)
    return text.strip()


def _clean_value(val: str) -> Optional[str]:
    """Clean a raw extracted value: strip markdown, noise chars, empty strings."""
    if not val:
        return None
    val = _strip_markdown(val)
    # Strip trailing punctuation noise
    val = re.sub(r'[.;|]+$', '', val).strip()
    # Strip leading colon/space leftover from pattern
    val = re.sub(r'^[:\s]+', '', val).strip()
    if not val:
        return None
    return val


def _extract_field(text: str, *patterns: str) -> Optional[str]:
    """
    Try multiple label patterns and return the value on the same line.
    Handles markdown formatting and label repetition in value.
    """
    for pattern in patterns:
        m = re.search(
            rf'(?:{pattern})\s*:?\s*(.+?)(?:\r?\n|$)',
            text,
            re.IGNORECASE,
        )
        if m:
            val = m.group(1).strip()
            # Strip leading label repetition (OCR sometimes duplicates label on value line)
            for pat in patterns:
                val = re.sub(rf'^{pat}\s*:?\s*', '', val, flags=re.IGNORECASE).strip()
            val = _clean_value(val)
            if val:
                return val
    return None


def _extract_field_strict(text: str, label: str) -> Optional[str]:
    """
    Strict extraction: label must be at start of line (after optional * or -).
    Avoids false positives inside table headers containing keywords.
    E.g., "Mã số doanh nghiệp đối với doanh nghiệp" in table header must NOT match
    "Mã số doanh nghiệp: 0107303060".
    """
    # Must be: (start of line, optional list marker) + label + colon + value
    m = re.search(
        rf'(?:^|(?<=\n))\s*[*\-]?\s*(?:{label})\s*:\s*(.+?)(?:\r?\n|$)',
        text,
        re.IGNORECASE,
    )
    if m:
        val = m.group(1).strip()
        val = _clean_value(val)
        # Reject if value is too long (likely caught wrong thing, e.g. table header)
        if val and len(val) < 200:
            return val
    return None


def _normalize_date(date_str: Optional[str]) -> Optional[str]:
    """Normalize various Vietnamese date formats to dd/MM/yyyy."""
    if not date_str:
        return None
    date_str = _strip_markdown(date_str).strip()

    m = re.match(r'^(\d{1,2})/(\d{1,2})/(\d{4})$', date_str)
    if m:
        return f"{int(m.group(1)):02d}/{int(m.group(2)):02d}/{m.group(3)}"

    m = re.search(r'ngày\s*(\d{1,2})\s*tháng\s*(\d{1,2})\s*năm\s*(\d{4})', date_str, re.IGNORECASE)
    if m:
        return f"{int(m.group(1)):02d}/{int(m.group(2)):02d}/{m.group(3)}"

    m = re.match(r'^(\d{1,2})-(\d{1,2})-(\d{4})$', date_str)
    if m:
        return f"{int(m.group(1)):02d}/{int(m.group(2)):02d}/{m.group(3)}"

    return date_str


def _is_separator_row(cells: list) -> bool:
    """Return True if this pipe-table row is a separator (---|--- dashes only)."""
    return all(re.match(r'^[-:\s]+$', c) for c in cells if c.strip())


# ── Main enterprise info parser ────────────────────────────────────────────────

def _parse_enterprise_info(text: str, biz: BusinessRegistration) -> None:
    """Extract top-level enterprise fields from OCR text."""

    # ── Mã số doanh nghiệp ──
    # Use strict: "Mã số doanh nghiệp: XXXXXXXXXX" — must be followed by digits only
    m = re.search(
        r'(?:^|(?<=\n))\s*[*_]*\s*Mã số doanh nghiệp\s*[*_]*\s*:\s*[*_]*\s*(\d{10,13})',
        text, re.IGNORECASE
    )
    if not m:
        # Also try "Mã số thuế: XXXXXXXXXX" or MST: XXXXXXXXXX
        m = re.search(r'(?:Mã số thuế|MST)\s*:\s*(\d{10,13})', text, re.IGNORECASE)
    biz.maSoDoanhNghiep = m.group(1).strip() if m else None

    # ── Tên doanh nghiệp ──
    # Strict: "Tên công ty viết bằng tiếng Việt:" or "Tên doanh nghiệp:"
    # Must NOT start with ** only (markdown artifact)
    raw = _extract_field_strict(
        text,
        r'Tên(?:\s+công\s+ty)?\s+(?:viết\s+bằng\s+)?tiếng\s+Việt',
    ) or _extract_field_strict(text, r'Tên doanh nghiệp') or _extract_field_strict(text, r'Tên công ty')
    # Reject if it's just markdown noise
    if raw and re.match(r'^\*+$', raw):
        raw = None
    biz.tenDoanhNghiep = raw

    # ── Tên tiếng Anh ──
    biz.tenDoanhNghiepEn = (
        _extract_field_strict(text, r'Tên(?:\s+công\s+ty)?\s+(?:viết\s+bằng\s+)?tiếng\s+nước\s+ngoài')
        or _extract_field_strict(text, r'Tên(?:\s+doanh\s+nghiệp)?\s+(?:bằng\s+)?tiếng\s+Anh')
        or _extract_field_strict(text, r'Tên giao dịch')
    )

    # ── Tên viết tắt ──
    biz.tenDoanhNghiepVietTat = _extract_field_strict(text, r'Tên(?:\s+công\s+ty)?\s+viết\s+tắt')

    # ── Loại hình ──
    biz.loaiHinhDoanhNghiep = (
        _extract_field_strict(text, r'Loại hình doanh nghiệp')
        or _extract_field_strict(text, r'Loại hình')
    )

    # ── Địa chỉ trụ sở chính ──
    # Strict match to avoid table header "Địa chỉ liên lạc đối với..."
    biz.diaChi = _extract_field_strict(text, r'Địa chỉ trụ sở chính')
    if not biz.diaChi:
        # Fallback: line directly after "2. Địa chỉ trụ sở chính" heading
        m = re.search(
            r'(?:2\.\s*)?Địa chỉ trụ sở chính\s*\n+\s*(.+?)(?:\n|$)',
            text, re.IGNORECASE
        )
        if m:
            biz.diaChi = _clean_value(m.group(1))

    # ── Điện thoại ──
    biz.dienThoai = _extract_field_strict(text, r'Điện thoại') or _extract_field_strict(text, r'Tel')

    # ── Email — only accept proper email format ──
    raw_email = _extract_field_strict(text, r'E-?mail')
    if raw_email:
        # Extract actual email address from potential noise
        email_m = re.search(r'[\w.\-+]+@[\w.\-]+\.[a-zA-Z]{2,}', raw_email)
        biz.email = email_m.group(0) if email_m else None
    else:
        biz.email = None

    # ── Fax ──
    biz.fax = _extract_field_strict(text, r'(?:Số\s+)?Fax')

    # ── Website — only accept URL-like value ──
    raw_web = _extract_field_strict(text, r'Website')
    if raw_web:
        web_m = re.search(r'(?:https?://|www\.)\S+', raw_web, re.IGNORECASE)
        biz.website = web_m.group(0) if web_m else None
    else:
        biz.website = None

    # ── Vốn điều lệ ──
    # OCR sometimes merges vốn vào dòng email/website như: "Email: [Website: 9.000.000.000 đồng](url)"
    # Strategy 1: direct label
    biz.vonDieuLe = _extract_field_strict(text, r'Vốn điều lệ')
    if not biz.vonDieuLe:
        # Strategy 2: find monetary amount + đồng/VND in the text (line must not look like a table row)
        for line in text.splitlines():
            if re.search(r'\d[\d.,]+\s*(?:đồng|VND|VNĐ)', line, re.IGNORECASE):
                # Skip table rows (pipe-delimited)
                if '|' in line:
                    continue
                # Skip lines that are clearly not vốn điều lệ context
                if re.search(r'góp vốn|phần vốn|tỷ lệ', line, re.IGNORECASE):
                    continue
                m2 = re.search(r'(\d[\d.,]+\s*(?:đồng|VND|VNĐ))', line, re.IGNORECASE)
                if m2:
                    biz.vonDieuLe = m2.group(1).strip()
                    break

    # ── Mệnh giá cổ phần / Tổng số cổ phần ──
    biz.menhGiaCoPhan = _extract_field_strict(text, r'Mệnh giá cổ phần')
    biz.tongSoCoPhan = _extract_field_strict(text, r'Tổng số cổ phần')

    # ── Ngày đăng ký lần đầu ──
    raw_ngay = (
        _extract_field_strict(text, r'Đăng ký lần đầu ngày')
        or _extract_field_strict(text, r'Đăng ký lần đầu')
        or _extract_field_strict(text, r'Ngày cấp lần đầu')
    )
    biz.ngayDangKy = _normalize_date(raw_ngay)

    # ── Lần đăng ký thay đổi ──
    m = re.search(r'(?:Đăng ký thay đổi lần thứ|Lần thứ)[:\s,]*(\d+)', text, re.IGNORECASE)
    if m:
        biz.lanDangKy = m.group(1).strip()

    # ── Ngày thay đổi ──
    m = re.search(
        r'(?:Đăng ký thay đổi.*?)ngày\s*(\d{1,2})\s*tháng\s*(\d{1,2})\s*năm\s*(\d{4})',
        text, re.IGNORECASE | re.DOTALL
    )
    if m:
        biz.ngayThayDoi = f"{int(m.group(1)):02d}/{int(m.group(2)):02d}/{m.group(3)}"
    else:
        biz.ngayThayDoi = _normalize_date(
            _extract_field_strict(text, r'Ngày đăng ký thay đổi')
            or _extract_field_strict(text, r'Ngày thay đổi')
        )

    # ── Nơi cấp ĐKKD ──
    # Tìm "Phòng Đăng ký kinh doanh" hoặc "Sở Kế hoạch" — KHÔNG dùng "Nơi cấp"
    # vì "Nơi cấp" thường nằm trong block người ĐDPL (nơi cấp CCCD/CMND)
    m = re.search(
        r'((?:Phòng\s+Đăng\s+ký\s+kinh\s+doanh|Sở\s+Kế\s+hoạch\s+và\s+Đầu\s+tư)[^\n]*)',
        text, re.IGNORECASE
    )
    if m:
        biz.noiCapDkkd = _clean_value(m.group(1))


# ── Legal representative parser ────────────────────────────────────────────────

def _parse_legal_representatives(text: str) -> List[LegalRepresentative]:
    """
    Extract legal representative blocks.
    Handles multiple representatives separated by known section markers.
    """
    reps = []

    split_pattern = re.compile(
        r'(?:^|\n)\s*\d*\.?\s*Người đại diện(?:\s+theo)?\s+pháp\s+luật',
        re.IGNORECASE,
    )
    parts = split_pattern.split(text)
    rep_parts = parts[1:] if len(parts) > 1 else []

    if not rep_parts:
        if re.search(r'Người đại diện(?:\s+theo)?\s+pháp\s+luật', text, re.IGNORECASE):
            rep_parts = [text]

    for part in rep_parts:
        rep = LegalRepresentative()

        rep.hoVaTen = (
            _extract_field_strict(part, r'Họ[,\s]+chữ\s+đệm\s+và\s+tên')
            or _extract_field_strict(part, r'Họ\s+và\s+tên')
            or _extract_field_strict(part, r'Họ tên')
        )
        rep.gioiTinh = _extract_field_strict(part, r'Giới tính')
        rep.chucDanh = _extract_field_strict(part, r'Chức danh') or _extract_field_strict(part, r'Chức vụ')

        raw_birth = (
            _extract_field_strict(part, r'Ngày[,\s]+tháng[,\s]+năm\s+sinh')
            or _extract_field_strict(part, r'Sinh ngày')
            or _extract_field_strict(part, r'Ngày sinh')
        )
        rep.ngaySinh = _normalize_date(raw_birth)

        rep.quocTich = _extract_field_strict(part, r'Quốc tịch')
        rep.danToc = _extract_field_strict(part, r'Dân tộc')

        # Loại giấy tờ — strip "pháp lý của cá nhân:" prefix
        raw_loai = _extract_field_strict(part, r'Loại giấy tờ pháp lý(?:\s+của\s+cá\s+nhân)?')
        if not raw_loai:
            raw_loai = _extract_field_strict(part, r'Loại giấy tờ')
        rep.loaiGiayTo = raw_loai

        # Số giấy tờ — strict match to extract only the ID number
        # Handles: "Số giấy tờ pháp lý của cá nhân: 001077025553"
        so_m = re.search(
            r'(?:Số\s+(?:giấy\s+tờ\s+pháp\s+lý(?:\s+của\s+cá\s+nhân)?|CCCD|CMND|Hộ\s+chiếu)|CMND/CCCD\s+số)\s*:\s*(\S+)',
            part, re.IGNORECASE
        )
        rep.soGiayTo = so_m.group(1).strip() if so_m else None

        raw_issue = _extract_field_strict(part, r'Ngày cấp')
        rep.ngayCap = _normalize_date(raw_issue)

        rep.noiCap = _extract_field_strict(part, r'Nơi cấp')
        rep.noiDkHktt = (
            _extract_field_strict(part, r'Nơi đăng ký hộ khẩu thường trú')
            or _extract_field_strict(part, r'ĐKHKTT')
            or _extract_field_strict(part, r'Hộ khẩu thường trú')
        )
        rep.diaChiTt = (
            _extract_field_strict(part, r'Địa chỉ thường trú')
            or _extract_field_strict(part, r'Chỗ ở hiện tại')
            or _extract_field_strict(part, r'Nơi ở hiện nay')
        )

        if rep.hoVaTen:
            reps.append(rep)

    return reps


# ── Capital contributors table parser ─────────────────────────────────────────

def _parse_capital_contributors(text: str) -> ThanhVienGopVon:
    """
    Extract capital contributors from the table section.
    Table: STT | Tên thành viên | Quốc tịch | Địa chỉ | Phần vốn góp | Tỷ lệ | Số GTPL | Ghi chú
    Returns ThanhVienGopVon in FE contract format: { Tables: [{ TableJson: {...} }] }
    """
    contributors = []

    # Find the capital contributors section (last occurrence if duplicated)
    # Take the LAST match so we get section 4 (not the orphan table at top of page)
    section_matches = list(re.finditer(
        r'(?:Danh sách thành viên góp vốn)(.*?)(?=\n---\s*PAGE|\Z)',
        text,
        re.IGNORECASE | re.DOTALL,
    ))
    if not section_matches:
        return ThanhVienGopVon()

    # Use the LAST found section (avoids orphan duplicate tables at page top)
    table_text = section_matches[-1].group(1)

    # Strategy 1: Pipe-delimited table rows
    pipe_rows = re.findall(r'\|(.+?)\|(.+?)\|(.+?)\|(.+?)\|(.+?)\|(.+?)\|(.+?)\|', table_text)
    if pipe_rows:
        for row in pipe_rows:
            cells = [c.strip() for c in row]
            if len(cells) < 7:
                continue
            # Skip header rows (contain column name keywords)
            if re.search(r'STT|Tên thành viên|Quốc tịch', cells[0], re.IGNORECASE):
                continue
            # Skip separator rows (all dashes/colons)
            if _is_separator_row(cells):
                continue
            # Skip empty rows
            if not any(c for c in cells if c):
                continue

            try:
                stt_val = int(cells[0]) if cells[0].isdigit() else None
            except (ValueError, IndexError):
                stt_val = None

            name = _clean_value(cells[1])
            if not name:
                continue

            contrib = {
                "stt": stt_val,
                "tenThanhVien": name,
                "quocTich": _clean_value(cells[2]),
                "diaChiLienLac": _clean_value(cells[3]),
                "phanVonGop": _clean_value(cells[4]),
                "tyLe": _clean_value(cells[5]),
                "soGiayToPhapLy": _clean_value(cells[6]),
                "ghiChu": _clean_value(cells[7]) if len(cells) > 7 else None,
            }
            contributors.append(contrib)

        if contributors:
            tables = [TableEntry(TableJson=c) for c in contributors]
            return ThanhVienGopVon(Tables=tables)

    # Strategy 2: Numbered rows in plain text
    row_pattern = re.compile(r'^(\d+)[.\s]+(.+?)$', re.MULTILINE)
    for stt_str, content in row_pattern.findall(table_text):
        contrib = {}
        try:
            contrib["stt"] = int(stt_str)
        except ValueError:
            pass
        contrib["tenThanhVien"] = _clean_value(content)
        m = re.search(r'(\d+[\.,]?\d*)\s*%', content)
        if m:
            contrib["tyLe"] = m.group(0).strip()
        if contrib.get("tenThanhVien"):
            contributors.append(contrib)

    if contributors:
        tables = [TableEntry(TableJson=c) for c in contributors]
        return ThanhVienGopVon(Tables=tables)
    return ThanhVienGopVon()


# ── Main public API ────────────────────────────────────────────────────────────

def parse_dkkd(raw_text: str) -> BusinessRegistration:
    """
    Parse business registration certificate from OCR text using regex patterns.
    Used as fallback when LLM extraction fails.

    Args:
        raw_text: Full OCR text (all pages combined, may contain --- PAGE N --- markers)

    Returns:
        BusinessRegistration object with extracted fields (some may be None if not found)
    """
    biz = BusinessRegistration()
    _parse_enterprise_info(raw_text, biz)
    biz.nguoiDaiDienPhapLuat = _parse_legal_representatives(raw_text)
    biz.thanhVienGopVon = _parse_capital_contributors(raw_text)
    return biz

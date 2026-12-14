"""ĐKKD result shaping: LLM output -> FE schema, plus regex fixes on the final dict.

ĐKKD certificates often print several fields on one line, e.g.
"Sinh ngày: 10/06/1973    Dân tộc: Kinh    Quốc tịch: Việt Nam", so values are split here.
"""
import re
from typing import Optional


def parse_vn_address(addr: str) -> Optional[dict]:
    """Best-effort split of a Vietnamese address into country/province/district/ward/street."""
    if not addr or not addr.strip():
        return None

    result = {"country": "Việt Nam", "province": None, "provinceCode": None,
              "district": None, "ward": None, "street": None}

    addr = addr.strip().rstrip(",").strip()

    addr = re.sub(r',?\s*Việt\s*Nam\s*$', '', addr, flags=re.IGNORECASE).strip()

    province_m = re.search(
        r'(?:,\s*)?(?:Thành phố|Tỉnh|TP\.?)\s+(.+?)$', addr, re.IGNORECASE
    )
    if province_m:
        result["province"] = province_m.group(1).strip()
        addr = addr[:province_m.start()].rstrip(",").strip()

    district_m = re.search(
        r'(?:,\s*)?(?:Quận|Huyện|Thị xã|TX\.?)\s+(.+?)$', addr, re.IGNORECASE
    )
    if district_m:
        result["district"] = district_m.group(1).strip()
        addr = addr[:district_m.start()].rstrip(",").strip()

    ward_m = re.search(
        r'(?:,\s*)?(?:Phường|Xã|Thị trấn|TT\.?)\s+(.+?)$', addr, re.IGNORECASE
    )
    if ward_m:
        result["ward"] = ward_m.group(1).strip()
        addr = addr[:ward_m.start()].rstrip(",").strip()

    if addr.strip():
        result["street"] = addr.strip()

    return result


def transform_llm_to_fe_format(llm_data: dict) -> dict:
    """Map the flat LLM output to the FE schema (thanhVienGopVon tables, structured addresses)
    and split fields the model returned concatenated on one line."""
    data = dict(llm_data)

    tvgv = data.get("thanhVienGopVon")
    if isinstance(tvgv, list):
        tables = [{"TableJson": item if isinstance(item, dict) else {}} for item in tvgv]
        data["thanhVienGopVon"] = {"Tables": tables if tables else [{"TableJson": {}}]}
    elif tvgv is None:
        data["thanhVienGopVon"] = {"Tables": [{"TableJson": {}}]}

    if not data.get("chiTietDiaChi") and data.get("diaChi"):
        parsed = parse_vn_address(data["diaChi"])
        if parsed:
            data["chiTietDiaChi"] = parsed

    reps = data.get("nguoiDaiDienPhapLuat", [])
    if isinstance(reps, list):
        for rep in reps:
            if not isinstance(rep, dict):
                continue
            if not rep.get("chiTietNoiDkHktt") and rep.get("noiDkHktt"):
                parsed = parse_vn_address(rep["noiDkHktt"])
                if parsed:
                    rep["chiTietNoiDkHktt"] = parsed
            if not rep.get("chiTietDiaChiTt") and rep.get("diaChiTt"):
                parsed = parse_vn_address(rep["diaChiTt"])
                if parsed:
                    rep["chiTietDiaChiTt"] = parsed


    phone = data.get("dienThoai") or ""
    if phone and re.search(r'Fax\s*:', phone, re.IGNORECASE):
        parts = re.split(r'\s+Fax\s*:\s*', phone, maxsplit=1, flags=re.IGNORECASE)
        data["dienThoai"] = parts[0].strip().rstrip(",;") if parts[0].strip() else None
        if len(parts) > 1 and not data.get("fax"):
            fax_val = parts[1].strip().rstrip(",;")
            web_m = re.split(r'\s+(?:Website|Web)\s*:\s*', fax_val, maxsplit=1, flags=re.IGNORECASE)
            data["fax"] = web_m[0].strip() if web_m[0].strip() else None
            if len(web_m) > 1 and not data.get("website"):
                data["website"] = web_m[1].strip() or None

    phone2 = data.get("dienThoai") or ""
    if phone2 and re.search(r'Website\s*:', phone2, re.IGNORECASE):
        parts = re.split(r'\s+(?:Website|Web)\s*:\s*', phone2, maxsplit=1, flags=re.IGNORECASE)
        data["dienThoai"] = parts[0].strip().rstrip(",;") if parts[0].strip() else None
        if len(parts) > 1 and not data.get("website"):
            data["website"] = parts[1].strip() or None
    email_val = data.get("email") or ""
    if email_val and re.search(r'Website\s*:', email_val, re.IGNORECASE):
        parts = re.split(r'\s+(?:Website|Web)\s*:\s*', email_val, maxsplit=1, flags=re.IGNORECASE)
        data["email"] = parts[0].strip().rstrip(",;") if parts[0].strip() else None
        if len(parts) > 1 and not data.get("website"):
            data["website"] = parts[1].strip() or None

    reps2 = data.get("nguoiDaiDienPhapLuat", [])
    if isinstance(reps2, list):
        for rep in reps2:
            if not isinstance(rep, dict):
                continue

            ht = rep.get("hoVaTen") or ""
            if ht and re.search(r'Giới\s*tính\s*:', ht, re.IGNORECASE):
                parts = re.split(r'\s+Giới\s*tính\s*:\s*', ht, maxsplit=1, flags=re.IGNORECASE)
                rep["hoVaTen"] = parts[0].strip() if parts[0].strip() else None
                if len(parts) > 1 and not rep.get("gioiTinh"):
                    rep["gioiTinh"] = parts[1].strip() or None

            ns = rep.get("ngaySinh") or ""
            if ns and re.search(r'(?:Dân tộc|Quốc tịch)', ns, re.IGNORECASE):
                date_m = re.match(r'(\d{1,2}/\d{1,2}/\d{4})', ns)
                if date_m:
                    rep["ngaySinh"] = date_m.group(1)
                dt_m = re.search(r'Dân\s*tộc\s*:\s*(\S+)', ns, re.IGNORECASE)
                if dt_m and not rep.get("danToc"):
                    rep["danToc"] = dt_m.group(1).strip()
                qt_m = re.search(r'Quốc\s*tịch\s*:\s*(.+?)(?:\s{2,}|$)', ns, re.IGNORECASE)
                if qt_m and not rep.get("quocTich"):
                    rep["quocTich"] = qt_m.group(1).strip()

            nc = rep.get("ngayCap") or ""
            if nc and re.search(r'Nơi cấp', nc, re.IGNORECASE):
                date_m = re.match(r'(\d{1,2}/\d{1,2}/\d{4})', nc)
                if date_m:
                    rep["ngayCap"] = date_m.group(1)
                nc_m = re.search(r'Nơi\s*cấp\s*:\s*(.+?)$', nc, re.IGNORECASE)
                if nc_m and not rep.get("noiCap"):
                    rep["noiCap"] = nc_m.group(1).strip()

            lg = rep.get("loaiGiayTo") or ""
            if lg and re.search(r'Số\s*(?:giấy\s*tờ|CMND|CCCD)', lg, re.IGNORECASE):
                parts = re.split(r'\s+Số\s*(?:giấy\s*tờ|CMND|CCCD)\s*:?\s*', lg, maxsplit=1, flags=re.IGNORECASE)
                rep["loaiGiayTo"] = parts[0].strip() if parts[0].strip() else None
                if len(parts) > 1 and not rep.get("soGiayTo"):
                    rep["soGiayTo"] = parts[1].strip() or None


    return data


def postprocess_biz_data(biz_data: dict, raw_text: str) -> None:
    """Final in-place fixes on the dumped result: fill gaps from raw_text, split
    concatenated fields, parse structured addresses."""


    if not biz_data.get("maSoThueHkd") and biz_data.get("maSoDoanhNghiep"):
        biz_data["maSoThueHkd"] = biz_data["maSoDoanhNghiep"]

    if not biz_data.get("loaiHinhDoanhNghiep") and raw_text:
        header_m = re.search(
            r'GIẤY\s+CHỨNG\s+NHẬN\s+ĐĂNG\s+KÝ\s+DOANH\s+NGHIỆP\s*\n\s*(.+?)(?:\n|$)',
            raw_text, re.IGNORECASE
        )
        if header_m:
            type_text = header_m.group(1).strip()
            if re.search(r'(?:CÔNG TY|DOANH NGHIỆP)', type_text, re.IGNORECASE):
                biz_data["loaiHinhDoanhNghiep"] = type_text.lower()

    if raw_text:
        addr_m = re.search(
            r'(?:2\.?\s*)?Địa chỉ trụ sở chính\s*\n\s*(.+?)(?:\n|$)',
            raw_text, re.IGNORECASE
        )
        if addr_m:
            section2_addr = addr_m.group(1).strip()
            current_addr = biz_data.get("diaChi") or ""
            if section2_addr and section2_addr != current_addr:
                if re.search(r'(?:Phường|Quận|Thành phố|Tỉnh|Huyện)', section2_addr):
                    biz_data["diaChi"] = section2_addr

    phone = biz_data.get("dienThoai") or ""
    if phone and re.search(r'Fax\s*:', phone, re.IGNORECASE):
        parts = re.split(r'\s+Fax\s*:\s*', phone, maxsplit=1, flags=re.IGNORECASE)
        biz_data["dienThoai"] = parts[0].strip().rstrip(",;") if parts[0].strip() else None
        if len(parts) > 1 and not biz_data.get("fax"):
            fax_val = parts[1].strip().rstrip(",;")
            web_parts = re.split(r'\s+(?:Website|Web)\s*:\s*', fax_val, maxsplit=1, flags=re.IGNORECASE)
            biz_data["fax"] = web_parts[0].strip() if web_parts[0].strip() else None
            if len(web_parts) > 1 and not biz_data.get("website"):
                biz_data["website"] = web_parts[1].strip() or None

    phone2 = biz_data.get("dienThoai") or ""
    if phone2 and re.search(r'Website\s*:', phone2, re.IGNORECASE):
        parts = re.split(r'\s+(?:Website|Web)\s*:\s*', phone2, maxsplit=1, flags=re.IGNORECASE)
        biz_data["dienThoai"] = parts[0].strip().rstrip(",;") if parts[0].strip() else None
        if len(parts) > 1 and not biz_data.get("website"):
            biz_data["website"] = parts[1].strip() or None

    email_val = biz_data.get("email") or ""
    if email_val and re.search(r'Website\s*:', email_val, re.IGNORECASE):
        parts = re.split(r'\s+(?:Website|Web)\s*:\s*', email_val, maxsplit=1, flags=re.IGNORECASE)
        biz_data["email"] = parts[0].strip().rstrip(",;") if parts[0].strip() else None
        if len(parts) > 1 and not biz_data.get("website"):
            biz_data["website"] = parts[1].strip() or None

    if not biz_data.get("website") and raw_text:
        web_m = re.search(r'Website\s*:\s*(\S+)', raw_text, re.IGNORECASE)
        if web_m:
            biz_data["website"] = web_m.group(1).strip()

    if not biz_data.get("chiTietDiaChi") and biz_data.get("diaChi"):
        parsed = parse_vn_address(biz_data["diaChi"])
        if parsed:
            biz_data["chiTietDiaChi"] = parsed

    reps = biz_data.get("nguoiDaiDienPhapLuat", [])
    if isinstance(reps, list):
        for rep in reps:
            if not isinstance(rep, dict):
                continue

            ht = rep.get("hoVaTen") or ""
            if ht and re.search(r'Giới\s*tính\s*:', ht, re.IGNORECASE):
                parts = re.split(r'\s{2,}Giới\s*tính\s*:\s*', ht, maxsplit=1, flags=re.IGNORECASE)
                rep["hoVaTen"] = parts[0].strip() if parts[0].strip() else None
                if len(parts) > 1 and not rep.get("gioiTinh"):
                    rep["gioiTinh"] = parts[1].strip() or None

            ns = rep.get("ngaySinh") or ""
            if ns and re.search(r'(?:Dân tộc|Quốc tịch)', ns, re.IGNORECASE):
                date_m = re.match(r'(\d{1,2}/\d{1,2}/\d{4})', ns)
                if date_m:
                    rep["ngaySinh"] = date_m.group(1)
                dt_m = re.search(r'Dân\s*tộc\s*:\s*(\S+)', ns, re.IGNORECASE)
                if dt_m and not rep.get("danToc"):
                    rep["danToc"] = dt_m.group(1).strip()
                qt_m = re.search(r'Quốc\s*tịch\s*:\s*(.+?)(?:\s{2,}|$)', ns, re.IGNORECASE)
                if qt_m and not rep.get("quocTich"):
                    rep["quocTich"] = qt_m.group(1).strip()

            nc = rep.get("ngayCap") or ""
            if nc and re.search(r'Nơi\s*cấp', nc, re.IGNORECASE):
                date_m = re.match(r'(\d{1,2}/\d{1,2}/\d{4})', nc)
                if date_m:
                    rep["ngayCap"] = date_m.group(1)
                nc_m = re.search(r'Nơi\s*cấp\s*:\s*(.+?)$', nc, re.IGNORECASE)
                if nc_m and not rep.get("noiCap"):
                    rep["noiCap"] = nc_m.group(1).strip()

            lg = rep.get("loaiGiayTo") or ""
            if lg and re.search(r'Số\s*(?:giấy|CMND|CCCD)', lg, re.IGNORECASE):
                parts = re.split(r'\s+Số\s*(?:giấy\s*(?:tờ|chứng)|CMND|CCCD)\s*[^:]*:\s*', lg, maxsplit=1, flags=re.IGNORECASE)
                rep["loaiGiayTo"] = parts[0].strip() if parts[0].strip() else None
                if len(parts) > 1 and not rep.get("soGiayTo"):
                    rep["soGiayTo"] = parts[1].strip() or None

            if not rep.get("chiTietNoiDkHktt") and rep.get("noiDkHktt"):
                parsed = parse_vn_address(rep["noiDkHktt"])
                if parsed:
                    rep["chiTietNoiDkHktt"] = parsed

            if not rep.get("chiTietDiaChiTt") and rep.get("diaChiTt"):
                parsed = parse_vn_address(rep["diaChiTt"])
                if parsed:
                    rep["chiTietDiaChiTt"] = parsed

    if raw_text and isinstance(reps, list):
        for rep in reps:
            if not isinstance(rep, dict):
                continue
            if not rep.get("loaiGiayTo"):
                lg_m = re.search(
                    r'Loại\s+giấy\s+tờ\s+(?:pháp\s+lý|chứng\s+thực)\s+(?:của\s+)?cá\s+nhân\s*:\s*(.+?)(?:\n|$)',
                    raw_text, re.IGNORECASE
                )
                if lg_m:
                    rep["loaiGiayTo"] = lg_m.group(1).strip()
            if not rep.get("soGiayTo"):
                sg_m = re.search(
                    r'Số\s+giấy\s+(?:tờ\s+pháp\s+lý|chứng\s+thực)\s+(?:của\s+)?cá\s+nhân\s*:\s*(\S+)',
                    raw_text, re.IGNORECASE
                )
                if sg_m:
                    rep["soGiayTo"] = sg_m.group(1).strip()

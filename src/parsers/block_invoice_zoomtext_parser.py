
import re
import unicodedata
from typing import List, Tuple
from src.schemas.invoice import Invoice

def _strip_diacritics(s: str) -> str:
    """Strip Unicode diacritics for fuzzy comparison (e.g., ÔNE → ONE)."""
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')

try:
    from src.parsers.block_invoice_parser import (
        parse_serial_form_no,
        parse_seller,
        parse_buyer,
        SELLER_LABEL_KEYS,
        BUYER_LABEL_KEYS,
    )
except ImportError:
    # Stubs used when the import fails (circular import or path issue)
    def parse_serial_form_no(text: str) -> Tuple[str, str]:
        return text.strip(), None
    parse_seller = None
    parse_buyer = None
    SELLER_LABEL_KEYS = {}
    BUYER_LABEL_KEYS = {}


def _detect_zoom_blocks(lines: List[str]):
    """Split zoom text into seller / buyer / header blocks (EN and VN invoices)."""
    seller_lines = []
    buyer_lines = []
    header_lines = []

    current = "header"

    SELLER_TRIGGERS = [
        "the seller:", "seller:", "shipper:", "shipper name", "beneficiary:",
        "beneficiary name",  # e.g. "## Beneficiary Name and Address" (no colon)
        "đơn vị bán hàng", "đơn vị bán", "bên a", "bên bán",
        "người bán",
        # EN commercial invoice
        "exporter:", "exporter details", "exporter name", "sender:", "sender name", "sender",
        "ship from", "bill from", "billed from", "shipper/exporter",
        "sender/exporter", "vendor/exporter", "from:",
        # Indian invoice
        "sold by",
    ]
    BUYER_TRIGGERS = [
        "the buyer:", "buyer:", "consignee:", "consignee", "bill to:", "bill to", "billed to",
        "khách hàng", "đơn vị mua", "bên b", "bên mua",
        "người mua",
        "tên người mua hàng", "họ tên người mua",
        "tên đơn vị mua", "người mua hàng:", "người mua",
        "tên đơn vị",  # "Tên đơn vị (Company):" appears in the buyer section
        # EN commercial invoice
        "sold to", "ship to", "importer:", "importer details",
        "consigned to", "consignee name", "invoice to", "recipient", "receiver",
        "notify party", "customer:", "issued to", "addressed to",
        # L/C trade: "For Account and Risk of M/s:" / "For Account of:"
        "for account and risk", "for account & risk", "for account of",
        # Indian invoice
        "billing address", "shipping address",
    ]
    HEADER_TRIGGERS = [
        "commercial invoice", "proforma invoice", "pro forma invoice",
        "tax invoice", "packing list",
        "vat invoice", "hóa đơn", "hòa đơn", "phiếu",
        "inv. no", "inv no", "invoice no",
        "invoice number", "invoice #",
        "inv. date", "s/c no", "payment",
        "transportation", "ký hiệu", "kí hiệu",
        "ngày:", "date:", "mã cửa hàng", "số đơn hàng",
        "date issued", "due date", "invoice date",
    ]

    # First unlabeled line is the seller name: the part before 2+ spaces, if it has no colon
    INVOICE_TYPE_KEYWORDS = {'invoice', 'commercial invoice', 'proforma invoice',
                              'pro forma invoice', 'tax invoice', 'vat invoice',
                              'packing list',
                              'hóa đơn', 'hòa đơn', 'phiếu'}
    first_content_idx = None
    for i, line in enumerate(lines):
        stripped = line.strip().strip('*').strip()
        if not stripped or stripped.startswith('|'):
            continue
        # Markdown headers: skip section labels, keep company-name headings
        if stripped.startswith('#'):
            _heading = stripped.lstrip('#').strip()
            _section_kws = ['shipper', 'exporter', 'consignee', 'importer', 'buyer',
                            'seller', 'invoice', 'bill', 'ship to', 'details',
                            'commercial', 'proforma', 'summary',
                            'hóa đơn', 'hòa đơn', 'phiếu']
            if any(sk in _heading.lower() for sk in _section_kws):
                continue
            # Pure numbers are invoice IDs (#123144), not company names
            if _heading.replace('-', '').replace('/', '').isdigit():
                continue
            if _heading and len(_heading) > 2:
                first_content_idx = i
                break
            continue
        first_part = re.split(r'\s{2,}', stripped)[0].strip()
        first_part_clean = first_part.lstrip('#').strip()
        if first_part_clean and ":" not in first_part_clean:
            # Invoice type keywords are document titles, not company names
            _fp_low = first_part_clean.lower()
            if _fp_low in INVOICE_TYPE_KEYWORDS:
                continue
            if 'zoom text' in _fp_low or _fp_low.startswith('--'):
                continue
            if any(hk in _fp_low for hk in HEADER_TRIGGERS):
                continue
            # Skip dates ("05 April 2023", "JAN-9-2026", "Ngày 26 tháng 05 năm 2025")
            if re.match(r'^\d{1,2}\s+[A-Za-z]+\s+\d{4}$', first_part_clean) or \
               re.match(r'^[A-Za-z]{3,}\s+\d{1,2},?\s+\d{4}$', first_part_clean) or \
               re.match(r'^[A-Za-z]{3}[\-]\d{1,2}[\-]\d{4}$', first_part_clean) or \
               re.match(r'^Ngày\s+(?:\([^)]*\)\s*)?\d+\s+tháng', first_part_clean, re.I):
                continue
            if any(sk in _fp_low for sk in ['bản thể hiện', 'mã cqt']):
                continue
            if first_part_clean.startswith('(') or (first_part_clean.startswith('*') and first_part_clean.endswith('*')):
                continue
            first_content_idx = i
            break

    for idx, line in enumerate(lines):
        l = line.lower().strip()

        if 'zoom text' in l and l.strip('-').strip().replace('zoom text', '').strip() == '':
            continue
        if 'zoom right' in l and l.strip('-').strip().replace('zoom right', '').strip() == '':
            continue

        # Seller triggers take priority on this line
        if any(k in l for k in SELLER_TRIGGERS):
            current = "seller"
        elif any(k in l for k in BUYER_TRIGGERS):
            current = "buyer"
        # Lines ending with " to:" (e.g. "ISS.I60 To:", "Issued To:") start the buyer block
        elif re.search(r'\bto\s*:\s*\**\s*$', l):
            current = "buyer"
        # Checked before HEADER_TRIGGERS
        elif idx == first_content_idx and current == "header":
            current = "seller"
        elif any(k in l for k in HEADER_TRIGGERS):
            current = "header"

        if current == "seller":
            seller_lines.append(line)
        elif current == "buyer":
            buyer_lines.append(line)
        else:
            header_lines.append(line)

    return seller_lines, buyer_lines, header_lines


def _parse_en_seller(lines: List[str], invoice: Invoice) -> None:
    """Parse the seller block (EN labels or VN unlabeled first-line company name)."""
    # Pipe-table pre-scan: seller name/address listed under a seller column header
    _pt_header_idx = None
    _pt_seller_col = None
    for _pi, _pline in enumerate(lines):
        _ps = _pline.strip()
        if not _ps.startswith('|'):
            continue
        _pcells = [c.strip().strip('*').strip() for c in _ps.split('|')]
        _pcells_real = [c for c in _pcells if c != '']
        if len(_pcells_real) < 2:
            continue
        _seller_col_kws = ['beneficiary', 'shipper', 'exporter', 'seller', 'sender']
        for _ci, _col in enumerate(_pcells_real):
            if any(k in _col.lower() for k in _seller_col_kws):
                _pt_header_idx = _pi
                _pt_seller_col = _ci
                break
        if _pt_header_idx is not None:
            break

    if _pt_header_idx is not None and _pt_seller_col is not None:
        _pt_name = None
        _pt_addr_parts = []
        for _di in range(_pt_header_idx + 1, len(lines)):
            _dline = lines[_di].strip()
            if not _dline.startswith('|'):
                break
            if set(_dline).issubset({'|', '-', ' ', ':', '+'}):
                continue
            # Positional split keeps empty cells aligned with the header
            _dcells_pos = [c.strip().strip('*').strip() for c in _dline.split('|')]
            if _dcells_pos and _dcells_pos[0] == '':
                _dcells_pos = _dcells_pos[1:]
            if _dcells_pos and _dcells_pos[-1] == '':
                _dcells_pos = _dcells_pos[:-1]
            if _pt_seller_col >= len(_dcells_pos):
                continue
            _cell_val = _dcells_pos[_pt_seller_col].strip()
            if not _cell_val:
                continue
            if not _pt_name:
                _pt_name = _cell_val
            else:
                # Subsequent rows in the same column are the address
                _pt_addr_parts.append(_cell_val)
        if _pt_name:
            invoice.sellerName = _pt_name
            if _pt_addr_parts:
                invoice.sellerAddress = ', '.join(_pt_addr_parts)
            return  # Pipe-table extraction is authoritative

    first_line = True
    pending_seller_address = False  # Seller name known; skip the name repeat and look for the address
    _addr_done = False
    _pending_field = None  # Label on its own line: 'tax', 'phone', 'email', 'address', 'bank'
    for line in lines:
        clean = line.strip()
        clean = re.sub(r'\*\*([^*]+)\*\*', r'\1', clean).strip()
        low = clean.lower()
        if not clean:
            continue
        if set(clean).issubset({'|', '-', ' ', ':', '+', '='}):
            continue

        if _pending_field and ':' not in clean:
            _val = clean.strip()
            if _val.startswith('|'):
                _cells = [c.strip() for c in _val.split('|') if c.strip()]
                if _cells:
                    _val = _cells[0]
            if _pending_field == 'tax' and not invoice.sellerTaxCode:
                m = re.search(r'[\dA-Z\-]{6,}', _val)
                if m:
                    invoice.sellerTaxCode = m.group(0).strip()
            elif _pending_field == 'phone' and not invoice.sellerPhoneNumber:
                m = re.search(r'[\d\s\-\+\(\)\.]{7,}', _val)
                if m:
                    invoice.sellerPhoneNumber = m.group(0).strip()
            elif _pending_field == 'email' and not invoice.sellerEmail:
                m = re.search(r'[\w.+-]+@[\w.-]+', _val)
                if m:
                    invoice.sellerEmail = m.group(0)
            elif _pending_field == 'address' and not invoice.sellerAddress:
                if len(_val) > 5:
                    invoice.sellerAddress = _val
            elif _pending_field == 'bank' and not invoice.sellerBankAccountNumber:
                m = re.search(r'[\d\-\.]{6,}', _val)
                if m:
                    invoice.sellerBankAccountNumber = m.group(0).strip()
            _pending_field = None
            continue

        # Labeled seller: "THE SELLER: <name>", "Exporter: <name>", ...
        if any(k in low for k in ["the seller:", "seller:", "shipper:", "beneficiary:",
                                   "đơn vị bán hàng:", "đơn vị bán:",
                                   "người bán:",
                                   "exporter:", "sender:", "sender name:",
                                   "ship from:", "bill from:", "billed from:",
                                   "shipper/exporter:", "sender/exporter:",
                                   "company name:", "sold by:"]):
            # Pipe-table line: take the value from the labeled cell, else the next cell
            if clean.startswith('|'):
                cells = [c.strip() for c in clean.split('|')]
                val = ''
                for ci, cell in enumerate(cells):
                    cell_low = cell.lower()
                    if any(k.rstrip(':') in cell_low for k in ["seller:", "shipper:", "exporter:",
                                                                 "beneficiary:", "sender:",
                                                                 "company name:"]):
                        if ':' in cell:
                            cv = cell.split(':', 1)[-1].strip()
                            if cv and len(cv) > 2 and not cv.startswith('|'):
                                val = cv
                        if not val and ci + 1 < len(cells):
                            next_cell = cells[ci + 1].strip()
                            if next_cell and len(next_cell) > 2:
                                val = next_cell
                        break
            else:
                val = clean.split(":", 1)[-1].strip()
            if val and not invoice.sellerName:
                invoice.sellerName = val
            elif not val and not invoice.sellerName:
                # Label without value: the next non-empty line is the seller name
                first_line = True
            elif not val and invoice.sellerName and not invoice.sellerAddress:
                pending_seller_address = True
            else:
                first_line = False
            continue

        # Unlabeled section labels ("Billed from", "Shipper/Exporter"); checked before first_line
        _section_labels = {"billed from", "bill from",
                           "shipper/exporter", "sender/exporter", "vendor/exporter",
                           "shipper name", "shipper", "exporter name",
                           "ship from", "exporter", "sender",
                           "the seller", "from", "sold by",
                           "beneficiary", "beneficiary name",
                           "beneficiary name and address"}
        _clean_for_label = clean.lstrip('#').strip()
        _label_low = _clean_for_label.lower()
        if _label_low in _section_labels or any(_label_low.startswith(sl + " ") for sl in _section_labels if len(sl) > 2):
            # Section label: following lines are authoritative for name and address
            # Reset sellerName only if it looks like a false positive (single generic word)
            if invoice.sellerName:
                _sn = invoice.sellerName.strip()
                _is_false_positive = (
                    ' ' not in _sn and len(_sn) < 15 and not any(c.isdigit() for c in _sn)
                )
                if _is_false_positive:
                    first_line = True
                    invoice.sellerName = None
                else:
                    # Name set by block parser looks legitimate; only reset the address
                    pending_seller_address = True
            else:
                first_line = True
            invoice.sellerAddress = None
            _addr_done = False
            continue

        # Unlabeled first line, e.g. "Chau Huu Materials    Ký hiệu: 001"
        if first_line and not invoice.sellerName:
            if clean.startswith('|'):
                cells = [c.strip() for c in clean.split('|') if c.strip()]
                if cells and not all(set(c).issubset({'-', ' ', ':'}) for c in cells):
                    for cell in cells:
                        cl = cell.lower()
                        if len(cell) > 2 and ':' not in cell and not any(
                            k in cl for k in ['shipper', 'exporter', 'seller', 'consignee',
                                               'importer', 'buyer', 'address', 'add.']):
                            invoice.sellerName = cell
                            first_line = False
                            break
                continue
            name_part = re.split(r'\s{2,}', clean)[0].strip()
            # Markdown header: section label or company name
            name_part_stripped = name_part.lstrip('#').strip()
            if clean.startswith('#'):
                _heading_text = clean.lstrip('#').strip()
                _section_kws = ['shipper', 'exporter', 'consignee', 'importer', 'buyer',
                                'seller', 'invoice', 'bill', 'ship to', 'details',
                                'commercial', 'proforma', 'summary']
                if any(sk in _heading_text.lower() for sk in _section_kws):
                    continue
                if _heading_text and len(_heading_text) > 2:
                    invoice.sellerName = _heading_text
                    first_line = False
                    continue
            if name_part_stripped and ":" not in name_part_stripped:
                _generic_vn = {'xuất nhập khẩu', 'nhập khẩu', 'xuất khẩu', 
                              'thương mại', 'dịch vụ', 'sản xuất'}
                # Reject single-char values (e.g. "S" from OCR-split logo "S-Invoice")
                if len(name_part_stripped) <= 2:
                    continue
                # Reject document-type keywords (e.g. "Invoice®" from a logo)
                _name_low_stripped = re.sub(r'[®™©]', '', name_part_stripped).strip().lower()
                _doc_type_kws = {'invoice', 'hóa đơn', 'hòa đơn', 'phiếu', 'receipt',
                                 'packing list', 'bill of lading', 'quotation'}
                if _name_low_stripped in _doc_type_kws:
                    continue
                if name_part_stripped.lower() not in _generic_vn:
                    invoice.sellerName = name_part_stripped
                else:
                    # Generic term; keep first_line=True for the next line
                    continue
            elif ":" in clean:
                # "Company: TLSH SAS" / "Company Name: XXX" on the first line
                _company_m = re.match(r'(?:Company(?:\s+Name)?)\s*:\s*(.+)', clean, re.I)
                if _company_m:
                    _comp_val = _company_m.group(1).strip().strip('*').strip()
                    if _comp_val and len(_comp_val) > 2:
                        invoice.sellerName = _comp_val
            # Inline Ký hiệu / Serial on the same line -> invoiceSerial
            m_kh = re.search(r'[Kk][ýí]\s*hi[eệ]u[^:]*[:\s]+([A-Z0-9/\-]+)', clean, re.I)
            if m_kh and not invoice.invoiceSerial:
                val_kh = m_kh.group(1).strip()
                if len(val_kh) >= 2:
                    invoice.invoiceSerial = val_kh
            first_line = False
            continue

        first_line = False

        # Skip the company-name repeat, then pick up the address
        if pending_seller_address:
            _addr_clean = clean
            if clean.startswith('|'):
                cells = [c.strip() for c in clean.split('|') if c.strip()]
                if not cells or all(set(c).issubset({'-', ' ', ':', '+'}) for c in cells):
                    continue
                for cell in cells:
                    cl = cell.lower()
                    if cl.startswith('add.') or cl.startswith('add ') or 'address' in cl or 'địa chỉ' in cl:
                        if ':' in cell:
                            addr_val = cell.split(':', 1)[-1].strip()
                            if addr_val and len(addr_val) > 3:
                                invoice.sellerAddress = addr_val
                                pending_seller_address = False
                        break
                else:
                    _first_cell = cells[0] if cells else ''
                    _addr_clean = _first_cell
                if pending_seller_address == False:
                    continue
            if _addr_clean.rstrip('.').strip().lower() == (invoice.sellerName or '').rstrip('.').strip().lower():
                continue
            and_not_phone = not any(k in _addr_clean.lower() for k in ["tel:", "fax:", "phone:"])
            skip_kws = ["commercial invoice", "proforma", "tax invoice", "packing list",
                        "inv.", "s/c", "payment", "transportation",
                        "hóa đơn", "phiếu", "ngày"]
            if and_not_phone and not any(k in _addr_clean.lower() for k in skip_kws) and len(_addr_clean) > 5:
                invoice.sellerAddress = _addr_clean
                pending_seller_address = False
                continue

        # Address label: "địa chỉ:", "address:", "add.:"
        if "address:" in low or "địa chỉ:" in low or "add.:" in low or "add :" in low:
            if clean.startswith('|'):
                cells = [c.strip() for c in clean.split('|') if c.strip()]
                for cell in cells:
                    cl = cell.lower()
                    if 'address' in cl or 'địa chỉ' in cl or cl.startswith('add.') or cl.startswith('add '):
                        if ':' in cell:
                            val = cell.split(':', 1)[-1].strip()
                            val = re.sub(r'\s{2,}S[oố][:\s]+\d+\s*$', '', val).strip()
                            if val and not invoice.sellerAddress:
                                invoice.sellerAddress = val
                        break
            else:
                # e.g. "Địa chỉ: 93 Điện Biên Phủ...   Số: 91511": take Số as invoiceID, then strip it
                m_so = re.search(r'\s{2,}S[oố][:\s]+(\d+)\s*$', clean)
                if m_so and not invoice.invoiceID:
                    invoice.invoiceID = m_so.group(1)
                val = clean.split(":", 1)[-1].strip()
                val = re.sub(r'\s{2,}S[oố][:\s]+\d+\s*$', '', val).strip()
                if val and not invoice.sellerAddress:
                    invoice.sellerAddress = val
                elif not val:
                    _pending_field = 'address'
            continue

        if any(k in low for k in ["tel:", "tel :", "tel/fax:", "phone:", "fax:", "điện thoại:"]):
            m = re.search(r"[\d\s\-\+\(\)\.]{7,}", clean)
            if m and not invoice.sellerPhoneNumber:
                invoice.sellerPhoneNumber = m.group(0).strip()
            else:
                _pending_field = 'phone'
            continue

        if any(k in low for k in ["vat:", "tax code:", "tax id:", "mã số thuế:"]):
            # Skip "Tax ID (Seller):" in the payment section; the canonical tax code is under the header
            m = re.search(r"[\dA-Z\-]{6,}", clean)
            if m and not invoice.sellerTaxCode:
                invoice.sellerTaxCode = m.group(0).strip()
            else:
                _pending_field = 'tax'
            continue

        if "email:" in low or "e-mail:" in low:
            em = re.search(r'[\w.+-]+@[\w.-]+', clean)
            if em and not invoice.sellerEmail:
                invoice.sellerEmail = em.group(0)
            else:
                _pending_field = 'email'
            continue

        # Unlabeled continuation lines while the seller address is still being built
        if invoice.sellerName and ":" not in clean and not _addr_done:
            skip_keywords = ["commercial invoice", "proforma", "tax invoice",
                             "invoice", "packing list",
                             "inv.", "s/c", "payment", "transportation",
                             "hóa đơn", "hộa đơn", "phiếu", "ngày",
                             "bán hàng",
                             "company name", "company address", "shipper", "exporter",
                             "consignee", "buyer", "importer", "bill to", "billed to",
                             "ship to", "sold to", "billed from",
                             "item no", "description of goods", "quantity", "unit price"]
            _low_no_diac = _strip_diacritics(low)
            skip_keywords_no_diac = [_strip_diacritics(k) for k in skip_keywords]
            clean_stripped = clean.lstrip('#').strip()
            # Lines with multiple 4+ space gaps are table headers
            _is_table_header = len(re.findall(r'\s{4,}', clean)) >= 2
            # Fuzzy repeat check: OCR may vary diacritics (ÔNE vs ONE) and punctuation (co.,ltd vs co., ltd)
            _clean_norm = _strip_diacritics(clean_stripped.lower())
            _seller_norm = _strip_diacritics((invoice.sellerName or '').lower())
            _clean_stripped_ws = re.sub(r'[\s,.\-]+', '', _clean_norm)
            _seller_stripped_ws = re.sub(r'[\s,.\-]+', '', _seller_norm)
            is_seller_repeat = (_clean_norm == _seller_norm
                                or _clean_stripped_ws == _seller_stripped_ws
                                or (_seller_norm and _seller_norm in _clean_norm)
                                or (_clean_norm and _clean_norm in _seller_norm))
            if (not any(k in low for k in skip_keywords)
                    and not any(k in _low_no_diac for k in skip_keywords_no_diac)
                    and not clean.startswith('#')
                    and not clean.startswith('|')
                    and not is_seller_repeat
                    and not _is_table_header
                    and len(clean) >= 2):
                if not invoice.sellerAddress:
                    _company_suffixes = re.compile(r'\b(?:Inc\.?|Ltd\.?|LLC|Corp\.?|Co\.?|GmbH|S\.?A\.?|PLC|Pty|Pvt|SARL|SRL|BV|NV)\b', re.I)
                    _is_phone_first = bool(re.match(r'^[\+\d\(][\d\s\-\(\)\.]{6,}$', clean))
                    if _company_suffixes.search(clean) and invoice.sellerName:
                        # Company suffix: continuation of the seller name
                        invoice.sellerName = invoice.sellerName + ' ' + clean
                    elif clean.lower().startswith('www.'):
                        pass
                    elif '@' in clean:
                        if not invoice.sellerEmail:
                            invoice.sellerEmail = clean
                    elif _is_phone_first:
                        if not invoice.sellerPhoneNumber:
                            invoice.sellerPhoneNumber = clean
                    elif len(clean) <= 5 and clean.replace(',', '').replace('.', '').isdigit():
                        invoice.sellerAddress = clean
                    else:
                        invoice.sellerAddress = clean
                elif len(invoice.sellerAddress) < 80:
                    # Append further address lines until a phone/email/pipe/separator line
                    _is_phone_num = bool(re.match(r'^[\+\d\(][\d\s\-\(\)\.]{6,}$', clean))
                    _is_separator = bool(re.match(r'^-{2,}$', clean.strip()))
                    _is_stopper = (clean.startswith('Phone')
                                   or clean.startswith('Tel')
                                   or '@' in clean
                                   or 'email' in low
                                   or clean.startswith('|')
                                   or _is_phone_num
                                   or _is_separator)
                    if _is_stopper:
                        _addr_done = True
                        if _is_phone_num and not invoice.sellerPhoneNumber:
                            invoice.sellerPhoneNumber = clean
                    else:
                        invoice.sellerAddress = invoice.sellerAddress.rstrip(', ').rstrip(',') + ', ' + clean


def _parse_en_buyer(lines: List[str], invoice: Invoice) -> None:
    """Parse the buyer block (EN labels or VN Tên người mua hàng / Tên đơn vị)."""
    _buyer_addr_done = False
    _pending_field = None  # Label on its own line: 'tax', 'address', 'phone', 'name'
    for line in lines:
        clean = line.strip()
        clean = re.sub(r'\*\*([^*]+)\*\*', r'\1', clean).strip()
        low = clean.lower()
        if not clean:
            continue
        if set(clean).issubset({'|', '-', ' ', ':', '+', '='}):
            continue

        if _pending_field and ':' not in clean:
            _val = clean.strip()
            if _val.startswith('|'):
                _cells = [c.strip() for c in _val.split('|') if c.strip()]
                if _cells:
                    _val = _cells[0]
            if _pending_field == 'tax' and not invoice.buyerTaxCode:
                m = re.search(r'[\dA-Z\-]{6,}', _val)
                if m:
                    invoice.buyerTaxCode = re.sub(r'\s+', '', m.group(0).strip())
            elif _pending_field == 'address' and not invoice.buyerAddress:
                if len(_val) > 5:
                    invoice.buyerAddress = _val
            elif _pending_field == 'phone' and not invoice.buyerPhoneNumber:
                m = re.search(r'[\d\+][\d\s\-\(\)\.]{6,}', _val)
                if m:
                    invoice.buyerPhoneNumber = m.group(0).strip()
            elif _pending_field == 'name' and not invoice.buyerName:
                if len(_val) > 3:
                    invoice.buyerName = _val
            _pending_field = None
            continue

        # Explicit buyer labels are authoritative and always overwrite
        if any(k in low for k in ["the buyer:", "buyer:", "consignee:", "bill to:", "billed to:",
                                   "người mua:",
                                   "sold to:", "ship to:", "importer:",
                                   "importer name", "consigned to:", "invoice to:",
                                    "recipient:", "customer:", "issued to:", "addressed to:",
                                   "billing address:", "shipping address:"]):
            # Pipe-table line: take the value from the labeled cell, not the whole line
            if clean.startswith('|'):
                cells = [c.strip() for c in clean.split('|')]
                val = ''
                for cell in cells:
                    cell_low = cell.lower()
                    if any(k in cell_low for k in ["buyer:", "consignee:", "bill to:", "billed to:",
                                                    "sold to:", "ship to:", "importer:",
                                                    "consigned to:", "invoice to:",
                                                    "recipient:", "customer:", "issued to:"]):
                        if ':' in cell:
                            val = cell.split(':', 1)[-1].strip()
                        break
            else:
                val = clean.split(":", 1)[-1].strip()
            # Reject "Country of Origin" and similar metadata values
            if val and not re.match(r'^Country\s+of\s+(?:Origin|Manufacture|Destination)', val, re.I):
                invoice.buyerName = val
            elif not val:
                # Label without value: the next unlabeled line is the buyer name
                invoice._pending_buyer_name = True
                _pending_field = 'name'
            continue

        # Fallback: line ending with " to:" (OCR-garbled labels like "ISS.I60 To:")
        if re.search(r'\bto\s*:\s*$', low):
            val = clean.split(":", 1)[-1].strip()
            if val and len(val) > 2:
                invoice.buyerName = val
            else:
                invoice._pending_buyer_name = True
            continue

        # Section headers without colon ("## Recipient/Ship To", "Billed to")
        clean_no_hash = clean.lstrip('#').strip()
        low_no_hash = clean_no_hash.lower()
        _buyer_headers = ["recipient", "receiver", "ship to", "sold to", "consignee",
                          "bill to", "billed to", "importer", "buyer",
                          "billing address", "shipping address"]
        _non_md_buyer_hdrs = {"billed to", "bill to", "sold to", "ship to", "consignee", "recipient",
                              "receiver", "billing address", "shipping address"}
        _is_buyer_header = (
            (clean.startswith('#') and any(k in low_no_hash for k in _buyer_headers)) or
            low_no_hash in _non_md_buyer_hdrs or
            any(low_no_hash.startswith(h + " ") for h in _non_md_buyer_hdrs if len(h) > 2)
        )
        if _is_buyer_header:
            invoice._pending_buyer_name = True
            continue

        # VN: Tên người mua hàng / Tên đơn vị; explicit label always overwrites
        if any(k in low for k in ["tên người mua hàng", "họ tên người mua",
                                   "tên đơn vị", "khách hàng:", "người mua:"]):
            val = clean.split(":", 1)[-1].strip() if ":" in clean else ""
            if val:
                invoice.buyerName = val
            else:
                _pending_field = 'name'
                invoice._pending_buyer_name = True
            continue

        if "address:" in low or "địa chỉ:" in low or "địa chỉ (" in low:
            if clean.startswith('|'):
                cells = [c.strip() for c in clean.split('|') if c.strip()]
                for cell in cells:
                    cl = cell.lower()
                    if 'address' in cl or 'địa chỉ' in cl:
                        if ':' in cell:
                            val = cell.split(':', 1)[-1].strip().rstrip(')')
                            if val and not invoice.buyerAddress:
                                invoice.buyerAddress = val
                        break
            else:
                val = clean.split(":", 1)[-1].strip()
                if val and not invoice.buyerAddress:
                    invoice.buyerAddress = val
                elif not val:
                    _pending_field = 'address'
            continue

        if "mã số thuế" in low or "tax id" in low or "tax code" in low:
            _tax_line = clean
            if clean.startswith('|'):
                cells = [c.strip() for c in clean.split('|') if c.strip()]
                for cell in cells:
                    if 'mã số thuế' in cell.lower() or 'tax id' in cell.lower() or 'tax code' in cell.lower():
                        _tax_line = cell
                        break
            m_tax = re.search(r'(?:Mã số thuế|Tax\s*(?:ID|Code))[^:]*:\s*([\d\-\s]+)', _tax_line, re.I)
            if m_tax:
                tax_val = re.sub(r'\s+', '', m_tax.group(1))
                if len(tax_val) >= 10 and not invoice.buyerTaxCode:
                    invoice.buyerTaxCode = tax_val
            else:
                _pending_field = 'tax'
            continue

        if "phone" in low or "số điện thoại" in low or "tel:" in low:
            _phone_line = clean
            if clean.startswith('|'):
                cells = [c.strip() for c in clean.split('|') if c.strip()]
                for cell in cells:
                    if 'phone' in cell.lower() or 'số điện thoại' in cell.lower() or 'tel' in cell.lower():
                        _phone_line = cell
                        break
            m_ph = re.search(r'[\d\+][\d\s\-\(\)\.\/]{6,}', _phone_line)
            if m_ph and not invoice.buyerPhoneNumber:
                invoice.buyerPhoneNumber = m_ph.group(0).strip()
            continue

        # Pending name from a label-only line (e.g. "THE BUYER:")
        if getattr(invoice, "_pending_buyer_name", False) and not invoice.buyerName:
            if ":" in clean:
                _company_m = re.match(r'(?:Company(?:\s+Name)?)\s*:\s*(.+)', clean, re.I)
                if _company_m:
                    _comp_val = _company_m.group(1).strip().strip('*').strip()
                    if _comp_val and len(_comp_val) > 2:
                        invoice.buyerName = _comp_val
                        invoice._pending_buyer_name = False
                        continue
            elif len(clean) > 2:
                skip_keywords = ["commercial invoice", "proforma", "inv.", "s/c", "payment", "transportation"]
                _name_val = clean
                if clean.startswith('|'):
                    cells = [c.strip() for c in clean.split('|') if c.strip()]
                    if not cells or all(set(c).issubset({'-', ' ', ':', '+'}) for c in cells):
                        continue
                    if cells and len(cells[0]) > 2:
                        _name_val = cells[0]
                    else:
                        continue
                if not any(k in _name_val.lower() for k in skip_keywords):
                    invoice.buyerName = _name_val
                    invoice._pending_buyer_name = False
                    continue

        # Unlabeled continuation while the buyer address is not yet complete
        if invoice.buyerName and ":" not in clean and not _buyer_addr_done:
            skip_keywords = ["commercial invoice", "proforma", "inv.", "s/c", "payment",
                             "invoice no", "invoice date", "date", "tracking",
                             "consignee", "notify party", "to the order of",
                             "beneficiary", "shipper", "exporter"]
            _cont_val = clean
            _from_pipe = False
            if clean.startswith('|'):
                _from_pipe = True
                cells = [c.strip() for c in clean.split('|') if c.strip()]
                if not cells or all(set(c).issubset({'-', ' ', ':', '+'}) for c in cells):
                    continue
                if cells and len(cells[0]) > 2 and ':' not in cells[0]:
                    _cont_val = cells[0]
                else:
                    continue
            if _cont_val.lstrip('#').strip().lower() != _cont_val.lower():
                # Heading equal to buyerName: the address follows, so don't mark it done
                _heading_text = _cont_val.lstrip('#').strip()
                _is_buyer_name_heading = (
                    invoice.buyerName and
                    (_heading_text.lower() == invoice.buyerName.lower()
                     or _heading_text.lower() in invoice.buyerName.lower()
                     or invoice.buyerName.lower() in _heading_text.lower())
                )
                if not _is_buyer_name_heading:
                    _buyer_addr_done = True
                continue
            if any(k in _cont_val.lower() for k in skip_keywords):
                _buyer_addr_done = True
                continue
            if re.match(r'^-{2,}$', _cont_val.strip()):
                _buyer_addr_done = True
                continue
            _is_phone = bool(re.match(r'^[\+\d][\d\s\-\(\)\.]{6,}$', _cont_val))
            _is_email = '@' in _cont_val or 'email' in _cont_val.lower()
            if _is_phone or _is_email:
                _buyer_addr_done = True
                if _is_phone and not invoice.buyerPhoneNumber:
                    invoice.buyerPhoneNumber = _cont_val
                continue
            if re.match(r'^\d{1,2}[/\.\-]\d{1,2}[/\.\-]\d{2,4}$', _cont_val):
                _buyer_addr_done = True
                continue
            # Pipe-table company-name continuation (COMPANY, LTD, JSC, ...), not an address
            if _from_pipe:
                _company_re = re.compile(
                    r'\b(?:COMPANY|CORPORATION|CORP|CO\b|LTD|LLC|JSC|INC|JOINT\s+STOCK|'
                    r'CONSTRUCTION|INVESTMENT|DEVELOPMENT|INDUSTRY|INDUSTRIES|'
                    r'ENTERPRISE|GROUP|TRADING|IMPORT|EXPORT)\b', re.I
                )
                if _company_re.search(_cont_val):
                    continue
            if not invoice.buyerAddress and len(_cont_val) >= 2:
                if _from_pipe:
                    _buyer_addr_done = True
                    continue
                invoice.buyerAddress = clean
            elif invoice.buyerAddress and len(invoice.buyerAddress) < 80 and len(clean) >= 2:
                if _from_pipe:
                    _buyer_addr_done = True
                    continue
                invoice.buyerAddress = invoice.buyerAddress.rstrip(', ').rstrip(',') + ', ' + clean


def _parse_en_header(lines: List[str], invoice: Invoice) -> None:
    """Parse invoice header fields (ID, name, date, payment, currency) from zoom text."""
    months = {
        'jan': '01', 'feb': '02', 'mar': '03', 'apr': '04',
        'may': '05', 'jun': '06', 'jul': '07', 'aug': '08',
        'sep': '09', 'oct': '10', 'nov': '11', 'dec': '12',
    }

    # Pipe-table pre-scan: invoice ID/date under INVOICE NO / DATE column headers
    _pipe_header_idx = None
    _pipe_cols = []
    for _pi, _pline in enumerate(lines):
        _ps = _pline.strip()
        if not _ps.startswith('|'):
            continue
        _pcells = [c.strip().strip('*').strip() for c in _ps.split('|')]
        _pcells = [c for c in _pcells if c is not None]
        _real = [c for c in _pcells if c != '']
        if len(_real) < 2:
            continue
        _has_inv_col = any(re.search(r'(?:invoice\s*no|inv\s*no)', c, re.I) for c in _real)
        if _has_inv_col:
            _pipe_header_idx = _pi
            _pipe_cols = _real
            break

    if _pipe_header_idx is not None and _pipe_cols:
        _inv_col_idx = None
        _date_col_idx = None
        for _ci, _col in enumerate(_pipe_cols):
            if re.search(r'(?:invoice\s*no|inv\s*no)', _col, re.I):
                _inv_col_idx = _ci
            elif re.match(r'^date$', _col.strip(), re.I):
                _date_col_idx = _ci
        for _di in range(_pipe_header_idx + 1, len(lines)):
            _dline = lines[_di].strip()
            if not _dline.startswith('|'):
                break
            if set(_dline).issubset({'|', '-', ' ', ':', '+'}):
                continue
            _dcells = [c.strip().strip('*').strip() for c in _dline.split('|')]
            _dcells = [c for c in _dcells if c is not None]
            _dreal = [c for c in _dcells if c != '']
            if len(_dreal) < 2:
                continue
            if _inv_col_idx is not None and _inv_col_idx < len(_dreal):
                _id_candidate = _dreal[_inv_col_idx].strip()
                if _id_candidate and not invoice.invoiceID and len(_id_candidate) >= 3:
                    # Must look like an ID (digits or hyphens), not a label
                    _id_label_words = {'date', 'terms', 'contract', 'amount', 'total',
                                       'description', 'quantity', 'payment', 'currency',
                                       'contract no', 'contract no.'}
                    if (_id_candidate.lower() not in _id_label_words
                            and re.search(r'[0-9\-/]', _id_candidate)):
                        invoice.invoiceID = _id_candidate
            if _date_col_idx is not None and _date_col_idx < len(_dreal):
                _date_candidate = _dreal[_date_col_idx].strip()
                if _date_candidate and not invoice.invoiceDate:
                    if re.match(r'^\d{1,2}[/\.\-]\d{1,2}[/\.\-]\d{2,4}$', _date_candidate):
                        invoice.invoiceDate = _date_candidate
            if invoice.invoiceID:
                break

    _pending_invoice_id = False
    _pending_payment_method = False
    for line in lines:
        clean = re.sub(r'\*\*([^*]+)\*\*', r'\1', line.strip()).strip()
        clean = re.sub(r'^#+\s+', '', clean).strip()

        # Invoice ID: "INV. NO.: INV250405", "Invoice Number:   XXX"
        if not invoice.invoiceID:
            m = re.search(
                r"(?:inv\.?\s*no\.?|invoice\s*no\.?|invoice\s*number|invoice\s*#)\s*[:\s]\s*([A-Z0-9][\w\-/]+(?:\s+\d{4})?)",
                clean, re.I
            )
            if m:
                _id_val = m.group(1).strip()
                # Reject header words captured by the regex (e.g. "INVOICE NO.    DATE")
                _id_label_words = {'date', 'terms', 'contract', 'amount', 'total', 'description',
                                   'quantity', 'payment', 'currency', 'remarks', 'notes'}
                if _id_val.lower() not in _id_label_words:
                    invoice.invoiceID = _id_val
                    _pending_invoice_id = False
            # "Nº: JW-202609001-1" / "N°: XXX" (European format)
            if not invoice.invoiceID:
                m_no = re.search(r'(?:N[ºo°]|No\.)\s*:\s*([A-Za-z0-9][\w\-/]+)', clean)
                if m_no:
                    # Reject when preceded by non-invoice context (customer, delivery, note, parcel)
                    _pre_ctx = clean[:m_no.start()].strip().lower()
                    if not any(k in _pre_ctx for k in ['customer', 'delivery', 'note', 'parcel', 'iban', 'bic', 'importer', 'exporter', 'vat', 'reg', 'order', 'sales']):
                        invoice.invoiceID = m_no.group(1).strip()
                        _pending_invoice_id = False
            # Label only, value on next line: "Invoice Number & Date", "INV.NO."
            if not invoice.invoiceID and re.match(
                r'(?:Invoice\s*Number\s*(?:&|and)\s*Date|Invoice\s*Number|Invoice\s*No\.?|Invoice\s*#|INV\.?\s*NO\.?)\s*$',
                clean, re.I
            ):
                _pending_invoice_id = True
                continue
            # Standalone "Number: IVN2025121" (not Account/Phone/Serial)
            if not invoice.invoiceID:
                m_num = re.match(r'Number\s*:\s*([A-Za-z0-9][\w\-/]+)', clean, re.I)
                if m_num:
                    invoice.invoiceID = m_num.group(1).strip()
                    _pending_invoice_id = False

        # Pending invoice ID: next non-empty line with digits
        if _pending_invoice_id and not invoice.invoiceID:
            val = clean.strip()
            # Reject header words that are not IDs (e.g. "DATE" after "INVOICE NO.")
            _label_words = {'date', 'terms', 'contract', 'amount', 'total', 'description',
                            'quantity', 'payment', 'currency', 'remarks', 'notes',
                            'beneficiary', 'consignee', 'shipper', 'exporter', 'importer'}
            if val and val.lower() in _label_words:
                continue  # Keep waiting for the real ID
            if val and re.match(r'^#?[A-Za-z0-9][\w\-/]*$', val) and len(val) >= 1:
                invoice.invoiceID = val
                _pending_invoice_id = False
                continue
            elif val:
                # Combined "234 30 Jan 2018" -> ID + date
                _combined_m = re.match(
                    r'^([A-Za-z0-9][\w\-/]*)\s+(\d{1,2})\s+'
                    r'(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+'
                    r'(\d{4})$', val, re.I
                )
                if _combined_m:
                    invoice.invoiceID = _combined_m.group(1)
                    _months = {'jan':'01','feb':'02','mar':'03','apr':'04',
                               'may':'05','jun':'06','jul':'07','aug':'08',
                               'sep':'09','oct':'10','nov':'11','dec':'12'}
                    _mon = _months.get(_combined_m.group(3).lower(), '01')
                    if not invoice.invoiceDate:
                        invoice.invoiceDate = f"{_combined_m.group(2).zfill(2)}/{_mon}/{_combined_m.group(4)}"
                _pending_invoice_id = False

        invoice_type_keywords = [
            "COMMERCIAL INVOICE", "PROFORMA INVOICE", "TAX INVOICE",
            "VAT INVOICE", "PACKING LIST",
            "HÓA ĐƠN", "HÒA ĐƠN", "HỘA ĐƠN", "PHIẾU",  # HÒA/HỘA ĐƠN: common OCR misspellings
        ]
        up = clean.upper()
        if any(kw in up for kw in invoice_type_keywords):
            _footer_kws = ["kiểm tra", "đối chiếu", "tra cứu", "phát hành bởi", "cần kiểm tra",
                           "mã nhận", "trang trả cứu", "bản thể hiện"]
            # Reject ID-label lines that merely contain invoice keywords, e.g. "Số hóa đơn (Invoice No.): 0000001"
            _is_id_or_meta_label = False
            if ":" in clean:
                _label_part = clean.split(":", 1)[0].lower()
                _id_label_kws = ["số hóa đơn", "số phiếu", "invoice no", "đơn vị cung cấp",
                                 "đơn vị phát hành"]
                if any(ik in _label_part for ik in _id_label_kws):
                    _is_id_or_meta_label = True
                # Keyword only in the value part (after colon) is not a title
                _label_part_up = _label_part.upper()
                _kw_in_label = any(kw in _label_part_up for kw in invoice_type_keywords)
                if not _kw_in_label:
                    _is_id_or_meta_label = True
            if not any(fk in clean.lower() for fk in _footer_kws) and not _is_id_or_meta_label:
                name_clean = re.sub(r'\s*[-–—]\s*No\.?\s*[A-Z0-9]+$', '', clean, flags=re.I).strip()
                name_clean = name_clean.lstrip('#').strip()
                _stripped_stars = name_clean.strip('*').strip()
                if _stripped_stars.startswith('(') and _stripped_stars.endswith(')'):
                    pass  # italic subtitle like *(VAT INVOICE)*
                elif name_clean and 5 < len(name_clean) < 80:
                    # Override an existing invoiceName only on a strong signal (HÓA ĐƠN), not OCR noise like "SỔ phiếu"
                    if not invoice.invoiceName or "HÓA ĐƠN" in name_clean.upper() or "HÒA ĐƠN" in name_clean.upper():
                        invoice.invoiceName = name_clean
        # Title continuation on its own line: "GIÁ TRỊ GIA TĂNG", "KIÊM VẬN CHUYỂN"
        elif invoice.invoiceName:
            if "GIÁ TRỊ" in up and "GIÁ TRỊ" not in invoice.invoiceName.upper():
                _cont_clean = clean.lstrip('#').strip()
                invoice.invoiceName = invoice.invoiceName + " " + _cont_clean
            elif "KIÊM" in up and "KIÊM" not in invoice.invoiceName.upper():
                _cont_clean = clean.lstrip('#').strip()
                invoice.invoiceName = invoice.invoiceName + " " + _cont_clean
        # Invoice date; also re-normalize non-numeric dates set earlier (e.g. "APR 4TH,2025")
        _date_needs_normalize = (
            invoice.invoiceDate and
            not re.match(r'^\d{1,2}/\d{1,2}/\d{4}$', str(invoice.invoiceDate))
        )
        if not invoice.invoiceDate or _date_needs_normalize:
            # Month-first: APR 4TH, 2025 / APR. 04, 2025 / JAN-9-2026
            m = re.search(r"([A-Za-z]{3})\.?[\s\-]*(\d{1,2})(?:ST|ND|RD|TH)?[,\s\-]*(\d{4})", clean, re.I)
            if m:
                month_abbr = m.group(1).lower()[:3]
                if month_abbr in months:
                    invoice.invoiceDate = f"{m.group(2).zfill(2)}/{months[month_abbr]}/{m.group(3)}"

            # Day-first with ordinal: 08TH MAR 2016 / 4th April 2025
            if not invoice.invoiceDate:
                m = re.search(r"(\d{1,2})(?:ST|ND|RD|TH)[\s\-]+([A-Za-z]{3,9})\.?[,\s\-]*(\d{4})", clean, re.I)
                if m:
                    month_abbr = m.group(2).lower()[:3]
                    if month_abbr in months:
                        invoice.invoiceDate = f"{m.group(1).zfill(2)}/{months[month_abbr]}/{m.group(3)}"

            # Day-month name-year: 10-Jun-2024 / 12 Aug 2024
            if not invoice.invoiceDate:
                m = re.search(r"(\d{1,2})[/\s\-]([A-Za-z]{3,9})\.?[/\s\-,]*(\d{4})", clean, re.I)
                if m:
                    month_abbr = m.group(2).lower()[:3]
                    if month_abbr in months:
                        invoice.invoiceDate = f"{m.group(1).zfill(2)}/{months[month_abbr]}/{m.group(3)}"

            # ISO: date: 2025-04-04 or 2025/04/04
            if not invoice.invoiceDate:
                m = re.search(r"date[:\s]+(\d{4})[/\-](\d{1,2})[/\-](\d{1,2})", clean, re.I)
                if m:
                    invoice.invoiceDate = f"{m.group(3).zfill(2)}/{m.group(2).zfill(2)}/{m.group(1)}"

            # VN short form: Ngày / Ngày lập: DD/MM/YYYY, defaults to D/M
            if not invoice.invoiceDate:
                m = re.search(r"[Nn]gày(?:\s+lập)?[:\s]+(\d{1,2})/(\d{1,2})/(\d{4})", clean)
                if m:
                    p1, p2, yr = int(m.group(1)), int(m.group(2)), m.group(3)
                    if p2 > 12:  # p2 can't be a month, so p1 is
                        invoice.invoiceDate = f"{str(p2).zfill(2)}/{str(p1).zfill(2)}/{yr}"
                    else:
                        invoice.invoiceDate = f"{str(p1).zfill(2)}/{str(p2).zfill(2)}/{yr}"

            # VN full form: Ngày DD tháng MM năm YYYY
            if not invoice.invoiceDate:
                m = re.search(r"Ngày\s*(?:\*?\([^)]*\)\*?\s*)?[\s*]*(\d{1,2})\s+tháng\s*(?:\*?\([^)]*\)\*?\s*)?[\s*]*(\d{1,2})\s+năm\s*(?:\*?\([^)]*\)\*?\s*)?[\s*]*(\d{2,4})[\.\s]*(\d{0,2})", clean, re.I)
                if m:
                    year = m.group(3) + (m.group(4) or '')
                    if len(year) == 4:
                        invoice.invoiceDate = f"{m.group(1).zfill(2)}/{m.group(2).zfill(2)}/{year}"

        # Payment method: "PAYMENT: T/T", "Hình thức thanh toán (Payment method): TM/CK"
        if not invoice.paymentMethod:
            # VN pattern first (may embed an EN annotation in parentheses)
            m_pm = re.search(
                r'hình thức thanh toán(?:\s*\([^)]*\))?\s*[:\s]\s*([^\n|]+)',
                clean, re.I
            )
            if not m_pm:
                m_pm = re.search(
                    r'(?:payment\s*(?:method|terms?|by)?|terms?\s+of\s+payment)\s*[:\s]\s*([^\n|]+)',
                    clean, re.I
                )
            if m_pm:
                pm_val = m_pm.group(1).strip().strip('*|"\'')
                pm_val = re.sub(r'^\(?[Pp]ayment\s*(?:method|terms?)?\)?\s*[:\s]*', '', pm_val).strip()
                pm_low = pm_val.lower()
                # Reject bank-related or empty values
                if pm_val and len(pm_val) >= 2 and not any(
                    pm_low.startswith(k) for k in [
                        'beneficiary', 'account', 'bank', 'swift', 'iban',
                        'address', 'room ', 'floor ']):
                    invoice.paymentMethod = pm_val
            # Label without a valid value: take it from the next line
            if not invoice.paymentMethod and re.search(
                    r'(?:hình thức thanh toán|payment\s*(?:method|terms?))', clean, re.I):
                _pending_payment_method = True

        if _pending_payment_method and not invoice.paymentMethod:
            val = clean.strip().strip('*"\'')
            if val and ':' not in val and len(val) >= 2 and len(val) <= 20:
                invoice.paymentMethod = val
                _pending_payment_method = False

        # Currency: "Đồng tiền thanh toán: VND" / "Currency: USD"
        if not invoice.currency:
            m_cur = re.search(
                r'(?:đồng tiền thanh toán|đồng tiền|currency)\s*[:\s]\s*([A-Za-z]{3})',
                clean, re.I
            )
            if m_cur:
                invoice.currency = m_cur.group(1).upper()


def parse_zoom_header(lines: List[str], invoice: Invoice) -> None:
    """Parse header, seller and buyer fields from the zoom-in text.

    Detects blocks first, then applies EN handlers with VN block-parser fallbacks.
    """

    # OCR output sometimes has literal \\n instead of newlines; re-split
    if lines and len(lines) <= 3:
        _joined = '\n'.join(lines)
        if '\\n' in _joined:
            _cleaned = _joined.replace('\\n', '\n')
            lines = [l.strip() for l in _cleaned.splitlines() if l.strip()]

    # Side-by-side pipe table: Exporter/Shipper | Importer/Consignee
    _full_text = '\n'.join(lines)
    _two_col_m = re.search(
        r'\|[ \t]*\*{0,2}(?:Exporter|Shipper|Seller)[/: \t]*(?:Exporter|Shipper|Seller)?\*{0,2}[ \t]*\|'
        r'[ \t]*\*{0,2}(?:Importer|Consignee|Buyer)[/: \t]*(?:Importer|Consignee|Buyer)?\*{0,2}[ \t]*\|',
        _full_text, re.I
    )
    # Also: | EXPORTER/SHIPPER: | <company_name> |
    _two_col_header_name = None
    if not _two_col_m:
        _two_col_m2 = re.search(
            r'\|[ \t]*\*{0,2}(?:Exporter|Shipper|Seller)[/: \t]*(?:Exporter|Shipper|Seller)?:?\*{0,2}[ \t]*\|'
            r'[ \t]*([^|\n]+?)[ \t]*\|',
            _full_text, re.I
        )
        if _two_col_m2:
            _two_col_header_name = _two_col_m2.group(1).strip()
            _two_col_m = _two_col_m2
    if _two_col_m:
        _after = _full_text[_two_col_m.end():]
        _seller_vals = []
        _buyer_vals = []
        for _tcrow in _after.split('\n'):
            _tcrow = _tcrow.strip()
            if not _tcrow:
                if _seller_vals or _buyer_vals:
                    break  # Empty line after data ends the table
                continue
            if not _tcrow.startswith('|'):
                break
            if set(_tcrow).issubset({'|', '-', ' ', ':', '+'}):
                continue
            _tccells = [c.strip().strip('*').strip() for c in _tcrow.split('|')]
            _tccells = [c for c in _tccells if c is not None]
            _real = [c for c in _tccells if c != '']
            if len(_real) >= 2:
                _seller_vals.append(_real[0])
                _buyer_vals.append(_real[1])
            elif len(_real) == 1:
                _seller_vals.append(_real[0])
        
        # Classify each value as name, address, phone or email
        if _seller_vals:
            _s_name = None; _s_addr = []; _s_phone = None; _s_email = None
            for v in _seller_vals:
                if re.search(r'@\S+\.\S+', v):
                    _s_email = re.sub(r'^Email:\s*', '', v, flags=re.I).strip()
                elif re.match(r'^(?:Phone:\s*)?[\+]?[\d()][\d()\s\-]{6,18}\d$', v):
                    _s_phone = re.sub(r'^Phone:\s*', '', v).strip()
                elif not _s_name:
                    _s_name = v
                else:
                    # Skip person names (two words, no digits/commas), e.g. "Jane Smith"
                    _words = v.split()
                    _is_person_name = (len(_words) <= 3 and not re.search(r'[\d,]', v)
                                       and not any(k in v.lower() for k in ['street', 'road', 'ave', 'drive', 'blvd', 'suite', 'floor']))
                    if not _is_person_name:
                        _s_addr.append(v)
            if _s_name:
                invoice.sellerName = _s_name
            if _s_addr:
                _new_addr = ', '.join(_s_addr)
                _existing_bad = (not invoice.sellerAddress
                    or '---' in (invoice.sellerAddress or '')
                    or _two_col_header_name  # Fallback pattern: block-parser data is likely wrong
                    or len(_new_addr) > len(invoice.sellerAddress or ''))
                if _existing_bad:
                    invoice.sellerAddress = _new_addr
            if _s_phone and not invoice.sellerPhoneNumber:
                invoice.sellerPhoneNumber = _s_phone
            if _s_email and not invoice.sellerEmail:
                invoice.sellerEmail = _s_email
        
        if _buyer_vals:
            _b_name = None; _b_addr = []; _b_phone = None; _b_email = None
            for v in _buyer_vals:
                if re.search(r'@\S+\.\S+', v):
                    _b_email = re.sub(r'^Email:\s*', '', v, flags=re.I).strip()
                elif re.match(r'^(?:Phone:\s*)?[\+]?[\d()][\d()\s\-]{6,18}\d$', v):
                    _b_phone = re.sub(r'^Phone:\s*', '', v).strip()
                elif not _b_name:
                    _b_name = v
                else:
                    # Skip person names (two words, no digits/commas), e.g. "John Doe"
                    _words = v.split()
                    _is_person_name = (len(_words) <= 3 and not re.search(r'[\d,]', v)
                                       and not any(k in v.lower() for k in ['street', 'road', 'ave', 'drive', 'blvd', 'suite', 'floor']))
                    if not _is_person_name:
                        _b_addr.append(v)
            if _b_name:
                invoice.buyerName = _b_name
            if _b_addr:
                _new_addr = ', '.join(_b_addr)
                if not invoice.buyerAddress or len(_new_addr) > len(invoice.buyerAddress):
                    invoice.buyerAddress = _new_addr
            if _b_phone and not invoice.buyerPhoneNumber:
                invoice.buyerPhoneNumber = _b_phone
            if _b_email and not invoice.buyerEmail:
                invoice.buyerEmail = _b_email

    seller_lines, buyer_lines, header_lines = _detect_zoom_blocks(lines)

    # Seller
    # Re-parse when sellerAddress just repeats sellerName
    _seller_addr_is_name = (
        invoice.sellerAddress and invoice.sellerName and
        invoice.sellerAddress.rstrip('.').strip() == invoice.sellerName.rstrip('.').strip()
    )
    # sellerName may be a section label rather than a company name
    _seller_name_is_label = False
    if invoice.sellerName:
        _sn_low = invoice.sellerName.lower().strip()
        _section_label_patterns = [
            'beneficiary name', 'beneficiary', 'shipper/exporter', 'shipper name',
            'exporter name', 'sender name', 'seller name', 'the seller',
            'billed from', 'bill from', 'ship from', 'sold by',
        ]
        if any(_sn_low == p or _sn_low.startswith(p + ' ') for p in _section_label_patterns):
            _seller_name_is_label = True
    if not invoice.sellerName or not invoice.sellerAddress or _seller_addr_is_name or _seller_name_is_label:
        if _seller_addr_is_name or _seller_name_is_label:
            invoice.sellerName = None
            invoice.sellerAddress = None
        _parse_en_seller(seller_lines, invoice)

        # VN fallback when the EN handler found nothing
        if not invoice.sellerName and parse_seller is not None and seller_lines:
            parse_seller(seller_lines, invoice)
    elif invoice.sellerName and invoice.sellerAddress and seller_lines:
        from src.schemas.invoice import Invoice as _Inv

        # Seller/buyer confusion: clean parse (no preset name) to see what zoom text calls the seller
        _tmp_clean = _Inv()
        _parse_en_seller(seller_lines, _tmp_clean)

        _zoom_sn = (_tmp_clean.sellerName or '').lower().strip()
        _raw_sn = invoice.sellerName.lower().strip()
        _zoom_name_differs = (_zoom_sn and _raw_sn and _zoom_sn != _raw_sn
                              and _zoom_sn not in _raw_sn and _raw_sn not in _zoom_sn)

        if _zoom_name_differs and buyer_lines:
            _buyer_has_raw_seller = any(
                _raw_sn in bl.lower() or _raw_sn in bl.lower().lstrip('#').strip()
                for bl in buyer_lines if bl.strip()
            )
            if _buyer_has_raw_seller:
                # Raw text parser confused buyer for seller: trust zoom text
                invoice.sellerName = _tmp_clean.sellerName
                if _tmp_clean.sellerAddress:
                    invoice.sellerAddress = _tmp_clean.sellerAddress
                if _tmp_clean.sellerPhoneNumber:
                    invoice.sellerPhoneNumber = _tmp_clean.sellerPhoneNumber
                if _tmp_clean.sellerEmail:
                    invoice.sellerEmail = _tmp_clean.sellerEmail
                if _tmp_clean.sellerTaxCode:
                    invoice.sellerTaxCode = _tmp_clean.sellerTaxCode

        # Address enrichment: keep the longer zoom address
        _tmp = _Inv()
        _tmp.sellerName = invoice.sellerName
        _parse_en_seller(seller_lines, _tmp)
        _names_match = (
            _tmp.sellerName and invoice.sellerName and
            (_tmp.sellerName.lower().strip() == invoice.sellerName.lower().strip()
             or _tmp.sellerName.lower() in invoice.sellerName.lower()
             or invoice.sellerName.lower() in _tmp.sellerName.lower())
        )

        # Reject a zoom address that starts with a different company name
        _addr_has_diff_company = False
        if _tmp.sellerAddress and invoice.sellerName:
            _addr_first_part = _tmp.sellerAddress.split(',')[0].strip()
            _sn = invoice.sellerName.lower().strip()
            if (len(_addr_first_part) > 10 and _addr_first_part.lower() != _sn
                    and _sn not in _addr_first_part.lower()
                    and any(k in _addr_first_part.upper() for k in ['COMPANY', 'CORPORATION', 'CO.', 'LTD',
                                                                      'GROUP', 'JSC', 'INC', 'LLC'])):
                _addr_has_diff_company = True
        if (_tmp.sellerAddress and len(_tmp.sellerAddress) > len(invoice.sellerAddress or '')
                and _names_match and not _addr_has_diff_company):
            # Keep an existing address with digits/street keywords over a digit-less zoom one (likely a tagline)
            _existing_has_digits = bool(re.search(r'\d', invoice.sellerAddress or ''))
            _zoom_has_digits = bool(re.search(r'\d', _tmp.sellerAddress))
            _street_kw = ['boulevard', 'street', 'road', 'avenue', 'drive', 'lane',
                          'blvd', 'st.', 'rd.', 'ave.', 'dr.', 'block', 'zone',
                          'industrial', 'floor', 'building', 'no.', 'no ']
            _existing_is_street = _existing_has_digits and any(
                k in (invoice.sellerAddress or '').lower() for k in _street_kw
            )
            if not (_existing_has_digits and not _zoom_has_digits) and not _existing_is_street:
                invoice.sellerAddress = _tmp.sellerAddress
        if _tmp.sellerPhoneNumber and not invoice.sellerPhoneNumber:
            invoice.sellerPhoneNumber = _tmp.sellerPhoneNumber

    # Buyer
    if not invoice.buyerName or not invoice.buyerAddress or not invoice.buyerTaxCode or getattr(invoice, '_pending_buyer_name', False):
        _parse_en_buyer(buyer_lines, invoice)

        # VN fallback only for an empty block; avoids storing label-only lines like "Mã số thuế:" as name
        if not invoice.buyerName and parse_buyer is not None and not buyer_lines:
            parse_buyer(buyer_lines, invoice)

    # Clean buyerAddress of non-address noise
    if invoice.buyerAddress:
        # Strip zoom markers (e.g. "--- ZOOM RIGHT ---")
        invoice.buyerAddress = re.sub(r',?\s*---\s*ZOOM\s+(?:RIGHT|TEXT|LEFT)\s*---.*$', '', invoice.buyerAddress, flags=re.I).strip()
        _addr_parts = [p.strip() for p in invoice.buyerAddress.split(', ')]
        _clean_parts = [
            p for p in _addr_parts
            if not re.match(r'^(?:Tax\s*(?:ID|Code)|MST|Mã số thuế|Attn|Người liên hệ)\s*:', p, re.I)
        ]
        if _clean_parts and len(_clean_parts) < len(_addr_parts):
            invoice.buyerAddress = ', '.join(_clean_parts)

    # Header fields
    _parse_en_header(header_lines + lines, invoice)

    # VN header fields (serial, form no, ID)
    serial_parsed = bool(invoice.invoiceSerial)

    for line in lines:
        clean = line.strip()
        low = clean.lower()

        # Skip adjustment/replacement references
        if "điều chỉnh" in low or "thay thế" in low or "liên quan" in low:
            continue

        if not serial_parsed:
            if "ký hiệu" in low or "kí hiệu" in low or "serial" in low:
                m = re.search(r"(?:ký hiệu|kí hiệu|serial)[^:\d]*[:\s\*]+([A-Z0-9/\-]+)", line, re.I)
                if m:
                    val = m.group(1).strip()
                    if len(val) >= 3:
                        s, f = parse_serial_form_no(val)
                        invoice.invoiceSerial = s
                        if f and not invoice.invoiceFormNo:
                            invoice.invoiceFormNo = f
                        serial_parsed = True

        # Form no: zoom text overrides raw text
        if "mẫu số" in low or "form no" in low:
            m = re.search(r"(?:Mẫu số|Form No).*?([0-9]+[A-Z0-9/]*)", line, re.I)
            if m:
                invoice.invoiceFormNo = m.group(1)

        # Invoice ID: explicit zoom "Số:" overrides block parser, which may match "số 18" in addresses
        contains_keyword = ("số" in low or "so" in low) and ":" in low
        is_clean = (
            "tài khoản" not in low and "tiền" not in low and
            "thuế" not in low and "điện thoại" not in low and
            "địa chỉ" not in low and "address" not in low and
            "đơn hàng" not in low and "cửa hàng" not in low and
            "mẫu số" not in low and "form no" not in low  # Mẫu số (Form) is the form no, not the ID
        )
        if contains_keyword and is_clean:
            # Strip all asterisks (nested bold like **Số *(Invoice No.)*: 00000438**)
            _clean_no_stars = re.sub(r'\*+', '', clean).strip()
            # Standalone "Số" label, optional (annotation), numeric or alphanumeric ID
            m = re.search(r"(?:^|\s)(?:Số|So)\s*(?:\([^)]*\))?\s*:\s*([A-Za-z0-9][\w\-/]*)", _clean_no_stars, re.I)
            if m:
                invoice.invoiceID = m.group(1)

        # Fallback seller name: a CÔNG TY line
        if not invoice.sellerName and "CÔNG TY" in clean.upper():
            if "HÓA ĐƠN" not in clean.upper() and ":" not in line:
                invoice.sellerName = clean

    # Fallback: scan for a bare serial value
    if not invoice.invoiceSerial:
        for line in lines:
            low = line.lower()
            if "điều chỉnh" in low or "thay thế" in low or "liên quan" in low:
                continue
            m = re.search(r"\b(\d?[A-Z]\d{2}[A-Z]{3})\b", line)
            if m:
                val = m.group(1)
                s, f = parse_serial_form_no(val)
                invoice.invoiceSerial = s
                if f and not invoice.invoiceFormNo:
                    invoice.invoiceFormNo = f
                break

    # VN GTGT invoices default to VND
    if not invoice.currency and invoice.invoiceName:
        _inv_name_upper = invoice.invoiceName.upper()
        if "HÓA ĐƠN" in _inv_name_upper or "PHIẾU" in _inv_name_upper:
            invoice.currency = "VND"


def parse_zoom_right_header(lines: List[str], invoice: Invoice):
    """Extract invoiceID and invoiceDate from the right-side header crop."""
    months = {
        'jan': '01', 'feb': '02', 'mar': '03', 'apr': '04',
        'may': '05', 'jun': '06', 'jul': '07', 'aug': '08',
        'sep': '09', 'oct': '10', 'nov': '11', 'dec': '12',
        'january': '01', 'february': '02', 'march': '03', 'april': '04',
        'june': '06', 'july': '07', 'august': '08', 'september': '09',
        'october': '10', 'november': '11', 'december': '12',
    }

    for line in lines:
        clean = line.strip()
        if not clean:
            continue

        if not invoice.invoiceID:
            # "No.: INV-20250102" / "Invoice No: 12345"
            m = re.search(
                r'(?:invoice\s*)?(?:no|number|số)\s*\.?\s*[:\s]\s*([A-Za-z0-9][\w\-/]+)',
                clean, re.I
            )
            if m:
                val = m.group(1).strip()
                if not re.match(r'^\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}$', val):
                    invoice.invoiceID = val
                    continue

            # "# 12345" / "#INV-2025"
            m = re.match(r'^#\s*([A-Za-z0-9][\w\-/]+)$', clean)
            if m:
                val = m.group(1).strip()
                if re.search(r'\d', val):
                    invoice.invoiceID = val
                    continue

            # Standalone ID line, e.g. "INV-20250102"
            if re.match(r'^[A-Za-z0-9][\w\-/]{4,20}$', clean) and re.search(r'\d', clean):
                if clean.lower() not in ('invoice', 'original', 'copy', 'draft', 'page'):
                    if not re.match(r'^\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}$', clean):
                        invoice.invoiceID = clean
                        continue

        if not invoice.invoiceDate:
            # "Date: 2025-01-15" / "Date: 15/01/2025"
            m = re.search(r'[Dd]ate\s*[:\s]\s*(\d{4})[/\-](\d{1,2})[/\-](\d{1,2})', clean)
            if m:
                invoice.invoiceDate = f"{m.group(3).zfill(2)}/{m.group(2).zfill(2)}/{m.group(1)}"
                continue
            m = re.search(r'[Dd]ate\s*[:\s]\s*(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})', clean)
            if m:
                invoice.invoiceDate = f"{m.group(1).zfill(2)}/{m.group(2).zfill(2)}/{m.group(3)}"
                continue
            # "Date: Jan 15, 2025" / "Date: 15 Jan 2025"
            m = re.search(
                r'[Dd]ate\s*[:\s]\s*(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\.?\s*,?\s*(\d{4})',
                clean
            )
            if m:
                month_abbr = m.group(2).lower()[:3]
                if month_abbr in months:
                    invoice.invoiceDate = f"{m.group(1).zfill(2)}/{months[month_abbr]}/{m.group(3)}"
                    continue
            m = re.search(
                r'[Dd]ate\s*[:\s]\s*([A-Za-z]{3,9})\.?\s*(\d{1,2})(?:st|nd|rd|th)?\s*,?\s*(\d{4})',
                clean
            )
            if m:
                month_abbr = m.group(1).lower()[:3]
                if month_abbr in months:
                    invoice.invoiceDate = f"{m.group(2).zfill(2)}/{months[month_abbr]}/{m.group(3)}"
                    continue

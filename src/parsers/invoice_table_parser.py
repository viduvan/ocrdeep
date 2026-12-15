from bs4 import BeautifulSoup
from typing import List, Optional
import re

from src.schemas.invoice_item import InvoiceItem


def safe_parse_float(value: str) -> Optional[float]:
    """Parse a number in VN (49.000,00) or EN (49,000.00) format; None if not numeric."""
    if not value:
        return None

    v = value.strip()
    if not v:
        return None

    v = v.lstrip('$€£¥₹₩฿₺₽₱﷼')
    v = re.sub(r'^(?:VND|USD|EUR|GBP|JPY|CNY|KRW|THB|INR|AUD|CAD|SGD|HKD|MYR|IDR|PHP)\s*', '', v, flags=re.I).strip()
    if not v:
        return None

    # Both separators: the last one decides. VN 1.234.567,89 vs EN 1,234,567.89;
    # 24.150,000 (3 digits after the comma) means both are thousand separators.
    
    if '.' in v and ',' in v:
        last_dot = v.rfind('.')
        last_comma = v.rfind(',')
        
        after_comma = v[last_comma + 1:]
        
        if last_comma > last_dot:
            if len(after_comma) == 3 and after_comma.isdigit():
                v = v.replace('.', '').replace(',', '')
            else:
                v = v.replace('.', '').replace(',', '.')
        else:
            v = v.replace(',', '')
    elif ',' in v:
        parts = v.split(',')
        if len(parts) == 2 and len(parts[1]) <= 2:
            v = v.replace(',', '.')
        elif len(parts) == 2 and parts[0].lstrip('-') == '0':
            # "0,588": integer part is 0, so the comma must be decimal
            v = v.replace(',', '.')
        else:
            v = v.replace(',', '')
    else:
        if '.' in v:
            parts = v.split('.')
            # VN uses a single dot as thousand separator too: "107.800" -> 107800, "1.5" -> 1.5
            
            last_part = parts[-1]
            
            if len(last_part) == 3 and last_part.isdigit():
                v = v.replace('.', '')
            # Multiple dots without a 3-digit tail (e.g. 109.258.00): last dot is decimal
            elif len(parts) > 2:
                v = "".join(parts[:-1]) + "." + parts[-1]

    v = re.sub(r'[^\d.]', '', v)

    if not v or v == '.':
        return None

    try:
        return float(v)
    except Exception:
        return None


def parse_quantity(value: str) -> Optional[float]:
    """Parse a quantity ("1.250" -> 1250, "6,00" -> 6, "4 x 5" -> 20)."""
    if not value:
        return None

    v = value.strip()

    m = re.search(r"(\d+)\s*[x×]\s*(\d+)", v)
    if m:
        return float(int(m.group(1)) * int(m.group(2)))

    result = safe_parse_float(v)
    return result


def parse_markdown_table(lines: List[str]) -> List[InvoiceItem]:
    """Parse invoice items from markdown pipe-table lines."""
    items: List[InvoiceItem] = []
    
    field_keywords = {
        "stt": ["stt", "item no", "item id", "#", "marks", "sl. no", "sl no"],
        "name": ["tên hàng", "description", "tên sản phẩm", "diễn giải", "hàng hóa", "nhãn hiệu", "quy cách", "phẩm chất",
                 "specifications", "specification", "规格", "product", "material description",
                 "goods", "commodity", "items", "item"],
        "code": ["mã số", "mã hàng", "mã sp", "product code", "code", "hs code", "tariff",
                 "harm.code", "hts code"],
        # tax_rate before price so "Tax Rate" does not match "rate"
        "tax_rate": ["thuế suất", "tax rate", "vat rate", "vat%", "tax (%)"],
        # tax_amt before amount so "Tax Amount" does not match "amount"
        "tax_amt": ["tiền thuế", "thuế gtgt", "tax amount", "vat amount"],
        "price": ["đơn giá", "unit price", "单价", "unit value", "rate",
                  "unit cost", "u.price", "price",
                  "unit (usd)", "unit (eur)", "unit (gbp)", "unit ($)", "unit (€)", "unit (£)",
                  "pate"],
        "amount": ["thành tiền", "amount", "atmount", "trị giá", "总计", "total value",
                   "total price", "line total", "total ($)", "total (£)",
                   "tol.amount", "total gross", "value in", "net value", "value",
                   "total (usd)", "total (eur)", "total (gbp)", "total (€)"],
        # qty before unit so "NO.OF UNIT" does not match "unit"
        "qty": ["số lượng", "sl", "quantity", "qty", "q-ty", "数量", "no.of unit", "no. of unit",
                "hrs/qty", "pcs", "net weight", "number of packages"],
        "unit": ["đvt", "đơn vị", "unit of measure", "unit"],
        "payment": ["thành tiền sau thuế", "tổng tiền sau thuế", "cộng tiền thanh toán", "tổng cộng"],
        "currency_col": ["currency", "货号"],
        "discount": ["discounts", "discount", "chiết khấu", "giảm giá"],
    }

    header_map = {} # col_index -> field_name
    data_start_idx = 0
    _header_unit = None  # e.g. "MT" from "Quantity. (MT)"
    
    # Join multi-line cells: non-pipe lines continue the previous pipe row
    joined_lines = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith('|'):
            joined_lines.append(line)
        elif joined_lines and not stripped.startswith('---') and stripped:
            # Short title-case lines (e.g. "Invoice Summary") are headings, not continuations
            _looks_like_heading = (len(stripped.split()) <= 3 and stripped[0].isupper()
                                   and '|' not in stripped and ':' not in stripped
                                   and not re.search(r'\d', stripped))
            if _looks_like_heading:
                joined_lines.append(line)
            else:
                joined_lines[-1] = joined_lines[-1].rstrip() + ' ' + stripped
        else:
            joined_lines.append(line)
    lines = joined_lines
    
    for i, line in enumerate(lines):
        if "|" not in line:
            continue
            
        content = line.strip().strip("|")
        cols = [c.strip() for c in content.split("|")]
        
        matches = 0
        detected_map = {}
        
        logical_idx = 0
        for raw_idx, col in enumerate(cols):
            low = col.lower()
            
            # Skip ghost "ColN" header columns (OCR artifacts absent from data rows)
            if re.match(r'^col\d+$', low):
                continue
            
            for field, kws in field_keywords.items():
                if any(kw in low for kw in kws):
                    # "thành tiền chưa có thuế GTGT" (before tax) is amount, not tax_amt
                    if field == 'tax_amt' and ('chưa' in low or 'excluding' in low or 'trước thuế' in low):
                        detected_map[logical_idx] = 'amount'
                    else:
                        detected_map[logical_idx] = field
                    matches += 1
                    break
            else:
                # Exact "Name" column only (not "Customer Name", "Bank Name")
                if low.strip() == 'name' or low.strip() == 'product name':
                    detected_map[logical_idx] = 'name'
                    matches += 1
                # "total" in the column name -> amount, unless weight/qty related
                elif 'total' in low:
                    _weight_words = {'weight', 'kg', 'lb', 'lbs', 'quantity', 'qty', 'pcs', 'units'}
                    _col_words = set(re.findall(r'\w+', low))
                    # "Subtotal" in the first column is usually a description column
                    _is_subtotal_first = (low.strip() == 'subtotal' and logical_idx == 0)
                    if not _col_words.intersection(_weight_words) and not _is_subtotal_first:
                        detected_map[logical_idx] = 'amount'
                        matches += 1
            
            logical_idx += 1
        
        # At least 2 recognised columns -> header row
        if matches >= 2:
            header_map = detected_map
            data_start_idx = i + 1
            
            # Resolve field mapping conflicts
            price_cols = [idx for idx, f in header_map.items() if f == 'price']
            amount_cols = [idx for idx, f in header_map.items() if f == 'amount']
            
            if len(price_cols) > 1:
                # Multiple price columns: keep the first (usually "Unit Price"), rest become amount
                for idx in price_cols[1:]:
                    header_map[idx] = 'amount'
            elif len(price_cols) == 1 and not amount_cols:
                # Single price column and no amount column:
                # keep it as price if an unmapped "Total" column exists, else a standalone "Price" is the amount
                _has_total_col = False
                _weight_words = {'weight', 'kg', 'lb', 'lbs', 'quantity', 'qty', 'pcs', 'units'}
                _total_col_idx = None
                _logical_idx_tmp = 0
                for _raw_idx_tmp, _col_tmp in enumerate(cols):
                    _low_tmp = _col_tmp.lower().strip()
                    if re.match(r'^col\d+$', _low_tmp):
                        continue
                    if _logical_idx_tmp not in header_map and 'total' in _low_tmp:
                        _words_tmp = set(re.findall(r'\w+', _low_tmp))
                        if not _words_tmp.intersection(_weight_words):
                            _has_total_col = True
                            _total_col_idx = _logical_idx_tmp
                    _logical_idx_tmp += 1
                
                if _has_total_col and _total_col_idx is not None:
                    header_map[_total_col_idx] = 'amount'
                else:
                    col_text = cols[price_cols[0]].lower().strip() if price_cols[0] < len(cols) else ''
                    is_unit_price = any(kw in col_text for kw in ['unit price', 'u.price', 'unit cost', 'đơn giá', '单价'])
                    if not is_unit_price:
                        header_map[price_cols[0]] = 'amount'
            
            # Unmapped "Total" columns -> amount (not "Total Weight", "Total Quantity", ...)
            amount_cols_after = [idx for idx, f in header_map.items() if f == 'amount']
            if not amount_cols_after:
                _weight_words = {'weight', 'kg', 'lb', 'lbs', 'quantity', 'qty', 'pcs', 'units'}
                logical_idx2 = 0
                for raw_idx2, col2 in enumerate(cols):
                    low2 = col2.lower().strip()
                    if re.match(r'^col\d+$', low2):
                        continue
                    if logical_idx2 not in header_map and 'total' in low2:
                        words_in_col = set(re.findall(r'\w+', low2))
                        if not words_in_col.intersection(_weight_words):
                            header_map[logical_idx2] = 'amount'
                    logical_idx2 += 1
            
            # Duplicate qty columns (e.g. "Q-ty (MTRS)" + "(PCS)"): keep the explicit qty/quantity one
            qty_cols = [idx for idx, f in header_map.items() if f == 'qty']
            if len(qty_cols) > 1:
                _primary_qty = None
                for qidx in qty_cols:
                    _col_low = cols[qidx].lower() if qidx < len(cols) else ''
                    if any(kw in _col_low for kw in ['qty', 'q-ty', 'quantity', 'số lượng']):
                        _primary_qty = qidx
                        break
                if _primary_qty is None:
                    _primary_qty = qty_cols[0]  # fallback: keep first
                for qidx in qty_cols:
                    if qidx != _primary_qty:
                        del header_map[qidx]
            
            # Unit embedded in headers: "Quantity. (MT)", "Unit Price. (USD/MT)" -> MT
            _header_unit = None
            for _hi, _hf in header_map.items():
                if _hf == 'qty' and _hi < len(cols):
                    _um = re.search(r'\(([A-Za-z]{1,10})\)', cols[_hi])
                    if _um:
                        _header_unit = _um.group(1)
                elif _hf == 'price' and _hi < len(cols) and not _header_unit:
                    _um2 = re.search(r'\w+/([A-Za-z]{1,10})\)', cols[_hi])
                    if _um2:
                        _header_unit = _um2.group(1)
            
            break
            
    if not header_map:
        pass
    
    # No name column mapped: treat column 0 as name
    if header_map and 'name' not in header_map.values() and 0 not in header_map:
        header_map[0] = 'name'
    
    # Data rows with one more column than the header and a text first column:
    # shift header_map right by 1 and map column 0 to name
    if header_map and 'name' not in header_map.values():
        header_col_count = max(header_map.keys()) + 1
        _sample_rows = []
        for _sl in lines[data_start_idx:]:
            if '|' not in _sl or set(_sl.strip()).issubset({'|', '-', ' ', ':', '+'}):
                continue
            _sc = [c.strip() for c in _sl.strip().strip('|').split('|')]
            if len(_sc) >= 2:
                _sample_rows.append(_sc)
            if len(_sample_rows) >= 3:
                break
        if _sample_rows:
            _avg_data_cols = sum(len(r) for r in _sample_rows) / len(_sample_rows)
            if _avg_data_cols >= header_col_count + 0.8:
                _first_cols_are_text = all(
                    not re.match(r'^[\$€£]?\s*[\d,\.]+$', r[0].strip()) and len(r[0].strip()) > 2
                    for r in _sample_rows if r[0].strip()
                )
                if _first_cols_are_text:
                    shifted = {k + 1: v for k, v in header_map.items()}
                    shifted[0] = 'name'
                    header_map = shifted

    for line in lines[data_start_idx:]:
        if "|" not in line:
            continue
        
        if set(line.strip()).issubset({"|", "-", " ", ":", "+"}):
            continue
        
        # Sub-header unit rows (e.g. | | CTNS | KGS | USD/KG | USD |): short text cells,
        # no full numbers, at least one known unit abbreviation
        content_check = line.strip().strip("|")
        _sub_cols = [c.strip() for c in content_check.split("|")]
        _unit_abbrevs = ['kg', 'kgs', 'mt', 'mts', 'pcs', 'set', 'sets', 'ctns', 'cartons',
                         'boxes', 'bags', 'rolls', 'units', 'lbs', 'tons', 'cbm', 'ltrs',
                         'pairs', 'doz', 'dozen', 'ea', 'each', 'nos', 'pkgs', 'drums']
        _is_unit_row = (len(_sub_cols) >= 3 and
                        all(len(c) <= 15 for c in _sub_cols) and
                        all(not re.match(r'^[\d,.]+$', c) for c in _sub_cols if c) and
                        any(c.strip().lower() in _unit_abbrevs for c in _sub_cols if c))
        if _is_unit_row:
            if header_map:
                for _qi, _qf in sorted(header_map.items()):
                    if _qf == 'qty' and _qi < len(_sub_cols) and _sub_cols[_qi].strip():
                        _header_unit = _sub_cols[_qi].strip()
                        # No break: the last qty column's unit wins (e.g. KGS over CTNS)
            continue
            
        content = line.strip().strip("|")
        cols = [c.strip() for c in content.split("|")]
        
        if len(cols) < 2:
            continue
            
        # Summary rows (VN / EN / CN)
        if len(cols) > 0:
            first_low = cols[0].lower().strip().strip('*').strip()
            summary_keywords = [
                "tổng cộng", "cộng tiền", "thuế suất", "tổng tiền",
                "total", "subtotal", "sub total", "grand total",
                "total amount", "total value", "total this page",
                "consignment total", "invoice total",
                "shipping", "customs/duties", "insurance",
                "other information",
                "total vat", "taxfree", "vat on", "a taxfree",
                "due date", "total net value", "total net",
                "§6 ustg", "$6 ustg", "ustg", "exporter",
                "tax due", "tax (", "payment due", "thank you",
                "message", "balance due",
            ]
            # Short first-column labels only; long descriptions may contain 'total'
            if len(first_low) < 60 and any(k in first_low for k in summary_keywords):
                continue
            # Name column when the first column is empty (e.g. |  | In Total | ...)
            _name_col_idx = next((k for k, v in header_map.items() if v == 'name'), None)
            if not first_low and _name_col_idx is not None and _name_col_idx < len(cols):
                _name_low = cols[_name_col_idx].lower().strip().strip('*').strip()
                if len(_name_low) < 60 and any(k in _name_low for k in summary_keywords):
                    continue
            
            # Other columns: only specific multi-word phrases, to avoid false positives in data rows
            extended_summary_phrases = [
                "total vat excluded", "taxfree export", "a taxfree",
                "total net value", "§6 ustg", "ustg is concerned",
                "total gross value",
            ]
            other_cols_text = [c.lower().strip() for c in cols[1:] if c.strip()]
            if any(any(ph in c for ph in extended_summary_phrases) for c in other_cols_text):
                continue
            
            # Item detail sub-rows ("Batch:", "Customs Tariff:", "Country of Origin:")
            _detail_prefixes = ["batch:", "customs tariff:", "country of origin:",
                                 "batch no", "origin:", "hs:", "tariff:", "siret",
                                 "origin vietnam", "origin viet nam"]  # L/C trade metadata rows
            # Skip only when the prefix starts column 0/1, not when inside a multi-line name
            _skip_detail = False
            for ci in range(min(2, len(cols))):
                cl = cols[ci].lower().strip()
                if any(cl.startswith(p) for p in _detail_prefixes):
                    _skip_detail = True
                    break
            if _skip_detail:
                continue
            
            # Chinese translation sub-header rows: 详细货品描述 | 数量 | 货号 | 单价 | 总计
            chinese_header_chars = ['详细', '数量', '单价', '总计', '货号', '货品', '描述',
                                    '规格', '金额', '合计', '价格']
            all_cols_text = ' '.join(cols).lower()
            if any(ch in all_cols_text for ch in chinese_header_chars):
                continue
            
            # "NO" with all other columns empty is a header row
            if first_low in ['no', 'no.'] and all(not c.strip() for c in cols[1:]):
                continue
        
        # Column sub-headers "Thực nhập" / "Thực xuất"
        is_subheader = False
        for c in cols:
            clow = c.lower().strip()
            if clow in ["thực nhập", "thực xuất", "số lượng", "đơn giá", "thành tiền"]:
                is_subheader = True
                break
        if is_subheader:
            continue

        _first_col = cols[0].strip().strip('*').lower() if cols else ''
        _summary_kws = ['total', 'subtotal', 'sub total', 'grand total', 'tổng cộng',
                        'tổng', 'cộng', 'tổng tiền', 'balance due', 'amount due']
        if _first_col in _summary_kws or (not _first_col and len(cols) > 1 and cols[1].strip().strip('*').lower() in _summary_kws):
            continue
        
        # Amount-in-words rows ("US DOLLARS SIXTY FIVE THOUSAND...") and
        # deduction/percentage rows ("DEDUCTION OF ADVANCE PAYMENT", "100 PCT. VALUE...")
        if _first_col and any(_first_col.startswith(k) for k in ['us dollar', 'say:', 'say ', 'in words',
                                                                    'deduction']):
            continue
        if _first_col and re.search(r'\bpct\.?\b', _first_col):
            continue

        # Column-numbering rows: (1) | (2) | (7=4x5) ... (digits, formulas or empty cells)
        is_garbage = True
        for c in cols:
            if not c: continue
            clean_c = c.replace("(", "").replace(")", "").strip()
            lower_c = clean_c.lower()
            
            if not clean_c.isdigit() and \
               "=" not in lower_c and \
               "x" not in lower_c and \
               "+" not in lower_c and \
               len(clean_c) > 1 and \
               clean_c != "":
                is_garbage = False
                break
        if is_garbage:
            continue
            
        item = InvoiceItem()
        
        if header_map:
            for idx, field in header_map.items():
                if idx < len(cols):
                    val = cols[idx]
                    if field == "name":
                        # Concatenate multiple name columns (e.g. Name + Description)
                        if val and val.strip():
                            if item.productName:
                                item.productName = item.productName + ' ' + val
                            else:
                                item.productName = val
                    elif field == "code": item.productCode = val
                    elif field == "unit": 
                        # A large numeric unit is likely a misaligned amount
                        f_unit = safe_parse_float(val)
                        if f_unit is not None and f_unit > 1000:
                             item.unit = None
                        else:
                             item.unit = val
                    elif field == "qty": item.quantity = parse_quantity(val)
                    elif field == "price":
                        # Price "2.044" (USD/MTR) with a small integer part (< 100) is decimal, not 2044
                        _pval = val.strip().lstrip('$€£¥')
                        _price_dot_parts = _pval.split('.')
                        if (len(_price_dot_parts) == 2 and
                                _price_dot_parts[0].replace(',', '').isdigit() and
                                _price_dot_parts[1].isdigit() and
                                len(_price_dot_parts[1]) == 3 and
                                int(_price_dot_parts[0].replace(',', '')) < 100):
                            item.unitPrice = float(_pval.replace(',', ''))
                        else:
                            item.unitPrice = safe_parse_float(val)
                    elif field == "amount": item.amount = safe_parse_float(val)
                    elif field == "tax_rate": 
                        if not val and idx + 1 < len(cols) and "%" in cols[idx+1]:
                            item.discountPercent = cols[idx+1]
                        else:
                            item.discountPercent = val
                    elif field == "payment": item.payment = safe_parse_float(val)
            
            # Row shorter than header (e.g. empty tax column collapsed): try the last cell as amount
            if not item.amount and 'amount' in header_map.values():
                _amt_idx = [k for k, v in header_map.items() if v == 'amount']
                if _amt_idx and _amt_idx[0] >= len(cols) and len(cols) > 0:
                    _last_cell = cols[-1]
                    _amt_val = safe_parse_float(_last_cell)
                    if _amt_val is not None and _amt_val > 0:
                        item.amount = _amt_val
            
            # Row longer than header: trailing extra columns may hold price/amount
            max_header_idx = max(header_map.keys()) if header_map else 0
            if len(cols) > max_header_idx + 1:
                extra_cols = cols[max_header_idx + 1:]
                for ec in extra_cols:
                    ec_stripped = ec.strip()
                    if '/' in ec_stripped and re.search(r'\d', ec_stripped):
                        # Unit price like "2.62/KG"
                        price_val = safe_parse_float(re.sub(r'/.*', '', ec_stripped))
                        if price_val is not None:
                            item.unitPrice = price_val
                    else:
                        # European format with space thousands: "1 297,45"
                        _ec_clean = re.sub(r'\s+', '', ec_stripped)
                        if re.match(r'^[\$€£¥]?[\d,\.]+$', _ec_clean):
                            amt_val = safe_parse_float(_ec_clean)
                            if amt_val is not None and amt_val > (item.amount or 0):
                                if item.amount and not item.unitPrice:
                                    item.unitPrice = item.amount
                                item.amount = amt_val

        else:
            # No header: positional layout STT | Name | Unit | Qty | Price | Amount
            
            if len(cols) >= 6:
                item.productName = cols[1]
                f_unit = safe_parse_float(cols[2])
                if f_unit is not None and f_unit > 1000:
                     item.unit = None
                else:
                     item.unit = cols[2]
                item.quantity = parse_quantity(cols[3])
                item.unitPrice = safe_parse_float(cols[4])
                item.amount = safe_parse_float(cols[5])
            
            # 5 columns: STT | Name | Qty | Price | Amount (no unit)
            elif len(cols) == 5:
                 item.productName = cols[1]
                 item.quantity = parse_quantity(cols[2])
                 item.unitPrice = safe_parse_float(cols[3])
                 item.amount = safe_parse_float(cols[4])

        if _header_unit and not item.unit:
            item.unit = _header_unit
        
        # Require a name or an amount; a numeric name is usually a misparsed STT
        if item.productName or item.amount:
            is_col_number_row = False
            pname = (item.productName or "").strip()
            
            if pname and pname.isdigit() and len(pname) < 4:
                is_col_number_row = True
            
            # Name that looks like a price ("$50.00", "€100")
            if pname and re.match(r'^[\$€£¥]?[\d,\.]+$', pname):
                is_col_number_row = True
            
            pname_low = pname.lower().strip('*').strip()
            if pname_low in ["total", "subtotal", "sub total", "grand total",
                            "total amount", "tổng cộng", "cộng", "tổng",
                            "in total", "total value", "-", "—"]:
                is_col_number_row = True
            
            if not is_col_number_row:
                 # Continuation row: a real name with no data replaces the previous item's numeric code name
                 if (items and 
                     item.productName and
                     not item.amount and item.quantity is None and item.unitPrice is None and
                     items[-1].productName and re.match(r'^[\d\.\,]+$', items[-1].productName.strip())):
                     items[-1].productName = item.productName
                 else:
                     items.append(item)
            elif is_col_number_row and item.amount and (item.unitPrice or item.quantity):
                # Numeric code name with data: keep for now (a continuation row may follow), unless a summary row
                _is_summary_name = pname_low in ["total", "subtotal", "sub total", "grand total",
                                                   "total amount", "tổng cộng", "cộng", "tổng",
                                                   "in total", "total value", "-", "—"]
                if not _is_summary_name:
                    items.append(item)

    # Deduplicate on (productName, qty, amount, unitPrice)
    seen = set()
    deduped = []
    for item in items:
        key = (item.productName, item.quantity, item.amount, item.unitPrice)
        if key not in seen:
            seen.add(key)
            deduped.append(item)
    
    deduped = [
        it for it in deduped
        if not (re.match(r'^[\d\.\,]+$', (it.productName or '').strip()) and
                it.amount is None and it.quantity is None and it.unitPrice is None)
    ]

    # Packaging sub-rows: no name, qty > 1 and total leaked into unitPrice (unitPrice == amount)
    deduped = [
        it for it in deduped
        if not (it.unitPrice is not None and it.amount is not None and
                it.unitPrice == it.amount and
                it.quantity is not None and it.quantity > 1 and
                not it.productName)
    ]
    # Cross-check qty * unitPrice vs amount to fix dot/comma misreads (x1000 or /1000)
    for it in deduped:
        if (it.quantity and it.quantity > 0 and
                it.unitPrice is not None and it.unitPrice > 0 and
                it.amount is not None and it.amount > 0):
            expected = it.quantity * it.unitPrice
            if abs(expected - it.amount) > it.amount * 0.05:  # More than 5% off
                # unitPrice too small by 1000 (42.000 read as 42.0)
                corrected = it.quantity * (it.unitPrice * 1000)
                if abs(corrected - it.amount) < it.amount * 0.02:  # Within 2%
                    it.unitPrice = it.unitPrice * 1000
                    continue
                
                # quantity too large by 1000 (761.425,000 read as 761425000.0)
                corrected_qty = (it.quantity / 1000) * it.unitPrice
                if abs(corrected_qty - it.amount) < it.amount * 0.02:
                    it.quantity = it.quantity / 1000
                    continue

                # unitPrice too large by 1000 (64.355,000 read as 64355000.0)
                corrected_price = it.quantity * (it.unitPrice / 1000)
                if abs(corrected_price - it.amount) < it.amount * 0.02:
                    it.unitPrice = it.unitPrice / 1000
                    continue

                # quantity too small by 1000
                corrected_qty_large = (it.quantity * 1000) * it.unitPrice
                if abs(corrected_qty_large - it.amount) < it.amount * 0.02:
                    it.quantity = it.quantity * 1000
                    continue

    return deduped


def parse_structured_items(raw_text: str) -> List[InvoiceItem]:
    """Parse items from non-table text: bold label/value blocks and freeform product lines."""
    items: List[InvoiceItem] = []
    lines = raw_text.split('\n')

    # Pattern 1: bold label/value pairs (**Description**, **Quantity**, **Unit Price**, **Total Price**)
    desc_labels = ['description', 'product', 'goods']
    qty_labels = ['quantity', 'qty']
    price_labels = ['unit price', 'unit-price', 'price']
    amount_labels = ['total price', 'total', 'amount']

    i = 0
    found_label_pattern = False
    while i < len(lines):
        line = lines[i].strip()
        clean = re.sub(r'\*\*([^*]+)\*\*', r'\1', line).strip()
        low = clean.lower()

        if any(low == lbl or low == lbl + ':' for lbl in desc_labels):
            found_label_pattern = True
            item = InvoiceItem()
            # Next non-empty line is the product name
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines):
                name_line = re.sub(r'\*\*([^*]+)\*\*', r'\1', lines[j].strip()).strip()
                if name_line and not any(name_line.lower().startswith(lbl) for lbl in qty_labels + price_labels + amount_labels):
                    item.productName = name_line
                    j += 1

            while j < len(lines):
                lbl_line = re.sub(r'\*\*([^*]+)\*\*', r'\1', lines[j].strip()).strip()
                lbl_low = lbl_line.lower()

                if any(lbl_low == q or lbl_low == q + ':' for q in qty_labels):
                    j += 1
                    while j < len(lines) and not lines[j].strip():
                        j += 1
                    if j < len(lines):
                        item.quantity = parse_quantity(re.sub(r'\*\*([^*]+)\*\*', r'\1', lines[j].strip()).strip())
                        j += 1
                elif any(lbl_low == p or lbl_low == p + ':' for p in price_labels):
                    j += 1
                    while j < len(lines) and not lines[j].strip():
                        j += 1
                    if j < len(lines):
                        item.unitPrice = safe_parse_float(re.sub(r'\*\*([^*]+)\*\*', r'\1', lines[j].strip()).strip())
                        j += 1
                elif any(lbl_low == a or lbl_low == a + ':' for a in amount_labels):
                    j += 1
                    while j < len(lines) and not lines[j].strip():
                        j += 1
                    if j < len(lines):
                        item.amount = safe_parse_float(re.sub(r'\*\*([^*]+)\*\*', r'\1', lines[j].strip()).strip())
                        j += 1
                elif any(lbl_low.startswith(d) for d in desc_labels):
                    break
                elif lbl_low.startswith('---') or lbl_low.startswith('other') or lbl_low.startswith('subtotal') or lbl_low.startswith('tax'):
                    break
                else:
                    j += 1

            if item.productName:
                items.append(item)
            i = j
        else:
            i += 1

    if found_label_pattern and items:
        return items

    # Pattern 1b: consecutive bold column labels, blank line, then value lines per item
    all_field_labels = {
        'name': ['description', 'product', 'goods', 'product name', 'item'],
        'qty': ['quantity', 'qty', 'number of packages'],
        'weight': ['weight', 'net weight', 'gross weight'],
        'price': ['unit price', 'unit-price', 'price', 'rate'],
        'amount': ['total price', 'total', 'amount', 'total amount'],
    }
    
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        clean = re.sub(r'\*\*([^*]+)\*\*', r'\1', line).strip()
        low = clean.lower()
        
        matched_type = None
        for ftype, labels in all_field_labels.items():
            if any(low == lbl or low == lbl + ':' for lbl in labels):
                matched_type = ftype
                break
        
        if matched_type:
            col_order = [matched_type]
            j = i + 1
            while j < len(lines):
                lline = lines[j].strip()
                lclean = re.sub(r'\*\*([^*]+)\*\*', r'\1', lline).strip()
                llow = lclean.lower()
                if not lline:
                    break  # blank line ends the header block
                lt = None
                for ftype, labels in all_field_labels.items():
                    if any(llow == lbl or llow == lbl + ':' for lbl in labels):
                        lt = ftype
                        break
                if lt:
                    col_order.append(lt)
                    j += 1
                else:
                    break
            
            if len(col_order) >= 2 and 'name' in col_order:
                while j < len(lines) and not lines[j].strip():
                    j += 1
                
                # Data blocks are separated by blank lines
                while j < len(lines):
                    data_vals = []
                    while j < len(lines) and lines[j].strip():
                        val_line = re.sub(r'\*\*([^*]+)\*\*', r'\1', lines[j].strip()).strip()
                        vlow = val_line.lower()
                        if any(k in vlow for k in ['other information', 'subtotal', 'tax rate',
                                                     'tax due', 'signature', 'total', 'notes']):
                            break
                        data_vals.append(val_line)
                        j += 1
                    
                    if data_vals and len(data_vals) >= 2:
                        item = InvoiceItem()
                        for idx, col_type in enumerate(col_order):
                            if idx >= len(data_vals):
                                break
                            val = data_vals[idx]
                            if col_type == 'name':
                                item.productName = val
                            elif col_type == 'qty':
                                item.quantity = parse_quantity(val)
                            elif col_type == 'price':
                                item.unitPrice = safe_parse_float(val)
                            elif col_type == 'amount':
                                item.amount = safe_parse_float(val)
                        if item.productName:
                            items.append(item)
                    
                    while j < len(lines) and not lines[j].strip():
                        j += 1
                    if j < len(lines):
                        next_clean = re.sub(r'\*\*([^*]+)\*\*', r'\1', lines[j].strip()).strip().lower()
                        if any(k in next_clean for k in ['other information', 'subtotal', 'tax',
                                                          'signature', 'total', 'notes']):
                            break
                
                if items:
                    return items
        i += 1

    # Pattern 1c: "### <name>" / amount pairs after a "Product Code" heading, until aggregate labels
    if not items:
        _stop_labels = {'unit quantity', 'quantity', 'price', 'unit price', 'amount',
                        'total', 'total amount', 'total this page', 'consignment total',
                        'invoice total', 'additional information', 'bank details',
                        'place and date of issue', 'signature company', 'signature',
                        'name of authorized signatory'}
        start_idx = None
        for idx, line in enumerate(lines):
            clean_l = re.sub(r'^#+\s*', '', line.strip())
            clean_l = re.sub(r'\*\*([^*]+)\*\*', r'\1', clean_l).strip()
            if clean_l.lower() == 'product code' and idx + 1 < len(lines):
                start_idx = idx + 2
                break
        
        if start_idx is not None:
            i = start_idx
            while i < len(lines) - 1:
                line = lines[i].strip()
                clean = re.sub(r'^#+\s*', '', line)
                clean = re.sub(r'\*\*([^*]+)\*\*', r'\1', clean).strip()
                low = clean.lower()
                if low in _stop_labels or line == '---':
                    break
                if line.startswith('|') or not clean:
                    i += 1
                    continue
                next_line = lines[i + 1].strip()
                next_clean = re.sub(r'^#+\s*', '', next_line).strip()
                next_val = safe_parse_float(next_clean)
                if next_val is not None and next_val > 0 and not next_line.startswith('|'):
                    if re.search(r'[A-Za-z]', clean) and len(clean) > 2 and low not in _stop_labels:
                        item = InvoiceItem()
                        item.productName = clean
                        item.amount = next_val
                        items.append(item)
                        i += 2
                        continue
                i += 1
            if items:
                return items

    # Pattern 2: freeform product lines followed by qty / unit price / amount lines
    # e.g. "COCONUT SAP (CLASS A)\n16,200KG\nUSD 0.60/KG\nUSD 9,720"
    product_pattern = re.compile(
        r'^(?:\d+[\.\)]\s*)?(?:\*\*)?([A-Z][A-Z\s,\.\-\(\)\/\&]+?)(?:\*\*)?\s*$'
    )
    amount_pattern = re.compile(
        r'(?:USD|EUR|GBP|£|\$|€)\s*([\d,\.]+(?:\.\d+)?)|'
        r'([\d,\.]+)\s*(?:USD|EUR|GBP)'
    )
    qty_pattern = re.compile(
        r'([\d,\.]+)\s*(?:KG|PCS|SETS?|UNITS?|EACH|CARTONS?|MTS?|ROLLS?|BOXES?|LBS)',
        re.I
    )

    pending_item = None

    for line in lines:
        clean = line.strip()
        if not clean:
            if pending_item and pending_item.productName:
                # Finalize only once the amount is known; item data may continue after a blank line
                if pending_item.amount:
                    items.append(pending_item)
                    pending_item = None
            continue

        low = clean.lower().strip('*').strip()
        if clean.startswith('---') or clean.startswith('#'):
            continue
        if any(k in low for k in ['total', 'subtotal', 'say:', 'made in', 'signature']):
            if pending_item and pending_item.productName:
                items.append(pending_item)
                pending_item = None
            continue

        pm = product_pattern.match(clean)
        if pm and len(pm.group(1).strip()) > 5:
            if pending_item and pending_item.productName:
                items.append(pending_item)
            pending_item = InvoiceItem(productName=pm.group(1).strip())
            continue

        if pending_item:
            qm = qty_pattern.search(clean)
            if qm:
                new_qty = parse_quantity(qm.group(1))
                if new_qty and (not pending_item.quantity or new_qty > pending_item.quantity):
                    pending_item.quantity = new_qty

            am = amount_pattern.search(clean)
            if am:
                val = safe_parse_float(am.group(1) or am.group(2))
                if val:
                    if '/' in clean and not pending_item.unitPrice:
                        # "USD 0.65/KG" is a unit price
                        pending_item.unitPrice = val
                    elif not pending_item.amount:
                        pending_item.amount = val
                    elif pending_item.amount and val > pending_item.amount * 10:
                        # Much larger new value: the current amount was actually the unit price
                        if not pending_item.unitPrice:
                            pending_item.unitPrice = pending_item.amount
                        pending_item.amount = val
                    elif not pending_item.unitPrice:
                        pending_item.unitPrice = val

    if pending_item and pending_item.productName:
        items.append(pending_item)

    # Keep only items with a name and at least one numeric field
    meaningful = [it for it in items if it.productName and (it.quantity or it.unitPrice or it.amount)]
    return meaningful


def parse_items_from_table(raw_text: str) -> List[InvoiceItem]:
    items: List[InvoiceItem] = []
    
    # HTML table
    if "<table" in raw_text:
        soup = BeautifulSoup(raw_text, "html.parser")
        table = soup.find("table")
        if not table:
            return items

        rows = table.find_all("tr")

        
        # Skip the header row; column-numbering rows are filtered below
        for row in rows[1:]:
            cols = [c.get_text(strip=True) for c in row.find_all("td")]

            if len(cols) < 6:
                continue

            # Column-numbering rows: 1 | 2 | 3 or (1) | (2) | (3)
            first_col = cols[0].strip("()")
            if first_col.isdigit() and all(c.strip("()").isdigit() or "=" in c or "x" in c.lower() for c in cols[:5]):
                continue

            # Summary rows
            if any(k in cols[0].lower() for k in ["tổng hợp", "cộng tiền", "thuế suất", "không chịu thuế", "không kê khai"]):
                continue

            quantity = parse_quantity(cols[3])
            unit_price = safe_parse_float(cols[4])
            amount = safe_parse_float(cols[5])
            
            if quantity is None and unit_price is None and amount is None:
                continue

            unit_val = cols[2] if cols[2] else None
            if unit_val:
                 f_unit = safe_parse_float(unit_val)
                 if f_unit is not None and f_unit > 1000:
                     unit_val = None
            
            item = InvoiceItem(
                productName=cols[1] if cols[1] else None,
                unit=unit_val,
                quantity=quantity,
                unitPrice=unit_price,
                amount=amount,
            )

            # Extra columns: 6 tax rate, 7 tax amount, 8 total after tax (payment)
            if len(cols) >= 8:
                tax_percent = cols[6].strip() if cols[6] else None
                tax_amount = safe_parse_float(cols[7])
                
                if tax_percent:
                    item.discountPercent = tax_percent  # Reuse field for tax info display
                
            if len(cols) >= 9:
                payment = safe_parse_float(cols[8])
                if payment:
                    item.payment = payment

            items.append(item)
            
    # Markdown table
    if not items and "|" in raw_text:
        lines = raw_text.split('\n')
        items = parse_markdown_table(lines)

    # Fallback: structured non-table items
    if not items:
        items = parse_structured_items(raw_text)

    return items


# src/utils/pdf_text.py
"""
Read the embedded text layer of a digital PDF (e-invoice, ĐKKD exported from
software / Word) so the VLM OCR step can be skipped.

The text is rebuilt row by row from word boxes, so a visual line such as
"Ký hiệu: 1C26MBK        Số: 00001104" stays on one line, and table cells
are separated by " | " (close to the markdown the VLM produces).

A page is REJECTED (caller falls back to VLM OCR) when:
  - it has too little text (scanned page / image-only PDF)
  - most of its text is invisible (render mode 3 = OCR layer added by a scanner)
  - the text looks like a broken legacy encoding (TCVN3 / VNI fonts without
    a ToUnicode map) or contains replacement / private-use characters
"""
import logging
from typing import Optional, Tuple

import fitz  # PyMuPDF

logger = logging.getLogger(__name__)

# Latin-1 Supplement letters that are legitimate in Vietnamese text.
# (U+00D0 "Ð" is sometimes used by fonts in place of "Đ".)
_VN_LATIN1 = set("àáâãèéêìíòóôõùúýÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝÐ")
# Common symbols that may legitimately appear on invoices.
_OK_SYMBOLS = set("°×·±©®«»¼½¾€£¥§¶µ")
# Characters typical of TCVN3/VNI text decoded with a wrong code page.
_LEGACY_HINTS = set("¸µ¶·¹¨¾»¼½Æ¤¡¢£¥¦§©ª«¬®¯±²³´¿ÇËÎÏÑÖ×ØÛÜÞßäåæçëîïðñöøûüþÿ")


def _bad_char_ratio(text: str) -> float:
    """Share of characters that indicate a broken / legacy font encoding."""
    letters = 0
    bad = 0
    legacy = 0
    for ch in text:
        if ch.isspace():
            continue
        letters += 1
        cp = ord(ch)
        if ch == "�" or 0xE000 <= cp <= 0xF8FF or (cp < 32):
            bad += 1
        elif 0x80 <= cp <= 0xFF and ch not in _VN_LATIN1:
            if ch in _LEGACY_HINTS:
                legacy += 1
            elif ch not in _OK_SYMBOLS:
                bad += 1
    if letters == 0:
        return 1.0
    # Legacy hint characters only count when they are frequent
    # (a single "§" or "·" is normal; TCVN3 text has them everywhere).
    legacy_ratio = legacy / letters
    return bad / letters + (legacy_ratio if legacy_ratio > 0.01 else 0.0)


def _invisible_ratio(page: "fitz.Page") -> float:
    """Share of characters drawn with render mode 3 (invisible OCR layer)."""
    try:
        total = 0
        invisible = 0
        for span in page.get_texttrace():
            n = len(span.get("chars", ()))
            total += n
            if span.get("type") == 3 or span.get("opacity", 1) == 0:
                invisible += n
        return invisible / total if total else 0.0
    except Exception:  # older PyMuPDF without get_texttrace
        return 0.0


def _rows_from_words(page: "fitz.Page") -> str:
    """Rebuild visual rows from word boxes; big horizontal gaps -> ' | '."""
    words = page.get_text("words")  # x0, y0, x1, y1, word, block, line, wno
    if not words:
        return ""

    words = sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    rows = []  # each: [y_center, height, [words]]
    for w in words:
        yc = (w[1] + w[3]) / 2
        h = max(w[3] - w[1], 1.0)
        if rows and abs(yc - rows[-1][0]) <= 0.5 * min(h, rows[-1][1]):
            row = rows[-1]
            row[2].append(w)
            n = len(row[2])
            row[0] = (row[0] * (n - 1) + yc) / n
        else:
            rows.append([yc, h, [w]])

    lines = []
    for _, h, row_words in rows:
        row_words.sort(key=lambda w: w[0])
        parts = [row_words[0][4]]
        for prev, cur in zip(row_words, row_words[1:]):
            gap = cur[0] - prev[2]
            parts.append(" | " if gap > 1.5 * h else " ")
            parts.append(cur[4])
        lines.append("".join(parts))
    return "\n".join(lines)


def extract_page_text(
    file_path: str,
    page_index: int,
    min_chars: int = 150,
    max_bad_ratio: float = 0.02,
    max_invisible_ratio: float = 0.5,
) -> Tuple[Optional[str], str]:
    """
    Return (text, reason). text is None when the page must go to VLM OCR.
    """
    try:
        with fitz.open(file_path) as doc:
            page = doc.load_page(page_index)
            raw = page.get_text("text")
            if len(raw.strip()) < min_chars:
                return None, f"too_little_text({len(raw.strip())})"

            inv = _invisible_ratio(page)
            if inv > max_invisible_ratio:
                return None, f"invisible_text({inv:.2f})"

            bad = _bad_char_ratio(raw)
            if bad > max_bad_ratio:
                return None, f"bad_encoding({bad:.3f})"

            text = _rows_from_words(page).strip()
            if len(text) < min_chars:
                return None, f"too_little_text_rows({len(text)})"
            return text, "ok"
    except Exception as e:
        logger.warning(f"[PDF_TEXT] failed on {file_path} p{page_index + 1}: {e}")
        return None, f"error({type(e).__name__})"

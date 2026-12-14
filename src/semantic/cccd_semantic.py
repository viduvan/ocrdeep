"""Semantic corrections for Vietnamese Citizen ID Card (CCCD) OCR text"""

from typing import List, Tuple


# Common OCR misreads in CCCD text as (wrong, correct) pairs
CCCD_CORRECTIONS: List[Tuple[str, str]] = [
    # Hưng Yên province districts
    ("Ấn Thị", "Ân Thi"),
    ("Ân Thị", "Ân Thi"),
    ("An Thi", "Ân Thi"),

    ("Thị xã", "Thị xã"),

    # Finger labels
    ("Ngôn trò", "Ngón trỏ"),
    ("Ngón trò", "Ngón trỏ"),
    ("Ngôn tro", "Ngón trỏ"),
    ("Ngon tro", "Ngón trỏ"),
    ("Ngón tro", "Ngón trỏ"),
    ("ngôn trò", "ngón trỏ"),
    ("ngón trò", "ngón trỏ"),

    # Diacritics
    ("quôc tịch", "quốc tịch"),
    ("quôc tich", "quốc tịch"),
    ("Quôc tịch", "Quốc tịch"),

    ("công dân", "công dân"),

    # ID card terms
    ("căn cuớc", "căn cước"),
    ("can cuoc", "căn cước"),
    ("Căn Cuớc", "Căn Cước"),

    ("Ngày, tháng, năm", "Ngày, tháng, năm"),

    ("nhân dạng", "nhân dạng"),
    ("nhan dang", "nhân dạng"),

    ("nơi thuờng trú", "nơi thường trú"),
    ("noi thuong tru", "nơi thường trú"),

    ("Nữ", "Nữ"),
    ("nữ", "nữ"),
]


def semantic_correct_cccd(text: str) -> str:
    """Apply CCCD_CORRECTIONS to OCR text."""
    if not text:
        return text

    corrected = text

    for wrong, correct in CCCD_CORRECTIONS:
        if wrong != correct:  # Skip no-op pairs
            corrected = corrected.replace(wrong, correct)

    return corrected


def correct_place_names(text: str) -> str:
    """Fix commonly misread Vietnamese place names."""
    place_corrections = {
        # Hưng Yên districts
        "Ấn Thị": "Ân Thi",
        "Ân Thị": "Ân Thi", 
        "An Thi": "Ân Thi",
        "Ẩn Thi": "Ân Thi",

        "Thành phó": "Thành phố",
        "Thành pho": "Thành phố",
    }

    corrected = text
    for wrong, correct in place_corrections.items():
        corrected = corrected.replace(wrong, correct)

    return corrected


def apply_all_corrections(text: str) -> str:
    """Apply all semantic corrections to CCCD text."""
    if not text:
        return text

    text = semantic_correct_cccd(text)
    text = correct_place_names(text)

    return text

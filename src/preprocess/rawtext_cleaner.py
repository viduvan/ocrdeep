import re

def clean_rawtext(raw_text: str) -> str:
    """Strip OCR ref/det tags and collapse blank lines; HTML tables are kept intact."""
    raw_text = re.sub(r"<\|ref\|>.*?<\|/ref\|>", "", raw_text, flags=re.S)
    raw_text = re.sub(r"<\|det\|>.*?<\|/det\|>", "", raw_text, flags=re.S)

    raw_text = raw_text.replace("\r", "\n")
    raw_text = re.sub(r"\n{2,}", "\n", raw_text)

    return raw_text.strip()

# src/olmocr/__init__.py
"""
olmOCR integration modules — extracted from allenai/olmocr for local use.
Only the minimal components needed for OCR inference are included.
"""

from .prompts import PageResponse, build_no_anchoring_v4_yaml_prompt
from .front_matter import FrontMatterParser
from .renderpdf import render_pdf_to_base64png

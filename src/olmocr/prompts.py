# src/olmocr/prompts.py
"""
olmOCR prompt definitions and response dataclass.
Extracted from: olmocr/prompts/prompts.py (allenai/olmocr)
"""

import re
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class PageResponse:
    """Parsed response from olmOCR model for a single page."""
    primary_language: Optional[str]
    is_rotation_valid: bool
    rotation_correction: int
    is_table: bool
    is_diagram: bool
    natural_text: Optional[str]

    def __post_init__(self):
        if self.rotation_correction not in {0, 90, 180, 270}:
            raise ValueError("rotation_correction must be one of [0, 90, 180, 270].")
        if not isinstance(self.is_rotation_valid, bool):
            raise TypeError("is_rotation_valid must be of type bool.")
        if not isinstance(self.is_table, bool):
            raise TypeError("is_table must be of type bool.")
        if not isinstance(self.is_diagram, bool):
            raise TypeError("is_diagram must be of type bool.")


def build_no_anchoring_v4_yaml_prompt() -> str:
    """
    Build the olmOCR v4 prompt (no anchoring, YAML front matter output).
    This is the prompt used by olmOCR-2-7B-1025-FP8 for inference.
    """
    return (
        "Attached is one page of a document that you must process. "
        "Just return the plain text representation of this document as if you were reading it naturally. Convert equations to LateX and tables to HTML.\n"
        "If there are any figures or charts, label them with the following markdown syntax ![Alt text describing the contents of the figure](page_startx_starty_width_height.png)\n"
        "Return your output as markdown, with a front matter section on top specifying values for the primary_language, is_rotation_valid, rotation_correction, is_table, and is_diagram parameters."
    )


def extract_raw_text(prompt: str) -> str:
    """Extract the anchor text component from an existing prompt string."""
    pattern = r"RAW_TEXT_START\s*\n(.*?)\nRAW_TEXT_END"
    match = re.search(pattern, prompt, re.DOTALL)
    if match:
        return match.group(1).strip()
    raise ValueError("Prompt does not contain raw text")

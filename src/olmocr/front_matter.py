# src/olmocr/front_matter.py
"""
YAML front matter parser for olmOCR model output.
Extracted from: olmocr/train/front_matter.py (allenai/olmocr)

olmOCR model returns:
---
primary_language: vi
is_rotation_valid: True
rotation_correction: 0
is_table: False
is_diagram: False
---
Actual OCR text content here...
"""

import logging
from dataclasses import fields
from typing import Any, Dict, Optional, Type, Union, get_args, get_origin

import yaml

from .prompts import PageResponse

logger = logging.getLogger(__name__)


class FrontMatterParser:
    """Parses YAML front matter from olmOCR model markdown output."""

    def __init__(self, front_matter_class: Optional[Type] = None):
        self.front_matter_class = front_matter_class

    def _is_optional_str(self, field_type: Type) -> bool:
        """Check if a type is Optional[str]."""
        origin = get_origin(field_type)
        args = get_args(field_type)
        return origin is Union and type(None) in args and str in args

    def _extract_front_matter_and_text(self, markdown_content: str) -> tuple:
        """Extract YAML front matter and text from markdown content."""
        if markdown_content.startswith("---\n"):
            try:
                end_index = markdown_content.find("\n---", 4)
                if end_index != -1:
                    front_matter_str = markdown_content[4:end_index]
                    text = markdown_content[end_index + 4:].strip()
                    front_matter = yaml.safe_load(front_matter_str) or {}
                    return front_matter, text
            except yaml.YAMLError as e:
                logger.warning(f"Failed to parse YAML front matter: {e}")

        return {}, markdown_content.strip()

    def _parse_front_matter(self, front_matter_dict: Dict[str, Any], text: str) -> Any:
        """Parse front matter dictionary into dataclass instance."""
        if not self.front_matter_class:
            return front_matter_dict

        field_info = {f.name: f.type for f in fields(self.front_matter_class)}
        kwargs = {}

        for field_name, field_type in field_info.items():
            # Special handling for natural_text in PageResponse
            if field_name == "natural_text" and self.front_matter_class == PageResponse:
                kwargs[field_name] = text if text else None
                continue

            if field_name not in front_matter_dict:
                raise ValueError(f"Missing required field '{field_name}' in front matter")

            value = front_matter_dict[field_name]

            if field_type is int and isinstance(value, str):
                kwargs[field_name] = int(value)
            elif field_type is bool and isinstance(value, str):
                kwargs[field_name] = value.lower() == "true"
            elif self._is_optional_str(field_type):
                if isinstance(value, bool):
                    kwargs[field_name] = None
                elif isinstance(value, str):
                    kwargs[field_name] = value if value else None
                else:
                    kwargs[field_name] = None if not value else value
            else:
                kwargs[field_name] = value

        return self.front_matter_class(**kwargs)

    def parse(self, model_output: str) -> Any:
        """
        Parse full model output into a PageResponse (or dict).
        
        Args:
            model_output: Raw text from olmOCR model
            
        Returns:
            PageResponse dataclass with front matter metadata + natural_text
        """
        front_matter, text = self._extract_front_matter_and_text(model_output)
        return self._parse_front_matter(front_matter, text)

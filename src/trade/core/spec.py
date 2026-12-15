"""DocSpec: everything one trade-document endpoint needs. Each doctype package registers exactly one."""
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional, Tuple, Type

from pydantic import BaseModel

from src import config

# (raw_text, zoom_text) -> (model or None, metadata with extraction_method / llm / fallback_reason)
Extractor = Callable[[str, str], Tuple[Optional[BaseModel], dict]]
Validator = Callable[[BaseModel], list]


@dataclass(frozen=True)
class DocSpec:
    doc_type: str                       # e.g. "BILL_OF_LADING" (response "docType")
    path: str                           # e.g. "/trade/bill-of-lading"
    summary: str                        # OpenAPI summary
    model: Type[BaseModel]
    system_prompt: str
    title_markers: Tuple[str, ...]      # upper-case title phrases, used only for the mismatch warning
    validators: Tuple[Validator, ...] = ()
    max_tokens: int = field(default_factory=lambda: config.TRADE_LLM_MAX_TOKENS)
    per_page: bool = False              # True: each page is its own document (invoices); data becomes a list
    with_header_zoom: bool = False      # also OCR a zoomed header crop of every page
    extractor: Optional[Extractor] = None  # replaces the default FPT LLM extraction
    required_paths: Tuple[str, ...] = ()   # required fields of a model without tf() metadata (VAT: Invoice)


REGISTRY: Dict[str, DocSpec] = {}


def register(spec: DocSpec) -> DocSpec:
    if spec.doc_type in REGISTRY and REGISTRY[spec.doc_type] is not spec:
        raise ValueError(f"duplicate doc_type {spec.doc_type}")
    REGISTRY[spec.doc_type] = spec
    return spec

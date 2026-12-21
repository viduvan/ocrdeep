"""Shared trade-document pipeline: OCR -> extraction (FPT LLM or spec.extractor) -> validation -> response body."""
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, ValidationError

from src import config
from src.clients import fpt
from src.clients.fpt import parse_json_response, pop_last_status
from src.services.ocr import LLM_POOL, run_vision_ocr
from src.services.result_log import log_result
from src.trade.core.schema_meta import missing_required
from src.trade.core.spec import REGISTRY, DocSpec

logger = logging.getLogger(__name__)

TITLE_WINDOW = 1500


def llm_extract(spec: DocSpec, text: str, zoom_text: str = "") -> Tuple[Optional[BaseModel], Dict[str, Any]]:
    """Default extraction: one FPT call with spec.system_prompt, parsed into spec.model."""
    tag = f"[{spec.doc_type}]"
    user = f"Extract the {spec.doc_type.replace('_', ' ').lower()} data from this OCR text:\n\n{text}"
    if zoom_text and zoom_text.strip():
        user += f"\n\n--- ADDITIONAL HEADER DETAIL (ZOOMED-IN) ---\n{zoom_text}"
    raw = fpt.chat(system_prompt=spec.system_prompt, user_content=user, max_tokens=spec.max_tokens, tag=tag)
    meta: Dict[str, Any] = {"extraction_method": "llm", "llm": pop_last_status()}
    if raw is None:
        return None, _failed(meta, meta["llm"].get("llm_status", "unknown"))
    data = parse_json_response(raw, tag=tag)
    if not isinstance(data, dict):
        return None, _failed(meta, "json_parse_failed")
    try:
        return spec.model.model_validate(data), meta
    except ValidationError as e:
        logger.warning(f"{tag} schema validation failed: {e}")
        return None, _failed(meta, "pydantic_invalid")


def _failed(meta: Dict[str, Any], reason: str) -> Dict[str, Any]:
    meta.update(extraction_method="failed", fallback_reason=reason)
    return meta


def _first_title_position(head: str, spec: DocSpec) -> Optional[int]:
    hits = [m.start() for marker in spec.title_markers
            for m in [re.search(rf"(?<!\w){re.escape(marker)}(?!\w)", head)] if m]
    return min(hits) if hits else None


def doc_type_warning(raw_text: str, spec: DocSpec) -> Optional[str]:
    """Warn when the title area names another registered document type (FE picked the wrong endpoint).

    The type whose title appears first wins, so a bill of exchange quoting "BILL OF LADING" in its tenor
    is still recognised as a bill of exchange. Markers match whole words only ("FORM D" != "FORM DATED").
    """
    head = raw_text[:TITLE_WINDOW].upper()
    positions = {s.doc_type: p for s in REGISTRY.values() if (p := _first_title_position(head, s)) is not None}
    own = _first_title_position(head, spec)
    if own is not None:
        positions[spec.doc_type] = own
    if not positions:
        return None
    first = min(positions, key=lambda t: (positions[t], t != spec.doc_type))
    if first == spec.doc_type:
        return None
    return f"DOC_TYPE_MISMATCH: expected {spec.doc_type}, title looks like {first}"


def _validate(spec: DocSpec, obj: Optional[BaseModel]) -> Dict[str, List[str]]:
    if obj is None:
        return {"missingRequired": [], "warnings": []}
    warnings: List[str] = []
    for check in spec.validators:
        try:
            warnings += check(obj)
        except Exception as e:  # a broken validator must not fail the request
            logger.warning(f"[{spec.doc_type}] validator {getattr(check, '__name__', check)} failed: {e}")
    return {"missingRequired": missing_required(obj, spec.required_paths), "warnings": warnings}


def _extract(spec: DocSpec, text: str, zoom: str) -> Tuple[Optional[BaseModel], Dict[str, Any]]:
    if spec.extractor is not None:
        return spec.extractor(text, zoom)
    return llm_extract(spec, text, zoom)


def extract_document(file_path: str, filename: str, spec: DocSpec, ocr_mode: str, pages: Optional[str],
                     per_file_timeout: int) -> Dict[str, Any]:
    t0 = time.perf_counter()
    ocr = run_vision_ocr(file_path, ocr_mode=ocr_mode, pages=pages, timeout_seconds=per_file_timeout,
                         allow_text_layer=config.USE_PDF_TEXT_LAYER_TRADE, with_header_zoom=spec.with_header_zoom,
                         max_tokens=config.TRADE_OCR_MAX_TOKENS)
    t_ocr = time.perf_counter() - t0
    raw_text = ocr.get("raw_text", "")
    indices = ocr.get("page_indices", [0])
    texts = ocr.get("page_texts", [raw_text])
    zooms = ocr.get("zoom_texts", {})
    page_count = ocr.get("page_count", 1)

    if spec.per_page and page_count > 1:
        units = [(t.strip(), zooms.get(i, "")) for i, t in zip(indices, texts) if t.strip()]
        results = [job.result() for job in [LLM_POOL.submit(_extract, spec, t, z) for t, z in units]]
    else:
        if len(texts) > 1:
            text = "\n\n".join(f"--- PAGE {i + 1} ---\n{t.strip()}" for i, t in zip(indices, texts))
        else:
            text = raw_text
        results = [_extract(spec, text, zooms.get(indices[0] if indices else 0, ""))]

    mismatch = doc_type_warning(raw_text, spec)
    validations = []
    for obj, _ in results:
        v = _validate(spec, obj)
        if mismatch:
            v["warnings"].append(mismatch)
        validations.append(v)
    metas = [meta for _, meta in results]

    body: Dict[str, Any] = {
        "filename": filename,
        "docType": spec.doc_type,
        "duration_sec": ocr.get("duration_sec"),
        "ocr_mode": ocr_mode,
        "page_count": page_count,
        "raw_text": raw_text,
        "text_sources": ocr.get("page_sources", []),
    }
    if spec.per_page and len(results) > 1:
        body.update(data=[obj for obj, _ in results], validation=validations, extraction_metadata=metas)
    else:
        meta = metas[0] if metas else {"extraction_method": "failed", "fallback_reason": "empty_ocr"}
        body.update(data=results[0][0] if results else None,
                    validation=validations[0] if validations else {"missingRequired": [], "warnings": []},
                    extraction_method=meta.get("extraction_method"), fallback_reason=meta.get("fallback_reason"),
                    llm=meta.get("llm", {}))
    t_total = time.perf_counter() - t0
    body["timings"] = {"ocr_sec": round(t_ocr, 3), "llm_sec": round(t_total - t_ocr, 3), "total_sec": round(t_total, 3)}
    if ocr.get("error"):
        body["error"] = ocr["error"]
    if ocr.get("timed_out"):
        body["warning"] = f"OCR timeout - partial results (limit: {per_file_timeout}s)"
    log_result(f"trade/{spec.doc_type}", filename, body["text_sources"], metas, body["timings"])
    return body

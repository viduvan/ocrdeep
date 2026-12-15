"""Invoice pipeline: OCR -> FPT LLM extraction -> regex fallback."""
import logging
import time
from typing import Any, Dict, Optional, Tuple

from src import config
from src.clients.fpt import pop_last_status
from src.extractors.invoice_validator import InvoiceValidator
from src.extractors.llm_extractor import extract_invoice_llm
from src.parsers.block_invoice_parser import parse_invoice_block_based
from src.parsers.block_invoice_zoomtext_parser import parse_zoom_header
from src.parsers.invoice_parser import normalize_invoice_output
from src.schemas.invoice import Invoice
from src.services.ocr import LLM_POOL, run_vision_ocr
from src.services.result_log import log_result
from src.utils.date_utils import parse_vn_date
from src.utils.text_to_number import text_to_number_vn

logger = logging.getLogger(__name__)


def _finalize(data: Dict[str, Any], tag: str) -> Dict[str, Any]:
    """Normalise the date and recover totalAmount from the amount in words."""
    if isinstance(data.get("invoiceDate"), str):
        data["invoiceDate"] = parse_vn_date(data["invoiceDate"])
    if not data.get("totalAmount") and data.get("invoiceTotalInWord"):
        try:
            value = text_to_number_vn(data["invoiceTotalInWord"])
            if value > 0:
                data["totalAmount"] = value
                logger.info(f"[{tag}] Recovered totalAmount from words: {value}")
        except Exception:
            pass
    return data


def _regex_extract(raw_text: str, zoom_text: str) -> Invoice:
    invoice = parse_invoice_block_based(raw_text)
    if not invoice.itemList and not invoice.sellerName and not invoice.buyerName:
        invoice = Invoice(**normalize_invoice_output(raw_text))
    if zoom_text and zoom_text.strip():
        parse_zoom_header(zoom_text.splitlines(), invoice)
    return Invoice(**_finalize(invoice.model_dump(), "FALLBACK"))


def finalize_invoice_data(data: Dict[str, Any], tag: str) -> Dict[str, Any]:
    """Public form of _finalize (date normalisation, total from amount in words) for the /trade invoice APIs."""
    return _finalize(data, tag)


def regex_extract(raw_text: str, zoom_text: str = "") -> Invoice:
    """Regex-only invoice extraction (the /ocr-invoice fallback), reused by /trade/commercial-invoice."""
    return _regex_extract(raw_text, zoom_text)


def process_invoice_page(raw_text: str, zoom_text: str = "", page_label: str = "single",
                         system_prompt: Optional[str] = None) -> Tuple[Invoice, Dict[str, Any]]:
    """Extract one page with the LLM; fall back to the regex parser on any failure.

    metadata: extraction_method (llm | regex_fallback), validation, llm status,
    and fallback_reason when the regex parser was used. system_prompt overrides the default invoice prompt.
    """
    metadata: Dict[str, Any] = {"extraction_method": "llm", "validation": {}}
    llm_result = extract_invoice_llm(raw_text, zoom_text, system_prompt=system_prompt)
    metadata["llm"] = pop_last_status()

    if llm_result is not None:
        logger.info(f"[LLM] Extraction OK — {page_label}")
        validator = InvoiceValidator()
        llm_result = validator.validate(llm_result, raw_text, zoom_text)
        metadata["validation"] = validator.get_summary(llm_result)
        _finalize(llm_result, "LLM")
        llm_result.pop("_flags", None)
        llm_result.pop("_confidence", None)
        try:
            return Invoice(**llm_result), metadata
        except Exception as e:
            fallback_reason = "pydantic_invalid"
            logger.warning(f"[LLM] Pydantic validation failed, falling back to regex — {page_label}: {e}")
    else:
        fallback_reason = metadata["llm"].get("llm_status", "unknown")
        logger.warning(f"[LLM] Extraction failed ({fallback_reason}) — falling back to regex — {page_label}")

    metadata["extraction_method"] = "regex_fallback"
    metadata["fallback_reason"] = fallback_reason
    logger.info(f"[FALLBACK] Using regex parser — {page_label}")
    return _regex_extract(raw_text, zoom_text), metadata


def handle_invoice_file(
    file_path: str,
    filename: str,
    ocr_mode: str,
    pages: Optional[str],
    per_file_timeout: int,
    label_prefix: str = "single",
) -> Dict[str, Any]:
    """OCR a file and extract every selected page; returns the API response body."""
    t0 = time.perf_counter()
    ocr = run_vision_ocr(
        file_path,
        ocr_mode=ocr_mode,
        pages=pages,
        timeout_seconds=per_file_timeout,
        allow_text_layer=config.USE_PDF_TEXT_LAYER_INVOICE,
        with_header_zoom=True,
    )
    t_ocr = time.perf_counter() - t0

    raw_text = ocr["raw_text"]
    page_count = ocr.get("page_count", 1)
    page_indices = ocr.get("page_indices", [0])
    page_texts = ocr.get("page_texts", [raw_text])
    zoom_texts = ocr.get("zoom_texts", {})
    sources = ocr.get("page_sources", [])

    if page_count > 1:
        jobs = [
            LLM_POOL.submit(process_invoice_page, text.strip(), zoom_texts.get(idx, ""),
                            page_label=f"{label_prefix}/{filename}/page_{idx + 1}")
            for idx, text in zip(page_indices, page_texts) if text.strip()
        ]
        results = [job.result() for job in jobs]
        metas = [meta for _, meta in results]
        body: Dict[str, Any] = {
            "filename": filename,
            "duration_sec": ocr["duration_sec"],
            "ocr_mode": ocr_mode,
            "page_count": page_count,
            "raw_text": raw_text,
            "extraction_metadata": metas,
            "data": [invoice for invoice, _ in results],
            "text_sources": sources,
        }
    else:
        zoom_text = zoom_texts.get(page_indices[0] if page_indices else 0, "")
        invoice, meta = process_invoice_page(raw_text, zoom_text, page_label=f"{label_prefix}/{filename}")
        metas = [meta]
        body = {
            "filename": filename,
            "duration_sec": ocr["duration_sec"],
            "ocr_mode": ocr_mode,
            "extraction_method": meta["extraction_method"],
            "validation": meta.get("validation", {}),
            "raw_text": raw_text,
            "zoom_text": zoom_text,
            "data": invoice,
            "text_sources": sources,
        }

    t_total = time.perf_counter() - t0
    body["timings"] = {"ocr_sec": round(t_ocr, 3), "llm_sec": round(t_total - t_ocr, 3), "total_sec": round(t_total, 3)}
    if page_count <= 1:
        body["fallback_reason"] = metas[0].get("fallback_reason")
        body["llm"] = metas[0].get("llm", {})
    log_result("invoice", filename, sources, metas, body["timings"])
    if ocr.get("timed_out"):
        body["warning"] = f"OCR timeout - partial results (limit: {per_file_timeout}s)"
    return body

"""Page-level OCR: PDF text layer when usable, otherwise olmOCR via vLLM.

All VLM calls go through one bounded pool so concurrent requests reach vLLM
together and are batched on the GPU.
"""
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

from src import config
from src.clients.vllm import OCRTimeoutError, ocr_image
from src.utils import documents
from src.utils.pdf_text import extract_page_text
from src.utils.table_guard import TableGuard

logger = logging.getLogger(__name__)

# Tasks in these pools never submit to another pool, so they cannot deadlock.
OCR_POOL = ThreadPoolExecutor(max_workers=config.OCR_MAX_PARALLEL, thread_name_prefix="vllm")
LLM_POOL = ThreadPoolExecutor(max_workers=config.LLM_MAX_PARALLEL, thread_name_prefix="llm")


def parse_page_selection(pages: Optional[str], total: int) -> List[int]:
    """'1,3' / '1-3' / 'all' / None -> sorted 0-based indices (all pages if empty or invalid)."""
    if pages is None or pages.strip() == "" or pages.lower() == "all":
        return list(range(total))
    indices = []
    for part in pages.split(","):
        part = part.strip()
        try:
            if "-" in part:
                start, end = part.split("-")
                indices.extend(range(max(1, int(start.strip())) - 1, min(total, int(end.strip()))))
            else:
                p = int(part)
                if 1 <= p <= total:
                    indices.append(p - 1)
        except ValueError:
            pass
    return sorted(set(indices)) or list(range(total))


def ocr_bytes(image_bytes: bytes, timeout_seconds: int, max_tokens: Optional[int] = None) -> str:
    return ocr_image(image_bytes, timeout_seconds=timeout_seconds, max_tokens=max_tokens).strip()


def _ocr_page(path: str, page_idx: int, is_pdf: bool, ocr_mode: str, timeout: int,
              max_tokens: Optional[int] = None) -> Dict[str, Any]:
    image_bytes = documents.extract_pdf_page_bytes(path, page_idx) if is_pdf else documents.get_image_bytes(path)
    guard = TableGuard(max_rows=150, max_consecutive_empty_rows=4) if ocr_mode == "markdown" else None
    timed_out = triggered = False
    try:
        text = ocr_image(image_bytes, timeout_seconds=timeout, max_tokens=max_tokens)
        if guard and text:
            text, triggered = guard.process(text)
    except OCRTimeoutError as e:
        timed_out = True
        text = f"\n<!-- OCR_TIMEOUT: {e} -->\n"
    return {
        "text": (text or "").strip(),
        "timed_out": timed_out,
        "triggered": triggered,
        "row_count": guard.row_count if guard else 0,
        "empty_row_streak": guard.empty_row_streak if guard else 0,
    }


def ocr_header(path: str, page_idx: int, ratio: float = documents.INVOICE_HEADER_RATIO) -> str:
    """Zoom pass on the top of a page; '' on any failure."""
    crop = documents.crop_page_top(path, page_idx, ratio)
    if not crop:
        return ""
    try:
        text = ocr_bytes(crop, config.ZOOM_OCR_TIMEOUT_SECONDS, config.ZOOM_MAX_TOKENS)
        if text:
            logger.info(f"Zoom-in text p{page_idx + 1}: {text[:100]}...")
        return text
    except Exception as e:
        logger.warning(f"Zoom-in OCR failed for page {page_idx + 1}: {e}")
        return ""


def run_vision_ocr(
    file_path: str,
    *,
    ocr_mode: str,
    pages: Optional[str] = None,
    timeout_seconds: Optional[int] = None,
    allow_text_layer: bool = False,
    with_header_zoom: bool = False,
    max_tokens: Optional[int] = None,
) -> Dict[str, Any]:
    """OCR the selected pages (text layer or VLM) with all VLM calls in parallel."""
    if documents.is_word(file_path):
        file_path = documents.convert_docx_to_pdf(file_path)

    is_pdf = documents.is_pdf(file_path)
    total = documents.get_pdf_page_count(file_path) if is_pdf else 1
    if total == 0:
        return {"raw_text": "", "duration_sec": 0, "ocr_mode": ocr_mode, "error": "Failed to read PDF"}

    page_indices = parse_page_selection(pages, total)
    page_count = len(page_indices)
    if timeout_seconds is not None:
        timeout = timeout_seconds
    elif page_count > 1:
        timeout = config.MULTIPAGE_OCR_TIMEOUT_SECONDS
    else:
        timeout = config.OCR_TIMEOUT_SECONDS

    start = time.perf_counter()
    texts: Dict[int, str] = {}
    sources: Dict[int, str] = {}
    page_jobs, zoom_jobs = {}, {}
    for idx in page_indices:
        if is_pdf and allow_text_layer:
            text, reason = extract_page_text(file_path, idx, min_chars=config.PDF_TEXT_MIN_CHARS)
            if text is not None:
                texts[idx], sources[idx] = text, "text_layer"
                continue
            logger.info(f"[PDF_TEXT] page {idx + 1} -> VLM ({reason})")
        sources[idx] = "vlm"
        page_jobs[idx] = OCR_POOL.submit(_ocr_page, file_path, idx, is_pdf, ocr_mode, timeout, max_tokens)
        if with_header_zoom:
            zoom_jobs[idx] = OCR_POOL.submit(ocr_header, file_path, idx)

    guard = {"timed_out": False, "triggered": False, "row_count": 0, "empty_row_streak": 0}
    for idx, job in page_jobs.items():
        res = job.result()
        texts[idx] = res["text"]
        guard["timed_out"] |= res["timed_out"]
        guard["triggered"] |= res["triggered"]
        guard["row_count"] = max(guard["row_count"], res["row_count"])
        guard["empty_row_streak"] = max(guard["empty_row_streak"], res["empty_row_streak"])
    zoom_texts = {idx: job.result() for idx, job in zoom_jobs.items()}
    elapsed = time.perf_counter() - start

    ordered = [texts.get(i, "") for i in page_indices]
    if page_count > 1:
        parts = [f"--- PAGE {i + 1} ---\n{t}" for i, t in zip(page_indices, ordered)]
    else:
        parts = ordered
    logger.info(f"[TIMING] ocr pages={page_count} sources={[sources[i] for i in page_indices]} "
                f"zoom={len(zoom_jobs)} wall={elapsed:.2f}s")

    return {
        "raw_text": "\n\n".join(parts).strip(),
        "duration_sec": round(elapsed, 3),
        "ocr_mode": ocr_mode,
        "page_count": page_count,
        "page_indices": page_indices,
        "page_texts": ordered,
        "page_sources": [sources[i] for i in page_indices],
        "zoom_texts": zoom_texts,
        "timed_out": guard["timed_out"],
        "table_guard": {k: guard[k] for k in ("triggered", "row_count", "empty_row_streak")},
    }

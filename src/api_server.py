# src/api_server.py
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.openapi.utils import get_openapi
from pydantic import BaseModel, Field
from typing import Dict, Any, List, Optional
from pathlib import Path
import uuid
import time
import re
import os
import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor

from starlette.concurrency import run_in_threadpool

from src import file_handler, config
from src.logging_setup import setup_logging
from src.extractors.fpt_limiter import pop_last_status

setup_logging()
from src.vllm_service import stream_ocr_response, OCRTimeoutError
from src.utils.table_guard import TableGuard
from src.utils.pdf_text import extract_page_text
from src.utils.date_utils import parse_vn_date
from src.schemas.invoice import Invoice
from src.schemas.invoice_item import InvoiceItem
from src.parsers.invoice_parser import normalize_invoice_output
from src.parsers.block_invoice_parser import parse_invoice_block_based, parse_header
from src.parsers.block_invoice_zoomtext_parser import parse_zoom_header, parse_zoom_right_header
from src.extractors.llm_extractor import extract_invoice_llm
from src.extractors.invoice_validator import InvoiceValidator

logger = logging.getLogger(__name__)


def _try_right_crop_zoom(invoice: Invoice, filepath: str, page_idx: int,
                          model_name: str) -> str:
    """
    Second zoom pass: crop right side of header to extract invoiceID
    when it overlaps with large title text on the left.
    Returns the right-crop OCR text (or empty string).
    """
    # Skip if invoiceID is already set (any value)
    if invoice.invoiceID:
        print(f"Right-crop skipped: invoiceID already set to '{invoice.invoiceID}'")
        return ""
    print(f"Right-crop triggered: invoiceID is null")
    
    right_bytes = file_handler.get_header_right_crop_bytes(filepath, page_idx)
    if not right_bytes:
        return ""
    
    try:
        zoom_prompt = config.PROMPTS.get("header_only", "Extract header info.")
        right_chunks = []
        for chunk in stream_ocr_response(
            model_name=config.VLLM_MODEL,
            prompt=zoom_prompt,
            image_bytes=right_bytes,
            options=config.INFERENCE_PARAMS,
            timeout_seconds=config.ZOOM_OCR_TIMEOUT_SECONDS,
        ):
            if chunk:
                right_chunks.append(chunk)
        
        right_text = "".join(right_chunks).strip()
        if right_text:
            print(f"Right-crop Zoom Text: {right_text[:100]}...")
            right_lines = right_text.splitlines()
            parse_zoom_right_header(right_lines, invoice)
        return right_text
    except Exception as e:
        print(f"Right-crop Zoom OCR failed: {e}")
        return ""



# ── LLM-first, Regex-fallback invoice processing ─────────────────────────────

def _process_invoice_page(
    raw_text: str,
    zoom_text: str = "",
    page_label: str = "single",
) -> tuple:
    """
    Process a single invoice page: LLM-first, regex-fallback.
    
    Args:
        raw_text: Full OCR text for this page
        zoom_text: Header zoom OCR text (if available)
        page_label: Label for logging (e.g., "single", "page_1", "batch_file_3")
    
    Returns:
        (Invoice, metadata_dict) where metadata contains:
        - extraction_method: "llm" or "regex_fallback"
        - validation: flags + confidence from InvoiceValidator (LLM only)
    """
    metadata = {"extraction_method": "llm", "validation": {}}
    
    # ── Step 1: Try LLM extraction ──
    llm_result = extract_invoice_llm(raw_text, zoom_text)
    llm_info = pop_last_status()  # llm_status, llm_latency_sec, throttle_wait_sec, tokens
    metadata["llm"] = llm_info
    fallback_reason = None
    
    if llm_result is not None:
        # LLM succeeded — validate and post-process
        logger.info(f"[LLM] Extraction OK — {page_label}")
        
        # Validate LLM output
        validator = InvoiceValidator()
        llm_result = validator.validate(llm_result, raw_text, zoom_text)
        summary = validator.get_summary(llm_result)
        metadata["validation"] = summary
        
        # Date conversion
        if isinstance(llm_result.get("invoiceDate"), str):
            llm_result["invoiceDate"] = parse_vn_date(llm_result["invoiceDate"])
        
        # Fallback totalAmount from words
        if not llm_result.get("totalAmount") and llm_result.get("invoiceTotalInWord"):
            from src.utils.text_to_number import text_to_number_vn
            try:
                val = text_to_number_vn(llm_result["invoiceTotalInWord"])
                if val > 0:
                    llm_result["totalAmount"] = val
                    logger.info(f"[LLM] Recovered totalAmount from words: {val}")
            except Exception:
                pass
        
        # Clean internal validator fields before Pydantic
        llm_result.pop("_flags", None)
        llm_result.pop("_confidence", None)
        
        try:
            invoice = Invoice(**llm_result)
            return invoice, metadata
        except Exception as e:
            fallback_reason = "pydantic_invalid"
            logger.warning(f"[LLM] Pydantic validation failed, falling back to regex — {page_label}: {e}")
    else:
        fallback_reason = llm_info.get("llm_status", "unknown")
        logger.warning(f"[LLM] Extraction failed ({fallback_reason}) — falling back to regex — {page_label}")
    
    # ── Step 2: Fallback to Regex Parser ──
    metadata["extraction_method"] = "regex_fallback"
    metadata["fallback_reason"] = fallback_reason
    logger.info(f"[FALLBACK] Using regex parser — {page_label}")
    
    invoice = parse_invoice_block_based(raw_text)
    
    # Secondary fallback if block parser is empty
    if not invoice.itemList and not invoice.sellerName and not invoice.buyerName:
        invoice_data = normalize_invoice_output(raw_text)
        invoice = Invoice(**invoice_data)
    
    # Apply zoom text via regex zoom parser
    if zoom_text and zoom_text.strip():
        zoom_lines = zoom_text.splitlines()
        parse_zoom_header(zoom_lines, invoice)
    
    # Date fix
    invoice_dict = invoice.model_dump()
    if isinstance(invoice_dict.get("invoiceDate"), str):
        invoice_dict["invoiceDate"] = parse_vn_date(invoice_dict["invoiceDate"])
    
    # Fallback totalAmount from words
    if not invoice_dict.get("totalAmount") and invoice_dict.get("invoiceTotalInWord"):
        from src.utils.text_to_number import text_to_number_vn
        try:
            val = text_to_number_vn(invoice_dict["invoiceTotalInWord"])
            if val > 0:
                invoice_dict["totalAmount"] = val
                logger.info(f"[FALLBACK] Recovered totalAmount from words: {val}")
        except Exception:
            pass
    
    invoice = Invoice(**invoice_dict)
    return invoice, metadata



# FASTAPI APP

app = FastAPI(
    title="Local Vision OCR API",
    description="FastAPI wrapper for local Vision OCR",
    version="1.0.0",
)


@app.get("/health", summary="Health check endpoint")
async def health_check():
    return {"status": "healthy"}



# OCR CORE (VISION OCR)

# Shared worker pools.
# - _OCR_POOL caps concurrent requests to vLLM (vLLM batches them on the GPU).
# - _LLM_POOL caps concurrent calls to the FPT extraction LLM.
# Endpoint handlers run in Starlette's threadpool and only submit to these
# pools (tasks in these pools never submit to another pool -> no deadlock).
_OCR_POOL = ThreadPoolExecutor(max_workers=config.OCR_MAX_PARALLEL, thread_name_prefix="vllm")
_LLM_POOL = ThreadPoolExecutor(max_workers=config.LLM_MAX_PARALLEL, thread_name_prefix="llm")


def _vlm_ocr_page(file_path: str, page_idx: int, is_pdf: bool, prompt: str,
                  ocr_mode: str, page_timeout: int) -> Dict[str, Any]:
    """OCR one page with the VLM. Returns text + table-guard / timeout info."""
    if is_pdf:
        image_bytes = file_handler.extract_pdf_page_bytes(file_path, page_idx)
    else:
        image_bytes = file_handler.get_image_bytes(file_path)

    table_guard = None
    if ocr_mode == "markdown":
        table_guard = TableGuard(max_rows=150, max_consecutive_empty_rows=4)

    chunks: List[str] = []
    timed_out = False
    triggered = False
    start = time.perf_counter()
    try:
        for chunk in stream_ocr_response(
            model_name=config.VLLM_MODEL,
            prompt=prompt,
            image_bytes=image_bytes,
            options=config.INFERENCE_PARAMS,
            timeout_seconds=page_timeout,
        ):
            if not chunk:
                continue
            if table_guard:
                chunk, force_close = table_guard.process(chunk)
                if force_close:
                    triggered = True
                    chunks.append(chunk)
                    break
            chunks.append(chunk)
    except OCRTimeoutError as e:
        # Hard timeout hit - return partial result
        timed_out = True
        chunks.append(f"\n<!-- OCR_TIMEOUT: {e} -->\n")

    return {
        "text": "".join(chunks).strip(),
        "duration": time.perf_counter() - start,
        "timed_out": timed_out,
        "triggered": triggered,
        "row_count": table_guard.row_count if table_guard else 0,
        "empty_row_streak": table_guard.empty_row_streak if table_guard else 0,
    }


def _zoom_header_ocr(file_path: str, page_idx: int) -> str:
    """Header-crop zoom OCR pass. Returns '' on any failure."""
    header_bytes = file_handler.get_header_crop_bytes_page(file_path, page_idx)
    if not header_bytes:
        return ""
    try:
        chunks = []
        for chunk in stream_ocr_response(
            model_name=config.VLLM_MODEL,
            prompt=config.PROMPTS.get("header_only", "Extract header info."),
            image_bytes=header_bytes,
            options={**config.INFERENCE_PARAMS, "max_tokens": config.ZOOM_MAX_TOKENS},
            timeout_seconds=config.ZOOM_OCR_TIMEOUT_SECONDS,
        ):
            if chunk:
                chunks.append(chunk)
        text = "".join(chunks).strip()
        if text:
            logger.info(f"Zoom-in Text p{page_idx + 1} (first 100): {text[:100]}...")
        return text
    except Exception as e:
        logger.warning(f"Zoom-in OCR failed for page {page_idx + 1}: {e}")
        return ""


def run_vision_ocr(
    file_path: str,
    *,
    model_name: str,
    ocr_mode: str,
    pages: str = None,  # Optional: "1,3" or "1-3" or "all" or None (=all)
    timeout_seconds: int = None,  # Per-file timeout override (None = use config defaults)
    allow_text_layer: bool = False,  # Use embedded PDF text when it is good enough
    with_header_zoom: bool = False,  # Also run header-crop zoom OCR (VLM pages only)
) -> Dict[str, Any]:
    """
    OCR the selected pages of a file.

    Per page: embedded PDF text layer (if allowed and valid) else VLM OCR.
    All VLM calls (pages + header zooms) are sent to vLLM in parallel.
    """
    prompt = config.PROMPTS.get(ocr_mode, config.PROMPTS["plain"])
    
    # Auto-convert Word files to PDF
    if file_handler.is_word(file_path):
        file_path = file_handler.convert_docx_to_pdf(file_path)
    
    is_pdf = file_handler.is_pdf(file_path)
    # Determine total pages in PDF
    if is_pdf:
        total_page_count = file_handler.get_pdf_page_count(file_path)
        if total_page_count == 0:
            return {"raw_text": "", "duration_sec": 0, "ocr_mode": ocr_mode, "error": "Failed to read PDF"}
    else:
        total_page_count = 1  # Images are single-page
    
    # Parse page selection
    if pages is None or pages.lower() == "all" or pages.strip() == "":
        # Process all pages
        page_indices = list(range(total_page_count))
    else:
        # Parse page selection string (1-indexed input, convert to 0-indexed)
        page_indices = []
        for part in pages.split(","):
            part = part.strip()
            if "-" in part:
                # Range: "1-3" means pages 1,2,3
                try:
                    start, end = part.split("-")
                    start = max(1, int(start.strip()))
                    end = min(total_page_count, int(end.strip()))
                    page_indices.extend(range(start - 1, end))  # 0-indexed
                except ValueError:
                    pass
            else:
                # Single page: "2" means page 2
                try:
                    p = int(part)
                    if 1 <= p <= total_page_count:
                        page_indices.append(p - 1)  # 0-indexed
                except ValueError:
                    pass
        # Remove duplicates and sort
        page_indices = sorted(set(page_indices))
    
    if not page_indices:
        page_indices = list(range(total_page_count))  # Fallback to all
    
    page_count = len(page_indices)

    # Use per-page timeout: prefer passed parameter, fallback to config
    if timeout_seconds is not None:
        page_timeout = timeout_seconds
    elif page_count > 1:
        page_timeout = config.MULTIPAGE_OCR_TIMEOUT_SECONDS
    else:
        page_timeout = config.OCR_TIMEOUT_SECONDS

    start_time = time.perf_counter()
    page_texts: Dict[int, str] = {}
    page_sources: Dict[int, str] = {}
    page_futures = {}
    zoom_futures = {}

    for page_idx in page_indices:
        if is_pdf and allow_text_layer:
            text, reason = extract_page_text(file_path, page_idx, min_chars=config.PDF_TEXT_MIN_CHARS)
            if text is not None:
                page_texts[page_idx] = text
                page_sources[page_idx] = "text_layer"
                continue
            logger.info(f"[PDF_TEXT] page {page_idx + 1} -> VLM ({reason})")

        page_sources[page_idx] = "vlm"
        page_futures[page_idx] = _OCR_POOL.submit(
            _vlm_ocr_page, file_path, page_idx, is_pdf, prompt, ocr_mode, page_timeout)
        if with_header_zoom:
            zoom_futures[page_idx] = _OCR_POOL.submit(_zoom_header_ocr, file_path, page_idx)

    timed_out = False
    triggered = False
    row_count = 0
    empty_row_streak = 0
    for page_idx, fut in page_futures.items():
        res = fut.result()  # re-raises vLLM errors like the sequential version
        page_texts[page_idx] = res["text"]
        timed_out = timed_out or res["timed_out"]
        triggered = triggered or res["triggered"]
        row_count = max(row_count, res["row_count"])
        empty_row_streak = max(empty_row_streak, res["empty_row_streak"])

    zoom_texts = {idx: fut.result() for idx, fut in zoom_futures.items()}
    total_duration = time.perf_counter() - start_time

    ordered_texts = [page_texts.get(idx, "") for idx in page_indices]
    if page_count > 1:
        all_raw_texts = [f"--- PAGE {idx + 1} ---\n{t}" for idx, t in zip(page_indices, ordered_texts)]
    else:
        all_raw_texts = ordered_texts

    logger.info(
        f"[TIMING] ocr pages={page_count} sources={[page_sources[i] for i in page_indices]} "
        f"zoom={len(zoom_futures)} wall={total_duration:.2f}s"
    )

    return {
        "raw_text": "\n\n".join(all_raw_texts).strip(),
        "duration_sec": round(total_duration, 3),
        "ocr_mode": ocr_mode,
        "page_count": page_count,
        "page_indices": page_indices,  # 0-indexed list of pages that were processed
        "page_texts": ordered_texts,  # aligned with page_indices
        "page_sources": [page_sources[i] for i in page_indices],  # "text_layer" | "vlm"
        "zoom_texts": zoom_texts,  # {page_idx: header zoom text}, VLM pages only
        "timed_out": timed_out,
        "table_guard": {
            "triggered": triggered,
            "row_count": row_count,
            "empty_row_streak": empty_row_streak,
        },
    }


# RESULT LOGGING
# One line per request, easy to grep:  docker logs ocr-api-model | grep RESULT
#   method=llm                      -> FPT LLM extraction used
#   method=regex_fallback reason=X  -> FPT failed, X = timeout | rate_limit | connection_error |
#                                      server_error | auth_error | no_api_key | empty_response |
#                                      json_parse_failed | pydantic_invalid | error
#   ocr=text_layer|vlm              -> where the text came from (per page)

def _tok(x: Dict[str, Any]) -> str:
    return f"{x.get('prompt_tokens')}->{x.get('completion_tokens')}"


def _log_result(kind: str, filename: str, sources, metas, timings: Dict[str, Any]) -> None:
    methods = [m.get("extraction_method") for m in metas]
    reasons = [m.get("fallback_reason") for m in metas if m.get("fallback_reason")]
    llm = [m.get("llm", {}) for m in metas]
    level = logging.WARNING if reasons else logging.INFO
    logger.log(
        level,
        f"[RESULT] {kind} file={filename!r} ocr={','.join(sources or [])} "
        f"method={','.join(map(str, methods))} reason={','.join(reasons) or '-'} "
        f"llm_status={','.join(str(x.get('llm_status')) for x in llm)} "
        f"llm_sec={','.join(str(x.get('llm_latency_sec')) for x in llm)} "
        f"wait_sec={','.join(str(x.get('throttle_wait_sec')) for x in llm)} "
        f"tokens={','.join(_tok(x) for x in llm)} "
        f"timings={timings}"
    )


# INVOICE PIPELINE (sync, runs in a worker thread)

def _handle_invoice_file(
    file_path: str,
    filename: str,
    ocr_mode: str,
    pages: Optional[str],
    per_file_timeout: int,
    label_prefix: str = "single",
) -> Dict[str, Any]:
    """
    OCR (text layer or VLM + header zoom, in parallel) -> LLM extraction.
    Returns the same response shape as before, plus "text_sources" and "timings".
    """
    t0 = time.perf_counter()
    ocr_result = run_vision_ocr(
        file_path,
        model_name=config.VLLM_MODEL,
        ocr_mode=ocr_mode,
        pages=pages,
        timeout_seconds=per_file_timeout,
        allow_text_layer=config.USE_PDF_TEXT_LAYER_INVOICE,
        with_header_zoom=True,
    )
    t_ocr = time.perf_counter() - t0

    raw_text = ocr_result["raw_text"]
    page_count = ocr_result.get("page_count", 1)
    page_indices = ocr_result.get("page_indices", [0])
    page_texts = ocr_result.get("page_texts", [raw_text])
    zoom_texts = ocr_result.get("zoom_texts", {})

    # ---- MULTI-PAGE: one LLM extraction per page, in parallel ----
    if page_count > 1:
        pairs = [(idx, txt.strip()) for idx, txt in zip(page_indices, page_texts) if txt.strip()]
        futures = [
            _LLM_POOL.submit(
                _process_invoice_page, txt, zoom_texts.get(idx, ""),
                page_label=f"{label_prefix}/{filename}/page_{idx + 1}",
            )
            for idx, txt in pairs
        ]
        results = [f.result() for f in futures]
        t_total = time.perf_counter() - t0
        result_data = {
            "filename": filename,
            "duration_sec": ocr_result["duration_sec"],
            "ocr_mode": ocr_mode,
            "page_count": page_count,
            "raw_text": raw_text,
            "extraction_metadata": [meta for _, meta in results],
            "data": [inv for inv, _ in results],
            "text_sources": ocr_result.get("page_sources", []),
            "timings": {
                "ocr_sec": round(t_ocr, 3),
                "llm_sec": round(t_total - t_ocr, 3),
                "total_sec": round(t_total, 3),
            },
        }
    # ---- SINGLE PAGE ----
    else:
        zoom_page_idx = page_indices[0] if page_indices else 0
        zoom_text = zoom_texts.get(zoom_page_idx, "")
        invoice, extraction_meta = _process_invoice_page(
            raw_text, zoom_text,
            page_label=f"{label_prefix}/{filename}",
        )
        t_total = time.perf_counter() - t0
        result_data = {
            "filename": filename,
            "duration_sec": ocr_result["duration_sec"],
            "ocr_mode": ocr_mode,
            "extraction_method": extraction_meta["extraction_method"],
            "validation": extraction_meta.get("validation", {}),
            "raw_text": raw_text,
            "zoom_text": zoom_text,
            "data": invoice,
            "text_sources": ocr_result.get("page_sources", []),
            "timings": {
                "ocr_sec": round(t_ocr, 3),
                "llm_sec": round(t_total - t_ocr, 3),
                "total_sec": round(t_total, 3),
            },
        }

    if page_count > 1:
        metas = result_data["extraction_metadata"]
    else:
        metas = [extraction_meta]
        result_data["fallback_reason"] = extraction_meta.get("fallback_reason")
        result_data["llm"] = extraction_meta.get("llm", {})
    _log_result("invoice", filename, result_data["text_sources"], metas, result_data["timings"])
    if ocr_result.get("timed_out"):
        result_data["warning"] = f"OCR timeout - partial results (limit: {per_file_timeout}s)"
    return result_data


async def _save_upload(file: UploadFile, temp_dir: Path) -> Path:
    temp_file = temp_dir / file.filename
    content = await file.read()
    await run_in_threadpool(temp_file.write_bytes, content)
    return temp_file


# API ENDPOINT - Single File (Full Logic)

@app.post(
    "/ocr-invoice",
    summary="Vision OCR single invoice file",
)
async def detect_single_invoice_ocr(
    file: UploadFile = File(...),
    ocr_mode: str = Form(config.DEFAULT_OCR_MODE),

    pages: str = Form(None),
    per_file_timeout: int = Form(config.OCR_TIMEOUT_SECONDS),
):
    """
    OCR a single invoice file (PNG, JPG, JPEG, PDF, DOC, DOCX).
    Returns parsed invoice data.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file uploaded")
    
    if not file.filename.lower().endswith(file_handler.SUPPORTED_EXTENSIONS):
        raise HTTPException(status_code=400, detail="Unsupported file type. Use PNG, JPG, JPEG, PDF, DOC, or DOCX.")
    
    session_id = str(uuid.uuid4())
    temp_dir = Path("temp_ocr") / session_id
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_file = await _save_upload(file, temp_dir)

    file_start_time = time.time()
    try:
        # Blocking work runs in a worker thread -> event loop stays free,
        # so concurrent requests reach vLLM together and get batched.
        return await run_in_threadpool(
            _handle_invoice_file, str(temp_file), file.filename,
            ocr_mode, pages, per_file_timeout, "single",
        )
    except Exception as e:
        elapsed = time.time() - file_start_time
        return {
            "filename": file.filename,
            "error": str(e),
            "duration_sec": round(elapsed, 2),
            "data": None
        }




# API ENDPOINT - Multiple Files

@app.post(
    "/ocr-invoices",
    summary="Vision OCR multiple invoice files (batch)",
)
async def detect_invoice_ocr(
    files: List[UploadFile] = File(...),  # Changed to support multiple files
    ocr_mode: str = Form(config.DEFAULT_OCR_MODE),  # chọn model OCR từ config.py

    pages: str = Form(None),  # Optional: "1,3" or "1-3" or "all" or None (=all)
    per_file_timeout: int = Form(config.OCR_TIMEOUT_SECONDS),  # Per-file timeout in seconds
):
    # Validate at least one file uploaded
    if not files or len(files) == 0:
        raise HTTPException(status_code=400, detail="No files uploaded")
    
    # Session ID for all files in this request
    session_id = str(uuid.uuid4())
    temp_dir = Path("temp_ocr") / session_id
    temp_dir.mkdir(parents=True, exist_ok=True)
    
    total_start_time = time.time()

    async def _one(file: UploadFile):
        if not file.filename:
            return None
        if not file.filename.lower().endswith(file_handler.SUPPORTED_EXTENSIONS):
            # Skip unsupported files but continue with others
            return {
                "filename": file.filename,
                "error": "Unsupported file type",
                "data": None
            }
        temp_file = await _save_upload(file, temp_dir)
        file_start_time = time.time()
        try:
            return await run_in_threadpool(
                _handle_invoice_file, str(temp_file), file.filename,
                ocr_mode, pages, per_file_timeout, "batch",
            )
        except Exception as e:
            elapsed = time.time() - file_start_time
            return {
                "filename": file.filename,
                "error": str(e),
                "duration_sec": round(elapsed, 2),
                "data": None
            }

    # Files are processed in parallel (order of results is kept)
    all_results = [r for r in await asyncio.gather(*[_one(f) for f in files]) if r is not None]

    # Return all results after processing all files
    total_duration = time.time() - total_start_time
    return {
        "total_files": len(files),
        "total_duration_sec": round(total_duration, 2),
        "results": all_results
    }



# ============================================
# CCCD OCR ENDPOINT (Căn Cước Công Dân)
# ============================================

@app.post(
    "/ocr-cccd",
    summary="OCR Vietnamese Citizen ID Card (CCCD)",
)
async def ocr_citizen_id(
    files: List[UploadFile] = File(...),  # 1-2 images: front and optionally back
    ocr_mode: str = Form("plain"),
    per_file_timeout: int = Form(config.OCR_TIMEOUT_SECONDS),
):
    """
    OCR Vietnamese Citizen ID Card (Căn Cước Công Dân).
    
    - Upload 1 image (front only) or 2 images (front + back)
    - Returns raw OCR text for each image
    """
    from src.schemas.citizen_id import CitizenID
    
    if not files or len(files) == 0:
        raise HTTPException(status_code=400, detail="No files uploaded")
    
    if len(files) > 2:
        raise HTTPException(status_code=400, detail="Maximum 2 files allowed (front + back)")
    
    session_id = str(uuid.uuid4())
    temp_dir = Path("temp_ocr") / session_id
    temp_dir.mkdir(parents=True, exist_ok=True)
    
    all_raw_texts = []
    total_start_time = time.time()
    
    for idx, file in enumerate(files):
        if not file.filename:
            continue
            
        if not file.filename.lower().endswith((".png", ".jpg", ".jpeg")):
            all_raw_texts.append({
                "side": "front" if idx == 0 else "back",
                "filename": file.filename,
                "error": "Unsupported file type. Use PNG or JPG.",
                "raw_text": None
            })
            continue
        
        temp_file = temp_dir / file.filename
        with open(temp_file, "wb") as f:
            f.write(await file.read())
        
        file_start_time = time.time()
        
        try:
            # Use CCCD-specific prompt if available
            cccd_prompt = config.PROMPTS.get("cccd", config.PROMPTS.get("plain", "Extract all text from this ID card image."))
            
            # Get image bytes
            image_bytes = file_handler.get_image_bytes(str(temp_file))
            
            chunks = []
            for chunk in stream_ocr_response(
                model_name=config.VLLM_MODEL,
                prompt=cccd_prompt,
                image_bytes=image_bytes,
                options=config.INFERENCE_PARAMS,
                timeout_seconds=per_file_timeout,
            ):
                if chunk:
                    chunks.append(chunk)
            
            raw_text = "".join(chunks).strip()
            elapsed = time.time() - file_start_time
            
            all_raw_texts.append({
                "side": "front" if idx == 0 else "back",
                "filename": file.filename,
                "duration_sec": round(elapsed, 2),
                "raw_text": raw_text
            })
            
        except OCRTimeoutError as e:
            elapsed = time.time() - file_start_time
            all_raw_texts.append({
                "side": "front" if idx == 0 else "back",
                "filename": file.filename,
                "error": f"OCR timeout after {round(elapsed, 1)}s",
                "duration_sec": round(elapsed, 2),
                "raw_text": "".join(chunks) if chunks else None
            })
            
        except Exception as e:
            elapsed = time.time() - file_start_time
            all_raw_texts.append({
                "side": "front" if idx == 0 else "back",
                "filename": file.filename,
                "error": str(e),
                "duration_sec": round(elapsed, 2),
                "raw_text": None
            })
    
    total_duration = time.time() - total_start_time
    
    # Phase 2: Parse CCCD data from raw text
    from src.parsers.cccd_parser import parse_cccd
    
    front_text = None
    back_text = None
    
    for result in all_raw_texts:
        if result.get("raw_text"):
            if result.get("side") == "front":
                front_text = result["raw_text"]
            elif result.get("side") == "back":
                back_text = result["raw_text"]
    
    # Parse if we have at least front side
    cccd_data = None
    if front_text:
        try:
            cccd = parse_cccd(front_text, back_text)
            cccd_data = cccd.model_dump()
        except Exception as e:
            cccd_data = {"parse_error": str(e)}
    
    return {
        "total_files": len(files),
        "total_duration_sec": round(total_duration, 2),
        "session_id": session_id,
        "results": all_raw_texts,
        "data": cccd_data,
    }



# ============================================
# CCCD REALTIME OCR ENDPOINT (Base64 Images)
# ============================================

class CCCDRealtimeRequest(BaseModel):
    """Request model for realtime CCCD OCR with base64 images"""
    front_image: str  # Base64 encoded image (required)
    back_image: Optional[str] = None  # Base64 encoded image (optional)
    timeout_seconds: Optional[int] = None

@app.post(
    "/ocr-cccd-realtime",
    summary="OCR Vietnamese Citizen ID Card (CCCD) - Realtime with Base64 images",
)
async def ocr_cccd_realtime(request: CCCDRealtimeRequest):
    """
    OCR Vietnamese Citizen ID Card using base64 encoded images.
    
    - Accepts JSON body with base64 encoded front/back images
    - Faster than file upload for web clients
    - Front image is required, back image is optional
    
    Request body:
    ```json
    {
      "front_image": "base64_encoded_string...",
      "back_image": "base64_encoded_string..." (optional),
      "model_name": "gemma3:4b" (optional),
      "timeout_seconds": 60 (optional)
    }
    ```
    """
    import base64
    from src.parsers.cccd_parser import parse_cccd
    model_name = config.VLLM_MODEL
    timeout = request.timeout_seconds or config.OCR_TIMEOUT_SECONDS
    
    if not request.front_image:
        raise HTTPException(status_code=400, detail="front_image is required")
    
    results = []
    total_start_time = time.time()
    
    # Process front image
    front_text = None
    back_text = None
    
    for side, b64_image in [("front", request.front_image), ("back", request.back_image)]:
        if not b64_image:
            continue
            
        try:
            # Decode base64 image
            # Handle data URL format: "data:image/jpeg;base64,/9j/..."
            if "," in b64_image:
                b64_image = b64_image.split(",", 1)[1]
            
            image_bytes = base64.b64decode(b64_image)
            
            file_start_time = time.time()
            
            # Get prompt
            cccd_prompt = config.PROMPTS.get("cccd", config.PROMPTS.get("plain", "Extract all text from this ID card image."))
            
            # OCR
            chunks = []
            for chunk in stream_ocr_response(
                model_name=config.VLLM_MODEL,
                prompt=cccd_prompt,
                image_bytes=image_bytes,
                options=config.INFERENCE_PARAMS,
                timeout_seconds=timeout,
            ):
                if chunk:
                    chunks.append(chunk)
            
            raw_text = "".join(chunks).strip()
            elapsed = time.time() - file_start_time
            
            if side == "front":
                front_text = raw_text
            else:
                back_text = raw_text
            
            results.append({
                "side": side,
                "duration_sec": round(elapsed, 2),
                "raw_text": raw_text
            })
            
        except base64.binascii.Error as e:
            results.append({
                "side": side,
                "error": f"Invalid base64 encoding: {str(e)}",
                "raw_text": None
            })
            
        except OCRTimeoutError as e:
            elapsed = time.time() - file_start_time
            partial_text = "".join(chunks) if chunks else None
            if side == "front":
                front_text = partial_text
            else:
                back_text = partial_text
            results.append({
                "side": side,
                "error": f"OCR timeout after {round(elapsed, 1)}s",
                "duration_sec": round(elapsed, 2),
                "raw_text": partial_text
            })
            
        except Exception as e:
            results.append({
                "side": side,
                "error": str(e),
                "raw_text": None
            })
    
    total_duration = time.time() - total_start_time
    
    # Parse CCCD
    cccd_data = None
    if front_text:
        try:
            cccd = parse_cccd(front_text, back_text)
            cccd_data = cccd.model_dump()
        except Exception as e:
            cccd_data = {"parse_error": str(e)}
    
    return {
        "total_duration_sec": round(total_duration, 2),
        "results": results,
        "data": cccd_data,
    }




# ============================================
# BILL OF LADING OCR ENDPOINT
# ============================================

@app.post(
    "/ocr-bol",
    summary="OCR Bill of Lading (B/L) document",
)
async def detect_bill_of_lading_ocr(
    file: UploadFile = File(...),
    ocr_mode: str = Form(config.DEFAULT_OCR_MODE),
    pages: str = Form(None),
    per_file_timeout: int = Form(config.OCR_TIMEOUT_SECONDS),
):
    """
    OCR a single Bill of Lading (B/L) document (PNG, JPG, JPEG, PDF, DOC, DOCX).
    Returns parsed B/L data with shipper, consignee, cargo details.
    Uses 45% header crop for zoom-in OCR pass.
    """
    from src.schemas.bill_of_lading import BillOfLading
    from src.parsers.block_bol_parser import parse_bol_block_based
    from src.parsers.block_bol_zoomtext_parser import parse_zoom_bol

    if not file.filename:
        raise HTTPException(status_code=400, detail="No file uploaded")

    if not file.filename.lower().endswith(file_handler.SUPPORTED_EXTENSIONS):
        raise HTTPException(status_code=400, detail="Unsupported file type. Use PNG, JPG, JPEG, PDF, DOC, or DOCX.")

    session_id = str(uuid.uuid4())
    temp_dir = Path("temp_ocr") / session_id
    temp_dir.mkdir(parents=True, exist_ok=True)

    # Save temp file
    temp_file = temp_dir / file.filename
    with open(temp_file, "wb") as f:
        f.write(await file.read())

    file_start_time = time.time()

    try:
        # OCR the full document
        ocr_result = run_vision_ocr(
            str(temp_file),
            model_name=config.VLLM_MODEL,
            ocr_mode=ocr_mode,
            pages=pages,
            timeout_seconds=per_file_timeout,
        )

        raw_text = ocr_result["raw_text"]

        # Parse B/L from raw text
        bol = parse_bol_block_based(raw_text)

        # ---- ZOOM-IN PASS (45% crop) ----
        # Always run zoom-in for B/L since header fields are critical
        missing_fields = []
        if not bol.blNumber:
            missing_fields.append("blNumber")
        if not bol.shipperName:
            missing_fields.append("shipperName")
        if not bol.consigneeName:
            missing_fields.append("consigneeName")
        if not bol.carrier:
            missing_fields.append("carrier")

        if missing_fields:
            print(f"B/L Missing fields {missing_fields} - Triggering 45% Zoom-in Pass...")
            selected_page_indices = ocr_result.get("page_indices", [0])
            zoom_page_idx = selected_page_indices[0] if selected_page_indices else 0

            # Use 45% crop for B/L documents
            bol_crop_bytes = file_handler.get_bol_crop_bytes_page(str(temp_file), zoom_page_idx)
            if bol_crop_bytes:
                zoom_prompt = config.PROMPTS.get("header_only", "Free OCR.")
                zoom_chunks = []
                try:
                    for chunk in stream_ocr_response(
                        model_name=config.VLLM_MODEL,
                        prompt=zoom_prompt,
                        image_bytes=bol_crop_bytes,
                        options=config.INFERENCE_PARAMS,
                        timeout_seconds=config.ZOOM_OCR_TIMEOUT_SECONDS,
                    ):
                        if chunk:
                            zoom_chunks.append(chunk)

                    zoom_text = "".join(zoom_chunks).strip()
                    print(f"B/L Zoom-in Text: {zoom_text[:100]}...")

                    # Parse zoom text
                    zoom_lines = zoom_text.splitlines()
                    parse_zoom_bol(zoom_lines, bol)

                    # Append zoom text for debugging
                    if zoom_text:
                        raw_text += f"\n\n--- ZOOM TEXT ---\n{zoom_text}"

                except Exception as e:
                    print(f"B/L Zoom-in OCR failed: {e}")
                    raw_text += f"\n\n--- ZOOM ERROR ---\n{e}"

        # Build result
        result_data = {
            "filename": file.filename,
            "duration_sec": ocr_result["duration_sec"],
            "ocr_mode": ocr_mode,
            "raw_text": raw_text,
            "data": bol,
        }
        if ocr_result.get("timed_out"):
            result_data["warning"] = f"OCR timeout - partial results (limit: {per_file_timeout}s)"
        return result_data

    except Exception as e:
        elapsed = time.time() - file_start_time
        return {
            "filename": file.filename,
            "error": str(e),
            "duration_sec": round(elapsed, 2),
            "data": None
        }



# ============================================
# DKKD HELPERS — LLM output → FE format transform
# ============================================

def _parse_vn_address(addr: str) -> dict:
    """
    Parse a Vietnamese address string into structured components.
    Returns { country, province, provinceCode, district, ward, street }.
    Best-effort — complex addresses may not fully parse.
    """
    if not addr or not addr.strip():
        return None

    result = {"country": "Việt Nam", "province": None, "provinceCode": None,
              "district": None, "ward": None, "street": None}

    import re
    addr = addr.strip().rstrip(",").strip()

    # Remove trailing ", Việt Nam"
    addr = re.sub(r',?\s*Việt\s*Nam\s*$', '', addr, flags=re.IGNORECASE).strip()

    # Extract province/city (Thành phố / Tỉnh — usually last segment)
    province_m = re.search(
        r'(?:,\s*)?(?:Thành phố|Tỉnh|TP\.?)\s+(.+?)$', addr, re.IGNORECASE
    )
    if province_m:
        result["province"] = province_m.group(1).strip()
        addr = addr[:province_m.start()].rstrip(",").strip()

    # Extract district (Quận / Huyện / Thị xã)
    district_m = re.search(
        r'(?:,\s*)?(?:Quận|Huyện|Thị xã|TX\.?)\s+(.+?)$', addr, re.IGNORECASE
    )
    if district_m:
        result["district"] = district_m.group(1).strip()
        addr = addr[:district_m.start()].rstrip(",").strip()

    # Extract ward (Phường / Xã / Thị trấn)
    ward_m = re.search(
        r'(?:,\s*)?(?:Phường|Xã|Thị trấn|TT\.?)\s+(.+?)$', addr, re.IGNORECASE
    )
    if ward_m:
        result["ward"] = ward_m.group(1).strip()
        addr = addr[:ward_m.start()].rstrip(",").strip()

    # Remaining = street address
    if addr.strip():
        result["street"] = addr.strip()

    return result


def _transform_llm_to_fe_format(llm_data: dict) -> dict:
    """
    Transform flat LLM extraction output into FE-compatible schema format.

    Key transformations:
    1. thanhVienGopVon: array → { Tables: [{ TableJson: {...} }] }
    2. diaChi → chiTietDiaChi (structured address breakdown)
    3. nguoiDaiDienPhapLuat.noiDkHktt → chiTietNoiDkHktt
    4. nguoiDaiDienPhapLuat.diaChiTt → chiTietDiaChiTt
    """
    data = dict(llm_data)  # shallow copy

    # ── 1. thanhVienGopVon: flat array → Tables wrapper ──
    tvgv = data.get("thanhVienGopVon")
    if isinstance(tvgv, list):
        # LLM returns array → wrap into FE format
        tables = [{"TableJson": item if isinstance(item, dict) else {}} for item in tvgv]
        data["thanhVienGopVon"] = {"Tables": tables if tables else [{"TableJson": {}}]}
    elif tvgv is None:
        data["thanhVienGopVon"] = {"Tables": [{"TableJson": {}}]}

    # ── 2. chiTietDiaChi: parse from diaChi ──
    if not data.get("chiTietDiaChi") and data.get("diaChi"):
        parsed = _parse_vn_address(data["diaChi"])
        if parsed:
            data["chiTietDiaChi"] = parsed

    # ── 3. nguoiDaiDienPhapLuat: add structured addresses ──
    reps = data.get("nguoiDaiDienPhapLuat", [])
    if isinstance(reps, list):
        for rep in reps:
            if not isinstance(rep, dict):
                continue
            # chiTietNoiDkHktt from noiDkHktt
            if not rep.get("chiTietNoiDkHktt") and rep.get("noiDkHktt"):
                parsed = _parse_vn_address(rep["noiDkHktt"])
                if parsed:
                    rep["chiTietNoiDkHktt"] = parsed
            # chiTietDiaChiTt from diaChiTt
            if not rep.get("chiTietDiaChiTt") and rep.get("diaChiTt"):
                parsed = _parse_vn_address(rep["diaChiTt"])
                if parsed:
                    rep["chiTietDiaChiTt"] = parsed

    # ── 4. Post-process: split concatenated fields ──
    # Vietnamese ĐKKD documents often put multiple fields on the same line:
    #   "Sinh ngày: 10/06/1973    Dân tộc: Kinh    Quốc tịch: Việt Nam"
    # LLM grabs everything after the label → need to split.

    import re

    # ── 4a. dienThoai: split out fax ──
    phone = data.get("dienThoai") or ""
    if phone and re.search(r'Fax\s*:', phone, re.IGNORECASE):
        parts = re.split(r'\s+Fax\s*:\s*', phone, maxsplit=1, flags=re.IGNORECASE)
        data["dienThoai"] = parts[0].strip().rstrip(",;") if parts[0].strip() else None
        if len(parts) > 1 and not data.get("fax"):
            fax_val = parts[1].strip().rstrip(",;")
            # Also split out website if embedded
            web_m = re.split(r'\s+(?:Website|Web)\s*:\s*', fax_val, maxsplit=1, flags=re.IGNORECASE)
            data["fax"] = web_m[0].strip() if web_m[0].strip() else None
            if len(web_m) > 1 and not data.get("website"):
                data["website"] = web_m[1].strip() or None

    # ── 4b. dienThoai: also split out website if no fax ──
    phone2 = data.get("dienThoai") or ""
    if phone2 and re.search(r'Website\s*:', phone2, re.IGNORECASE):
        parts = re.split(r'\s+(?:Website|Web)\s*:\s*', phone2, maxsplit=1, flags=re.IGNORECASE)
        data["dienThoai"] = parts[0].strip().rstrip(",;") if parts[0].strip() else None
        if len(parts) > 1 and not data.get("website"):
            data["website"] = parts[1].strip() or None
    # ── 4c. email: split out website ──
    email_val = data.get("email") or ""
    if email_val and re.search(r'Website\s*:', email_val, re.IGNORECASE):
        parts = re.split(r'\s+(?:Website|Web)\s*:\s*', email_val, maxsplit=1, flags=re.IGNORECASE)
        data["email"] = parts[0].strip().rstrip(",;") if parts[0].strip() else None
        if len(parts) > 1 and not data.get("website"):
            data["website"] = parts[1].strip() or None

    # ── 4d. nguoiDaiDienPhapLuat: split concatenated fields ──
    reps2 = data.get("nguoiDaiDienPhapLuat", [])
    if isinstance(reps2, list):
        for rep in reps2:
            if not isinstance(rep, dict):
                continue

            # hoVaTen: "DƯƠNG DŨNG TRIỆU                Giới tính: Nam"
            ht = rep.get("hoVaTen") or ""
            if ht and re.search(r'Giới\s*tính\s*:', ht, re.IGNORECASE):
                parts = re.split(r'\s+Giới\s*tính\s*:\s*', ht, maxsplit=1, flags=re.IGNORECASE)
                rep["hoVaTen"] = parts[0].strip() if parts[0].strip() else None
                if len(parts) > 1 and not rep.get("gioiTinh"):
                    rep["gioiTinh"] = parts[1].strip() or None

            # ngaySinh: "10/06/1973    Dân tộc: Kinh    Quốc tịch: Việt Nam"
            ns = rep.get("ngaySinh") or ""
            if ns and re.search(r'(?:Dân tộc|Quốc tịch)', ns, re.IGNORECASE):
                # Extract date (first dd/MM/yyyy pattern)
                date_m = re.match(r'(\d{1,2}/\d{1,2}/\d{4})', ns)
                if date_m:
                    rep["ngaySinh"] = date_m.group(1)
                # Extract danToc
                dt_m = re.search(r'Dân\s*tộc\s*:\s*(\S+)', ns, re.IGNORECASE)
                if dt_m and not rep.get("danToc"):
                    rep["danToc"] = dt_m.group(1).strip()
                # Extract quocTich
                qt_m = re.search(r'Quốc\s*tịch\s*:\s*(.+?)(?:\s{2,}|$)', ns, re.IGNORECASE)
                if qt_m and not rep.get("quocTich"):
                    rep["quocTich"] = qt_m.group(1).strip()

            # ngayCap: "07/06/2007    Nơi cấp: Công an Thành phố Hà Nội"
            nc = rep.get("ngayCap") or ""
            if nc and re.search(r'Nơi cấp', nc, re.IGNORECASE):
                date_m = re.match(r'(\d{1,2}/\d{1,2}/\d{4})', nc)
                if date_m:
                    rep["ngayCap"] = date_m.group(1)
                nc_m = re.search(r'Nơi\s*cấp\s*:\s*(.+?)$', nc, re.IGNORECASE)
                if nc_m and not rep.get("noiCap"):
                    rep["noiCap"] = nc_m.group(1).strip()

            # soGiayTo: may be embedded in loaiGiayTo
            # "Chứng minh nhân dân    Số giấy tờ: 011674617"
            lg = rep.get("loaiGiayTo") or ""
            if lg and re.search(r'Số\s*(?:giấy\s*tờ|CMND|CCCD)', lg, re.IGNORECASE):
                parts = re.split(r'\s+Số\s*(?:giấy\s*tờ|CMND|CCCD)\s*:?\s*', lg, maxsplit=1, flags=re.IGNORECASE)
                rep["loaiGiayTo"] = parts[0].strip() if parts[0].strip() else None
                if len(parts) > 1 and not rep.get("soGiayTo"):
                    rep["soGiayTo"] = parts[1].strip() or None

            # Also try extracting loaiGiayTo from a combined line:
            # "Loại giấy tờ pháp lý của cá nhân: Chứng minh nhân dân    Số giấy tờ pháp lý: 011674617"
            if not rep.get("loaiGiayTo") and not rep.get("soGiayTo"):
                # Check if soGiayTo has the combined line
                sg = rep.get("soGiayTo") or ""
                # Sometimes LLM puts it nowhere — we can't fix that without raw text

    return data


def _postprocess_biz_data(biz_data: dict, raw_text: str) -> None:
    """
    Post-process biz_data dict AFTER model_dump().
    Guaranteed to modify the final output dict directly.
    
    Handles:
    1. Auto-fill maSoThueHkd
    2. loaiHinhDoanhNghiep from raw_text header
    3. diaChi from raw_text section 2
    4. dienThoai/fax/email/website same-line splitting
    5. nguoiDaiDienPhapLuat field splitting (hoVaTen, ngaySinh, ngayCap, loaiGiayTo)
    6. chiTietDiaChi, chiTietNoiDkHktt, chiTietDiaChiTt address parsing
    """
    import re

    logger.info("[DKKD-POSTPROCESS] ▶ ENTERED _postprocess_biz_data")
    logger.info(f"[DKKD-POSTPROCESS] dienThoai BEFORE = {biz_data.get('dienThoai')!r}")
    logger.info(f"[DKKD-POSTPROCESS] hoVaTen BEFORE = {(biz_data.get('nguoiDaiDienPhapLuat', [{}])[0] if biz_data.get('nguoiDaiDienPhapLuat') else {}).get('hoVaTen')!r}")

    # ── 1. Auto-fill maSoThueHkd ──
    if not biz_data.get("maSoThueHkd") and biz_data.get("maSoDoanhNghiep"):
        biz_data["maSoThueHkd"] = biz_data["maSoDoanhNghiep"]

    # ── 2. loaiHinhDoanhNghiep from raw_text header ──
    if not biz_data.get("loaiHinhDoanhNghiep") and raw_text:
        header_m = re.search(
            r'GIẤY\s+CHỨNG\s+NHẬN\s+ĐĂNG\s+KÝ\s+DOANH\s+NGHIỆP\s*\n\s*(.+?)(?:\n|$)',
            raw_text, re.IGNORECASE
        )
        if header_m:
            type_text = header_m.group(1).strip()
            if re.search(r'(?:CÔNG TY|DOANH NGHIỆP)', type_text, re.IGNORECASE):
                biz_data["loaiHinhDoanhNghiep"] = type_text.lower()

    # ── 3. diaChi from raw_text section 2 ──
    if raw_text:
        addr_m = re.search(
            r'(?:2\.?\s*)?Địa chỉ trụ sở chính\s*\n\s*(.+?)(?:\n|$)',
            raw_text, re.IGNORECASE
        )
        if addr_m:
            section2_addr = addr_m.group(1).strip()
            current_addr = biz_data.get("diaChi") or ""
            if section2_addr and section2_addr != current_addr:
                if re.search(r'(?:Phường|Quận|Thành phố|Tỉnh|Huyện)', section2_addr):
                    biz_data["diaChi"] = section2_addr

    # ── 4a. dienThoai: split out fax ──
    phone = biz_data.get("dienThoai") or ""
    if phone and re.search(r'Fax\s*:', phone, re.IGNORECASE):
        parts = re.split(r'\s+Fax\s*:\s*', phone, maxsplit=1, flags=re.IGNORECASE)
        biz_data["dienThoai"] = parts[0].strip().rstrip(",;") if parts[0].strip() else None
        if len(parts) > 1 and not biz_data.get("fax"):
            fax_val = parts[1].strip().rstrip(",;")
            # Also split out website if embedded in fax line
            web_parts = re.split(r'\s+(?:Website|Web)\s*:\s*', fax_val, maxsplit=1, flags=re.IGNORECASE)
            biz_data["fax"] = web_parts[0].strip() if web_parts[0].strip() else None
            if len(web_parts) > 1 and not biz_data.get("website"):
                biz_data["website"] = web_parts[1].strip() or None

    # ── 4b. dienThoai: split out website (if no fax) ──
    phone2 = biz_data.get("dienThoai") or ""
    if phone2 and re.search(r'Website\s*:', phone2, re.IGNORECASE):
        parts = re.split(r'\s+(?:Website|Web)\s*:\s*', phone2, maxsplit=1, flags=re.IGNORECASE)
        biz_data["dienThoai"] = parts[0].strip().rstrip(",;") if parts[0].strip() else None
        if len(parts) > 1 and not biz_data.get("website"):
            biz_data["website"] = parts[1].strip() or None

    # ── 4c. email: split out website ──
    email_val = biz_data.get("email") or ""
    if email_val and re.search(r'Website\s*:', email_val, re.IGNORECASE):
        parts = re.split(r'\s+(?:Website|Web)\s*:\s*', email_val, maxsplit=1, flags=re.IGNORECASE)
        biz_data["email"] = parts[0].strip().rstrip(",;") if parts[0].strip() else None
        if len(parts) > 1 and not biz_data.get("website"):
            biz_data["website"] = parts[1].strip() or None

    # ── 4d. website: fallback from raw_text ──
    if not biz_data.get("website") and raw_text:
        web_m = re.search(r'Website\s*:\s*(\S+)', raw_text, re.IGNORECASE)
        if web_m:
            biz_data["website"] = web_m.group(1).strip()

    # ── 5. chiTietDiaChi: parse from diaChi ──
    if not biz_data.get("chiTietDiaChi") and biz_data.get("diaChi"):
        parsed = _parse_vn_address(biz_data["diaChi"])
        if parsed:
            biz_data["chiTietDiaChi"] = parsed

    # ── 6. nguoiDaiDienPhapLuat: split concatenated fields + address parsing ──
    reps = biz_data.get("nguoiDaiDienPhapLuat", [])
    if isinstance(reps, list):
        for rep in reps:
            if not isinstance(rep, dict):
                continue

            # 6a. hoVaTen + gioiTinh on same line
            ht = rep.get("hoVaTen") or ""
            if ht and re.search(r'Giới\s*tính\s*:', ht, re.IGNORECASE):
                parts = re.split(r'\s{2,}Giới\s*tính\s*:\s*', ht, maxsplit=1, flags=re.IGNORECASE)
                rep["hoVaTen"] = parts[0].strip() if parts[0].strip() else None
                if len(parts) > 1 and not rep.get("gioiTinh"):
                    rep["gioiTinh"] = parts[1].strip() or None

            # 6b. ngaySinh + danToc + quocTich on same line
            ns = rep.get("ngaySinh") or ""
            if ns and re.search(r'(?:Dân tộc|Quốc tịch)', ns, re.IGNORECASE):
                date_m = re.match(r'(\d{1,2}/\d{1,2}/\d{4})', ns)
                if date_m:
                    rep["ngaySinh"] = date_m.group(1)
                dt_m = re.search(r'Dân\s*tộc\s*:\s*(\S+)', ns, re.IGNORECASE)
                if dt_m and not rep.get("danToc"):
                    rep["danToc"] = dt_m.group(1).strip()
                qt_m = re.search(r'Quốc\s*tịch\s*:\s*(.+?)(?:\s{2,}|$)', ns, re.IGNORECASE)
                if qt_m and not rep.get("quocTich"):
                    rep["quocTich"] = qt_m.group(1).strip()

            # 6c. ngayCap + noiCap on same line
            nc = rep.get("ngayCap") or ""
            if nc and re.search(r'Nơi\s*cấp', nc, re.IGNORECASE):
                date_m = re.match(r'(\d{1,2}/\d{1,2}/\d{4})', nc)
                if date_m:
                    rep["ngayCap"] = date_m.group(1)
                nc_m = re.search(r'Nơi\s*cấp\s*:\s*(.+?)$', nc, re.IGNORECASE)
                if nc_m and not rep.get("noiCap"):
                    rep["noiCap"] = nc_m.group(1).strip()

            # 6d. loaiGiayTo + soGiayTo embedded
            lg = rep.get("loaiGiayTo") or ""
            if lg and re.search(r'Số\s*(?:giấy|CMND|CCCD)', lg, re.IGNORECASE):
                parts = re.split(r'\s+Số\s*(?:giấy\s*(?:tờ|chứng)|CMND|CCCD)\s*[^:]*:\s*', lg, maxsplit=1, flags=re.IGNORECASE)
                rep["loaiGiayTo"] = parts[0].strip() if parts[0].strip() else None
                if len(parts) > 1 and not rep.get("soGiayTo"):
                    rep["soGiayTo"] = parts[1].strip() or None

            # 6e. chiTietNoiDkHktt from noiDkHktt
            if not rep.get("chiTietNoiDkHktt") and rep.get("noiDkHktt"):
                parsed = _parse_vn_address(rep["noiDkHktt"])
                if parsed:
                    rep["chiTietNoiDkHktt"] = parsed

            # 6f. chiTietDiaChiTt from diaChiTt
            if not rep.get("chiTietDiaChiTt") and rep.get("diaChiTt"):
                parsed = _parse_vn_address(rep["diaChiTt"])
                if parsed:
                    rep["chiTietDiaChiTt"] = parsed

    # ── 7. Fallback: extract loaiGiayTo / soGiayTo from raw_text ──
    if raw_text and isinstance(reps, list):
        for rep in reps:
            if not isinstance(rep, dict):
                continue
            # If LLM missed loaiGiayTo entirely, try regex on raw_text
            if not rep.get("loaiGiayTo"):
                lg_m = re.search(
                    r'Loại\s+giấy\s+tờ\s+(?:pháp\s+lý|chứng\s+thực)\s+(?:của\s+)?cá\s+nhân\s*:\s*(.+?)(?:\n|$)',
                    raw_text, re.IGNORECASE
                )
                if lg_m:
                    rep["loaiGiayTo"] = lg_m.group(1).strip()
            if not rep.get("soGiayTo"):
                sg_m = re.search(
                    r'Số\s+giấy\s+(?:tờ\s+pháp\s+lý|chứng\s+thực)\s+(?:của\s+)?cá\s+nhân\s*:\s*(\S+)',
                    raw_text, re.IGNORECASE
                )
                if sg_m:
                    rep["soGiayTo"] = sg_m.group(1).strip()

    logger.info(f"[DKKD-POSTPROCESS] ◀ FINISHED — dienThoai AFTER = {biz_data.get('dienThoai')!r}")
    logger.info(f"[DKKD-POSTPROCESS] ◀ FINISHED — fax AFTER = {biz_data.get('fax')!r}")
    rep0 = (biz_data.get('nguoiDaiDienPhapLuat', [{}]) or [{}])[0] if biz_data.get('nguoiDaiDienPhapLuat') else {}
    logger.info(f"[DKKD-POSTPROCESS] ◀ FINISHED — hoVaTen={rep0.get('hoVaTen')!r} gioiTinh={rep0.get('gioiTinh')!r} ngaySinh={rep0.get('ngaySinh')!r} danToc={rep0.get('danToc')!r}")


# ============================================
# DKKD OCR ENDPOINT (Giấy Đăng Ký Kinh Doanh)
# ============================================

class DKKDResponse(BaseModel):
    """Response envelope for /ocr-dkkd — format thống nhất với FE."""
    status: int = Field(..., description="HTTP-style status code: 200 = success, 500 = error")
    message: str = Field(..., description="Status message")
    data: Optional[Any] = Field(None, description="Structured extraction result — see BusinessRegistration schema")
    rawText: Optional[str] = Field(None, description="Raw OCR text for debugging")

    model_config = {
        "json_schema_extra": {
            "example": {
                "status": 200,
                "message": "Thành công",
                "data": {
                    "maSoDoanhNghiep": "0104128565",
                    "loaiHinhDoanhNghiep": "công ty trách nhiệm hữu hạn",
                    "ngayDangKy": "13/08/2009",
                    "lanDangKy": "21",
                    "ngayThayDoi": "28/03/2019",
                    "tenDoanhNghiep": "CÔNG TY TNHH HỆ THỐNG THÔNG TIN FPT",
                    "tenDoanhNghiepEn": "FPT INFORMATION SYSTEM CORPORATION",
                    "tenDoanhNghiepVietTat": "FIS., CORP",
                    "diaChi": "Tầng 22 tòa nhà Keangnam Landmark72, E6 đường Phạm Hùng, Phường Mễ Trì, Quận Nam Từ Liêm, Thành phố Hà Nội, Việt Nam",
                    "dienThoai": "84-4-35626000",
                    "email": "contact@fis.com.vn",
                    "fax": "84-4-35624850",
                    "website": "www.fis.com.vn",
                    "vonDieuLe": "850000000000",
                    "menhGiaCoPhan": "",
                    "tongSoCoPhan": "",
                    "thanhVienGopVon": {"Tables": [{"TableJson": {}}]},
                    "maSoThueHkd": "0104128565",
                    "nguoiDaiDienPhapLuat": [
                        {
                            "hoVaTen": "DƯƠNG DŨNG TRIỀU",
                            "gioiTinh": "Nam",
                            "chucDanh": "Chủ tịch hội đồng thành viên",
                            "ngaySinh": "10/06/1973",
                            "quocTich": "Việt Nam",
                            "danToc": "Kinh",
                            "loaiGiayTo": "CMND",
                            "soGiayTo": "011674617",
                            "ngayCap": "07/06/2007",
                            "noiCap": "Công an Thành phố Hà Nội",
                            "noiDkHktt": "C9, Tập thể Đại hoc Xây Dựng, Tổ 3, Phường Phương Liệt, Quận Thanh Xuân, Hà Nội",
                            "chiTietNoiDkHktt": {"country": "Việt Nam", "province": "Hà Nội", "provinceCode": "101", "district": "Thanh Xuân", "ward": "Phương Liệt", "street": "C9 Tập Thể Đại Hoc Xây Dựng Tổ 3"},
                            "diaChiTt": "E2301, Golden Westlake, Hoàng Hoa Thám, Phường Ngọc Hà, Quận Ba Đình, Hà Nội",
                            "chiTietDiaChiTt": {"country": "Việt Nam", "province": "Hà Nội", "provinceCode": "101", "district": "Ba Đình", "ward": "Ngọc Hà", "street": "E2301 Golden Westlake Hoàng Hoa Thám"},
                        }
                    ],
                    "chiTietDiaChi": {"country": "Việt Nam", "province": "Hà Nội", "provinceCode": "101", "district": "Từ Liêm", "ward": "Mễ Trì", "street": "Tầng 22 Tòa Nhà Keangnam Landmark72 E6 Đường Phạm Hùng"},
                    "noiCapDkkd": "SKHĐT",
                    "noiCapDkkd2": "",
                }
            }
        }
    }

def _dkkd_process(temp_file: str, filename: str, per_file_timeout: int) -> Dict[str, Any]:
    """Sync ĐKKD pipeline (runs in a worker thread): OCR -> LLM -> regex fallback."""
    from src.extractors.dkkd_extractor import extract_dkkd_llm
    from src.parsers.dkkd_parser import parse_dkkd
    from src.schemas.business_registration import BusinessRegistration

    file_start_time = time.time()

    try:
        # ---- OCR ALL PAGES ----
        ocr_result = run_vision_ocr(
            temp_file,
            model_name=config.VLLM_MODEL,
            ocr_mode="plain",
            pages=None,
            timeout_seconds=per_file_timeout,
            allow_text_layer=config.USE_PDF_TEXT_LAYER_DKKD,
        )

        raw_text = ocr_result["raw_text"]
        page_count = ocr_result.get("page_count", 1)
        duration = ocr_result["duration_sec"]
        timed_out = ocr_result.get("timed_out", False)

        logger.info(
            f"[DKKD] OCR done — file={filename}, pages={page_count}, "
            f"duration={duration}s, chars={len(raw_text)}, "
            f"sources={ocr_result.get('page_sources')}"
        )

        # ---- LLM extraction (primary) ----
        t_llm = time.perf_counter()
        llm_result = extract_dkkd_llm(raw_text, model=None)
        llm_info = pop_last_status()
        fallback_reason = None if llm_result is not None else llm_info.get("llm_status", "unknown")

        if llm_result is not None:
            # Transform flat LLM output → FE schema format
            llm_result = _transform_llm_to_fe_format(llm_result)
            try:
                biz = BusinessRegistration(**llm_result)
            except Exception as e:
                logger.warning(f"[DKKD] Pydantic validation failed for LLM result, falling back: {e}")
                llm_result = None
                fallback_reason = "pydantic_invalid"

        # ---- Regex fallback ----
        if llm_result is None:
            logger.warning(f"[DKKD] LLM failed ({fallback_reason}) — using regex fallback for {filename}")
            biz = parse_dkkd(raw_text)

        _log_result(
            "dkkd", filename, ocr_result.get("page_sources"),
            [{"extraction_method": "llm" if llm_result is not None else "regex_fallback",
              "fallback_reason": fallback_reason, "llm": llm_info}],
            {"ocr_sec": duration, "llm_sec": round(time.perf_counter() - t_llm, 3),
             "total_sec": round(time.time() - file_start_time, 3)},
        )

        # ---- Build response (FE contract: { status, message, data }) ----
        biz_data = biz.model_dump()

        # ════════════════════════════════════════════════════════
        # POST-PROCESS biz_data: fix concatenated fields, fill gaps
        # Runs on final dict AFTER Pydantic serialization
        # ════════════════════════════════════════════════════════
        _postprocess_biz_data(biz_data, raw_text)

        message = "Thành công"
        if timed_out:
            message = f"Thành công (cảnh báo: OCR timeout, limit: {per_file_timeout}s)"

        return {"status": 200, "message": message, "data": biz_data, "rawText": raw_text}

    except Exception as e:
        elapsed = time.time() - file_start_time
        logger.error(f"[DKKD] Unexpected error for {filename}: {e}", exc_info=True)
        return {"status": 500, "message": f"Lỗi xử lý: {str(e)}", "data": None, "rawText": raw_text if 'raw_text' in locals() else None}



@app.post(
    "/ocr-dkkd",
    summary="OCR Giấy đăng ký kinh doanh (Business Registration Certificate)",
    response_model=DKKDResponse,
    responses={
        200: {
            "description": "Successful OCR and extraction",
            "content": {"application/json": {"example": DKKDResponse.model_config["json_schema_extra"]["example"]}},
        },
        400: {"description": "Invalid file type or no file uploaded"},
        500: {"description": "Internal server error during OCR or extraction"},
    },
)
async def detect_dkkd_ocr(
    file: UploadFile = File(..., description="PDF, DOC, or DOCX file of the business registration certificate"),
    per_file_timeout: int = Form(config.OCR_TIMEOUT_SECONDS, description="Max OCR wait time in seconds"),
):
    """
    OCR a Vietnamese Business Registration Certificate (Giấy ĐKKD).

    - Always OCRs ALL pages (typically 2 pages)
    - LLM extraction first (FPT Cloud Qwen3-32B), regex fallback if LLM fails
    - Returns JSON: { "status": 200, "message": "Thành công", "data": { ...fields... } }

    Accepted file types: PDF, DOC, DOCX
    """
    from src.extractors.dkkd_extractor import extract_dkkd_llm
    from src.parsers.dkkd_parser import parse_dkkd
    from src.schemas.business_registration import BusinessRegistration

    if not file.filename:
        raise HTTPException(status_code=400, detail="No file uploaded")

    if not file.filename.lower().endswith((".pdf", ".doc", ".docx")):
        raise HTTPException(
            status_code=400,
            detail="Unsupported file type. Use PDF, DOC, or DOCX.",
        )

    session_id = str(uuid.uuid4())
    temp_dir = Path("temp_ocr") / session_id
    temp_dir.mkdir(parents=True, exist_ok=True)

    temp_file = temp_dir / file.filename
    with open(temp_file, "wb") as f:
        f.write(await file.read())

    return await run_in_threadpool(
        _dkkd_process, str(temp_file), file.filename, per_file_timeout,
    )


# FILE ACCESS (DEBUG)
@app.get("/files/{session_id}/{filename}")
async def get_temp_file(session_id: str, filename: str):
    path = Path("temp_ocr") / session_id / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(str(path))



# STARTUP

@app.on_event("startup")
def on_startup():
    Path("temp_ocr").mkdir(exist_ok=True)



# OPENAPI

def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema

    schema = get_openapi(
        title="Local Vision OCR API",
        version="1.0.0",
        description="FastAPI wrapper for local Vision OCR engine",
        routes=app.routes,
    )
    app.openapi_schema = schema
    return schema


app.openapi = custom_openapi


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("src.api_server:app", host="0.0.0.0", port=8000, reload=False)

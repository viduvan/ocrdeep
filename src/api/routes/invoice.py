import asyncio
import time
from typing import List

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from src import config
from src.api.uploads import new_session, save_upload
from src.services.invoice import handle_invoice_file
from src.utils.documents import SUPPORTED_EXTENSIONS

router = APIRouter()

UNSUPPORTED = "Unsupported file type. Use PNG, JPG, JPEG, PDF, DOC, or DOCX."


def _error(filename: str, error: Exception, start: float) -> dict:
    return {"filename": filename, "error": str(error), "duration_sec": round(time.time() - start, 2), "data": None}


@router.post("/ocr-invoice", summary="Vision OCR single invoice file")
async def detect_single_invoice_ocr(
    file: UploadFile = File(...),
    ocr_mode: str = Form(config.DEFAULT_OCR_MODE),
    pages: str = Form(None),
    per_file_timeout: int = Form(config.OCR_TIMEOUT_SECONDS),
):
    """OCR a single invoice file (PNG, JPG, JPEG, PDF, DOC, DOCX) and return parsed invoice data."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file uploaded")
    if not file.filename.lower().endswith(SUPPORTED_EXTENSIONS):
        raise HTTPException(status_code=400, detail=UNSUPPORTED)

    _, temp_dir = new_session()
    path = await save_upload(file, temp_dir)
    start = time.time()
    try:
        return await run_in_threadpool(
            handle_invoice_file, str(path), file.filename, ocr_mode, pages, per_file_timeout, "single")
    except Exception as e:
        return _error(file.filename, e, start)


@router.post("/ocr-invoices", summary="Vision OCR multiple invoice files (batch)")
async def detect_invoice_ocr(
    files: List[UploadFile] = File(...),
    ocr_mode: str = Form(config.DEFAULT_OCR_MODE),
    pages: str = Form(None),
    per_file_timeout: int = Form(config.OCR_TIMEOUT_SECONDS),
):
    """OCR several invoice files in parallel; results keep the upload order."""
    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded")

    _, temp_dir = new_session()
    start_all = time.time()

    async def one(file: UploadFile):
        if not file.filename:
            return None
        if not file.filename.lower().endswith(SUPPORTED_EXTENSIONS):
            return {"filename": file.filename, "error": "Unsupported file type", "data": None}
        path = await save_upload(file, temp_dir)
        start = time.time()
        try:
            return await run_in_threadpool(
                handle_invoice_file, str(path), file.filename, ocr_mode, pages, per_file_timeout, "batch")
        except Exception as e:
            return _error(file.filename, e, start)

    results = [r for r in await asyncio.gather(*(one(f) for f in files)) if r is not None]
    return {
        "total_files": len(files),
        "total_duration_sec": round(time.time() - start_all, 2),
        "results": results,
    }

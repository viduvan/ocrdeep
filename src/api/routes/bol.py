from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from src import config
from src.api.routes.invoice import UNSUPPORTED
from src.api.uploads import new_session, save_upload
from src.services.bol import handle_bol_file
from src.utils.documents import SUPPORTED_EXTENSIONS

router = APIRouter()


@router.post("/ocr-bol", summary="OCR Bill of Lading (B/L) document")
async def detect_bill_of_lading_ocr(
    file: UploadFile = File(...),
    ocr_mode: str = Form(config.DEFAULT_OCR_MODE),
    pages: str = Form(None),
    per_file_timeout: int = Form(config.OCR_TIMEOUT_SECONDS),
):
    """OCR a Bill of Lading (PNG, JPG, JPEG, PDF, DOC, DOCX): shipper, consignee and cargo details."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file uploaded")
    if not file.filename.lower().endswith(SUPPORTED_EXTENSIONS):
        raise HTTPException(status_code=400, detail=UNSUPPORTED)

    _, temp_dir = new_session()
    path = await save_upload(file, temp_dir)
    return await run_in_threadpool(handle_bol_file, str(path), file.filename, ocr_mode, pages, per_file_timeout)

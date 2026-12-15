from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from src import config
from src.api.schemas import DKKDResponse
from src.api.uploads import new_session, save_upload
from src.services.dkkd import process_dkkd

router = APIRouter()


@router.post(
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
    """OCR a Vietnamese Business Registration Certificate (Giấy ĐKKD).

    - OCRs all pages (PDF text layer when available)
    - FPT LLM extraction first, regex fallback if it fails
    - Returns `{ "status", "message", "data", "rawText" }`
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file uploaded")
    if not file.filename.lower().endswith((".pdf", ".doc", ".docx")):
        raise HTTPException(status_code=400, detail="Unsupported file type. Use PDF, DOC, or DOCX.")

    _, temp_dir = new_session()
    path = await save_upload(file, temp_dir)
    return await run_in_threadpool(process_dkkd, str(path), file.filename, per_file_timeout)

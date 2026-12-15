import time
from typing import List

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from src import config
from src.api.schemas import CCCDRealtimeRequest
from src.api.uploads import new_session, save_upload
from src.services.cccd import ocr_base64_side, ocr_uploaded_side, parse_sides
from src.utils.documents import IMAGE_EXTENSIONS

router = APIRouter()


@router.post("/ocr-cccd", summary="OCR Vietnamese Citizen ID Card (CCCD)")
async def ocr_citizen_id(
    files: List[UploadFile] = File(...),
    ocr_mode: str = Form("plain"),
    per_file_timeout: int = Form(config.OCR_TIMEOUT_SECONDS),
):
    """OCR a citizen ID card: 1 image (front) or 2 images (front + back)."""
    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded")
    if len(files) > 2:
        raise HTTPException(status_code=400, detail="Maximum 2 files allowed (front + back)")

    session_id, temp_dir = new_session()
    start = time.time()
    results = []
    for idx, file in enumerate(files):
        if not file.filename:
            continue
        side = "front" if idx == 0 else "back"
        if not file.filename.lower().endswith(IMAGE_EXTENSIONS):
            results.append({"side": side, "filename": file.filename,
                            "error": "Unsupported file type. Use PNG or JPG.", "raw_text": None})
            continue
        path = await save_upload(file, temp_dir)
        results.append(await run_in_threadpool(ocr_uploaded_side, side, file.filename, str(path), per_file_timeout))
    total = time.time() - start

    return {
        "total_files": len(files),
        "total_duration_sec": round(total, 2),
        "session_id": session_id,
        "results": results,
        "data": await run_in_threadpool(parse_sides, results),
    }


@router.post("/ocr-cccd-realtime", summary="OCR Vietnamese Citizen ID Card (CCCD) - Realtime with Base64 images")
async def ocr_cccd_realtime(request: CCCDRealtimeRequest):
    """OCR a citizen ID card from base64 images (front required, back optional).

    ```json
    {"front_image": "<base64 or data URL>", "back_image": "<optional>", "timeout_seconds": 60}
    ```
    """
    if not request.front_image:
        raise HTTPException(status_code=400, detail="front_image is required")

    timeout = request.timeout_seconds or config.OCR_TIMEOUT_SECONDS
    start = time.time()
    results = []
    for side, image in (("front", request.front_image), ("back", request.back_image)):
        if image:
            results.append(await run_in_threadpool(ocr_base64_side, side, image, timeout))
    total = time.time() - start

    return {
        "total_duration_sec": round(total, 2),
        "results": results,
        "data": await run_in_threadpool(parse_sides, results),
    }

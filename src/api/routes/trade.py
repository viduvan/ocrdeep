"""One POST endpoint per trade document type; FE chooses the type and calls that endpoint."""
import importlib
import pkgutil
import time

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from src import config
from src.api.uploads import new_session, save_upload
from src.trade import doctypes
from src.trade.core.pipeline import extract_document
from src.trade.core.spec import REGISTRY, DocSpec
from src.utils.documents import SUPPORTED_EXTENSIONS

router = APIRouter()

UNSUPPORTED = "Unsupported file type. Use PNG, JPG, JPEG, PDF, DOC, or DOCX."


def add_trade_route(spec: DocSpec) -> None:
    async def endpoint(
        file: UploadFile = File(...),
        ocr_mode: str = Form(config.DEFAULT_OCR_MODE),
        pages: str = Form(None),
        per_file_timeout: int = Form(config.OCR_TIMEOUT_SECONDS),
    ):
        if not file.filename:
            raise HTTPException(status_code=400, detail="No file uploaded")
        if not file.filename.lower().endswith(SUPPORTED_EXTENSIONS):
            raise HTTPException(status_code=400, detail=UNSUPPORTED)
        _, temp_dir = new_session()
        path = await save_upload(file, temp_dir)
        start = time.time()
        try:
            return await run_in_threadpool(
                extract_document, str(path), file.filename, spec, ocr_mode, pages, per_file_timeout)
        except Exception as e:
            return {"filename": file.filename, "docType": spec.doc_type, "error": str(e),
                    "duration_sec": round(time.time() - start, 2), "data": None}

    router.add_api_route(spec.path, endpoint, methods=["POST"], summary=spec.summary,
                         name=f"trade_{spec.doc_type.lower()}", tags=["trade"])


def _load_doctypes() -> None:
    for module in pkgutil.iter_modules(doctypes.__path__):
        importlib.import_module(f"{doctypes.__name__}.{module.name}")
    for spec in sorted(REGISTRY.values(), key=lambda s: s.path):
        add_trade_route(spec)


_load_doctypes()

"""Temporary storage for uploaded files (one folder per request under temp_ocr/)."""
import uuid
from pathlib import Path
from typing import Tuple

from fastapi import UploadFile
from starlette.concurrency import run_in_threadpool

TEMP_ROOT = Path("temp_ocr")


def new_session() -> Tuple[str, Path]:
    session_id = str(uuid.uuid4())
    temp_dir = TEMP_ROOT / session_id
    temp_dir.mkdir(parents=True, exist_ok=True)
    return session_id, temp_dir


async def save_upload(file: UploadFile, temp_dir: Path) -> Path:
    path = temp_dir / file.filename
    content = await file.read()
    await run_in_threadpool(path.write_bytes, content)
    return path

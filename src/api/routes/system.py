from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from src.api.uploads import TEMP_ROOT

router = APIRouter()


@router.get("/health", summary="Health check endpoint")
async def health_check():
    return {"status": "healthy"}


@router.get("/files/{session_id}/{filename}")
async def get_temp_file(session_id: str, filename: str):
    """Download an uploaded file (debugging)."""
    path = TEMP_ROOT / session_id / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(str(path))

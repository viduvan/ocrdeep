"""Citizen ID card (CCCD) OCR: front and optional back image -> CitizenID."""
import base64
import binascii
import time
from typing import Any, Dict, List, Optional

from src.clients.vllm import OCRTimeoutError
from src.parsers.cccd_parser import parse_cccd
from src.services.ocr import ocr_bytes
from src.utils import documents


def parse_sides(results: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Parse the OCR text of the front (required) and back sides."""
    front = next((r["raw_text"] for r in results if r.get("raw_text") and r.get("side") == "front"), None)
    back = next((r["raw_text"] for r in results if r.get("raw_text") and r.get("side") == "back"), None)
    if not front:
        return None
    try:
        return parse_cccd(front, back).model_dump()
    except Exception as e:
        return {"parse_error": str(e)}


def ocr_uploaded_side(side: str, filename: str, path: str, timeout: int) -> Dict[str, Any]:
    start = time.time()
    try:
        text = ocr_bytes(documents.get_image_bytes(path), timeout)
        return {"side": side, "filename": filename, "duration_sec": round(time.time() - start, 2), "raw_text": text}
    except OCRTimeoutError:
        elapsed = time.time() - start
        return {"side": side, "filename": filename, "error": f"OCR timeout after {round(elapsed, 1)}s",
                "duration_sec": round(elapsed, 2), "raw_text": None}
    except Exception as e:
        return {"side": side, "filename": filename, "error": str(e),
                "duration_sec": round(time.time() - start, 2), "raw_text": None}


def ocr_base64_side(side: str, b64_image: str, timeout: int) -> Dict[str, Any]:
    """OCR a base64 image (plain or data-URL form)."""
    start = time.time()
    try:
        if "," in b64_image:
            b64_image = b64_image.split(",", 1)[1]
        image_bytes = base64.b64decode(b64_image)
        start = time.time()
        text = ocr_bytes(image_bytes, timeout)
        return {"side": side, "duration_sec": round(time.time() - start, 2), "raw_text": text}
    except binascii.Error as e:
        return {"side": side, "error": f"Invalid base64 encoding: {str(e)}", "raw_text": None}
    except OCRTimeoutError:
        elapsed = time.time() - start
        return {"side": side, "error": f"OCR timeout after {round(elapsed, 1)}s",
                "duration_sec": round(elapsed, 2), "raw_text": None}
    except Exception as e:
        return {"side": side, "error": str(e), "raw_text": None}

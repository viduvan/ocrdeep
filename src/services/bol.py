"""Bill of Lading pipeline: OCR -> regex parser -> header zoom pass when key fields are missing."""
import logging
import time
from typing import Any, Dict, Optional

from src import config
from src.parsers.block_bol_parser import parse_bol_block_based
from src.parsers.block_bol_zoomtext_parser import parse_zoom_bol
from src.services.ocr import ocr_bytes, run_vision_ocr
from src.utils import documents

logger = logging.getLogger(__name__)

KEY_FIELDS = ("blNumber", "shipperName", "consigneeName", "carrier")


def handle_bol_file(file_path: str, filename: str, ocr_mode: str, pages: Optional[str],
                    per_file_timeout: int) -> Dict[str, Any]:
    start = time.time()
    try:
        ocr = run_vision_ocr(file_path, ocr_mode=ocr_mode, pages=pages, timeout_seconds=per_file_timeout)
        raw_text = ocr["raw_text"]
        bol = parse_bol_block_based(raw_text)

        missing = [f for f in KEY_FIELDS if not getattr(bol, f)]
        if missing:
            logger.info(f"B/L missing fields {missing} - running header zoom pass")
            indices = ocr.get("page_indices", [0])
            crop = documents.crop_page_top(file_path, indices[0] if indices else 0, documents.BOL_HEADER_RATIO)
            if crop:
                try:
                    zoom_text = ocr_bytes(crop, config.ZOOM_OCR_TIMEOUT_SECONDS)
                    parse_zoom_bol(zoom_text.splitlines(), bol)
                    if zoom_text:
                        raw_text += f"\n\n--- ZOOM TEXT ---\n{zoom_text}"
                except Exception as e:
                    logger.warning(f"B/L zoom OCR failed: {e}")
                    raw_text += f"\n\n--- ZOOM ERROR ---\n{e}"

        body = {
            "filename": filename,
            "duration_sec": ocr["duration_sec"],
            "ocr_mode": ocr_mode,
            "raw_text": raw_text,
            "data": bol,
        }
        if ocr.get("timed_out"):
            body["warning"] = f"OCR timeout - partial results (limit: {per_file_timeout}s)"
        return body
    except Exception as e:
        return {"filename": filename, "error": str(e), "duration_sec": round(time.time() - start, 2), "data": None}

"""ĐKKD pipeline: OCR all pages -> FPT LLM -> regex fallback -> FE schema."""
import logging
import time
from typing import Any, Dict, Optional

from src import config
from src.clients.fpt import pop_last_status
from src.extractors.dkkd_extractor import extract_dkkd_llm
from src.parsers.dkkd_parser import parse_dkkd
from src.schemas.business_registration import BusinessRegistration
from src.services.dkkd_postprocess import postprocess_biz_data, transform_llm_to_fe_format
from src.services.ocr import run_vision_ocr
from src.services.result_log import log_result

logger = logging.getLogger(__name__)

SUCCESS_MESSAGE = "Thành công"


def process_dkkd(file_path: str, filename: str, per_file_timeout: int) -> Dict[str, Any]:
    """Return the FE envelope {status, message, data, rawText}."""
    start = time.time()
    raw_text: Optional[str] = None
    try:
        ocr = run_vision_ocr(
            file_path,
            ocr_mode="plain",
            timeout_seconds=per_file_timeout,
            allow_text_layer=config.USE_PDF_TEXT_LAYER_DKKD,
        )
        raw_text = ocr["raw_text"]
        logger.info(f"[DKKD] OCR done — file={filename}, pages={ocr.get('page_count', 1)}, "
                    f"duration={ocr['duration_sec']}s, chars={len(raw_text)}, sources={ocr.get('page_sources')}")

        t_llm = time.perf_counter()
        llm_result = extract_dkkd_llm(raw_text)
        llm_info = pop_last_status()
        fallback_reason = None if llm_result is not None else llm_info.get("llm_status", "unknown")

        if llm_result is not None:
            llm_result = transform_llm_to_fe_format(llm_result)
            try:
                biz = BusinessRegistration(**llm_result)
            except Exception as e:
                logger.warning(f"[DKKD] Pydantic validation failed for LLM result, falling back: {e}")
                llm_result = None
                fallback_reason = "pydantic_invalid"
        if llm_result is None:
            logger.warning(f"[DKKD] LLM failed ({fallback_reason}) — using regex fallback for {filename}")
            biz = parse_dkkd(raw_text)

        log_result(
            "dkkd", filename, ocr.get("page_sources"),
            [{"extraction_method": "llm" if llm_result is not None else "regex_fallback",
              "fallback_reason": fallback_reason, "llm": llm_info}],
            {"ocr_sec": ocr["duration_sec"], "llm_sec": round(time.perf_counter() - t_llm, 3),
             "total_sec": round(time.time() - start, 3)},
        )

        data = biz.model_dump()
        postprocess_biz_data(data, raw_text)
        message = SUCCESS_MESSAGE
        if ocr.get("timed_out", False):
            message = f"{SUCCESS_MESSAGE} (cảnh báo: OCR timeout, limit: {per_file_timeout}s)"
        return {"status": 200, "message": message, "data": data, "rawText": raw_text}

    except Exception as e:
        logger.error(f"[DKKD] Unexpected error for {filename}: {e}", exc_info=True)
        return {"status": 500, "message": f"Lỗi xử lý: {str(e)}", "data": None, "rawText": raw_text}

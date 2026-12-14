# src/vllm_service.py
# olmOCR Vision OCR service (API-only, non-streaming)
#
# Replaces DeepSeek-OCR streaming engine with olmOCR-2-7B-FP8 pipeline.
# Uses olmOCR prompt format + YAML front matter parsing.

import logging
import time
import base64
from openai import OpenAI
from typing import Dict, Any, Optional

from src import config
from src.olmocr.prompts import build_no_anchoring_v4_yaml_prompt, PageResponse
from src.olmocr.front_matter import FrontMatterParser
from src.olmocr.renderpdf import render_pdf_to_base64png, render_image_to_base64png

logger = logging.getLogger(__name__)

# ── vLLM Client Singleton ──────────────────────────────────────────────────────

_vllm_client: OpenAI | None = None


def get_vllm_client() -> OpenAI:
    """
    Lazily create and reuse a single vLLM client.
    Uses OpenAI-compatible API.
    """
    global _vllm_client

    if _vllm_client is None:
        _vllm_client = OpenAI(
            base_url=getattr(config, "VLLM_HOST", "http://127.0.0.1:8000/v1"),
            api_key="EMPTY",
        )

    return _vllm_client


class OCRTimeoutError(Exception):
    """Raised when OCR exceeds the timeout limit."""
    pass


# ── Front Matter Parser ───────────────────────────────────────────────────────

_parser = FrontMatterParser(front_matter_class=PageResponse)


def _parse_olmocr_output(raw_output: str) -> tuple:
    """
    Parse olmOCR model output into (PageResponse metadata, natural_text).
    
    olmOCR returns YAML front matter + markdown:
    ---
    primary_language: vi
    is_rotation_valid: True
    rotation_correction: 0
    is_table: False
    is_diagram: False
    ---
    Extracted text content...
    
    Returns:
        Tuple of (PageResponse or None, natural_text string)
    """
    try:
        page_response = _parser.parse(raw_output)
        natural_text = page_response.natural_text if page_response else raw_output
        return page_response, natural_text or ""
    except Exception as e:
        logger.warning(f"Failed to parse olmOCR front matter: {e}. Using raw output.")
        # Fallback: strip the front matter manually and return raw text
        text = raw_output
        if text.startswith("---\n"):
            end_idx = text.find("\n---", 4)
            if end_idx != -1:
                text = text[end_idx + 4:].strip()
        return None, text


# ── OCR Functions ──────────────────────────────────────────────────────────────

def ocr_pdf_page(
    *,
    file_path: str,
    page_num: int,
    model_name: str | None = None,
    timeout_seconds: int | None = None,
    target_longest_dim: int | None = None,
) -> str:
    """
    OCR a single PDF page using olmOCR model via vLLM.
    
    Args:
        file_path: Path to the PDF file
        page_num: Page number (1-indexed)
        model_name: vLLM model name (defaults to config.VLLM_MODEL)
        timeout_seconds: Max seconds for inference
        target_longest_dim: Image resolution (defaults to config.TARGET_LONGEST_IMAGE_DIM)
        
    Returns:
        Extracted text string from the page
    """
    if model_name is None:
        model_name = config.VLLM_MODEL
    if timeout_seconds is None:
        timeout_seconds = getattr(config, "OCR_TIMEOUT_SECONDS", 90)
    if target_longest_dim is None:
        target_longest_dim = getattr(config, "TARGET_LONGEST_IMAGE_DIM", 2048)

    # Render PDF page to high-res PNG
    image_base64 = render_pdf_to_base64png(
        file_path, page_num, target_longest_image_dim=target_longest_dim
    )

    return _call_vllm_ocr(
        image_base64=image_base64,
        model_name=model_name,
        timeout_seconds=timeout_seconds,
    )


def ocr_image(
    *,
    image_bytes: bytes,
    model_name: str | None = None,
    timeout_seconds: int | None = None,
    target_longest_dim: int | None = None,
    max_tokens: int | None = None,
) -> str:
    """
    OCR a single image (JPEG/PNG bytes) using olmOCR model via vLLM.
    
    Args:
        image_bytes: Raw image bytes
        model_name: vLLM model name
        timeout_seconds: Max seconds for inference
        target_longest_dim: Image resolution
        
    Returns:
        Extracted text string
    """
    if not image_bytes:
        raise ValueError("image_bytes is empty or None")
    if model_name is None:
        model_name = config.VLLM_MODEL
    if timeout_seconds is None:
        timeout_seconds = getattr(config, "OCR_TIMEOUT_SECONDS", 90)
    if target_longest_dim is None:
        target_longest_dim = getattr(config, "TARGET_LONGEST_IMAGE_DIM", 2048)

    image_base64 = render_image_to_base64png(image_bytes, target_longest_dim)

    return _call_vllm_ocr(
        image_base64=image_base64,
        model_name=model_name,
        timeout_seconds=timeout_seconds,
        max_tokens=max_tokens,
    )


def _call_vllm_ocr(
    *,
    image_base64: str,
    model_name: str,
    timeout_seconds: int,
    max_tokens: int | None = None,
) -> str:
    """
    Internal: Call vLLM with olmOCR prompt and parse output.
    Non-streaming — waits for complete response then parses YAML front matter.
    """
    client = get_vllm_client()
    prompt = build_no_anchoring_v4_yaml_prompt()

    inference_params = {
        "temperature": config.INFERENCE_PARAMS.get("temperature", 0.1),
        "max_tokens": max_tokens or config.INFERENCE_PARAMS.get("max_tokens", 2048),
    }

    start_time = time.time()

    try:
        response = client.chat.completions.create(
            model=model_name,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{image_base64}"
                            },
                        },
                    ],
                }
            ],
            stream=False,
            timeout=timeout_seconds,
            **inference_params,
        )

        elapsed = time.time() - start_time

        if elapsed > timeout_seconds:
            raise OCRTimeoutError(
                f"OCR inference took {elapsed:.1f}s (limit: {timeout_seconds}s)"
            )

        raw_output = response.choices[0].message.content
        if not raw_output:
            logger.warning("olmOCR returned empty output")
            return ""

        # Parse YAML front matter and extract natural text
        _page_response, natural_text = _parse_olmocr_output(raw_output)

        logger.debug(
            f"olmOCR: {len(natural_text)} chars in {elapsed:.1f}s "
            f"(tokens: {response.usage.prompt_tokens}→{response.usage.completion_tokens})"
        )

        return natural_text

    except Exception as e:
        if isinstance(e, OCRTimeoutError):
            raise
        raise RuntimeError(f"vLLM inference error: {str(e)}") from e


# ── Backward-compatible wrapper ────────────────────────────────────────────────
# Legacy interface for existing api_server.py code that uses stream_ocr_response

def stream_ocr_response(
    *,
    model_name: str,
    prompt: str,
    image_bytes: bytes,
    options: Dict[str, Any] | None = None,
    timeout_seconds: int | None = None,
):
    """
    Backward-compatible wrapper that matches the old DeepSeek streaming interface.
    Now uses olmOCR non-streaming internally, yields text as single chunk.
    
    This allows existing api_server.py code to work without modification.
    """
    text = ocr_image(
        image_bytes=image_bytes,
        model_name=model_name,
        timeout_seconds=timeout_seconds,
        max_tokens=(options or {}).get("max_tokens"),
    )
    yield text

"""olmOCR inference through the vLLM OpenAI-compatible API."""
import logging
import time
from functools import lru_cache
from typing import Optional

from openai import OpenAI

from src import config
from src.olmocr.front_matter import FrontMatterParser
from src.olmocr.prompts import PageResponse, build_no_anchoring_v4_yaml_prompt
from src.olmocr.renderpdf import render_image_to_base64png

logger = logging.getLogger(__name__)

_parser = FrontMatterParser(front_matter_class=PageResponse)


class OCRTimeoutError(Exception):
    """OCR finished but took longer than the allowed time."""


@lru_cache(maxsize=1)
def get_vllm_client() -> OpenAI:
    return OpenAI(base_url=config.VLLM_HOST, api_key="EMPTY")


def _natural_text(raw_output: str) -> str:
    """Strip the olmOCR YAML front matter and return the page text."""
    try:
        page = _parser.parse(raw_output)
        text = page.natural_text if page else raw_output
        return text or ""
    except Exception as e:
        logger.warning(f"Failed to parse olmOCR front matter: {e}. Using raw output.")
        text = raw_output
        if text.startswith("---\n"):
            end = text.find("\n---", 4)
            if end != -1:
                text = text[end + 4:].strip()
        return text


def ocr_image(
    image_bytes: bytes,
    *,
    timeout_seconds: Optional[int] = None,
    max_tokens: Optional[int] = None,
) -> str:
    """OCR one image (PNG/JPEG bytes) and return its text."""
    if not image_bytes:
        raise ValueError("image_bytes is empty or None")
    timeout_seconds = timeout_seconds or config.OCR_TIMEOUT_SECONDS
    image_b64 = render_image_to_base64png(image_bytes, config.TARGET_LONGEST_IMAGE_DIM)

    start = time.time()
    try:
        response = get_vllm_client().chat.completions.create(
            model=config.VLLM_MODEL,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": build_no_anchoring_v4_yaml_prompt()},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}},
                ],
            }],
            stream=False,
            timeout=timeout_seconds,
            temperature=config.INFERENCE_PARAMS.get("temperature", 0.1),
            max_tokens=max_tokens or config.INFERENCE_PARAMS.get("max_tokens", 2048),
        )
    except Exception as e:
        raise RuntimeError(f"vLLM inference error: {e}") from e

    elapsed = time.time() - start
    if elapsed > timeout_seconds:
        raise OCRTimeoutError(f"OCR inference took {elapsed:.1f}s (limit: {timeout_seconds}s)")

    raw_output = response.choices[0].message.content
    if not raw_output:
        logger.warning("olmOCR returned empty output")
        return ""
    if getattr(response.choices[0], "finish_reason", None) == "length":
        logger.warning(f"olmOCR output truncated at max_tokens={max_tokens or config.INFERENCE_PARAMS.get('max_tokens', 2048)}")
    text = _natural_text(raw_output)
    usage = getattr(response, "usage", None)
    logger.debug(f"olmOCR: {len(text)} chars in {elapsed:.1f}s (tokens: "
                 f"{getattr(usage, 'prompt_tokens', None)}->{getattr(usage, 'completion_tokens', None)})")
    return text

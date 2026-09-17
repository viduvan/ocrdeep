# src/config.py
import sys
import os

APP_VERSION = "v1"

# vLLM inference server
# Can be overridden by environment variables (e.g., in Docker)
VLLM_HOST = os.getenv("VLLM_HOST", "http://127.0.0.1:8000/v1")
VLLM_MODEL = os.getenv("VLLM_MODEL", "allenai/olmOCR-2-7B-1025-FP8")

# olmOCR works best with high-res images (longest dimension in px)
TARGET_LONGEST_IMAGE_DIM = int(os.getenv("TARGET_LONGEST_IMAGE_DIM", "1536"))  #2048

# Inference parameters for olmOCR
INFERENCE_PARAMS = {
    "temperature": 0.0,
    "max_tokens": 2048,  # Đủ cho tài liệu ngắn (ĐKKD, hóa đơn, CCCD)
}

# olmOCR uses its own prompt format (YAML front matter)
# These keys are kept for backward compatibility with api_server.py routing
PROMPTS = {
    "markdown": "olmocr_v4",
    "plain":  "olmocr_v4",
    "header_only": "olmocr_v4",
    "dkkd": "olmocr_v4",
}



DEFAULT_OCR_MODE = "plain" 

# Hard timeout for OCR inference (seconds)
# olmOCR 7B is larger than DeepSeek 3.3B — may need more time
OCR_TIMEOUT_SECONDS = 90

# Separate timeout for Zoom OCR (header crop is smaller, should be faster)
ZOOM_OCR_TIMEOUT_SECONDS = 45

# Per-page timeout for multi-page PDF OCR (each page gets this much time)
MULTIPAGE_OCR_TIMEOUT_SECONDS = 60

# ── FPT Cloud LLM Configuration ─────────────────────────────────────
# Used by src/extractors/llm_extractor.py for invoice data extraction
# Can be overridden by environment variables (e.g., via .env file in Docker)
FPT_API_BASE = os.getenv("FPT_API_BASE", "https://mkp-api.fptcloud.com/v1")
FPT_API_KEY = os.getenv("FPT_API_KEY", "")
FPT_MODEL = os.getenv("FPT_MODEL", "gemma-4-31B-it")
FPT_TIMEOUT = int(os.getenv("FPT_TIMEOUT", "60"))

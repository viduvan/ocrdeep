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

# ── Latency / concurrency ───────────────────────────────────────────
# Use the embedded text layer of digital PDFs instead of VLM OCR
# (falls back to VLM automatically when the text layer is missing/broken).
USE_PDF_TEXT_LAYER_INVOICE = os.getenv("USE_PDF_TEXT_LAYER_INVOICE", "1") == "1"
USE_PDF_TEXT_LAYER_DKKD = os.getenv("USE_PDF_TEXT_LAYER_DKKD", "1") == "1"
PDF_TEXT_MIN_CHARS = int(os.getenv("PDF_TEXT_MIN_CHARS", "150"))

# Max concurrent requests sent to vLLM by this API process (vLLM batches them)
OCR_MAX_PARALLEL = int(os.getenv("OCR_MAX_PARALLEL", "32"))
# Max concurrent calls to the FPT extraction LLM
LLM_MAX_PARALLEL = int(os.getenv("LLM_MAX_PARALLEL", "8"))
# Output cap for the header-zoom OCR pass (header text is short)
ZOOM_MAX_TOKENS = int(os.getenv("ZOOM_MAX_TOKENS", "1024"))

# ── FPT Cloud LLM Configuration ─────────────────────────────────────
# Used by src/extractors/llm_extractor.py for invoice data extraction
# Can be overridden by environment variables (e.g., via .env file in Docker)
FPT_API_BASE = os.getenv("FPT_API_BASE", "https://mkp-api.fptcloud.com/v1")
FPT_API_KEY = os.getenv("FPT_API_KEY", "")
FPT_MODEL = os.getenv("FPT_MODEL", "gemma-4-31B-it")
FPT_TIMEOUT = int(os.getenv("FPT_TIMEOUT", "90"))  # read timeout per attempt (s)
FPT_CONNECT_TIMEOUT = float(os.getenv("FPT_CONNECT_TIMEOUT", "5"))
FPT_MAX_RETRIES = int(os.getenv("FPT_MAX_RETRIES", "1"))  # OpenAI client retries (429/5xx/timeout)
# Client-side guard, a bit under the API key plan (Default: 100k TPM, 50 RPM)
FPT_TPM_LIMIT = int(os.getenv("FPT_TPM_LIMIT", "90000"))
FPT_RPM_LIMIT = int(os.getenv("FPT_RPM_LIMIT", "45"))

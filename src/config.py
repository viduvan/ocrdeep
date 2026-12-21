"""Runtime settings; every value can be overridden by an environment variable."""
import os


def _int(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


def _flag(name: str, default: bool) -> bool:
    return os.getenv(name, "1" if default else "0") == "1"


# vLLM / olmOCR
VLLM_HOST = os.getenv("VLLM_HOST", "http://127.0.0.1:8000/v1")
VLLM_MODEL = os.getenv("VLLM_MODEL", "allenai/olmOCR-2-7B-1025-FP8")
TARGET_LONGEST_IMAGE_DIM = _int("TARGET_LONGEST_IMAGE_DIM", 1536)
INFERENCE_PARAMS = {"temperature": 0.0, "max_tokens": 2048}
DEFAULT_OCR_MODE = "plain"

# Timeouts (seconds)
OCR_TIMEOUT_SECONDS = 90
ZOOM_OCR_TIMEOUT_SECONDS = 45
MULTIPAGE_OCR_TIMEOUT_SECONDS = 60

# PDF text layer (skip the VLM for digital PDFs; falls back automatically)
USE_PDF_TEXT_LAYER_INVOICE = _flag("USE_PDF_TEXT_LAYER_INVOICE", True)
USE_PDF_TEXT_LAYER_DKKD = _flag("USE_PDF_TEXT_LAYER_DKKD", True)
PDF_TEXT_MIN_CHARS = _int("PDF_TEXT_MIN_CHARS", 150)
USE_PDF_TEXT_LAYER_TRADE = _flag("USE_PDF_TEXT_LAYER_TRADE", True)

# Concurrency
OCR_MAX_PARALLEL = _int("OCR_MAX_PARALLEL", 32)  # in-flight requests to vLLM
LLM_MAX_PARALLEL = _int("LLM_MAX_PARALLEL", 8)  # in-flight per-page FPT calls
ZOOM_MAX_TOKENS = _int("ZOOM_MAX_TOKENS", 1024)

# FPT AI Marketplace LLM (field extraction)
FPT_API_BASE = os.getenv("FPT_API_BASE", "https://mkp-api.fptcloud.com/v1")
FPT_API_KEY = os.getenv("FPT_API_KEY", "")
FPT_MODEL = os.getenv("FPT_MODEL", "gemma-4-31B-it")
FPT_TIMEOUT = _int("FPT_TIMEOUT", 90)  # read timeout per attempt
FPT_CONNECT_TIMEOUT = float(os.getenv("FPT_CONNECT_TIMEOUT", "5"))
FPT_MAX_RETRIES = _int("FPT_MAX_RETRIES", 1)
# Client-side guard, a bit under the key's plan (Default: 100k TPM, 50 RPM)
FPT_TPM_LIMIT = _int("FPT_TPM_LIMIT", 90000)
FPT_RPM_LIMIT = _int("FPT_RPM_LIMIT", 45)

# Trade documents (/trade/*)
TRADE_LLM_MAX_TOKENS = _int("TRADE_LLM_MAX_TOKENS", 6144)
# olmOCR output budget for trade pages (default 2048 cut long B/L container tables; model len is 8192)
TRADE_OCR_MAX_TOKENS = _int("TRADE_OCR_MAX_TOKENS", 4096)

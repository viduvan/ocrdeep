# src/logging_setup.py
r"""
App-wide logging: timestamped format, LOG_LEVEL from env, quiet HTTP client
libraries, and no access-log lines for /health (Docker healthcheck noise).

Useful filters:
    docker logs -f ocr-api-model 2>&1 | grep -E "\\[RESULT\]|\[LLM\]|\[DKKD-LLM\]|PDF_TEXT|throttled|ERROR"
"""
import logging
import os


class _SkipHealth(logging.Filter):
    """Drop uvicorn access lines for /health.

    uvicorn.access records carry args = (client, method, path, http_version, status).
    """

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        return not (
            isinstance(args, tuple) and len(args) >= 3 and str(args[2]).startswith("/health")
        )


def setup_logging() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s | %(message)s",
        force=True,
    )
    for noisy in ("httpx", "httpcore", "openai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").addFilter(_SkipHealth())

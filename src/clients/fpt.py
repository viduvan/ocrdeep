"""FPT AI Marketplace chat client.

Adds a client-side TPM/RPM guard (requests wait instead of getting 429),
classifies failures, and records the last call status per thread so the
API layer can label each result.
"""
import json
import logging
import re
import threading
import time
from functools import lru_cache
from typing import Any, Dict, Optional

import httpx
import openai
from openai import OpenAI

from src import config

logger = logging.getLogger(__name__)

# Rough ratio measured on our prompts: 14.4k chars -> 4,848 tokens.
CHARS_PER_TOKEN = 3
DEFAULT_OUTPUT_TOKENS = 800


class TokenBucket:
    """Thread-safe token + request bucket refilled continuously per minute."""

    def __init__(self, tpm: int, rpm: int):
        self.tpm = float(tpm)
        self.rpm = float(rpm)
        self.tokens = float(tpm)
        self.reqs = float(rpm)
        self.ts = time.monotonic()
        self.lock = threading.Lock()

    def _refill(self) -> None:
        now = time.monotonic()
        dt, self.ts = now - self.ts, now
        self.tokens = min(self.tpm, self.tokens + dt * self.tpm / 60.0)
        self.reqs = min(self.rpm, self.reqs + dt * self.rpm / 60.0)

    def acquire(self, est_tokens: int) -> float:
        """Block until the request fits; return seconds waited."""
        need = min(float(est_tokens), self.tpm)
        start = time.monotonic()
        while True:
            with self.lock:
                self._refill()
                if self.tokens >= need and self.reqs >= 1:
                    self.tokens -= need
                    self.reqs -= 1
                    return time.monotonic() - start
            time.sleep(0.2)

    def settle(self, est_tokens: int, actual_tokens: Optional[int]) -> None:
        """Replace the reservation with the real usage once known."""
        if not actual_tokens:
            return
        with self.lock:
            self._refill()
            self.tokens = min(self.tpm, self.tokens + min(est_tokens, self.tpm) - actual_tokens)


BUCKET = TokenBucket(config.FPT_TPM_LIMIT, config.FPT_RPM_LIMIT)


def estimate_tokens(*texts: str, max_output: int = DEFAULT_OUTPUT_TOKENS) -> int:
    return sum(len(t or "") for t in texts) // CHARS_PER_TOKEN + max_output


_local = threading.local()


def update_last_status(**info: Any) -> None:
    status = getattr(_local, "status", None) or {}
    status.update(info)
    _local.status = status


def pop_last_status() -> Dict[str, Any]:
    status = getattr(_local, "status", None) or {"llm_status": "not_called"}
    _local.status = None
    return status


@lru_cache(maxsize=1)
def get_fpt_client() -> OpenAI:
    if not config.FPT_API_KEY:
        raise ValueError("FPT_API_KEY not set. Export it or add to .env file: FPT_API_KEY='your-key'")
    return OpenAI(
        base_url=config.FPT_API_BASE,
        api_key=config.FPT_API_KEY,
        timeout=httpx.Timeout(config.FPT_TIMEOUT, connect=config.FPT_CONNECT_TIMEOUT),
        max_retries=config.FPT_MAX_RETRIES,
    )


def chat(
    *,
    system_prompt: str,
    user_content: str,
    model: Optional[str] = None,
    temperature: float = 0.0,
    max_tokens: int = 4096,
    tag: str = "[LLM]",
) -> Optional[str]:
    """One chat completion. Returns the text or None; always records a status.

    llm_status: ok | empty_response | timeout | rate_limit | connection_error |
                auth_error | no_api_key | server_error | error
    """
    model = model or config.FPT_MODEL
    est = estimate_tokens(system_prompt, user_content)
    waited = BUCKET.acquire(est)
    if waited > 1:
        logger.info(f"{tag} throttled {waited:.1f}s by TPM/RPM guard (est={est} tokens)")

    status: Dict[str, Any] = {"llm_model": model, "throttle_wait_sec": round(waited, 2)}
    _local.status = status
    start = time.time()
    try:
        response = get_fpt_client().chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
            top_p=1,
            stream=False,
        )
        latency = time.time() - start
        usage = getattr(response, "usage", None)
        p_tok = getattr(usage, "prompt_tokens", None)
        c_tok = getattr(usage, "completion_tokens", None)
        BUCKET.settle(est, (p_tok or 0) + (c_tok or 0) or None)
        status.update(llm_latency_sec=round(latency, 2), prompt_tokens=p_tok, completion_tokens=c_tok)

        text = response.choices[0].message.content if response.choices else None
        if not text:
            status["llm_status"] = "empty_response"
            logger.error(f"{tag} Empty response from {model} (latency={latency:.1f}s)")
            return None
        status["llm_status"] = "ok"
        logger.info(f"{tag} FPT call ok — latency={latency:.1f}s, wait={waited:.1f}s, tokens={p_tok}->{c_tok}")
        return text

    except ValueError as e:
        status["llm_status"] = "no_api_key"
        logger.error(f"{tag} API key not configured: {e}")
    except openai.AuthenticationError as e:
        status["llm_status"] = "auth_error"
        logger.error(f"{tag} Auth failed (key expired/invalid) — base_url={config.FPT_API_BASE}: {e}")
    except openai.RateLimitError as e:
        status["llm_status"] = "rate_limit"
        logger.error(f"{tag} Rate limit (429) after retries — model={model}: {e}")
    except openai.APITimeoutError:  # subclass of APIConnectionError, keep first
        status["llm_status"] = "timeout"
        logger.error(f"{tag} Timeout after {time.time() - start:.1f}s "
                     f"(read limit={config.FPT_TIMEOUT}s, retries={config.FPT_MAX_RETRIES}) — model={model}")
    except openai.APIConnectionError as e:
        status["llm_status"] = "connection_error"
        logger.error(f"{tag} Connection failed to {config.FPT_API_BASE}: {e}")
    except openai.APIStatusError as e:
        status["llm_status"] = "server_error"
        logger.error(f"{tag} HTTP {e.status_code} from FPT — model={model}: {e}")
    except Exception as e:
        status["llm_status"] = "error"
        logger.error(f"{tag} Unexpected error — {type(e).__name__}: {e} (model={model})")

    status["llm_latency_sec"] = round(time.time() - start, 2)
    return None


def parse_json_response(raw: str, tag: str = "[LLM]") -> Optional[dict]:
    """Parse a JSON object from an LLM reply (strips <think> blocks and code fences)."""
    text = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*\n?", "", text)
        text = re.sub(r"\n?```\s*$", "", text)
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        logger.warning(f"{tag} JSON parse failed: {e}")
        match = re.search(r"\{[\s\S]*\}", text)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
        return None

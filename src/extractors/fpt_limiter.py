# src/extractors/fpt_limiter.py
"""
Client-side guard for the FPT AI Marketplace limits of one API key
(Default plan: 50 RPM, 100,000 TPM).

Requests wait here (and log how long) instead of being rejected with 429
and retried by the OpenAI client.  Limits are set a bit under the plan
via FPT_TPM_LIMIT / FPT_RPM_LIMIT.

Also keeps a per-thread "last call status" so the API layer can label
each response/log line with why the LLM step succeeded or failed.
"""
import threading
import time
from typing import Any, Dict, Optional

from src import config


class TokenBucket:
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
        """Block until the request fits; returns seconds waited."""
        need = min(float(est_tokens), self.tpm)  # a single huge request must still pass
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
        """Correct the reservation with the real usage once it is known."""
        if not actual_tokens:
            return
        with self.lock:
            self._refill()
            self.tokens = min(self.tpm, self.tokens + min(est_tokens, self.tpm) - actual_tokens)


FPT_BUCKET = TokenBucket(config.FPT_TPM_LIMIT, config.FPT_RPM_LIMIT)


def estimate_tokens(*texts: str, max_output: int = 800) -> int:
    """~3 chars/token measured on our prompts (14.4k chars -> 4,848 tokens)."""
    return sum(len(t or "") for t in texts) // 3 + max_output


# ── per-thread status of the last LLM call ─────────────────────────────
_local = threading.local()


def set_last_status(**info: Any) -> None:
    _local.status = info


def pop_last_status() -> Dict[str, Any]:
    info = getattr(_local, "status", None) or {"llm_status": "not_called"}
    _local.status = None
    return info


def update_last_status(**info: Any) -> None:
    cur = getattr(_local, "status", None) or {}
    cur.update(info)
    _local.status = cur


# ── one FPT chat call: limiter + error classification + status ─────────
import logging  # noqa: E402

import openai  # noqa: E402

logger = logging.getLogger(__name__)


def call_fpt(
    client_factory,
    *,
    model: str,
    system_prompt: str,
    user_content: str,
    temperature: float,
    max_tokens: int,
    tag: str = "[LLM]",
) -> Optional[str]:
    """
    Call the FPT chat API once (the OpenAI client may retry per FPT_MAX_RETRIES).
    Returns the message text, or None on failure.  Always records a status:
      llm_status: ok | empty_response | timeout | rate_limit | connection_error
                  | auth_error | no_api_key | server_error | error
    """
    est = estimate_tokens(system_prompt, user_content)
    waited = FPT_BUCKET.acquire(est)
    if waited > 1:
        logger.info(f"{tag} throttled {waited:.1f}s by TPM/RPM guard (est={est} tokens)")

    start = time.time()
    status: Dict[str, Any] = {"llm_model": model, "throttle_wait_sec": round(waited, 2)}
    _local.status = status  # filled in below; read by the API layer
    try:
        client = client_factory()
        response = client.chat.completions.create(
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
        FPT_BUCKET.settle(est, (p_tok or 0) + (c_tok or 0) or None)
        status.update(llm_latency_sec=round(latency, 2), prompt_tokens=p_tok, completion_tokens=c_tok)

        text = response.choices[0].message.content if response.choices else None
        if not text:
            status["llm_status"] = "empty_response"
            logger.error(f"{tag} Empty response from {model} (latency={latency:.1f}s)")
            return None
        status["llm_status"] = "ok"
        logger.info(f"{tag} FPT call ok — latency={latency:.1f}s, wait={waited:.1f}s, tokens={p_tok}->{c_tok}")
        return text

    except ValueError as e:  # FPT_API_KEY not set (raised by client_factory)
        status["llm_status"] = "no_api_key"
        logger.error(f"{tag} API key not configured: {e}")
    except openai.AuthenticationError as e:
        status["llm_status"] = "auth_error"
        logger.error(f"{tag} Auth failed (key expired/invalid) — base_url={config.FPT_API_BASE}: {e}")
    except openai.RateLimitError as e:
        status["llm_status"] = "rate_limit"
        logger.error(f"{tag} Rate limit (429) after retries — model={model}: {e}")
    except openai.APITimeoutError:  # must come before APIConnectionError (subclass)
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
    FPT_BUCKET.settle(est, None)
    return None

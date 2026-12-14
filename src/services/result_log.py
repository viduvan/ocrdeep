"""One greppable [RESULT] line per request.

    docker logs ocr-api-model 2>&1 | grep RESULT
    method=llm                      FPT LLM extraction used
    method=regex_fallback reason=X  FPT failed: timeout | rate_limit | connection_error | server_error |
                                    auth_error | no_api_key | empty_response | json_parse_failed |
                                    pydantic_invalid | error
    ocr=text_layer|vlm              where each page's text came from
"""
import logging
from typing import Any, Dict, Iterable, List

logger = logging.getLogger("src.result")


def _join(values: Iterable[Any]) -> str:
    return ",".join(str(v) for v in values)


def _tokens(llm: Dict[str, Any]) -> str:
    return f"{llm.get('prompt_tokens')}->{llm.get('completion_tokens')}"


def log_result(kind: str, filename: str, sources: List[str], metas: List[Dict[str, Any]],
               timings: Dict[str, Any]) -> None:
    reasons = [m["fallback_reason"] for m in metas if m.get("fallback_reason")]
    llm = [m.get("llm", {}) for m in metas]
    logger.log(
        logging.WARNING if reasons else logging.INFO,
        f"[RESULT] {kind} file={filename!r} ocr={_join(sources or [])} "
        f"method={_join(m.get('extraction_method') for m in metas)} reason={_join(reasons) or '-'} "
        f"llm_status={_join(x.get('llm_status') for x in llm)} "
        f"llm_sec={_join(x.get('llm_latency_sec') for x in llm)} "
        f"wait_sec={_join(x.get('throttle_wait_sec') for x in llm)} "
        f"tokens={_join(_tokens(x) for x in llm)} "
        f"timings={timings}"
    )

"""Shared fixtures for trade-document tests: fake OCR and fake FPT LLM."""
import json
import os
import sys
from typing import Callable, List, Optional

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
for path in (ROOT, os.path.dirname(os.path.abspath(__file__))):
    if path not in sys.path:
        sys.path.insert(0, path)

from src.clients import fpt  # noqa: E402
from src.trade.core import pipeline  # noqa: E402


@pytest.fixture
def fake_ocr(monkeypatch) -> Callable[..., None]:
    """fake_ocr(["page 1 text", "page 2 text"], zoom={0: "header"}) replaces run_vision_ocr."""

    def install(page_texts: List[str], zoom: Optional[dict] = None, timed_out: bool = False) -> None:
        def run(file_path, **kwargs):
            return {
                "raw_text": "\n\n".join(page_texts),
                "duration_sec": 0.01,
                "ocr_mode": kwargs.get("ocr_mode"),
                "page_count": len(page_texts),
                "page_indices": list(range(len(page_texts))),
                "page_texts": list(page_texts),
                "page_sources": ["text_layer"] * len(page_texts),
                "zoom_texts": zoom or {},
                "timed_out": timed_out,
            }

        monkeypatch.setattr(pipeline, "run_vision_ocr", run)

    return install


class LlmSpy:
    def __init__(self) -> None:
        self.calls: List[dict] = []


@pytest.fixture
def fake_llm(monkeypatch) -> Callable[..., LlmSpy]:
    """fake_llm({...}) makes fpt.chat return that JSON; fake_llm(None) simulates an LLM failure."""

    def install(payload, status: str = "ok") -> LlmSpy:
        spy = LlmSpy()

        def chat(**kwargs):
            spy.calls.append(kwargs)
            if payload is None:
                fpt.update_last_status(llm_status="timeout")
                return None
            fpt.update_last_status(llm_status=status)
            return payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)

        monkeypatch.setattr(fpt, "chat", chat)
        return spy

    return install

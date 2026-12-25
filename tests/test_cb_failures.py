"""Phase 8: what the worker sees when the internet, the AI or the voice service is down."""
import re
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app import asr, main, privacy

PAGE = (Path(__file__).resolve().parent.parent / "frontend" / "index.html").read_text(encoding="utf-8")


@pytest.fixture()
def voice_down(monkeypatch):
    def fail(*args, **kwargs):
        raise httpx.ConnectError("[Errno 11001] getaddrinfo failed")
    monkeypatch.setattr(asr, "transcribe", fail)
    return TestClient(main.app, raise_server_exceptions=False)


@pytest.mark.parametrize("path", ["/api/transcribe", "/api/check"])
def test_voice_service_down_is_explained_in_bangla(voice_down, path):
    r = voice_down.post(path, files={"audio": ("v.ogg", b"0" * 200, "audio/ogg")},
                        data={"consent": privacy.CONSENT_VERSION})
    detail = r.json()["detail"]
    assert r.status_code == 503 and re.search("[ক-হ]", detail)
    assert "Speech-to-text" in detail  # the Android app looks for this
    assert "getaddrinfo" not in detail and "ConnectError" not in detail


def test_page_never_shows_a_raw_browser_or_server_error():
    assert "Server error" not in PAGE and "uvicorn" not in PAGE
    assert "failText(err)" in PAGE and "esc(err.message)" not in PAGE and "say(err.message" not in PAGE


def test_page_is_compressed_for_slow_phones():
    r = TestClient(main.app).get("/", headers={"Accept-Encoding": "gzip"})
    assert r.headers.get("content-encoding") == "gzip" and "প্রতিশ্রুতি" in r.text


def test_a_hidden_section_is_never_marked_as_the_part_on_screen():
    assert "t && !t.hidden && t.getBoundingClientRect" in PAGE  # a hidden section measures 0 and moved the menu to its end

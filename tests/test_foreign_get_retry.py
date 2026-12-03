"""fetchers/foreign._get: a passing 5xx/429 is retried, a 4xx is not (the ECB answered 503 on 2026-12-03)."""
import sys
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from fetchers import foreign  # noqa: E402


class _Resp:
    def __init__(self, status, content=b"ok"):
        self.status_code, self.content = status, content

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(f"{self.status_code}", response=self)


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    monkeypatch.setattr(foreign, "_CACHE", {})
    monkeypatch.setattr(foreign.time, "sleep", lambda s: None)


def _script(monkeypatch, statuses):
    calls = []

    def fake(url, **kw):
        calls.append(url)
        return _Resp(statuses[min(len(calls), len(statuses)) - 1])
    monkeypatch.setattr(foreign.requests, "get", fake)
    return calls


def test_a_503_is_retried_until_the_server_answers(monkeypatch):
    calls = _script(monkeypatch, [503, 503, 200])
    assert foreign._get("https://x.example/a") == b"ok" and len(calls) == 3


def test_a_503_that_does_not_pass_raises_after_the_attempts(monkeypatch):
    calls = _script(monkeypatch, [503])
    with pytest.raises(requests.exceptions.HTTPError):
        foreign._get("https://x.example/b")
    assert len(calls) == 3


def test_a_429_is_retried_a_404_is_not(monkeypatch):
    calls = _script(monkeypatch, [429, 200])
    assert foreign._get("https://x.example/c") == b"ok" and len(calls) == 2
    calls = _script(monkeypatch, [404])
    with pytest.raises(requests.exceptions.HTTPError):
        foreign._get("https://x.example/d")
    assert len(calls) == 1

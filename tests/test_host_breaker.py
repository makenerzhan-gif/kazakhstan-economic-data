"""lib/host_breaker: a host that does not accept connections is asked three times, not 166."""
import sys
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from lib import host_breaker as hb  # noqa: E402


@pytest.fixture
def breaker(monkeypatch):
    calls = {"n": 0, "fail": True}

    def fake(self, method, url, *a, **k):
        calls["n"] += 1
        if "slow" in url:
            raise requests.exceptions.ReadTimeout("slow answer")
        if calls["fail"] and "dead.example" in url:
            raise requests.exceptions.ConnectTimeout("no connection")
        return "ok"
    monkeypatch.setattr(requests.Session, "request", fake)
    hb._original = None
    hb.install()
    yield calls
    hb.uninstall()


def test_a_dead_host_is_skipped_after_three_connection_failures(breaker):
    for _ in range(hb.FAILURES_TO_OPEN):
        with pytest.raises(requests.exceptions.ConnectTimeout):
            requests.get("https://dead.example/a")
    for _ in range(5):
        with pytest.raises(hb.HostSkipped, match="dead.example skipped: 3 connection failures"):
            requests.get("https://dead.example/b")
    assert breaker["n"] == 3 and hb.skipped() == {"dead.example": 5}
    assert requests.get("https://alive.example/") == "ok"            # other hosts are not affected
    assert isinstance(hb.HostSkipped("x"), requests.exceptions.ConnectionError)   # fetchers catch it as before


def test_the_host_is_tried_again_after_the_pause_and_comes_back(breaker, monkeypatch):
    clock = {"t": 1000.0}
    monkeypatch.setattr(hb.time, "monotonic", lambda: clock["t"])
    for _ in range(hb.FAILURES_TO_OPEN):
        with pytest.raises(requests.exceptions.ConnectTimeout):
            requests.get("https://dead.example/a")
    clock["t"] += hb.RETRY_AFTER + 1
    with pytest.raises(requests.exceptions.ConnectTimeout):          # one real attempt; still dead, the pause restarts
        requests.get("https://dead.example/a")
    with pytest.raises(hb.HostSkipped):
        requests.get("https://dead.example/a")
    clock["t"] += hb.RETRY_AFTER + 1
    breaker["fail"] = False
    assert requests.get("https://dead.example/a") == "ok" and requests.get("https://dead.example/a") == "ok"
    assert hb.skipped() == {}


def test_a_slow_answer_or_one_success_does_not_open_the_breaker(breaker):
    for _ in range(6):
        with pytest.raises(requests.exceptions.ReadTimeout):
            requests.get("https://dead.example/slow")
    for _ in range(2):
        with pytest.raises(requests.exceptions.ConnectTimeout):
            requests.get("https://dead.example/a")
    breaker["fail"] = False
    assert requests.get("https://dead.example/a") == "ok"            # a success resets the count
    breaker["fail"] = True
    for _ in range(2):
        with pytest.raises(requests.exceptions.ConnectTimeout):
            requests.get("https://dead.example/a")
    assert hb.skipped() == {}

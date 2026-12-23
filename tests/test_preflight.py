"""lib/preflight.py: the probe at the start of the run, the fast failure of a host that did not answer, and the failure gate."""
import sys
import time
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from lib import preflight  # noqa: E402
from lib.pipeline_logging import LogEntry  # noqa: E402


class _Resp:
    def __init__(self, status=200):
        self.status_code = status


@pytest.fixture
def net(monkeypatch):
    """A fake network: hosts in `down` time out, all others answer. Records every call that reached the 'wire'."""
    calls, down = [], set()

    def fake(self, method, url, *a, **k):
        calls.append(url)
        if requests.utils.urlparse(url).hostname in down:
            raise requests.ConnectTimeout("no connection")
        return _Resp(200)
    monkeypatch.setattr(preflight, "_original_request", fake)
    monkeypatch.setattr(preflight, "PROBE_PAUSE", 0)
    yield calls, down
    preflight.uninstall()


def test_a_host_that_answers_even_with_an_error_status_is_up(net, monkeypatch):
    calls, down = net
    monkeypatch.setattr(preflight, "_original_request", lambda self, m, u, *a, **k: _Resp(503))
    assert preflight.probe("https://a.example/x", pause=0)


def test_a_silent_host_fails_at_once_and_the_others_are_untouched(net):
    calls, down = net
    down.add("down.example")
    assert preflight.run({"down.example": "https://down.example/probe"}) == ["down.example"]
    before = len(calls)
    t = time.monotonic()
    for i in range(50):                                                   # 50 fetchers of the dead host: no wire, no waiting
        with pytest.raises(preflight.HostUnreachable) as err:
            requests.get(f"https://down.example/api?i={i}", timeout=30)
        assert preflight.UNREACHABLE_MARKER in str(err.value)
    assert len(calls) == before and time.monotonic() - t < 2
    assert requests.get("https://other.example/ok").status_code == 200   # other hosts: as before


def test_the_probe_tries_twice_before_giving_up(net):
    calls, down = net
    down.add("down.example")
    preflight.run({"down.example": "https://down.example/probe"})
    assert calls.count("https://down.example/probe") == preflight.PROBE_TRIES


def test_a_host_that_comes_back_is_used_again(net, monkeypatch):
    calls, down = net
    down.add("down.example")
    preflight.run({"down.example": "https://down.example/probe"})
    monkeypatch.setattr(preflight, "RECHECK_SECONDS", 0)
    down.clear()                                                          # the service recovers during the run
    assert requests.get("https://down.example/api").status_code == 200
    assert requests.get("https://down.example/api").status_code == 200    # and stays in use


def test_a_host_that_stays_down_is_probed_again_only_after_the_interval(net, monkeypatch):
    calls, down = net
    down.add("down.example")
    preflight.run({"down.example": "https://down.example/probe"})
    monkeypatch.setattr(preflight, "RECHECK_SECONDS", 0)
    n = len(calls)
    with pytest.raises(preflight.HostUnreachable):
        requests.get("https://down.example/api")
    assert len(calls) == n + 1                                            # one probe, no more
    assert "probed again" in str(pytest.raises(preflight.HostUnreachable, requests.get, "https://down.example/api").value)


def _entry(source, dataset, status="ok", error=None):
    return LogEntry(timestamp="t", source=source, dataset=dataset, action="fetch", status=status, errors=[error] if error else [])


def test_a_host_outage_does_not_trip_the_failure_gate_but_real_failures_do():
    import update_all
    down = f"data.nationalbank.kz {preflight.UNREACHABLE_MARKER} (preflight probe failed; not requested)"
    ok = [_entry("bns", f"S{i}") for i in range(300)]
    outage = [_entry("nbk", f"N{i}", "error", down) for i in range(167)]       # 36 % of the entries: more than the limit, and still fine
    proceed, failed = update_all.failure_gate(ok + outage)
    assert proceed and len(failed) == 167                                      # reported, not counted
    real = [_entry("imf", f"X{i}", "error", "HTTP 500") for i in range(70)]    # 70 of 370 (19 %) + the outage: still fine
    assert update_all.failure_gate(ok + outage + real)[0]
    assert not update_all.failure_gate(ok + outage + [_entry("imf", f"Y{i}", "error", "HTTP 500") for i in range(100)])[0]


def test_a_host_that_connects_but_is_slow_to_answer_is_up(net, monkeypatch):
    def slow(self, m, u, *a, **k):
        raise requests.ReadTimeout("read timed out")
    monkeypatch.setattr(preflight, "_original_request", slow)
    assert preflight.probe("https://taldau.example/ru", pause=0)


def test_taldau_and_gov_kz_are_probed():
    """2026-12-23 run 132: both refused connections all run and their 189 series stopped the commit."""
    assert {"data.nationalbank.kz", "taldau.stat.gov.kz", "www.gov.kz"} <= set(preflight.PROBES)

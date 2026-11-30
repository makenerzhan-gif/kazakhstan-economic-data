"""Stop asking a host that does not answer.

On 2026-11-28 data.nationalbank.kz accepted no connection for the whole day. Each of 166 NBK
series waited out its own connect timeout (and urllib3's retries), and two runs took 2 h 23 min
and 2 h 16 min instead of about 55 minutes -- to learn 166 times what the third attempt had
already shown.

`install()` wraps `requests.Session.request`, which every `requests.get/post` in the fetchers
goes through. A host that fails to CONNECT (connection refused, DNS, connect timeout -- not a
slow answer, not an HTTP error) FAILURES_TO_OPEN times in a row is skipped: further requests to
it raise `HostSkipped` at once, which a fetcher sees as the connection error it would have got
anyway, so the series keeps its previous data and is reported as failed. After RETRY_AFTER
seconds one request is let through; if it connects the host is back for the rest of the run.

The counters live in the process: each worker of update_all (scripts/update_all.py, forked)
learns about a dead host by itself, which costs at most FAILURES_TO_OPEN timeouts per worker.
"""
from __future__ import annotations

import time
from urllib.parse import urlsplit

import requests

FAILURES_TO_OPEN = 3
RETRY_AFTER = 300.0      # seconds

_state: dict[str, dict] = {}
_original = None


class HostSkipped(requests.exceptions.ConnectionError):
    """Raised instead of connecting to a host that has just failed FAILURES_TO_OPEN times in a row."""


def _connect_failure(exc: Exception) -> bool:
    if isinstance(exc, requests.exceptions.ReadTimeout):
        return False                                   # it connected; the answer was slow
    return isinstance(exc, (requests.exceptions.ConnectTimeout, requests.exceptions.ConnectionError))


def before(host: str, now: float) -> None:
    s = _state.get(host)
    if s and s["failures"] >= FAILURES_TO_OPEN and now - s["since"] < RETRY_AFTER:
        s["skipped"] += 1
        raise HostSkipped(f"{host} skipped: {s['failures']} connection failures in a row this run "
                          f"(lib/host_breaker; next attempt {int(RETRY_AFTER - (now - s['since']))} s from now)")


def after(host: str, exc: Exception | None, now: float) -> None:
    if exc is None or not _connect_failure(exc):
        _state.pop(host, None)
        return
    s = _state.setdefault(host, {"failures": 0, "since": now, "skipped": 0})
    s["failures"] += 1
    s["since"] = now                                   # the retry clock starts at the latest failure


def _request(self, method, url, *args, **kwargs):
    host = urlsplit(str(url)).netloc
    before(host, time.monotonic())
    try:
        resp = _original(self, method, url, *args, **kwargs)
    except Exception as exc:  # noqa: BLE001 -- recorded and re-raised unchanged
        after(host, exc, time.monotonic())
        raise
    after(host, None, time.monotonic())
    return resp


def install() -> None:
    global _original
    if _original is None:
        _original = requests.Session.request
        requests.Session.request = _request


def uninstall() -> None:
    global _original
    if _original is not None:
        requests.Session.request = _original
        _original = None
    _state.clear()


def skipped() -> dict[str, int]:
    """{host: requests not sent} in this process -- for the log."""
    return {h: s["skipped"] for h, s in _state.items() if s["skipped"]}

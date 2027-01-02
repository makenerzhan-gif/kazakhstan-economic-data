"""One probe per fragile host at the start of the run, so that a host that is down costs seconds, not hours.

2026-11-28 .. 2026-12-03: `data.nationalbank.kz` accepted no connections. Each of its 167 series asked for 30 seconds (connect timeout) one
after another, and the runs took 2 h 23 min to 3 h 05 min instead of 51 minutes. The fetchers cannot know; this module does:

  * `run()` probes each host of PROBES (two tries, a pause between). A host that answers -- with any status -- is up.
  * For a host that does not answer, every later request to it (`requests.Session.request`, so also `requests.get`) raises HostUnreachable at once,
    and the fetcher ends as it would after a timeout: «error», previous data kept. Nothing else is skipped: other hosts, and the other fetchers of
    the same agency, run as before.
  * A host marked down is probed again at most every RECHECK_SECONDS; when it answers, it is used again for the rest of the run.
  * A probed host that STALLS later -- takes the connection and never answers -- is marked down as well: after STALL_TRIES read timeouts in
    a row, or once its read timeouts add up to STALL_SECONDS in the run. 2027-01-02, run 149: Taldau answered the probe and then hung on
    and off; its regional datasets, up to three tries of 120 s per request, had taken over 40 minutes when the run was cancelled at 1 h 48 min.
    Such a host is used again only when a probe is answered in full, as a taken connection proves nothing here.

The failures this causes carry UNREACHABLE_MARKER; update_all.failure_gate leaves them out of the share it compares with the limit, because one host
being down is neither a shared-code bug nor a reason to drop the data of every other source.
(lib/host_breaker.py, removed on 2026-11-30, paused a host in the middle of a run on three failures and counted what it skipped as failures;
this probes before anything is requested, and only the hosts listed here.)"""
from __future__ import annotations

import time
from urllib.parse import urlparse

import requests

PROBES = {
    "data.nationalbank.kz": "https://data.nationalbank.kz/api/v1/data?formId=34&page=0&pageSize=1",
    # 2026-12-23 run 132: neither accepted connections all run; 101 BNS (Taldau) and 88 Minfin/ARDFM (gov.kz) series
    # failed on connect timeouts, more than the failure limit, and the run committed nothing.
    "taldau.stat.gov.kz": "https://taldau.stat.gov.kz/ru",
    "www.gov.kz": "https://www.gov.kz/",
}
PROBE_TIMEOUT = 10
PROBE_TRIES = 2
PROBE_PAUSE = 10
RECHECK_SECONDS = 600
UNREACHABLE_MARKER = "unreachable at the start of the run"
STALLED_MARKER = "stopped answering during the run"
STALL_TRIES = 3
STALL_SECONDS = 600
STALL_PROBE_TIMEOUT = 30               # Taldau's page often takes longer than PROBE_TIMEOUT when it is well

_original_request = requests.sessions.Session.request
_down: dict[str, float] = {}           # host -> time of the last probe that failed
_probes: dict[str, str] = {}
_stalls: dict[str, list[float]] = {}   # host -> [read timeouts in a row, seconds lost to read timeouts in the run]
_stalled: set[str] = set()             # the hosts of _down that were marked for stalling


class HostUnreachable(requests.ConnectionError):
    """Raised instead of waiting for a connection that the probe found impossible."""


def probe(url: str, tries: int = PROBE_TRIES, timeout: float = PROBE_TIMEOUT, pause: float = PROBE_PAUSE, answer: bool = False) -> bool:
    """True if the host answers at all (any HTTP status). The probe uses the unpatched request method. `answer`: a connection that is
    taken but not answered does not count."""
    for attempt in range(tries):
        try:
            _original_request(requests.Session(), "GET", url, timeout=timeout, headers={"User-Agent": "Mozilla/5.0 (compatible; KZEconDataPipeline/1.0)"})
            return True
        except requests.ReadTimeout:
            if answer:
                continue
            return True             # connected, only slow to answer: the host is up (Taldau often takes longer than the probe)
        except requests.RequestException:
            if attempt + 1 < tries:
                time.sleep(pause)
    return False


def _mark_stalled(host: str) -> None:
    _down[host] = time.monotonic()
    _stalled.add(host)
    row, lost = _stalls[host]
    print(f"::warning title=Host stalled::{host} took connections without answering ({row:.0f} read timeouts in a row, {lost:.0f} s lost in "
          f"this run); its requests are not attempted (re-probed every {RECHECK_SECONDS // 60} min); the series that need it keep their "
          "previous data.", flush=True)


def _guarded_request(self, method, url, *args, **kwargs):
    host = urlparse(str(url)).hostname or ""
    if host in _down:
        stalled = host in _stalled
        what = STALLED_MARKER if stalled else UNREACHABLE_MARKER
        if time.monotonic() - _down[host] < RECHECK_SECONDS:
            raise HostUnreachable(f"{host} {what} ({'not requested' if stalled else 'preflight probe failed; not requested'})")
        if probe(_probes.get(host, str(url)), tries=1, timeout=STALL_PROBE_TIMEOUT if stalled else PROBE_TIMEOUT, answer=stalled):
            del _down[host]                                 # it is back: use it
            _stalled.discard(host)
            _stalls.pop(host, None)
        else:
            _down[host] = time.monotonic()
            raise HostUnreachable(f"{host} {what} (probed again, still no answer; not requested)")
    if host not in _probes:
        return _original_request(self, method, url, *args, **kwargs)
    started = time.monotonic()
    try:
        response = _original_request(self, method, url, *args, **kwargs)
    except requests.ReadTimeout:
        row, lost = _stalls.get(host, (0, 0.0))
        _stalls[host] = [row + 1, lost + time.monotonic() - started]
        if row + 1 >= STALL_TRIES or _stalls[host][1] >= STALL_SECONDS:
            _mark_stalled(host)
        raise
    if host in _stalls:
        _stalls[host][0] = 0                                # the seconds lost stay counted: a host that hangs on and off is no better
    return response


def run(probes: dict[str, str] | None = None) -> list[str]:
    """Probe the hosts, mark the silent ones, and install the guard. Returns the hosts found down."""
    probes = PROBES if probes is None else probes
    _down.clear()
    _probes.clear()
    _stalls.clear()
    _stalled.clear()
    _probes.update(probes)
    for host, url in probes.items():
        if probe(url):
            print(f"preflight: {host} answers.")
        else:
            _down[host] = time.monotonic()
            print(f"::warning title=Host unreachable::{host} did not answer {PROBE_TRIES} probes; its requests are not attempted this run "
                  f"(re-probed every {RECHECK_SECONDS // 60} min); the series that need it keep their previous data.")
    requests.sessions.Session.request = _guarded_request
    return sorted(_down)


def uninstall() -> None:
    requests.sessions.Session.request = _original_request
    _down.clear()
    _probes.clear()
    _stalls.clear()
    _stalled.clear()


def is_outage(error_text: str) -> bool:
    return any(marker in (error_text or "") for marker in (UNREACHABLE_MARKER, STALLED_MARKER))

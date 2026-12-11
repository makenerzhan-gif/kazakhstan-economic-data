"""Site fallbacks for NBK scalar series from NBK's statistical xlsx files (scripts/fetchers/nbk_scalar_fallback.py),
used by update_nbk when the open-data API does not answer."""
import sys
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import update_nbk  # noqa: E402
from fetchers import nbk, nbk_scalar_fallback as fb  # noqa: E402
from lib import periods, preflight, validation  # noqa: E402

QUARTERS = [f"{y}-{m:02d}-01" for y in range(2021, 2027) for m in (1, 4, 7, 10)][:-1]       # 2021-01 .. 2026-07
STORED = {d: float(i) for i, d in enumerate(QUARTERS)}


def test_a_new_release_adds_later_dates_and_may_revise_only_the_latest_ones():
    site = {**STORED, "2026-07-01": 99.0, "2026-10-01": 100.0}
    merged, added, revised = fb.merge_release("X", STORED, site, 0.01)
    assert added == ["2026-10-01"] and revised == ["2026-07-01"]
    assert merged["2026-07-01"] == 99.0 and merged["2021-01-01"] == 0.0
    with pytest.raises(validation.StructuralChangeError):                 # a difference deep in the history: wrong row
        fb.merge_release("X", STORED, {**site, "2021-04-01": 5.0}, 0.01)
    with pytest.raises(validation.StructuralChangeError):
        fb.merge_release("X", STORED, {}, 0.01)


def test_fdi_flows_read_the_quarter_columns_by_line_code():
    rows = [["Прямые инвестиции"], [None, None, 2025, "I-25", "II-25", 2026, "I-26", "II-26", "III-26"],
            ["Прямые инвестиции в Казахстан (чистый приток)", "20=21+30", 9999.0, 1.5, 2.5, 8888.0, 3.5, 4.5, None],
            ["Прямые инвестиции за рубеж", "1=2+10", 1, 1, 1, 1, 1, 1, 1]]
    assert fb.fdi_flows_by_line(rows, 20) == {"2025-01-01": 1.5, "2025-04-01": 2.5, "2026-01-01": 3.5, "2026-04-01": 4.5}


def test_every_source_is_a_known_indicator_with_a_tolerance():
    meta = {i: update_nbk._indicator_meta(i) for i in fb.SOURCES}
    assert len(fb.SOURCES) >= 43
    assert all(m["frequency"] in ("quarterly", "monthly") for m in meta.values())
    assert all(tol > 0 for _, tol, _ in fb.SOURCES.values())


def test_a_flow_goes_back_to_the_api_dating_before_the_date_basis(monkeypatch):
    """CURRENT_ACCOUNT_BALANCE is stored under the quarter it covers; the API dates it a quarter later and update_nbk
    shifts it back, so the fallback must return the API's dating."""
    monkeypatch.setitem(fb.SOURCES, "CURRENT_ACCOUNT_BALANCE",
                        (lambda: ({**STORED, "2026-10-01": 780.8}, "url"), fb.USD, "test file"))
    monkeypatch.setattr(nbk, "_load_processed_series", lambda i: dict(STORED))
    meta = update_nbk._indicator_meta("CURRENT_ACCOUNT_BALANCE")
    records, manifest = fb.fallback("CURRENT_ACCOUNT_BALANCE", RuntimeError("down"), meta)
    assert records[-1] == {"date": "2027-01-01", "value": 780.8}
    covered = periods.apply_date_basis(records, "quarterly", meta["date_basis"])
    assert covered[-1]["date"] == "2026-10-01" and covered[0]["date"] == "2021-01-01"
    assert "added 2026-10-01" in manifest["note"]


def _down():
    raise preflight.HostUnreachable("data.nationalbank.kz unreachable at the start of the run (preflight probe failed; not requested)")


def test_update_nbk_falls_back_only_for_registered_series_and_only_on_an_outage(monkeypatch):
    monkeypatch.setattr(fb, "fallback", lambda i, exc, meta: (["site"], {"note": i}))
    assert update_nbk._fetch("IIP_NET", _down) == (["site"], {"note": "IIP_NET"})
    with pytest.raises(requests.ConnectionError):
        update_nbk._fetch("BUSINESS_ACTIVITY_INDEX", _down)                   # no site source: fails as before

    def not_found():
        resp = requests.Response()
        resp.status_code = 404
        raise requests.HTTPError(response=resp)
    with pytest.raises(requests.HTTPError):
        update_nbk._fetch("IIP_NET", not_found)

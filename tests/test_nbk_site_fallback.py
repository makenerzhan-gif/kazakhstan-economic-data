"""The NBK main-site fallback (scripts/fetchers/nbk_site_fallback.py): BASE_RATE from the schedule page,
FX_RESERVES and NATIONAL_FUND_ASSETS from the site table, used when data.nationalbank.kz does not answer.
Fixtures are trimmed copies of the pages as read on 2026-12-04."""
import json
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fetchers import nbk, nbk_site_fallback as fb  # noqa: E402
from lib import preflight, validation  # noqa: E402

SCHEDULE = (ROOT / "tests" / "fixtures" / "nbk_base_rate_schedule_2026.html").read_text(encoding="utf-8")
RESERVES = (ROOT / "tests" / "fixtures" / "nbk_reserves_page_records_2026.json").read_text(encoding="utf-8")


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setattr(fb.raw_store, "save_raw_bytes", lambda *a, **k: None)
    monkeypatch.setattr(fb.raw_store, "write_download_manifest", lambda *a, **k: None)
    monkeypatch.setattr(fb, "_PAGES", {})
    monkeypatch.setattr(fb, "_schedule_page", lambda rubric: SCHEDULE)

    class Resp:
        text = RESERVES
        content = RESERVES.encode("utf-8")
    monkeypatch.setattr(fb, "_get", lambda url, params=None: Resp())


def test_the_schedule_page_gives_effective_dates_rates_and_corridors():
    rows = fb.parse_schedule(SCHEDULE)
    assert rows["2026-12-07"] == {"rate": 15.75, "lower": 14.75, "upper": 16.75}       # decided 04.12.2026
    assert rows["2026-10-27"]["rate"] == 15.75 and rows["2026-06-08"]["rate"] == 17.0
    assert sorted(rows)[0] == "2026-01-26" and len(rows) == 8


def test_a_date_written_with_a_space_is_read():
    """The 2021 page writes «27.04 .2021»."""
    page = ("<table><tr><th>Дата установления базовой ставки</th><th>Размер</th><th>Коридор</th></tr>"
            "<tr><td>27.04 .2021</td><td>9,00</td><td>8,00 - 10,00</td></tr></table>")
    assert fb.parse_schedule(page) == {"2021-04-27": {"rate": 9.0, "lower": 8.0, "upper": 10.0}}


def test_planned_meetings_without_a_decision_are_skipped():
    """The page of a new year lists its dates with empty rates («22.01.2027*», seen 2027-01-01)."""
    page = ("<table><tr><th>Дата установления базовой ставки</th><th>Размер</th><th>Коридор</th></tr>"
            "<tr><td>22.01.2027</td><td>15,50</td><td>14,50 - 16,50</td></tr><tr><td>12.03.2027*</td><td></td><td></td></tr></table>")
    assert list(fb.parse_schedule(page)) == ["2027-01-22"]


def test_year_pages_are_found_from_the_links():
    rubrics = fb.schedule_rubrics(SCHEDULE)
    assert rubrics[2026] == "2365" and rubrics[2015] == "1548" and len(rubrics) == 12


def test_a_page_that_disagrees_with_the_stored_series_stops_the_fallback(offline):
    with pytest.raises(validation.StructuralChangeError):
        fb.base_rate_decisions({"2026-10-27": 16.0}, today=date(2026, 12, 4))


def test_base_rate_falls_back_to_the_site_when_the_api_does_not_answer(offline, monkeypatch):
    stored = {"2026-09-07": 16.25, "2026-10-27": 15.75}

    def down(url, params=None):
        raise preflight.HostUnreachable("data.nationalbank.kz unreachable at the start of the run")
    monkeypatch.setattr(nbk, "_download", down)
    monkeypatch.setattr(nbk, "_load_processed_series", lambda ind: dict(stored))

    class Dec2026(date):                                 # the saved page is the one of 2026
        @classmethod
        def today(cls):
            return cls(2026, 12, 8)
    monkeypatch.setattr(fb, "date", Dec2026)
    records, manifest = nbk.fetch_base_rate()
    assert records[-1] == {"date": "2026-12-07", "value": 15.75} and {"date": "2026-10-27", "value": 15.75} in records
    assert "schedule" in manifest["dataset_id"] and "HostUnreachable" in manifest["note"]


def test_reserves_take_only_the_sites_later_months(offline):
    site = fb.reserves_months("FX_RESERVES", today=date(2026, 12, 4))
    assert site["2026-11-01"] == 63947.0 and site["2026-10-01"] == 65881.0      # reporting 2026-10-31 -> 2026-11-01
    stored = {"2026-09-01": 70214.06037240228, "2026-10-01": 65881.26178259606}
    out = fb.extend_reserves("FX_RESERVES", stored, site)
    assert out[-1] == {"date": "2026-11-01", "value": 63947.0}
    assert {"date": "2026-10-01", "value": 65881.26178259606} in out                # the API's figure is kept
    with pytest.raises(validation.StructuralChangeError):
        fb.extend_reserves("FX_RESERVES", {"2026-10-01": 65000.0}, site)


def test_reserve_fetchers_fall_back_when_the_api_does_not_answer(offline, monkeypatch):
    def down():
        raise preflight.HostUnreachable("data.nationalbank.kz unreachable at the start of the run")
    monkeypatch.setattr(nbk, "_fetch_reserves_natfund_rows", down)
    monkeypatch.setattr(nbk, "_load_processed_series",
                        lambda ind: {"2026-10-01": 65881.26178259606} if ind == "FX_RESERVES" else {"2026-10-01": 66481.31057478565})
    fx, manifest = nbk.fetch_fx_reserves()
    nf, _ = nbk.fetch_national_fund_assets()
    assert fx[-1] == {"date": "2026-11-01", "value": 63947.0} and nf[-1] == {"date": "2026-11-01", "value": 66972.0}
    assert "2026-11-01 added" in manifest["note"]


def test_the_fixture_is_the_site_layout():
    records = json.loads(RESERVES)
    assert all(k in records[0] for k in ("reporting_date", *fb.RESERVES_FIELDS.values()))


def test_only_an_api_that_does_not_answer_triggers_the_fallback():
    import requests

    def http(status):
        resp = requests.Response()
        resp.status_code = status
        return requests.HTTPError(response=resp)
    assert nbk._api_down(preflight.HostUnreachable("x")) and nbk._api_down(requests.Timeout()) and nbk._api_down(http(503))
    assert not nbk._api_down(http(404)) and not nbk._api_down(ValueError())


def test_a_4xx_from_the_api_is_raised_not_hidden(offline, monkeypatch):
    import requests

    def gone(url, params=None):
        resp = requests.Response()
        resp.status_code = 404
        raise requests.HTTPError(response=resp)
    monkeypatch.setattr(nbk, "_download", gone)
    with pytest.raises(requests.HTTPError):
        nbk.fetch_base_rate()


# ---------------------------------------------------------------------------------------------------- effective rates

def _effective_grid():
    from datetime import datetime
    rows = json.loads((ROOT / "tests" / "fixtures" / "nbk_effective_rates_monthly_2026.json").read_text(encoding="utf-8"))
    return [[datetime.fromisoformat(c) if isinstance(c, str) and c[:2] == "20" and "T" in c else c for c in r] for r in rows]


def test_the_effective_rates_file_is_found_on_the_page_not_the_methodology():
    page = (ROOT / "tests" / "fixtures" / "nbk_effective_rates_page.html").read_text(encoding="utf-8")
    assert fb.effective_file_url(page) == "https://nationalbank.kz/file/download/139263"


def test_the_eight_series_are_read_by_their_column_titles():
    out = fb.parse_effective_monthly(_effective_grid())
    assert set(out) == set(fb.EFFECTIVE_COLUMNS.values())
    assert out["REER"]["2026-08-01"] == pytest.approx(132.41040763046175) and out["NEER"]["2026-10-01"] == pytest.approx(90.61869, abs=1e-4)
    assert "2026-10-01" not in out["REER"]                          # «NA» in the file: not a number, not a zero
    assert out["RER_USD"]["2026-09-01"] == pytest.approx(127.3091, abs=1e-4)


def test_revised_months_take_the_files_figure_and_equal_ones_stay():
    stored = {"2026-07-01": 128.92813, "2026-08-01": 132.39323, "2026-09-01": 137.71624}
    stored.update({f"2025-{m:02d}-01": 100.0 + m for m in range(1, 13)})
    site = dict(stored)
    site.update({"2026-08-01": 132.41040763046175, "2026-09-01": 137.716241, "2026-10-01": 135.0})
    out = {r["date"]: r["value"] for r in fb.merge_with_revisions("REER", stored, site)}
    assert out["2026-08-01"] == 132.41040763046175                  # revised
    assert out["2026-09-01"] == 137.71624                           # equal to 1e-4: the stored figure stays
    assert out["2026-10-01"] == 135.0                               # added
    with pytest.raises(validation.StructuralChangeError):           # a wrong column, not a revision
        fb.merge_with_revisions("REER", stored, {d: v * 1.5 for d, v in site.items()})


def test_effective_rate_fetchers_fall_back_when_the_api_does_not_answer(monkeypatch):
    def down(*a, **k):
        raise preflight.HostUnreachable("data.nationalbank.kz unreachable at the start of the run")
    monkeypatch.setattr(nbk, "_fetch_effective_rate_rows", down)
    monkeypatch.setattr(nbk, "_fetch_nbk_form_paginated", down)
    site = fb.parse_effective_monthly(_effective_grid())
    monkeypatch.setattr(fb, "effective_rates", lambda today=None: (site, "https://nationalbank.kz/file/download/139263"))
    stored = {"REER": {"2026-08-01": 132.39323, "2026-09-01": 137.71624}, "RER_USD": {"2026-08-01": 123.16133}}
    monkeypatch.setattr(nbk, "_load_processed_series", lambda ind: dict(stored[ind]))
    reer, manifest = nbk.fetch_reer()
    by = {r["date"]: r["value"] for r in reer}
    assert by["2026-08-01"] == site["REER"]["2026-08-01"] and by["2026-09-01"] == 137.71624     # revised / kept
    assert by["2026-06-01"] == site["REER"]["2026-06-01"]                                       # a month the store lacked
    usd, _ = nbk.fetch_rer_usd()
    assert usd[-1]["date"] == "2026-09-01" and "fallback" in manifest["dataset_id"]

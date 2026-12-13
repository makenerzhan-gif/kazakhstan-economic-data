"""Site fallbacks added 2026-12-11 (scripts/fetchers/nbk_site_fallback.py «loans, deposits, expectations»): loans to business
and households (form 445), rates on loans issued (486), the weighted lending rate (27), household deposits (261) and
consumer inflation expectations (305), used while data.nationalbank.kz does not answer. Grids are trimmed to the layout of
the files read on 2026-12-11; the figures are those files' own."""
import json
import sys
from datetime import datetime
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fetchers import nbk, nbk_site_fallback as fb  # noqa: E402
from lib import periods, preflight, validation  # noqa: E402

LOANS_GRID = [
    [None, "Кредиты банковского сектора экономике"],
    [None, "млн.теңге, на конец периода"],
    [None, None, datetime(2026, 10, 1)] + [datetime(2025, m, 1) for m in range(1, 12)] + [datetime(2026, 11, 1)],
    [None, "Всего", 46.0e6] + [1.0] * 11 + [47019524.9070156],
    [None, "кредиты бизнесу", 2.0e7] + [1.0] * 11 + [20184635.5807545],
    [None, "по видам валют"],
    [None, "в национальной валюте", 13.4e6] + [1.0] * 11 + [13597704.1361737],
    [None, "в иностранной валюте", 6.5e6] + [1.0] * 11 + [6586931.4445808],
    [None, "кредиты населению", 2.6e7] + [1.0] * 11 + [26834889.3262611],
    [None, "по видам валют"],
    [None, "в национальной валюте", 26.5e6] + [1.0] * 11 + [26832734.9238969],
    [None, "в иностранной валюте", 2200.0] + [1.0] * 11 + [2154.40236418],
]


def _rates_grid():
    """«Лист 1»: « MM.YY» strings to 11.21, dates after; «KZT»/«СКВ» to 10.21, «в нац.валюте»/«в ин.валюте» after."""
    header, currency = [None], [None]
    for y, mo in [(1997, 1), (1997, 2)] + [(2021, mo) for mo in range(1, 13)] + [(2026, 10)]:
        header += [f" {mo:02d}.{y % 100:02d}" if (y < 2000 or (y, mo) == (2021, 11)) else datetime(y, mo, 1), None]
        currency += ["KZT", " СКВ"] if (y, mo) <= (2021, 10) else ["в нац.валюте", "в ин.валюте"]
    n = len(header)
    legal = ["юридическим лицам"] + [36.2, 20.7, 34.9, 21.6] + [12.0, 4.0] * 12 + [19.067607519369744, 6.88]
    indiv = ["физическим лицам**"] + [32.6, 25.0, 27.0, 25.0] + [18.1, 5.0] * 12 + [21.465984486813255, 6.37]
    return [[LOAN_TITLE], [None], ["в процентах"], [None], header, [None] * n, currency,
            ["Кредиты "], legal, ["из них сроком:"], ["  до 1 месяца"] + [1.0] * (n - 1), ["Кредиты"], indiv]


LOAN_TITLE = fb.LOAN_RATES_SHEET_TITLE

LENDING_GRID = [
    ["Ставки вознаграждения по кредитам, выданным банковским сектором экономике"],
    [None],
    ["ставка, в %"],
    [None, "за сентябрь 2026", None, "за октябрь 2026", None],
    [None, "в национальной валюте", "в иностранной валюте", "в национальной валюте", "в иностранной валюте"],
    ["По всем кредитам:", 20.5486908350891, 6.61, 20.4190303856461, 6.85],
    ["по кредитам, выданным субъектам предпринимательства", 20.9, 6.6, 20.8098878953449, 6.85],
]

DEPOSITS = json.dumps([
    {"total": 1, "d_d_c_a_nc": 2400000, "d_d_c_a_fc": 1100000, "c_d_nc": 8000, "c_d_fc": 60, "t_d_nc": 20600000,
     "t_d_fc": 4400000, "s_d_n_c": 2700000, "s_d_f_c": 27000, "reporting_date": "2026-09-30 00:00:00"},
    {"total": 31382791, "d_d_c_a_nc": 2413322, "d_d_c_a_fc": 1082201, "c_d_nc": 8002, "c_d_fc": 65, "t_d_nc": 20724011,
     "t_d_fc": 4407828, "s_d_n_c": 2720137, "s_d_f_c": 27225, "reporting_date": "2026-10-30 00:00:00"},
])


def test_loans_are_the_tenge_and_fx_rows_of_each_block_dated_as_in_the_header():
    out = fb.parse_loans_stock(LOANS_GRID)
    assert out["LOANS_BUSINESS_KZT"]["2026-11-01"] == 13597704.1361737
    assert out["LOANS_BUSINESS_FX"]["2026-11-01"] == 6586931.4445808
    assert out["LOANS_INDIVIDUALS_KZT"]["2026-11-01"] == 26832734.9238969
    assert out["LOANS_INDIVIDUALS_FX"]["2026-11-01"] == 2154.40236418
    assert out["LOANS_BUSINESS_KZT"]["2026-10-01"] == 13.4e6


def test_a_missing_loans_row_stops_the_fallback():
    with pytest.raises(validation.StructuralChangeError):
        fb.parse_loans_stock([r for r in LOANS_GRID if r[1] != "кредиты населению"])


def test_loan_rates_take_the_tenge_column_under_both_header_styles():
    out = fb.parse_loan_rates_issued(_rates_grid())
    legal, indiv = out["LOAN_RATE_ISSUED_LEGAL_KZT"], out["LOAN_RATE_ISSUED_INDIVIDUAL_KZT"]
    assert legal["1997-01-01"] == 36.2 and legal["1997-02-01"] == 34.9          # KZT, not СКВ
    assert legal["2021-11-01"] == 12.0                                         # «в нац.валюте» from 11.21
    assert legal["2026-10-01"] == 19.067607519369744 and indiv["2026-10-01"] == 21.465984486813255
    assert len(legal) == 15


def test_lending_rate_is_the_all_loans_tenge_row():
    assert fb.parse_lending_rate(LENDING_GRID) == {"2026-09-01": 20.5486908350891, "2026-10-01": 20.4190303856461}


def test_household_deposits_are_dated_the_first_day_of_the_next_month(monkeypatch):
    monkeypatch.setattr(fb, "_PAGES", {"HOUSEHOLD_DEPOSITS_RECORDS": DEPOSITS})
    out, _ = fb.household_deposits()
    assert out["HOUSEHOLD_DEPOSITS_FIXED_TERM_KZT"] == {"2026-10-01": 20600000.0, "2026-11-01": 20724011.0}
    assert out["HOUSEHOLD_DEPOSITS_SAVING_FX"]["2026-11-01"] == 27225.0
    assert out["HOUSEHOLD_DEPOSITS_DEMAND_FX"]["2026-11-01"] == 1082201.0


def test_extend_series_adds_only_later_dates_and_stops_on_a_disagreement():
    records, added = fb.extend_series("X", {"2026-09-01": 1.0, "2026-10-01": 2.0},
                                      {"2026-08-01": 0.5, "2026-10-01": 2.0, "2026-11-01": 3.0}, 1e-6)
    assert added == ["2026-11-01"]
    assert records == [{"date": "2026-09-01", "value": 1.0}, {"date": "2026-10-01", "value": 2.0},
                       {"date": "2026-11-01", "value": 3.0}]
    with pytest.raises(validation.StructuralChangeError):
        fb.extend_series("X", {"2026-10-01": 2.0}, {"2026-10-01": 2.1, "2026-11-01": 3.0}, 1e-6)


def _api_down(*args, **kwargs):
    raise preflight.HostUnreachable("data.nationalbank.kz unreachable at the start of the run (preflight probe failed; not requested)")


def test_lending_rate_goes_back_to_the_api_dating_before_the_date_basis(monkeypatch):
    """Stored under the covered month (October = 20.419...); the fallback returns the API's report_date, a month later,
    and apply_date_basis brings it back -- so a new month lands where the API's would."""
    monkeypatch.setattr(nbk, "_fetch_lending_rate_api", _api_down)
    monkeypatch.setattr(nbk, "_load_processed_series", lambda i: {"2026-09-01": 20.5486908350891})
    monkeypatch.setattr(fb, "lending_rate", lambda: (fb.parse_lending_rate(LENDING_GRID), "url"))
    records, manifest = nbk.fetch_lending_rate()
    assert records == [{"date": "2026-10-01", "value": 20.5486908350891}, {"date": "2026-11-01", "value": 20.4190303856461}]
    covered = periods.apply_date_basis(records, "monthly", periods.NEXT_PERIOD_START)
    assert [r["date"] for r in covered] == ["2026-09-01", "2026-10-01"]
    assert "2026-10-01 added" in manifest["note"]


def test_loan_rates_issued_are_rounded_to_the_api_six_decimals(monkeypatch):
    monkeypatch.setattr(nbk, "_fetch_loan_rate_issued_api", _api_down)
    monkeypatch.setattr(nbk, "_load_processed_series", lambda i: {"2026-09-01": 19.049316})
    monkeypatch.setattr(fb, "loan_rates_issued",
                        lambda: ({"LOAN_RATE_ISSUED_LEGAL_KZT": {"2026-09-01": 19.04931635856241, "2026-10-01": 19.067607519369744}}, "url"))
    records, _ = nbk.fetch_loan_rate_issued_legal_kzt()
    assert records[-1] == {"date": "2026-11-01", "value": 19.067608}


def test_inflation_expectations_are_rounded_to_one_decimal_and_checked(monkeypatch):
    monkeypatch.setattr(nbk, "_fetch_inflation_expectations_api", _api_down)
    monkeypatch.setattr(nbk, "_load_processed_series", lambda i: {"2026-10-01": 9.8})
    monkeypatch.setattr(fb, "inflation_expectations", lambda: ({"2026-10-01": 9.771523178807946, "2026-11-01": 11.42735042735043}, "url"))
    records, _ = nbk.fetch_inflation_expectations()
    assert records == [{"date": "2026-10-01", "value": 9.8}, {"date": "2026-11-01", "value": 11.4}]
    monkeypatch.setattr(nbk, "_load_processed_series", lambda i: {"2026-10-01": 9.7})
    with pytest.raises(validation.StructuralChangeError):
        nbk.fetch_inflation_expectations()


def test_loans_and_deposits_fall_back_only_when_the_api_does_not_answer(monkeypatch):
    monkeypatch.setattr(nbk, "_fetch_nbk_exact_row", _api_down)
    monkeypatch.setattr(nbk, "_load_processed_series", lambda i: {"2026-10-01": 13.4e6})
    monkeypatch.setattr(fb, "loans_stock", lambda: (fb.parse_loans_stock(LOANS_GRID), "url"))
    records, _ = nbk.fetch_loans_business_kzt()
    assert records[-1] == {"date": "2026-11-01", "value": 13597704.1361737}

    def client_error(*a, **k):
        resp = requests.Response()
        resp.status_code = 404
        raise requests.HTTPError(response=resp)
    monkeypatch.setattr(nbk, "_fetch_nbk_exact_row", client_error)
    with pytest.raises(requests.HTTPError):                 # an answer, not an outage: no fallback
        nbk.fetch_household_deposits_fixed_term_kzt()


def test_loan_months_missing_inside_the_api_series_are_filled_from_the_site(monkeypatch):
    api = [{"date": "2022-01-01", "value": 13.4e6}, {"date": "2022-04-01", "value": 13.6e6}]
    site = {"2022-01-01": 13.4e6, "2022-02-01": 13.45e6, "2022-03-01": 13.5e6, "2022-04-01": 13.6e6, "2022-05-01": 13.7e6}
    monkeypatch.setattr(fb, "loans_stock", lambda: ({"LOANS_BUSINESS_KZT": site}, "url"))
    records, manifest = nbk._fill_loan_months("LOANS_BUSINESS_KZT", (api, {"note": "API."}))
    assert [r["date"] for r in records] == ["2022-01-01", "2022-02-01", "2022-03-01", "2022-04-01"]   # not after the last
    assert "2022-02..2022-03, 2" in manifest["note"]
    monkeypatch.setattr(fb, "loans_stock", lambda: ({"LOANS_BUSINESS_KZT": {**site, "2022-04-01": 1.0}}, "url"))
    assert nbk._fill_loan_months("LOANS_BUSINESS_KZT", (api, {"note": "API."}))[0] == api               # disagreement: no fill


def test_a_site_request_that_times_out_is_tried_once_more(monkeypatch):
    calls = []

    class Resp:
        def raise_for_status(self):
            pass

    def get(url, **kw):
        calls.append(url)
        if len(calls) == 1:
            raise requests.ReadTimeout("read timeout=40")
        return Resp()
    monkeypatch.setattr(fb.requests, "get", get)
    assert isinstance(fb._get("https://nationalbank.kz/x"), Resp) and len(calls) == 2

    calls.clear()

    def always(url, **kw):
        calls.append(url)
        raise requests.ReadTimeout("read timeout=40")
    monkeypatch.setattr(fb.requests, "get", always)
    with pytest.raises(requests.ReadTimeout):
        fb._get("https://nationalbank.kz/x")
    assert len(calls) == fb.GET_TRIES

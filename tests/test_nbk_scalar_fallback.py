"""Site fallbacks for NBK scalar series from NBK's statistical xlsx files (scripts/fetchers/nbk_scalar_fallback.py),
used by update_nbk when the open-data API does not answer."""
import sys
from datetime import datetime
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
        update_nbk._fetch("NON_CASH_PAYMENTS_SHARE", _down)                   # no site source: fails as before

    def not_found():
        resp = requests.Response()
        resp.status_code = 404
        raise requests.HTTPError(response=resp)
    with pytest.raises(requests.HTTPError):
        update_nbk._fetch("IIP_NET", not_found)


def test_records_series_dates_flows_by_the_month_and_stocks_as_at_the_next():
    recs = [{"reporting_date": "2026-10-30 09:00:00", "v_e_t_p_usd": 8526, "meykam_volume": 23292365},
            {"reporting_date": "2026-11-28 09:20:00", "v_e_t_p_usd": 10485, "meykam_volume": None}]
    assert fb.records_series(recs, "v_e_t_p_usd", 1e6) == {"2026-10-01": 8526e6, "2026-11-01": 10485e6}
    assert fb.records_series(recs, "meykam_volume", 1.0, True) == {"2026-11-01": 23292365.0}
    with pytest.raises(validation.StructuralChangeError):
        fb.records_series(recs, "absent_field")


def test_otc_sheet_reads_the_interbank_purchases_of_each_currency():
    grid = [["Ежемесячные сведения по внебиржевым операциям за ноябрь 2026 года"], ["Наименование валюты", "Объем  сделки"],
            ["1. USD/KZT"], ["1.1. Межбанковские операции,всего", 39900.60786318, 41299.97, 447.725053801621, 448.02],
            ["1.1.1. с банками - резидентами", 3905.3, 3905.3, 451.6, 451.6], ["2. EUR"],
            ["1.1. Межбанковские операции,всего", 1017.81727792, 992.5, 498.823311902665, 498.9]]
    assert fb.parse_otc_sheet(grid) == {("2026-11-01", "VOL.USD"): 39900.60786318, ("2026-11-01", "RATE.USD"): 447.725053801621,
                                        ("2026-11-01", "VOL.EUR"): 1017.81727792, ("2026-11-01", "RATE.EUR"): 498.823311902665}


def test_national_fund_tables_treat_blanks_as_zero_and_drop_footnote_stars():
    page = ("<table><tr><th>Период</th><th>Трансферт</th><th>Другие</th><th>млн</th><th>млрд</th></tr>"
            "<tr><td>Октябрь 2026</td><td>233</td><td></td><td>430</td><td>193</td></tr>"
            "<tr><td>Ноябрь 2026</td><td>1 414*</td><td>-</td><td>830</td><td>369</td></tr></table>"
            "<table><tr><td>Ноябрь 2026</td><td>229</td><td>3 378</td><td>1 398</td><td>1 767</td><td>5 200</td></tr></table>")
    out = fb.parse_nf_page(page)
    assert out[("2026-11-01", "TRANSFERS")] == 1414.0 and out[("2026-10-01", "OTHER_OPS")] == 0.0
    assert out[("2026-11-01", "EQUITY_FAIR")] == 5200.0 and out[("2026-11-01", "KZT_ACCOUNT")] == 229.0


def test_pension_payments_are_stored_under_the_month_before_the_sheet_date():
    sheet = [["Сведения о пенсионных выплатах"], ["1", "2", "3", "4", "5"],
             ["100", "Выплаты пенсионных накоплений", "1074243", "6719692", "904637302"]]
    assert fb.parse_pension_payments({"01.11.2026": sheet, "Лист1": sheet}) == {"2026-10-01": 904637.302}


def test_bulletin_rows_are_found_inside_their_blocks():
    grid = [["4.1. Основные показатели платежной системы"], [None, 2025, "08.26", "09.26", "10.26", "07.26", "06.26", "05.26"],
            ["Платежные инструменты на территории Казахстана*"],
            ["Количество платежей  - всего, тыс. транзакций**", 1, 1, 1, 1379316.953, 1, 1, 1],
            ["Платежные карточки", 1, 1, 1, 1326078.219, 1, 1, 1],
            ["Объем платежей, всего, млн. теңге**", 1, 1, 1, 85168714.17562482, 1, 1, 1],
            ["Платежные карточки", 1, 1, 1, 19466959.22263206, 1, 1, 1],
            ["Количество отправленных переводов (всего,тыс.транзакций), в том числе ", 1, 1, 1, 72.739, 1, 1, 1],
            ["Количество полученных переводов (всего, тыс. транзакций), \nв том числе", 1, 1, 1, 41.993, 1, 1, 1],
            ["Объем отправленных переводов (всего, млн. теңге), в том числе ", 1, 1, 1, 36681.951836727, 1, 1, 1],
            ["Объем полученных переводов (всего, млн. теңге), в том числе", 1, 1, 1, 14155.009667122995, 1, 1, 1]]
    grid[7:7] = [["Платежные карточки***"],                               # the card block, between the instruments and the remittances
                 ["Количество платежей, всего, тыс. транзакций", 1, 1, 1, 1318699.231, 1, 1, 1],
                 ["безналичные платежи и переводы денег", 1, 1, 1, 1300725.787, 1, 1, 1],
                 ["безналичные платежи и переводы денег, в % к общему количеству", 1, 1, 1, 98.6, 1, 1, 1],
                 ["по выдаче наличности:", 1, 1, 1, 17973.444, 1, 1, 1],
                 ["по выдаче наличности в % к общему количеству", 1, 1, 1, 1.4, 1, 1, 1],
                 ["Объем платежей, всего, млн.теңге", 1, 1, 1, 19085632.720847, 1, 1, 1],
                 ["безналичные платежи и переводы денег", 1, 1, 1, 17068554.77733, 1, 1, 1],
                 ["безналичные платежи и переводы денег, в % к общему объему", 1, 1, 1, 89.4, 1, 1, 1],
                 ["по выдаче наличности:", 1, 1, 1, 2017077.943517, 1, 1, 1]]
    out = fb.parse_bulletin_payments(grid)
    assert out["CASHLESS_PAYMENTS_COUNT"]["2026-10-01"] == 1300725.787 and out["CASH_WITHDRAWALS_COUNT"]["2026-10-01"] == 17973.444
    assert out["CASHLESS_PAYMENTS_VALUE"]["2026-10-01"] == pytest.approx(17068.55477733)
    assert out["CASH_WITHDRAWALS_VALUE"]["2026-10-01"] == pytest.approx(2017.077943517)
    assert out["REMITTANCES_RECEIVED"]["2026-10-01"] == pytest.approx(14155.009667122995)
    assert out["PAYMENTS_TOTAL_COUNT"]["2026-10-01"] == 1379316.953
    assert out["PAYMENT_CARDS_VALUE"]["2026-10-01"] == pytest.approx(19466.95922263206)
    assert out["REMITTANCES_RECEIVED_COUNT"]["2026-10-01"] == 41.993 and "2025-01-01" not in out["REMITTANCES_SENT"]


def test_known_differences_are_neither_checked_nor_overwritten():
    stored = {**STORED, "2021-04-01": 7.0}
    merged, _, revised = fb.merge_release("PAYMENTS_TOTAL_COUNT", {**stored, "2025-01-01": 1.0},
                                          {**stored, "2025-01-01": 2.0}, 0.06)
    assert merged["2025-01-01"] == 1.0 and "2025-01-01" not in revised


def test_an_ended_series_is_kept_quietly_while_the_api_is_down(monkeypatch):
    """CAPITAL_ADEQUACY_RATIO and the four others stopped in 2024: nothing to fetch, nothing to report as failed."""
    import update_nbk
    from fetchers import nbk
    monkeypatch.setattr(nbk, "_load_processed_series", lambda ind: {"2023-10-01": 4.5, "2024-01-01": 4.95})
    monkeypatch.setattr(nbk, "_api_down", lambda exc: isinstance(exc, ConnectionError))

    def down():
        raise ConnectionError("data.nationalbank.kz unreachable")

    metas = {"BANK_ROA": {"id": "BANK_ROA", "frequency": "quarterly", "lifecycle": "superseded", "superseded_by": "FSI_ROA",
                          "date_basis": "next_period_start"},
             "NPL_RATIO": {"id": "NPL_RATIO", "frequency": "quarterly", "lifecycle": "superseded_not_spliceable"},
             "GOLD_BULLION_SALES": {"id": "GOLD_BULLION_SALES", "frequency": "quarterly"}}
    monkeypatch.setattr(update_nbk, "_indicator_meta", lambda ind: metas[ind])
    records, manifest = update_nbk._fetch("NPL_RATIO", down)
    assert records == [{"date": "2023-10-01", "value": 4.5}, {"date": "2024-01-01", "value": 4.95}]
    assert "ended at the source (superseded_not_spliceable)" in manifest["note"]
    shifted, manifest = update_nbk._fetch("BANK_ROA", down)                       # back to the API's dating: update_nbk shifts it again
    assert [r["date"] for r in shifted] == ["2024-01-01", "2024-04-01"] and "see FSI_ROA" in manifest["note"]
    with pytest.raises(ConnectionError):
        update_nbk._fetch("GOLD_BULLION_SALES", down)                             # a living series without a site source still fails

    def changed():
        raise ValueError("the form changed")
    with pytest.raises(ValueError):
        update_nbk._fetch("NPL_RATIO", changed)                                   # only an outage is passed over


HEAD = [None, "Код строки", "Состояние на 01.10.2025", "Состояние на 01.01.2026", "Состояние на 01.04.2026", "Состояние на 01.07.2026"]


def test_external_debt_rows_are_sums_of_the_lines_of_the_standard_presentation():
    rows = [HEAD, ["Внешний долг", "1=2+3=\n4+18", 100.0, 101.0, 102.0, 103.0], ["межфирменная", "65=66+67", 40.0, 41.0, 42.0, 43.0]]
    assert fb.sum_lines(rows, (1, -65)) == {"2025-10-01": 60.0, "2026-01-01": 60.0, "2026-04-01": 60.0, "2026-07-01": 60.0}
    assert fb.sum_lines(rows, (1, 69)) == {}                               # a line not found: nothing, not a smaller sum


def _maturity_sheet(total):
    return [["Краткосрочный внешний долг"], ["млн. долл. США"], [None, datetime(2026, 10, 1)],
            ["ВСЕГО краткосрочный внешний долг (по сроку)", total], ["Краткосрочный долг по первоначальному сроку2", 60.0],
            ["Долгосрочный долг, подлежащий погашению в течение года и менее", 40.0],
            ["Органы государственного управления", 10.0], ["Краткосрочный долг по первоначальному сроку", 1.0],
            ["Центральный Банк", 5.0], ["Банки", 25.0], ["Другие сектора", 30.0], ["Прямые инвестиции: межфирменная", 30.0],
            ["Всего краткосрочный внешний долг, включая вознаграждение", 140.0]]


def test_debt_due_within_a_year_is_one_date_that_must_add_up():
    site = fb.parse_due_within_year(_maturity_sheet(100.0))
    assert site == {"2026-10-01": 100.0}
    with pytest.raises(validation.StructuralChangeError):
        fb.parse_due_within_year(_maturity_sheet(104.0))
    _, added, _ = fb.merge_release("EXTERNAL_DEBT_DUE_WITHIN_YEAR", STORED, site, 0.01)
    assert added == ["2026-10-01"]
    with pytest.raises(validation.StructuralChangeError):                  # any other series needs shared dates
        fb.merge_release("EXTERNAL_DEBT_BANKS", STORED, site, 0.01)


def test_debt_by_instrument_has_no_site_source():
    """The site prints intercompany debt undivided, so these four would lose about 86 bn USD of it."""
    assert not any(fb.has_fallback(f"EXTERNAL_DEBT_{k}") for k in ("LOANS", "DEBT_SECURITIES", "TRADE_CREDITS", "OTHER_LIABILITIES"))

"""Gaps closed on 2027-01-02: announcement dates of the base-rate decisions, seven months of payment instruments that the
NBK API never returned, October 2025 of the retail volume index."""
import csv
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fetchers import bns, nbk, nbk_decisions as nd, nbk_scalar_fallback as fb, nbk_site_fallback as site  # noqa: E402
from lib import validation  # noqa: E402

GAP = ["2025-09-01", "2025-10-01", "2025-11-01", "2025-12-01", "2026-01-01", "2026-02-01", "2026-03-01"]


def _series(agency, indicator):
    with (ROOT / "data" / "processed" / agency / f"{indicator.lower()}.csv").open(encoding="utf-8") as f:
        return {r["date"]: float(r["value"]) for r in csv.DictReader(f)}


# ---------------------------------------------------------------- announcement dates

def test_every_base_rate_decision_has_its_announcement_date():
    table, base = nd.load_table(), _series("nbk", "BASE_RATE")
    shared = set(table) & set(base)
    assert len(shared) >= 93 and set(base) - set(table) == set()
    assert all(float(table[d]["rate"]) == base[d] for d in shared)
    leads = {d: (date.fromisoformat(d) - date.fromisoformat(r["announced"])).days for d, r in table.items()}
    assert all(0 <= n <= nd.MAX_LEAD for n in leads.values())
    first = {d: n for d, n in leads.items() if d <= "2026-12-07"}
    assert sum(n > 0 for n in first.values()) == 89
    assert sorted(d for d in first if d[:7] != table[d]["announced"][:7]) == [
        "2024-06-03", "2024-09-02", "2024-12-02", "2025-09-02", "2025-12-01"]
    assert table["2026-12-07"]["announced"] == "2026-12-04" and table["2022-02-24"]["announced"] == "2022-02-24"


def test_the_series_is_the_table_by_announcement_date():
    table, series = nd.load_table(), _series("nbk", "BASE_RATE_ANNOUNCED")
    assert series == {r["announced"]: float(r["rate"]) for r in table.values()} and len(series) == len(table)


PAGE = ('<table><tr><th>Дата установления базовой ставки</th><th>Размер</th><th>Коридор</th></tr>'
        '<tr><td>25.01.2027</td><td>15,50</td><td>14,50 - 16,50</td><td><a href="/file/download/1">Пресс-релиз</a>'
        '<a href="/file/download/2">Заявление Председателя</a></td></tr>'
        '<tr><td>12.03.2027*</td><td></td><td></td><td></td></tr></table>')
TEXT = "ПРЕСС-РЕЛИЗ О снижении базовой ставки до 15,50% 22 января 2027 г. г. Астана … Очередное решение 12 марта 2027 года"


@pytest.fixture
def new_decision(monkeypatch, tmp_path):
    monkeypatch.setattr(nd, "TABLE", tmp_path / "t.csv")
    monkeypatch.setattr(site, "schedule_rubrics", lambda page: {2027: "1"})
    monkeypatch.setattr(site, "_schedule_page", lambda rubric: PAGE)
    monkeypatch.setattr(nd.raw_store, "save_raw_bytes", lambda *a, **k: None)
    monkeypatch.setattr(nd.raw_store, "write_download_manifest", lambda *a, **k: None)
    monkeypatch.setattr(nd, "release_text", lambda content: TEXT)
    opened = []

    class Resp:
        content = b"%PDF"
    monkeypatch.setattr(site, "_get", lambda url, params=None: opened.append(url) or Resp())
    return opened


def test_a_new_decision_is_read_once_and_planned_meetings_are_skipped(new_decision):
    rows, added = nd.update_table([2027])
    assert added == ["2027-01-25"] and rows["2027-01-25"]["announced"] == "2027-01-22"
    assert nd.update_table([2027])[1] == [] and new_decision == ["https://nationalbank.kz/file/download/1"]


def test_a_release_that_does_not_fit_its_decision_stops():
    assert nd.announced_on(TEXT, "2027-01-25", 15.5, "u") == "2027-01-22"
    for text, effective, rate in ((TEXT, "2027-03-15", 15.5), (TEXT, "2027-01-20", 15.5), (TEXT, "2027-01-25", 15.0), ("", "2027-01-25", 15.5)):
        with pytest.raises(validation.StructuralChangeError):
            nd.announced_on(text, effective, rate, "u")


# ---------------------------------------------------------------- payments

def test_payment_months_are_complete_and_cards_add_up():
    for kind, tolerance in (("COUNT", 0.5), ("VALUE", 0.01)):
        cards, cashless, cash = (_series("nbk", f"{n}_{kind}") for n in ("PAYMENT_CARDS", "CASHLESS_PAYMENTS", "CASH_WITHDRAWALS"))
        assert set(GAP) <= set(_series("nbk", f"PAYMENTS_TOTAL_{kind}"))
        for d in GAP:
            assert cards[d] == pytest.approx(cashless[d] + cash[d], abs=tolerance), d


MONTHS = [f"2025-{m:02d}-01" for m in range(1, 13)] + [f"2026-{m:02d}-01" for m in range(1, 13)]
FULL = {d: 100.0 + i for i, d in enumerate(MONTHS)}
API = {d: v for d, v in FULL.items() if d not in GAP}


def test_the_site_path_fills_the_inner_months_of_payment_series_only():
    merged, added, _ = fb.merge_release("CASHLESS_PAYMENTS_VALUE", API, FULL, 0.06)
    assert merged == FULL and added == GAP
    assert fb.merge_release("REMITTANCES_SENT", API, FULL, 0.06)[0] == API


def _api(monkeypatch, reader, stored):
    monkeypatch.setitem(fb.SOURCES, "CASHLESS_PAYMENTS_VALUE", (reader, 0.06, "the bulletin"))
    monkeypatch.setattr(nbk, "_load_processed_series", lambda ind: dict(stored))
    records, manifest = fb.fill_api_gaps("CASHLESS_PAYMENTS_VALUE", [{"date": d, "value": v} for d, v in API.items()], {"note": "n"})
    return {r["date"]: r["value"] for r in records}, manifest["note"]


def test_the_api_path_keeps_the_filled_months(monkeypatch):
    """When the API answers again, still without the seven months, they must not disappear."""
    def down():
        raise ConnectionError("nationalbank.kz")
    filled, note = _api(monkeypatch, lambda: (FULL, "url"), API)
    assert filled == FULL and "2025-09" in note
    assert _api(monkeypatch, down, FULL)[0] == FULL                                # the site down: as stored
    wrong = {d: v * 2 for d, v in FULL.items()}
    assert _api(monkeypatch, lambda: (wrong, "url"), FULL)[0] == FULL              # the site disagrees: not used
    assert _api(monkeypatch, down, API) == (API, "n")                              # nothing known: the API's answer as it is


def test_a_complete_api_answer_is_left_alone(monkeypatch):
    records = [{"date": d, "value": v} for d, v in FULL.items()]
    monkeypatch.setattr(nbk, "_load_processed_series", lambda ind: pytest.fail("not needed"))
    assert fb.fill_api_gaps("CASHLESS_PAYMENTS_VALUE", records, {})[0] is records


# ---------------------------------------------------------------- retail volume index

def test_october_2025_of_the_retail_index_is_the_bulletins():
    assert _series("bns", "RETAIL_TRADE_INDEX_MONTHLY")["2025-10-01"] == 108.7
    assert _series("bns", "RETAIL_TRADE_INDEX_YTD")["2025-10-01"] == 107.4


def test_the_archived_edition_is_read_and_another_month_is_refused():
    content = next((ROOT / "data" / "raw" / "bns").glob("bns_retail_trade_index_monthly_354950_*.xls")).read_bytes()
    if content.startswith(b"version https://git-lfs"):
        pytest.skip("LFS content not fetched")
    row = bns.parse_archived_retail_index(content, "2025-10-01", "u")
    assert row[bns.LOCAL_MARKET_COL_MONTH_YOY] == 108.7 and row[bns.LOCAL_MARKET_COL_YTD_YOY] == 107.4
    with pytest.raises(validation.StructuralChangeError):
        bns.parse_archived_retail_index(content, "2025-11-01", "u")
    assert bns._retail_index_from_archive("X", 2, {"2025-10-01"}) == {}            # stored already: not downloaded


def test_april_2026_of_the_state_budget_stays_missing_until_minfin_posts_it():
    vat = _series("minfin", "STATE_VAT_YTD")
    assert vat["2026-03-01"] < vat["2026-05-01"]

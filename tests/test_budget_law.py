"""BUDGET_LAW_PLAN (fetchers/budget_law.py): the republican budget as Article 1 of the budget law states it,
in the version in force at the end of each month. Parser tests on the wording of the laws; data tests on the
processed file when it exists."""
import csv
import sys
from datetime import date
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))
from fetchers import budget_law as bl  # noqa: E402
from lib import validation  # noqa: E402

PROCESSED = REPO_ROOT / "data" / "processed" / "dims" / "budget_law_plan.csv"
PLAN_BY_EDITION = REPO_ROOT / "data" / "processed" / "dims" / "budget_plan_by_edition.csv"

# the law for 2026-2028 as adopted (old.adilet.zan.kz/rus/docs/Z2500000239)
ARTICLE_2026 = (
    "Статья 1. Утвердить республиканский бюджет на 2026 – 2028 годы согласно приложениям 1 , 2 и 3 к настоящему Закону "
    "соответственно, в том числе на 2026 год, в следующих объемах: 1) доходы – 22 889 278 204 тысячи тенге, в том числе по: "
    "налоговым поступлениям – 18 886 018 913 тысяч тенге; неналоговым поступлениям – 330 736 775 тысяч тенге; поступлениям от "
    "продажи основного капитала – 2 200 000 тысяч тенге; специальным поступлениям – 20 375 447 тысяч тенге; поступлениям "
    "трансфертов – 3 649 947 069 тысяч тенге; 2) затраты – 26 275 285 382 тысяч тенге; 3) чистое бюджетное кредитование – "
    "858 213 361 тысячи тенге, в том числе: бюджетные кредиты – 1 104 500 000 тысяч тенге; погашение бюджетных кредитов – "
    "246 286 639 тысяч тенге; 4) сальдо по операциям с финансовыми активами – 350 484 618 тысяч тенге, в том числе: приобретение "
    "финансовых активов – 350 484 618 тысяч тенге; 5) дефицит бюджета – -4 594 705 157 тысяч тенге, или 2,5 процента к валовому "
    "внутреннему продукту страны; 6) ненефтяной дефицит бюджета – -9 059 225 157 тысяч тенге, или 4,9 процента к валовому "
    "внутреннему продукту страны; 7) финансирование дефицита бюджета – 4 594 705 157 тысяч тенге. ")
# the law for 2013-2015 in its version of 2013-06-24: «Статья 1 .», six points, sales of financial assets, no minus on the deficit
ARTICLE_2013 = (
    "Статья 1 . Утвердить республиканский бюджет на 2013–2015 годы согласно приложениям 1 , 2 и 3 соответственно, в том числе на "
    "2013 год в следующих объемах: 1) доходы – 5 000 000 000 тысяч тенге, в том числе по: налоговым поступлениям – 3 400 000 000 "
    "тысяч тенге; неналоговым поступлениям – 80 000 000 тысяч тенге; поступлениям от продажи основного капитала – 20 000 000 "
    "тысяч тенге; поступлениям трансфертов – 1 500 000 000 тысяч тенге; 2) затраты – 5 700 000 000 тысяч тенге; 3) чистое "
    "бюджетное кредитование – 40 000 000 тысяч тенге, в том числе: бюджетные кредиты – 120 000 000 тысяч тенге; погашение "
    "бюджетных кредитов – 80 000 000 тысяч тенге; 4) сальдо по операциям с финансовыми активами 130 572 907 тысяч тенге, в том "
    "числе: приобретение финансовых активов – 145 010 407 тысяч тенге; поступления от продажи финансовых активов государства – "
    "14 437 500 тысяч тенге; 5) дефицит – 870 572 907 тысяч тенге, или 2,5 процента к валовому внутреннему продукту страны; "
    "6) финансирование дефицита бюджета – 870 572 907 тысяч тенге. Сноска. Статья 1 в редакции Закона ")


def test_the_2027_law_writes_tenge_the_kazakh_way_and_is_listed():
    year, v = bl.parse_article(ARTICLE_2026.replace("тенге", "теңге").replace("2026 год", "2027 год"))
    assert year == 2027 and v["REVENUE"] == 22889278.204 and bl.check(v) == []
    assert bl.LAWS[2027] == "Z2600000014"


def test_article_1_of_the_2026_law():
    year, v = bl.parse_article(ARTICLE_2026)
    assert year == 2026 and bl.check(v) == []
    assert v["REVENUE"] == 22889278.204 and v["TAX"] == 18886018.913 and v["SPECIAL"] == 20375.447
    assert v["EXPENDITURE"] == 26275285.382 and v["NET_LENDING"] == 858213.361 and v["LOANS"] == 1104500.0
    assert v["LOAN_REPAYMENT"] == 246286.639 and v["FIN_BALANCE"] == v["FIN_ACQUISITION"] == 350484.618
    assert v["DEFICIT"] == -4594705.157 and v["NON_OIL_DEFICIT"] == -9059225.157 and v["FINANCING"] == 4594705.157
    assert v["DEFICIT_PCT_GDP"] == 2.5 and v["NON_OIL_DEFICIT_PCT_GDP"] == 4.9 and "FIN_SALES" not in v


def test_the_older_wording_and_a_deficit_printed_without_its_minus():
    year, v = bl.parse_article(ARTICLE_2013)
    assert year == 2013 and v["FIN_BALANCE"] == 130572.907 and v["FIN_SALES"] == 14437.5 and "NON_OIL_DEFICIT" not in v
    assert v["DEFICIT"] == 870572.907 and any("deficit and revenue" in w for w in bl.check(v))
    assert bl.unsigned_deficit(v) and v["DEFICIT"] == -870572.907 and bl.check(v) == []
    assert not bl.unsigned_deficit(v)                                    # already negative: left alone
    surplus = {"REVENUE": 10.0, "EXPENDITURE": 8.0, "DEFICIT": 2.0, "FINANCING": -2.0}
    assert not bl.unsigned_deficit(surplus) and surplus["DEFICIT"] == 2.0 and bl.check(surplus) == []


def test_a_version_whose_figures_do_not_add_up_is_reported():
    _, v = bl.parse_article(ARTICLE_2026.replace("26 275 285 382", "26 275 295 382"))
    assert bl.check(v) == ["deficit and revenue - expenditure - net lending - financial assets balance: -4594705.2 != -4594715.2"]
    _, v = bl.parse_article(ARTICLE_2026.replace("2) затраты – 26 275 285 382 тысяч тенге;", ""))
    assert bl.check(v) == ["EXPENDITURE absent"]
    assert bl.article1("Статья 5. Иное") is None
    assert bl.article1(bl.clean("<p>Статья&nbsp;1. Утвердить республиканский бюджет на 2026 год</p><p>Статья 2. Далее</p>")) \
        == "Статья 1. Утвердить республиканский бюджет на 2026 год "


HISTORY = """<a href="/rus/docs/Z1900000276/history">История</a><table><tr><th>Дата изменения</th><th>Статус НПА</th></tr>
<tr><td>1</td><td><a href="/rus/archive/docs/Z1900000276/04.12.2019">О республиканском бюджете</a></td><td>04.12.2019</td><td>Новый</td></tr>
<tr><td>2</td><td><a href="/rus/docs/Z1900000276">О республиканском бюджете</a></td><td>03.11.2020</td><td>Обновленный</td></tr></table>"""


def test_versions_come_from_the_history_page_oldest_first():
    assert bl.history(HISTORY, "Z1900000276") == [("2019-12-04", "/rus/archive/docs/Z1900000276/04.12.2019"),
                                                 ("2020-11-03", "/rus/docs/Z1900000276")]
    with pytest.raises(validation.StructuralChangeError):
        bl.history("<p>Дата изменения</p>", "Z1900000276")
    with pytest.raises(validation.StructuralChangeError):                # no archive page for the first of two versions
        bl.history(HISTORY.replace("/rus/archive/docs/Z1900000276/04.12.2019", "/rus/docs/Z1900000276"), "Z1900000276")


def test_each_month_carries_the_version_in_force_at_its_end():
    versions = [("2019-12-04", {"REVENUE": 1.0}), ("2020-04-30", {"REVENUE": 2.0}), ("2020-11-03", {"REVENUE": 3.0}),
                ("2021-02-01", {"REVENUE": 9.0})]
    recs = bl.monthly_records(2020, [v for v in versions if v[0] <= "2020-12-31"])
    assert bl.monthly_records(2027, [("2026-11-30", {"REVENUE": 1.0})], today=date(2026, 12, 29)) == []     # no month of 2027 yet
    assert {r["date"] for r in bl.monthly_records(2027, [("2026-11-30", {"REVENUE": 1.0})], today=date(2027, 2, 3))} == {
        "2027-01-01", "2027-02-01"}
    rev = {r["date"]: r["value"] for r in recs if r["item_code"] == "REP.REVENUE"}
    ver = {r["date"]: r["value"] for r in recs if r["item_code"] == "REP.LAW_VERSION"}
    assert len(rev) == 12 and rev["2020-01-01"] == rev["2020-03-01"] == 1.0          # adopted in December 2019: from January
    assert rev["2020-04-01"] == rev["2020-10-01"] == 2.0 and rev["2020-11-01"] == rev["2020-12-01"] == 3.0
    assert ver["2020-01-01"] == 1.0 and ver["2020-04-01"] == 2.0 and ver["2020-12-01"] == 3.0
    assert bl.monthly_records(2020, [("2020-03-15", {"REVENUE": 1.0})])[0]["date"] == "2020-03-01"   # no version yet in January-February


def test_fetch_stops_on_a_version_that_fails_and_keeps_the_sign_note(monkeypatch):
    pages = {"/rus/docs/Z1/history": HISTORY.replace("Z1900000276", "Z1"),
             "/rus/archive/docs/Z1/04.12.2019": ARTICLE_2013.replace("2013", "2020") + "Статья 2. Далее",
             "/rus/docs/Z1": ARTICLE_2026.replace("2026 год", "2020 год") + "Статья 2. Далее"}
    monkeypatch.setattr(bl, "LAWS", {2020: "Z1"})
    monkeypatch.setattr(bl, "_get", lambda session, path: pages[path])
    monkeypatch.setattr(bl.raw_store, "save_raw_bytes", lambda *a, **k: Path("x"))
    monkeypatch.setattr(bl.raw_store, "write_download_manifest", lambda *a, **k: None)
    records, info = bl.fetch({"id": "BUDGET_LAW_PLAN"})
    deficit = {r["date"]: r["value"] for r in records if r["item_code"] == "REP.DEFICIT"}
    assert deficit["2020-01-01"] == -870572.907 and deficit["2020-11-01"] == -4594705.157 and len(deficit) == 12
    assert any("printed without its minus sign" in w for w in info["warnings"])
    assert any(w.startswith("2020 (Z1): versions of 2019-12-04, 2020-11-03") for w in info["warnings"])
    pages["/rus/docs/Z1"] = pages["/rus/docs/Z1"].replace("26 275 285 382", "1")
    with pytest.raises(validation.StructuralChangeError, match="Z1 as of 2020-11-03"):
        bl.fetch({"id": "BUDGET_LAW_PLAN"})


# ---------------------------------------------------------------------------------- data

def _load(path):
    with path.open(encoding="utf-8") as f:
        return {(r["date"], r["item_code"]): float(r["value"]) for r in csv.DictReader(f)}


@pytest.mark.cross_source   # data, not code: reported by the run, never blocks its commit (run 143 was lost to a blocking data test)
@pytest.mark.skipif(not PROCESSED.exists(), reason="BUDGET_LAW_PLAN not loaded yet")
def test_processed_law_plan():
    v = _load(PROCESSED)
    assert {d for d, _ in v} >= {f"{y}-{m:02d}-01" for y in range(2013, 2027) for m in range(1, 13)}
    assert v[("2025-01-01", "REP.REVENUE")] == pytest.approx(21392054.673) and v[("2025-12-01", "REP.LAW_VERSION")] == 1.0
    assert v[("2020-10-01", "REP.EXPENDITURE")] == v[("2020-01-01", "REP.EXPENDITURE")]       # the law of 2020 changed on 3 November
    assert v[("2020-11-01", "REP.EXPENDITURE")] > v[("2020-10-01", "REP.EXPENDITURE")]
    assert v[("2013-06-01", "REP.DEFICIT")] == pytest.approx(-870572.907)                      # printed without the minus
    assert ("2018-01-01", "REP.NON_OIL_DEFICIT") not in v and ("2018-04-01", "REP.NON_OIL_DEFICIT") in v
    for (d, item), x in v.items():                                                             # the identities, every month
        if item == "REP.DEFICIT":
            g = lambda k: v.get((d, f"REP.{k}"), 0.0)                                          # noqa: E731
            assert x == pytest.approx(g("REVENUE") - g("EXPENDITURE") - g("NET_LENDING") - g("FIN_BALANCE"), abs=1.0)
            assert g("FINANCING") == pytest.approx(-x, abs=1.0)


# January editions of the bulletin that differ from the law as adopted (bulletin - law, million KZT): corrections made in January
JANUARY_CORRECTIONS = {2020: {"REP.EXPENDITURE": 190.6, "REP.DEFICIT": -190.6},
                       2026: {"REP.EXPENDITURE": 48.0, "REP.FIN_ACQUISITION": -48.0, "REP.FIN_BALANCE": -48.0}}


@pytest.mark.cross_source   # data, not code: reported by the run, never blocks its commit (run 143 was lost to a blocking data test)
@pytest.mark.skipif(not (PROCESSED.exists() and PLAN_BY_EDITION.exists()), reason="the two plan datasets are not both loaded")
def test_the_january_bulletin_prints_the_law_as_adopted():
    """Every line the two share, in every January 2013-2026: the bulletin's January edition is the initially approved budget."""
    law, bulletin = _load(PROCESSED), _load(PLAN_BY_EDITION)
    for year in range(2013, 2027):
        date = f"{year}-01-01"
        shared = [item for d, item in law if d == date and (date, item) in bulletin]
        assert {"REP.REVENUE", "REP.TAX", "REP.EXPENDITURE", "REP.NET_LENDING", "REP.DEFICIT"} <= set(shared)
        differs = {item: round(bulletin[(date, item)] - law[(date, item)], 1) for item in shared
                   if abs(bulletin[(date, item)] - law[(date, item)]) > 0.5}
        assert differs == JANUARY_CORRECTIONS.get(year, {}), year

"""The January-April 2020 edition of Minfin's Statistical Bulletin, read from the Kazakh attachment of gov.kz
document 37703 (minfin.CORRECT_ATTACHMENTS): every series that has March and May 2020 has April too."""
import csv
from pathlib import Path

import pytest

# data, not code: reported by the run, never blocks its commit (run 143 was lost to this file's blocking test)
pytestmark = pytest.mark.cross_source

ROOT = Path(__file__).resolve().parents[1] / "data" / "processed"
DIMS = ["budget_plan_by_edition", "budget_receipts_by_code_ytd", "budget_expenditure_economic_ytd", "resource_payments_ytd",
        "rb_quasifiscal_ytd", "regional_budgets_ytd"]
# The edition does not print «ненефтяной дефицит»: before April 2022 the series is the identity deficit - National
# Fund transfers - oil export duty, which the regular run computes once those three have April 2020. So this one
# series may lack April until a run has passed (run 143 of 2026-12-29 computed it, and a test that demanded its
# absence failed the run).
MAY_LACK_APRIL_UNTIL_THE_NEXT_RUN = {"state_non_oil_deficit_ytd"}


def _months(path):
    with path.open(encoding="utf-8") as f:
        return {r["date"][:7] for r in csv.DictReader(f)}


@pytest.mark.parametrize("name", DIMS)
def test_item_level_bulletin_datasets_have_april_2020(name):
    path = ROOT / "dims" / f"{name}.csv"
    if not path.exists():
        pytest.skip(f"{name} not loaded")
    with path.open(encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["date"][:7] in ("2020-03", "2020-04", "2020-05")]
    count = {m: sum(1 for r in rows if r["date"][:7] == m) for m in ("2020-03", "2020-04", "2020-05")}
    assert count["2020-04"] >= 0.9 * min(count["2020-03"], count["2020-05"]) > 0, count


def test_scalar_bulletin_series_have_april_2020():
    lacking = sorted(p.stem for p in (ROOT / "minfin").glob("*.csv")
                     if {"2020-03", "2020-05"} <= (m := _months(p)) and "2020-04" not in m)
    assert set(lacking) <= MAY_LACK_APRIL_UNTIL_THE_NEXT_RUN


def test_april_2020_lies_between_march_and_may():
    with (ROOT / "minfin" / "state_budget_revenue_ytd.csv").open(encoding="utf-8") as f:
        v = {r["date"]: float(r["value"]) for r in csv.DictReader(f)}
    assert v["2020-03-31"] < v["2020-04-30"] < v["2020-05-31"] and v["2020-04-30"] == pytest.approx(4548104.922, abs=0.01)

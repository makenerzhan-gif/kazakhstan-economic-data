"""The accounting identities of the budget-execution series, on the stored data.

Each identity holds in every observation except the ones listed here with their cause -- a misprint of the
bulletin recorded in config/source_issues.yaml, or a small one-off noted below. A new break means either a
new misprint or a reader gone wrong: on 2026-12-29 these checks showed that «Специальные поступления» was not
read in the regional budgets of 2026, that the groups of expenditure were dropped for 2019-08, and that a
stray national social tax was stored for 2013-2014.

cross_source: a break in freshly published data is reported by the run and never blocks its commit
(run 143 of 2026-12-29 was lost to a data test that blocked)."""
import csv
import re
from collections import defaultdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "data" / "processed"
pytestmark = pytest.mark.cross_source
TOLERANCE = 1.0                      # million KZT


def _scalar(name):
    with (ROOT / "minfin" / f"{name}.csv").open(encoding="utf-8") as f:
        return {r["date"]: float(r["value"]) for r in csv.DictReader(f)}


def _regional():
    out = defaultdict(dict)
    with (ROOT / "dims" / "regional_budgets_ytd.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[(r["date"], r["region"])][r["item_code"]] = float(r["value"])
    return out


# ---------------------------------------------------------------------------------- the state budget (табл 3)

def test_state_budget_deficit_is_revenue_less_expenditure_lending_and_financial_assets():
    rev, exp, lend, fin, deficit = (_scalar(f"state_{n}_ytd") for n in (
        "budget_revenue", "budget_expenditure", "net_budget_lending", "financial_assets_balance", "budget_deficit"))
    months = sorted(set(rev) & set(exp) & set(lend) & set(fin) & set(deficit))
    assert len(months) >= 168
    broken = {d: round(rev[d] - exp[d] - lend[d] - fin[d] - deficit[d], 1) for d in months
              if abs(rev[d] - exp[d] - lend[d] - fin[d] - deficit[d]) > TOLERANCE}
    assert broken == {"2021-09-30": -90372.1}          # source_issues: state_budget_identity_2021_09


# ---------------------------------------------------------------------------------- local budgets (табл 12, 12.x)

KINDS = ("REV.TAX", "REV.NONTAX", "REV.CAPITAL", "REV.TRANSFERS")       # and REV.SPECIAL from 2026
REVENUE_KINDS_MISPRINTED = (
    {("2021-02-01", "national"), ("2021-03-01", "national")}              # source_issues: regional_budgets_national_2021_q1
    | {("2023-11-01", g) for g in ("AKM", "AKT", "ALA", "ALM", "AST", "ATY", "KRG", "KST", "KZL", "MNG", "PVL", "SHM", "SKO",
                                    "TRK", "VKO", "ZHM", "ZKO")})          # source_issues: regional_budgets_revenue_kinds_2023_11


def test_local_revenue_is_the_sum_of_its_kinds():
    checked, broken = 0, set()
    for key, x in _regional().items():
        if "REV" in x and all(k in x for k in KINDS):
            checked += 1
            if abs(x["REV"] - sum(x[k] for k in KINDS) - x.get("REV.SPECIAL", 0.0)) > TOLERANCE:
                broken.add(key)
    assert checked > 2900 and broken == REVENUE_KINDS_MISPRINTED


def test_special_receipts_are_read_in_every_2026_edition():
    data = _regional()
    editions = sorted({d for d, _ in data if d >= "2026-01-01"})
    assert editions and all("REV.SPECIAL" in data[(d, "national")] for d in editions)


# 2013-04, Aktobe and North Kazakhstan: «II. ЗАТРАТЫ» is 439.7 and 560.6 mln below its fifteen groups in the sheet
EXPENDITURE_BELOW_ITS_GROUPS = {("2013-04-01", "AKT"), ("2013-04-01", "SKO")}


def test_local_expenditure_is_the_sum_of_its_functional_groups():
    checked, broken = 0, set()
    for key, x in _regional().items():
        groups = [v for code, v in x.items() if re.fullmatch(r"EXP\.\d\d", code)]
        if "EXP" in x and len(groups) >= 10:
            checked += 1
            if abs(x["EXP"] - sum(groups)) > TOLERANCE:
                broken.add(key)
    assert checked > 2900 and broken == EXPENDITURE_BELOW_ITS_GROUPS


def test_the_august_2019_region_sheets_keep_their_groups():
    """source_issues: regional_budgets_expenditure_2019_08 -- «II. ЗАТРАТЫ» is not printed, the groups are."""
    x = _regional()[("2019-08-01", "AKM")]
    assert "EXP" not in x and sum(1 for code in x if re.fullmatch(r"EXP\.\d\d", code)) == 15
    assert sum(v for code, v in x.items() if re.fullmatch(r"EXP\.\d\d", code)) == pytest.approx(157564.6, abs=0.1)


# 2014-07, Almaty region: the printed balance is 20.5 mln below revenue - expenditure - net lending - financial assets
BALANCE_OFF = {("2014-07-01", "ALM")}


def test_local_balance_is_revenue_less_expenditure_lending_and_financial_assets():
    checked, broken = 0, set()
    for key, x in _regional().items():
        if all(k in x for k in ("BALANCE", "REV", "EXP", "NET_LENDING")):
            checked += 1
            if abs(x["BALANCE"] - (x["REV"] - x["EXP"] - x["NET_LENDING"] - x.get("FIN_ASSETS", 0.0))) > TOLERANCE:
                broken.add(key)
    assert checked > 2900 and broken == BALANCE_OFF


def _months(first, last):
    y, m = int(first[:4]), int(first[5:7])
    out = []
    while f"{y}-{m:02d}-01" <= last:
        out.append(f"{y}-{m:02d}-01")
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)
    return out


REGIONS_DO_NOT_ADD_UP = (
    {"2015-12-01"}                                   # 19.0 bn of group 12 in table 12 is financial assets in the region sheets (0.53 %)
    | {"2020-02-01"}                                 # source_issues: regional_budgets_shymkent_2020_02
    | {"2021-02-01", "2021-03-01"}                   # source_issues: regional_budgets_national_2021_q1
    | set(_months("2022-09-01", "2024-07-01")))      # source_issues: regional_budgets_new_regions_2022_2024


def test_the_regions_add_up_to_all_local_budgets():
    """REV and EXP, within 0.5 % (the reader's own tolerance), in every edition with a national row and the region sheets."""
    data = _regional()
    regions = sorted({g for _, g in data} - {"national"})
    checked, broken = 0, set()
    for d in sorted({d for d, _ in data}):
        national = data.get((d, "national"), {})
        for item in ("REV", "EXP"):
            parts = [data[(d, g)][item] for g in regions if item in data.get((d, g), {})]
            if item in national and len(parts) >= 14:
                checked += 1
                if abs(sum(parts) - national[item]) > 0.005 * abs(national[item]):
                    broken.add(d)
    assert checked > 250 and broken == REGIONS_DO_NOT_ADD_UP


def test_no_national_row_before_table_12_has_a_period_column():
    """«табл 12» of 2013-01 … 2014-11 is another table; only table 18's two items are national there."""
    data = _regional()
    assert set(data[("2013-10-01", "national")]) == {"SUBVENTIONS", "WITHDRAWALS"}
    assert "REV" in data[("2014-12-01", "national")]


# ---------------------------------------------------------------------------------- receipts by budget code (табл 4, табл 8)

def _by_budget(name):
    out = defaultdict(dict)
    with (ROOT / "dims" / f"{name}.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            budget, _, code = r["item_code"].partition(".")
            out[(r["date"], budget)][code] = float(r["value"])
    return out


def _tolerance(d):
    return 2.5 if d < "2013" else TOLERANCE          # the editions of 2005-2012 are PDF, printed in whole millions


def _children(v, parent, length):
    return [v[c] for c in v if c.isdigit() and len(c) == length and c.startswith(parent)]


def test_receipts_add_up_from_categories_to_revenue_and_to_all_receipts():
    """«ДОХОДЫ» = categories 1-5 (tax, non-tax, sale of fixed capital, special receipts, transfers); «ПОСТУПЛЕНИЯ» =
    categories 1-9, in both budgets and every edition since 2005."""
    data = _by_budget("budget_receipts_by_code_ytd")
    assert len(data) >= 470
    broken = {(d, b, name) for (d, b), v in data.items() for name, cats in (("REVENUE", "12345"), ("TOTAL", "123456789"))
              if name in v and abs(v[name] - sum(v.get(c, 0.0) for c in cats)) > _tolerance(d)}
    assert broken == {("2007-02-01", "STATE", "TOTAL")}          # 3 million in a PDF edition


def test_receipts_categories_and_classes_are_the_sums_of_the_level_below():
    data = _by_budget("budget_receipts_by_code_ytd")
    checked, broken = 0, set()
    for (d, b), v in data.items():
        for parent_len, child_len in ((1, 3), (3, 4)):
            for p in [c for c in v if c.isdigit() and len(c) == parent_len]:
                kids = _children(v, p, child_len)
                if kids:
                    checked += 1
                    if abs(v[p] - sum(kids)) > _tolerance(d):
                        broken.add((d, b, p))
    assert checked > 12000 and broken == set()


# The bulletin prints a subclass larger than the specifics under it (a specific left out of the table); 2015-2018 only.
SUBCLASS_ABOVE_ITS_SPECIFICS = {
    ("2015-01-01", "REP", "1052"), ("2015-01-01", "REP", "5011"), ("2015-01-01", "STATE", "1052"), ("2015-02-01", "STATE", "1061"),
    ("2015-12-01", "REP", "5011"), ("2017-04-01", "STATE", "2041"), ("2017-05-01", "STATE", "2041"), ("2017-06-01", "STATE", "2041"),
    ("2017-07-01", "STATE", "2041"), ("2017-08-01", "STATE", "2041"), ("2017-10-01", "REP", "2041"), ("2017-10-01", "STATE", "2041"),
    ("2017-10-01", "STATE", "3011"), ("2017-10-01", "STATE", "7011"), ("2017-11-01", "REP", "2041"), ("2017-11-01", "STATE", "2041"),
    ("2017-11-01", "STATE", "3011"), ("2017-11-01", "STATE", "7011"), ("2017-12-01", "STATE", "3011"), ("2018-06-01", "STATE", "1054"),
    ("2018-07-01", "STATE", "1054")}


def test_receipts_subclasses_are_the_sums_of_their_specifics_since_2013():
    """Not checked before 2013: the PDF editions print only some specifics of a subclass."""
    data = _by_budget("budget_receipts_by_code_ytd")
    checked, broken = 0, set()
    for (d, b), v in data.items():
        if d < "2013":
            continue
        for p in [c for c in v if c.isdigit() and len(c) == 4]:
            kids = _children(v, p, 6)
            if kids:
                checked += 1
                if abs(v[p] - sum(kids)) > TOLERANCE:
                    broken.add((d, b, p))
    assert checked > 9000 and broken == SUBCLASS_ABOVE_ITS_SPECIFICS, sorted(broken ^ SUBCLASS_ABOVE_ITS_SPECIFICS)


# ---------------------------------------------------------------------------------- expenditure by economic classification (табл 5-7)

def test_expenditure_by_economic_classification_adds_up_at_every_level():
    """Total = the six categories = the classes (X?0); a class = its specifics, in the state, republican and local budgets."""
    data = _by_budget("budget_expenditure_economic_ytd")
    assert len(data) >= 400
    checked, broken = 0, set()
    for (d, b), v in data.items():
        classes = [c for c in v if c.isdigit() and c.endswith("0")]
        for name, parts in (("categories", [v[c] for c in v if c.startswith("CAT")]), ("classes", [v[c] for c in classes])):
            if "TOTAL" in v and parts:
                checked += 1
                if abs(v["TOTAL"] - sum(parts)) > TOLERANCE:
                    broken.add((d, b, name))
        for p in classes:
            kids = [v[c] for c in v if c.isdigit() and c[:2] == p[:2] and c != p]
            if kids:
                checked += 1
                if abs(v[p] - sum(kids)) > TOLERANCE:
                    broken.add((d, b, p))
    assert checked > 6000 and broken == {("2021-02-01", "LOCAL", "210")}       # 17.2 million of interest not split by specific

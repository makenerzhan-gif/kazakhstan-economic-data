"""Source dates restated to the period an observation covers (audit 2026-09-25).

NBK open data stamps a flow or an average with the day AFTER its period: the
balance of payments for Q1 2020 arrives as report_date 2020-04-01. The values
were right and every lag built on them was one period off. `date_basis` in
indicators.yaml marks those series; `periods.apply_date_basis` moves them back.
Separately, `processed_store.write_processed` used to restate point-in-time
stocks to the period start, so the National Fund's end-of-June portfolio landed
on 1 April."""
import csv
import sys
from collections import defaultdict
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from lib import periods, processed_store  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
INDICATORS = yaml.safe_load((REPO_ROOT / "config" / "indicators.yaml").read_text(encoding="utf-8"))["indicators"]


def _processed(agency: str, indicator_id: str) -> dict[str, float]:
    path = REPO_ROOT / "data" / "processed" / agency / f"{indicator_id.lower()}.csv"
    with path.open(encoding="utf-8") as f:
        return {r["date"]: float(r["value"]) for r in csv.DictReader(f)}


def test_shift_back_one_period_crosses_year_boundaries():
    assert periods.shift_back_one_period("2020-04-01", "quarterly") == "2020-01-01"
    assert periods.shift_back_one_period("2021-01-01", "quarterly") == "2020-10-01"
    assert periods.shift_back_one_period("2021-02-15", "quarterly") == "2020-10-01"
    assert periods.shift_back_one_period("2026-08-01", "monthly") == "2026-07-01"
    assert periods.shift_back_one_period("2026-01-01", "monthly") == "2025-12-01"
    assert periods.shift_back_one_period("2026-01-01", "annual") == "2026-01-01"


def test_apply_date_basis_only_moves_marked_series():
    recs = [{"date": "2026-04-01", "value": 1.0}]
    assert periods.apply_date_basis(recs, "quarterly", None) == recs
    assert periods.apply_date_basis(recs, "quarterly", periods.NEXT_PERIOD_START) == [{"date": "2026-01-01", "value": 1.0}]


def test_every_date_basis_is_evidenced_and_applies_to_flows_only():
    marked = [i for i in INDICATORS if "date_basis" in i]
    assert len(marked) >= 30
    for i in marked:
        assert i["date_basis"] == periods.NEXT_PERIOD_START, i["id"]
        assert i.get("date_basis_evidence"), i["id"]
        assert i["frequency"] in periods.NORMALISED_FREQUENCIES, i["id"]
        # A stock "as at 1 July" is a correct point-in-time date; only flows and
        # averages have a covered period to move to.
        assert i.get("observation_type") != "point_in_time", i["id"]


# The NBK revises the balance of payments for the last three years or so, and the IMF's
# WEO and the NBK's open-data forms take a revision up at different times. On 2026-10-13
# the October WEO had 2023 at -8 284.3 mln USD -- the NBK's own workbook of 30.09.2026
# says -8 284.4 -- while form 324 still summed to -9 315.5, and the WEO's 2024 (-6 763.9)
# matched neither form 324 (-7 935.5) nor that workbook (-6 819.4). Both 2022 and every
# earlier year were equal in all three.
BOP_REVISION_WINDOW_YEARS = 3


@pytest.mark.cross_source
def test_quarterly_current_account_sums_to_the_imf_calendar_year():
    """The proof the shift is right: four quarters of a calendar year add up to the
    IMF's annual figure only after the relabelling (2020: -11 054.8 mln USD). Checked
    on the years both publications have settled, i.e. before the IMF's last
    BOP_REVISION_WINDOW_YEARS actual years, where the two vintages may differ."""
    quarters = _processed("nbk", "CURRENT_ACCOUNT_BALANCE")
    path = REPO_ROOT / "data" / "processed" / "imf" / "imf_current_account_usd.csv"
    with path.open(encoding="utf-8") as f:
        imf_rows = list(csv.DictReader(f))
    imf = {r["date"][:4]: float(r["value"]) / 1e6 for r in imf_rows}
    last_actual = max(int(r["date"][:4]) for r in imf_rows if r["transformation"] == "level")
    by_year = defaultdict(list)
    for d, v in quarters.items():
        by_year[d[:4]].append(v)
    checked = 0
    # formId=481 from 2000, 324 where 481 has no single amount (see nbk._bop_merge).
    for year in (str(y) for y in range(2000, last_actual - BOP_REVISION_WINDOW_YEARS + 1)):
        assert len(by_year[year]) == 4, year
        assert abs(sum(by_year[year]) - imf[year]) < 1.0, (year, sum(by_year[year]), imf[year])
        checked += 1
    assert checked >= 22, (last_actual, checked)


def test_year_to_date_pension_payments_restart_in_january():
    """With the source's next-month dating, the 1 January point held the whole
    previous year and decumulation produced a negative February."""
    series = sorted(_processed("nbk", "PENSION_PAYMENTS").items())
    for (d0, v0), (d1, v1) in zip(series, series[1:]):
        if d0[:4] == d1[:4]:
            assert v1 >= v0, (d0, v0, d1, v1)


def test_write_processed_keeps_a_point_in_time_stock_on_its_own_date(tmp_path, monkeypatch):
    monkeypatch.setattr(processed_store, "PROCESSED_ROOT", tmp_path)
    path = processed_store.write_processed(
        "minfin", "NATIONAL_FUND_GOLD", [{"date": "2026-06-30", "value": 1.0}], frequency="quarterly")
    assert path.read_text(encoding="utf-8").splitlines()[1].startswith("2026-06-30,")
    # A period-labelled series is still restated to the period start.
    path = processed_store.write_processed(
        "nbk", "CURRENT_ACCOUNT_BALANCE", [{"date": "2026-03-31", "value": 1.0}], frequency="quarterly")
    assert path.read_text(encoding="utf-8").splitlines()[1].startswith("2026-01-01,")


def test_year_to_date_series_say_so_in_the_transformation_column():
    for i in INDICATORS:
        if i.get("cumulation") != "year_to_date":
            continue
        path = REPO_ROOT / "data" / "processed" / i["agency"] / f"{i['id'].lower()}.csv"
        with path.open(encoding="utf-8") as f:
            labels = {r["transformation"] for r in csv.DictReader(f)}
        assert labels and all("year-to-date" in t for t in labels), (i["id"], labels)


def test_every_known_source_issue_names_a_real_series_and_pins_real_values():
    """config/source_issues.yaml lists what the official files get wrong; each entry must
    point at a series the pipeline carries, and when it pins values they must parse."""
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import build_project_knowledge as bpk
    dims_ids = {d["id"] for d in yaml.safe_load((REPO_ROOT / "config" / "dims.yaml").read_text(encoding="utf-8"))["datasets"]}
    known = {i["id"] for i in INDICATORS} | dims_ids
    issues = bpk.load_source_issues()
    assert issues
    for issue in issues:
        assert issue["kind"] in {"error", "break", "inconsistent", "preliminary", "caveat"}, issue["id"]
        assert issue["variable"] in known and all(v in known for v in issue.get("also", [])), issue["id"]
        assert issue.get("advice") and issue.get("evidence"), issue["id"]
        for obs in issue.get("observations") or []:
            float(obs["value"])
        assert bpk.issue_status(issue) in ("still in the data", "caveat") or "corrected" in bpk.issue_status(issue) or bpk.issue_status(issue).startswith("resolved --")


def test_source_issue_rows_stay_on_one_line_of_the_catalog_table():
    """A folded YAML `advice: >` ends in a newline; before 2026-12-04 it split each row of the catalog table in two."""
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import build_project_knowledge as bpk
    section = bpk.build_source_issues_section(bpk.load_source_issues())
    rows = [line for line in section.splitlines() if line.startswith("| ") and not line.startswith("| Variable")]
    assert rows and all(line.endswith(" |") for line in rows)
    assert not any(line.strip() == "|" for line in section.splitlines())


def test_gaps_inside_series_are_found_per_frequency():
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import build_project_knowledge as bpk
    assert bpk.series_gaps(["2022-01-01", "2022-04-01", "2022-05-01"], 12) == [("2022-02", "2022-03", 2)]
    assert bpk.series_gaps(["2020-01-01", "2020-04-01", "2021-01-01"], 4) == [("2020Q3", "2020Q4", 2)]
    assert bpk.series_gaps(["2004-12-31", "2011-12-31", "2012-12-31"], 1) == [("2005", "2010", 6)]
    assert bpk.series_gaps(["2024-01-01", "2024-02-01"], 12) == []                  # the ends are not gaps
    section = bpk.build_gaps_section(bpk.load_indicators(), bpk.load_source_issues())
    assert "## Gaps inside series" in section and "| OIL_EXPORTS_JODI | monthly |" in section

"""lib/history_guard: what a run did to the history that was already stored."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from lib import history_guard as g  # noqa: E402

HEAD = "date,value,transformation\n"


def _csv(rows):
    return HEAD + "".join(f"{d},{v},level\n" for d, v in rows)


def test_new_points_at_the_end_are_not_a_finding():
    old = _csv([("2026-01-01", 1), ("2026-02-01", 2)])
    assert g.compare(old, old + "2026-03-01,3,level\n") == []


def test_the_ardfm_shift_is_found_twice():
    """Rows shifted a month back on every run: the start moves and one value repeats."""
    old = _csv([(f"2026-{m:02d}-01", 795.9) for m in range(3, 6)] + [("2026-06-01", 800.1), ("2026-07-01", 801.0)])
    new = _csv([(f"2025-{m:02d}-01", 795.9) for m in range(9, 13)] + [(f"2026-{m:02d}-01", 795.9) for m in range(1, 6)]
               + [("2026-06-01", 800.1), ("2026-07-01", 801.0)])
    found = g.compare(old, new)
    assert any(f.startswith("start moved back from 2026-03-01 to 2025-09-01 (6 observations") for f in found)
    assert any(f.startswith("9 identical values in a row") and "before was 3" in f for f in found)


def test_inserted_and_removed_observations():
    old = _csv([("2026-01-01", 1), ("2026-03-01", 3), ("2026-04-01", 4)])
    new = _csv([("2026-01-01", 1), ("2026-02-01", 2), ("2026-04-01", 4), ("2026-05-01", 5)])
    assert g.compare(old, new) == ["1 observations inserted inside the stored span (2026-02-01..2026-02-01)",
                                   "1 stored observations removed (2026-03-01..2026-03-01)"]


def test_a_step_function_that_only_grows_at_the_end_is_not_flat_news():
    old = _csv([(f"2026-01-{d:02d}", 16.5) for d in range(1, 21)])
    new = _csv([(f"2026-01-{d:02d}", 16.5) for d in range(1, 29)])
    assert g.compare(old, new) == []


def test_item_level_files_report_start_and_removals_only():
    head = "date,region,item_code,item_name,value,transformation\n"
    old = head + "2026-01-01,national,A,a,1,level\n2026-02-01,national,A,a,2,level\n"
    new = head + "2025-12-01,national,A,a,0,level\n2026-01-01,national,A,a,1,level\n2026-01-01,national,B,b,1,level\n"
    assert g.compare(old, new) == ["start moved back from 2026-01-01 to 2025-12-01 (1 observations before the old start)",
                                   "1 stored observations removed (2026-02-01..2026-02-01)"]


def test_report_lines_and_no_git_is_no_finding(tmp_path, monkeypatch):
    assert g.report_lines([]) == []
    lines = g.report_lines([{"file": "ardfm/x.csv", "finding": "start moved back"}])
    assert lines[0] == "## Stored history changed shape" and "- **ardfm/x.csv**: start moved back" in lines
    monkeypatch.setattr(g, "REPO_ROOT", tmp_path)          # not a repository
    assert g.findings() == []


# ---------------------------------------------------------------------------------- enforce

import subprocess  # noqa: E402
from datetime import date  # noqa: E402

DIMS_HEAD = "date,region,item_code,item_name,value,transformation\n"


def _repo(tmp_path, monkeypatch, files, indicators="indicators: []\n", dims="datasets: []\n"):
    """A repository with `files` committed, config included; history_guard looks at it."""
    def git(*a):
        subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-q")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "t")
    for name, text in {**files, "config/indicators.yaml": indicators, "config/dims.yaml": dims}.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "base")
    monkeypatch.setattr(g, "REPO_ROOT", tmp_path)
    return tmp_path


def _items(rows):
    return DIMS_HEAD + "".join(f"{d},national,{i},{i.lower()},{v},level\n" for d, i, v in rows)


def test_a_dataset_that_loses_an_item_is_put_back(tmp_path, monkeypatch):
    """Run 141: TOTAL of INVESTMENT_BY_SOURCE_BY_REGION gone, the other items updated."""
    old = _items([("2024-12-31", "TOTAL", 10), ("2025-12-31", "TOTAL", 11), ("2025-12-31", "OWN", 7)])
    root = _repo(tmp_path, monkeypatch, {"data/processed/dims/inv.csv": old, "metadata/revisions/inv_revisions.jsonl": "{}\n"})
    (root / "data/processed/dims/inv.csv").write_text(_items([("2025-12-31", "OWN", 8), ("2026-12-31", "OWN", 9)]), encoding="utf-8")
    (root / "metadata/revisions/inv_revisions.jsonl").write_text("{}\n{}\n", encoding="utf-8")
    kept = g.enforce()
    assert [(k["file"], k["agency"], k["dataset"]) for k in kept] == [("dims/inv.csv", "dims", "INV")]
    assert "2 stored observations would be removed (2024-12-31..2025-12-31; items TOTAL)" in kept[0]["error"]
    assert (root / "data/processed/dims/inv.csv").read_text(encoding="utf-8") == old          # as committed
    assert (root / "metadata/revisions/inv_revisions.jsonl").read_text(encoding="utf-8") == "{}\n"
    assert g.enforce() == [] and g.findings() == []                                           # nothing left to report


def test_new_points_and_revised_values_pass(tmp_path, monkeypatch):
    old = _csv([("2026-01-01", 1), ("2026-02-01", 2)])
    root = _repo(tmp_path, monkeypatch, {"data/processed/bns/x.csv": old})
    new = _csv([("2025-12-01", 0), ("2026-01-01", 1.5), ("2026-02-01", 2), ("2026-03-01", 3)])
    (root / "data/processed/bns/x.csv").write_text(new, encoding="utf-8")
    assert g.enforce() == [] and (root / "data/processed/bns/x.csv").read_text(encoding="utf-8") == new


def test_a_series_allowed_to_lose_history_is_left_as_the_run_wrote_it(tmp_path, monkeypatch):
    old, new = _csv([("2026-01-01", 1), ("2026-02-01", 2)]), _csv([("2026-02-01", 2)])
    dims = ("datasets:\n  - {id: WDI, agency: wb, history_removal_ok: the source withdraws values}\n"
            "  - {id: ONCE, agency: bns, history_removal_ok: traced to the source, history_removal_ok_until: '2026-12-31'}\n")
    files = {f"data/processed/dims/{n}.csv": old for n in ("wdi", "once", "plain")}
    root = _repo(tmp_path, monkeypatch, files, dims=dims)
    for n in ("wdi", "once", "plain"):
        (root / f"data/processed/dims/{n}.csv").write_text(new, encoding="utf-8")
    assert [k["file"] for k in g.enforce(today=date(2026, 12, 31))] == ["dims/plain.csv"]
    (root / "data/processed/dims/plain.csv").write_text(new, encoding="utf-8")
    assert [k["file"] for k in g.enforce(today=date(2027, 1, 1))] == ["dims/once.csv", "dims/plain.csv"]   # the dated reason has run out
    assert (root / "data/processed/dims/wdi.csv").read_text(encoding="utf-8") == new


def test_a_derived_series_follows_its_inputs_unless_an_input_was_put_back(tmp_path, monkeypatch):
    old, new = _csv([("2026-01-01", 1), ("2026-02-01", 2)]), _csv([("2026-02-01", 2)])
    indicators = "indicators:\n  - {id: GAP, agency: bns, derived_from: {dataset: X}}\n"
    files = {"data/processed/derived/d.csv": old, "data/processed/bns/gap.csv": old, "data/processed/bns/input.csv": old}
    root = _repo(tmp_path, monkeypatch, files, indicators=indicators)
    (root / "data/processed/derived/d.csv").write_text(new, encoding="utf-8")
    (root / "data/processed/bns/gap.csv").write_text(new, encoding="utf-8")
    assert g.enforce() == []                                             # recomputed from inputs that changed: allowed
    (root / "data/processed/bns/input.csv").write_text(new, encoding="utf-8")
    assert [k["file"] for k in g.enforce()] == ["bns/input.csv", "bns/gap.csv", "derived/d.csv"]
    assert (root / "data/processed/derived/d.csv").read_text(encoding="utf-8") == old


def test_enforce_without_git_does_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "REPO_ROOT", tmp_path)
    assert g.enforce() == []


def test_the_config_of_this_repository_names_its_exemptions():
    allowed = g.exemptions(date(2026, 12, 29))
    assert allowed.get("wdi_kaz", "").startswith("The World Bank withdraws")
    assert allowed.get("hh_net_lending_gap") == "derived" and "investment_by_source_by_region" not in allowed


# ---------------------------------------------------------------- values (2026-12-29)

def _monthly(values, start=2024):
    return _csv([(f"{start + i // 12}-{i % 12 + 1:02d}-01", v) for i, v in enumerate(values)])


def test_values_moved_one_observation_along_the_dates_are_a_fault():
    """The ARDFM fault: every date carries the value of the month after it."""
    values = [100 + 3 * i + (i % 5) for i in range(24)]
    found = g.value_faults(_monthly(values), _monthly(values[1:] + [values[-1]]))
    assert len(found) == 1 and found[0].startswith("the stored values moved one observation earlier: 23 of 23 dates")
    later = g.value_faults(_monthly(values), _monthly([values[0]] + values[:-1]))
    assert len(later) == 1 and "one observation later" in later[0]


def test_a_unit_read_differently_is_a_fault_in_scalar_and_item_level_files():
    values = [1500.5 + 7 * i for i in range(20)]
    found = g.value_faults(_monthly(values), _monthly([v / 1000 for v in values]))
    assert found == ["20 of 20 stored observations changed by a factor of 10^-3 (2024-01-01..2025-08-01): a unit was read differently"]
    rows = [(f"2025-{m:02d}-01", item, 10.0 * m + n) for m in range(1, 13) for n, item in enumerate(("A", "B"))]
    assert g.value_faults(_items(rows), _items([(d, i, v * 1000) for d, i, v in rows]))[0].startswith("24 of 24 stored observations changed by a factor of 10^3")
    assert g.value_faults(_items(rows), _items([(d, i, v * 1000 if i == "A" else v) for d, i, v in rows])) == []      # one item of two: not the file


def test_what_a_source_does_to_its_history_is_not_a_fault():
    values = [100 + 3 * i + (i % 5) for i in range(36)]
    old = _monthly(values)
    assert g.value_faults(old, _monthly([v * 1.013 for v in values])) == []                 # every value revised
    assert g.value_faults(old, _monthly([v * 100 / values[12] for v in values])) == []      # an index rebased
    assert g.value_faults(old, _monthly([v + (5 if i > 20 else 0) for i, v in enumerate(values)])) == []
    assert g.value_faults(old, _monthly(values + [values[-1]] * 9)) == []                   # new points, even flat ones
    assert g.value_faults(old, _monthly(values[:30])) == []                                 # removals are removed_keys' business
    assert g.value_faults(_monthly([5.0] * 30), _monthly([5.0] * 30 + [6.0])) == []         # a constant series cannot shift
    short = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert g.value_faults(_monthly(short), _monthly(short[1:] + [5.0])) == []               # too few points to tell


def test_a_file_with_a_value_fault_is_put_back_unless_the_change_is_allowed(tmp_path, monkeypatch):
    values = [100 + 3 * i + (i % 5) for i in range(24)]
    old, new = _monthly(values), _monthly([v * 1000 for v in values])
    indicators = "indicators:\n  - {id: OK, agency: bns, history_change_ok: the source moved from million to thousand}\n"
    root = _repo(tmp_path, monkeypatch, {"data/processed/bns/x.csv": old, "data/processed/bns/ok.csv": old,
                                         "data/processed/derived/d.csv": old}, indicators=indicators)
    for name in ("bns/x.csv", "bns/ok.csv"):
        (root / "data/processed" / name).write_text(new, encoding="utf-8")
    kept = g.enforce()
    assert [k["file"] for k in kept] == ["bns/x.csv"]
    assert "changed by a factor of 10^3" in kept[0]["error"] and "history_change_ok" in kept[0]["error"]
    assert (root / "data/processed/bns/x.csv").read_text(encoding="utf-8") == old
    assert (root / "data/processed/bns/ok.csv").read_text(encoding="utf-8") == new


def test_the_ardfm_shift_of_2026_would_have_been_put_back(tmp_path, monkeypatch):
    """The stored rows a month back and one value repeated: `flat` alone blocks it."""
    old = _csv([(f"2025-{m:02d}-01", 700 + m) for m in range(1, 13)] + [(f"2026-{m:02d}-01", 795.9) for m in range(1, 4)]
               + [("2026-04-01", 800.1)])
    new = _csv([(f"2025-{m:02d}-01", 700 + m) for m in range(1, 7)] + [(f"2025-{m:02d}-01", 795.9) for m in range(7, 13)]
               + [(f"2026-{m:02d}-01", 795.9) for m in range(1, 4)] + [("2026-04-01", 800.1)])
    root = _repo(tmp_path, monkeypatch, {"data/processed/ardfm/x.csv": old})
    (root / "data/processed/ardfm/x.csv").write_text(new, encoding="utf-8")
    kept = g.enforce()
    assert len(kept) == 1 and "9 identical values in a row" in kept[0]["error"]

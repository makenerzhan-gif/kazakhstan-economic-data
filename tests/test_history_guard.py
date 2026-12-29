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

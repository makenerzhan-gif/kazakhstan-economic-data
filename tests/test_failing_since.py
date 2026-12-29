"""lib/run_report: for how many days a dataset has been failing (metadata/failing_since.json, «## Not updated for days»)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from lib import run_report as rr  # noqa: E402
from lib.pipeline_logging import LogEntry, RunLogger  # noqa: E402


def _e(source, dataset, status, action="update"):
    return LogEntry(timestamp="t", source=source, dataset=dataset, action=action, status=status, errors=["boom"] if status != "ok" else [])


def test_a_row_of_failures_keeps_its_first_day_and_ends_with_a_success():
    day1 = rr.failing_since([_e("nbk", "A", "error"), _e("nbk", "B", "ok"), _e("bns", "C", "structural_change")], {}, "2026-12-26")
    assert day1 == {"bns/C": "2026-12-26", "nbk/A": "2026-12-26"}
    day2 = rr.failing_since([_e("nbk", "A", "error"), _e("nbk", "B", "error"), _e("bns", "C", "ok")], day1, "2026-12-30")
    assert day2 == {"nbk/A": "2026-12-26", "nbk/B": "2026-12-30"}                      # A keeps its day, B starts, C is out
    day3 = rr.failing_since([_e("nbk", "B", "ok")], day2, "2027-01-02")
    assert day3 == {"nbk/A": "2026-12-26"}                                             # a dataset the run did not touch stays
    kept = rr.failing_since([_e("bns", "D", "ok"), _e("bns", "D", "error", action="history_guard")], {}, "2027-01-02")
    assert kept == {"bns/D": "2027-01-02"}                                             # put back by the history guard: not updated


def test_the_report_groups_by_source_and_leaves_out_what_failed_today_only():
    state = {"nbk/A": "2026-12-26", "nbk/B": "2026-12-28", "eec/X": "2026-12-23", "bns/NEW": "2026-12-30"}
    lines = rr.failing_lines(state, "2026-12-30")
    assert lines[0] == "## Not updated for days"
    items = [line for line in lines if line.startswith("- ")]
    assert items == ["- **eec**: 1 dataset(s), the longest for 7 days (since 2026-12-23): X",
                     "- **nbk**: 2 dataset(s), the longest for 4 days (since 2026-12-26): A, B"]
    assert rr.failing_lines({"bns/NEW": "2026-12-30"}, "2026-12-30") == []
    many = {f"nbk/S{i:02d}": "2026-12-26" for i in range(11)}
    assert rr.failing_lines(many, "2026-12-30")[4].endswith("S00, S01, S02, S03, S04, S05, S06, S07 … and 3 more")


def test_the_state_is_saved_and_read_back_and_a_damaged_file_is_an_empty_one(tmp_path):
    path = tmp_path / "failing_since.json"
    assert rr.load_failing(path) == {}
    rr.save_failing({"nbk/A": "2026-12-26"}, path)
    assert rr.load_failing(path) == {"nbk/A": "2026-12-26"}
    path.write_text("not json", encoding="utf-8")
    assert rr.load_failing(path) == {}


def test_a_committed_run_writes_the_state_and_the_section_reaches_the_issue(tmp_path, monkeypatch):
    import run_issue
    import update_all
    monkeypatch.setattr(update_all, "REPO_ROOT", tmp_path)
    (tmp_path / "metadata").mkdir()
    rr.save_failing({"nbk/A": "2026-12-01"}, tmp_path / "metadata" / "failing_since.json")
    logger = RunLogger(run_timestamp="t")
    logger.log(_e("nbk", "A", "error"))
    update_all._write_report("t", logger, unified_updated=True, tests_passed=True)
    assert rr.load_failing(tmp_path / "metadata" / "failing_since.json") == {"nbk/A": "2026-12-01"}
    report = next((tmp_path / "reports").glob("update_report_*.md")).read_text(encoding="utf-8")
    assert "## Not updated for days" in report and "- **nbk**: 1 dataset(s), the longest for" in report
    body = run_issue.body(report, "success", "https://example/run")
    assert "### Не обновляются несколько прогонов подряд (по источникам): 1" in body
    logger2 = RunLogger(run_timestamp="t")
    logger2.log(_e("nbk", "A", "ok"))
    update_all._write_report("t", logger2, unified_updated=True, tests_passed=False)          # not committed: the state stays
    assert rr.load_failing(tmp_path / "metadata" / "failing_since.json") == {"nbk/A": "2026-12-01"}

"""dims.detect_revisions with skip_latest_period: the period still being filled (Damu's approvals of the current year, a
year-to-date total every edition raises) is not logged as a revision; earlier periods are."""
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from lib import dims  # noqa: E402

OLD = [{"date": "2025-01-01", "region": "national", "item_code": "TOTAL", "value": "120.0"},
       {"date": "2026-01-01", "region": "national", "item_code": "TOTAL", "value": "45.040951"}]
NEW = [{"date": "2025-01-01", "region": "national", "item_code": "TOTAL", "value": 119.5},
       {"date": "2026-01-01", "region": "national", "item_code": "TOTAL", "value": 59.711349}]


def test_the_latest_period_is_skipped_only_when_asked():
    every = dims.detect_revisions("X", "damu", OLD, NEW, date(2026, 12, 11))
    assert sorted(r.period for r in every) == ["2025-01-01 TOTAL", "2026-01-01 TOTAL"]
    closed = dims.detect_revisions("X", "damu", OLD, NEW, date(2026, 12, 11), skip_latest_period=True)
    assert [r.period for r in closed] == ["2025-01-01 TOTAL"]        # a cancelled project in a past year is still a revision


def test_both_damu_datasets_skip_their_latest_period():
    cfg = {d["id"]: d for d in dims.load_config()["datasets"]}
    assert cfg["DAMU_SUBSIDISED_LOANS_ANNUAL"].get("revisions_skip_latest_period") is True
    assert cfg["DAMU_SUBSIDISED_LOANS_MONTHLY"].get("revisions_skip_latest_period") is True

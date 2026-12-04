"""The freshness check covers the item-level datasets of config/dims.yaml (added 2026-11-22: two Taldau regional
datasets had stopped at 2026-06 unnoticed)."""
import sys
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
from lib import staleness  # noqa: E402


def test_a_dims_dataset_past_its_limit_is_reported_unless_explained(tmp_path):
    for name, last in (("a_monthly", "2026-06-01"), ("b_monthly", "2026-10-01"), ("c_annual", "2019-12-31")):
        (tmp_path / f"{name}.csv").write_text(f"date,region,item_code,value\n2020-01-01,national,X,1\n{last},national,X,2\n", encoding="utf-8")
    datasets = [{"id": "A_MONTHLY", "agency": "bns", "frequency": "monthly"},
                {"id": "B_MONTHLY", "agency": "bns", "frequency": "monthly"},
                {"id": "C_ANNUAL", "agency": "bns", "frequency": "annual", "stale_ok": "historical by design"}]
    st = staleness.stale_datasets(datasets, today=date(2026, 11, 22), processed_root=tmp_path)
    assert [r["id"] for r in st] == ["C_ANNUAL", "A_MONTHLY"]
    assert [r["id"] for r in staleness.unexplained(st)] == ["A_MONTHLY"]


def test_every_stopped_dims_dataset_today_has_a_reason():
    """A new stop must be looked at: either fixed or explained with `stale_ok` in config/dims.yaml."""
    st = staleness.stale_datasets(today=date(2026, 11, 22))
    assert staleness.unexplained(st) == []


def test_a_reason_with_an_end_date_lapses_after_it(tmp_path):
    """`stale_ok_until`: the reason holds up to and including that date; after it the warning comes back by itself."""
    (tmp_path / "a_annual.csv").write_text("date,region,item_code,value\n2024-12-31,national,X,1\n", encoding="utf-8")
    ds = [{"id": "A_ANNUAL", "agency": "bns", "frequency": "annual",
           "stale_ok": "the 2025 edition is due on 30.04.2027", "stale_ok_until": "2027-05-15"}]
    held = staleness.stale_datasets(ds, today=date(2027, 5, 15), processed_root=tmp_path)
    assert staleness.unexplained(held) == [] and "expected by 2027-05-15" in held[0]["known"]
    lapsed = staleness.stale_datasets(ds, today=date(2027, 5, 16), processed_root=tmp_path)
    assert [r["id"] for r in staleness.unexplained(lapsed)] == ["A_ANNUAL"]
    assert staleness.stale_reason({"stale_ok_until": "2027-05-15"}, date(2027, 1, 1)) is None     # a date alone explains nothing


def test_end_dates_in_the_configs_are_dates_and_come_with_a_reason():
    import yaml
    for path, key in ((REPO / "config" / "indicators.yaml", "indicators"), (REPO / "config" / "dims.yaml", "datasets")):
        for entry in yaml.safe_load(path.read_text(encoding="utf-8"))[key]:
            if "stale_ok_until" in entry:
                date.fromisoformat(str(entry["stale_ok_until"]))
                assert entry.get("stale_ok"), entry["id"]


def test_nothing_is_stale_without_a_reason_on_the_day_of_the_change():
    """2026-12-04: the 19 annual BNS series waiting for their 2025 releases are explained until their dates."""
    import yaml
    inds = yaml.safe_load((REPO / "config" / "indicators.yaml").read_text(encoding="utf-8"))["indicators"]
    st = staleness.stale_series(inds, today=date(2026, 12, 4)) + staleness.stale_datasets(today=date(2026, 12, 4))
    assert staleness.unexplained(st) == []


def test_a_dataset_with_a_known_long_lag_is_checked_against_its_own_limit(tmp_path):
    (tmp_path / "lagging.csv").write_text("date,region,item_code,value\n2026-07-01,national,X,1\n", encoding="utf-8")
    plain = [{"id": "LAGGING", "agency": "eia", "frequency": "monthly"}]
    own = [{**plain[0], "stale_after_days": 240}]
    assert [r["id"] for r in staleness.stale_datasets(plain, today=date(2026, 12, 4), processed_root=tmp_path)] == ["LAGGING"]
    assert staleness.stale_datasets(own, today=date(2026, 12, 4), processed_root=tmp_path) == []
    assert [r["id"] for r in staleness.stale_datasets(own, today=date(2027, 3, 1), processed_root=tmp_path)] == ["LAGGING"]

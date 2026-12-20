"""Stored years a Taldau release stops returning are kept (keep_dropped_dates)."""
import csv
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import update_bns  # noqa: E402

TSA = ["TOURISM_VALUE_ADDED", "TOURISM_GDP_SHARE", "TOURISM_EMPLOYMENT", "TOURISM_EMPLOYMENT_SHARE",
       "TOURISM_INBOUND_CONSUMPTION", "TOURISM_OUTBOUND_CONSUMPTION"]


def test_dropped_dates_come_back_and_the_release_wins_on_shared_dates():
    release = [{"date": "2004-12-31", "value": 101.0}, {"date": "2021-12-31", "value": 573.0}]
    stored = [{"date": "2004-12-31", "value": "100.0", "transformation": "level"},
              {"date": "2011-12-31", "value": "364.0", "transformation": "level"},
              {"date": "2020-12-31", "value": "410.0", "transformation": "level"},
              {"date": "2021-12-31", "value": "572.0", "transformation": "level"}]
    merged, kept = update_bns.keep_dropped_dates(release, stored)
    assert kept == ["2011-12-31", "2020-12-31"]
    assert [(r["date"], r["value"]) for r in merged] == [
        ("2004-12-31", 101.0), ("2011-12-31", 364.0), ("2020-12-31", 410.0), ("2021-12-31", 573.0)]


def test_nothing_is_kept_when_the_release_carries_every_stored_date():
    release = [{"date": "2021-12-31", "value": 1.0}]
    merged, kept = update_bns.keep_dropped_dates(release, [{"date": "2021-12-31", "value": "2.0"}])
    assert kept == [] and merged == release


def test_tourism_satellite_account_keeps_its_2011_to_2020_years():
    indicators = {i["id"]: i for i in yaml.safe_load(
        (REPO_ROOT / "config" / "indicators.yaml").read_text(encoding="utf-8"))["indicators"]}
    for ind in TSA:
        assert indicators[ind].get("keep_dropped_dates"), ind
        path = REPO_ROOT / "data" / "processed" / "bns" / f"{ind.lower()}.csv"
        with path.open(encoding="utf-8") as f:
            years = {r["date"][:4] for r in csv.DictReader(f)}
        assert {"2011", "2014", "2016", "2017", "2018", "2019", "2020"} <= years, ind

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from lib import unified


def test_build_wide_pivots_correctly():
    long_rows = [
        {"date": "2026-01-01", "variable": "GDP_REAL", "value": "100"},
        {"date": "2026-01-01", "variable": "CPI", "value": "5"},
        {"date": "2026-02-01", "variable": "GDP_REAL", "value": "101"},
    ]
    fieldnames, rows = unified.build_wide(long_rows)
    assert fieldnames == ["date", "CPI", "GDP_REAL"]
    row0 = next(r for r in rows if r["date"] == "2026-01-01")
    assert row0["GDP_REAL"] == "100"
    assert row0["CPI"] == "5"
    row1 = next(r for r in rows if r["date"] == "2026-02-01")
    assert row1["CPI"] == ""  # missing for that date, not fabricated


def test_long_columns_match_spec():
    expected = [
        "date", "country", "region", "frequency", "variable", "value", "unit",
        "source", "source_version", "transformation", "last_updated",
    ]
    assert unified.LONG_COLUMNS == expected


def test_content_dates_move_only_when_the_content_does(tmp_path, monkeypatch):
    """macro_long.csv keeps a row's dates while the series' figures stay the same (metadata/content_dates.json)."""
    import json
    from datetime import date
    data = {"A_SERIES": [{"date": "2025-12-31", "value": "1.5", "transformation": "level"}]}
    monkeypatch.setattr(unified, "_load_processed_series", lambda agency, i: [dict(r) for r in data[i]])
    meta = tmp_path / "meta" / "bns"
    meta.mkdir(parents=True)
    (meta / "a_series.json").write_text(json.dumps({"download_date": "2026-12-01", "last_update_date": "2026-11-30"}))
    monkeypatch.setattr(unified, "METADATA_ROOT", tmp_path / "meta")
    cfg = [{"id": "A_SERIES", "agency": "bns", "frequency": "annual", "unit": "u"}]
    reg = tmp_path / "dates.json"
    first = unified.build_long(cfg, content_dates_path=reg, today=date(2026, 12, 3))     # a new series starts from its metadata
    assert first[0]["last_updated"] == first[0]["source_version"] == "2026-11-30"
    (meta / "a_series.json").write_text(json.dumps({"download_date": "2026-12-06", "last_update_date": "2026-12-06"}))
    again = unified.build_long(cfg, content_dates_path=reg, today=date(2026, 12, 6))     # same figures re-downloaded
    assert again == first
    before = reg.read_text(encoding="utf-8")
    data["A_SERIES"][0]["value"] = "1.6"                                                 # the source revised the value
    later = unified.build_long(cfg, content_dates_path=reg, today=date(2026, 12, 9))
    assert later[0]["last_updated"] == later[0]["source_version"] == "2026-12-09" and reg.read_text(encoding="utf-8") != before
    plain = unified.build_long(cfg)                                                      # without a registry: the metadata's dates
    assert plain[0]["source_version"] == plain[0]["last_updated"] == "2026-12-06"


def test_weo_projections_are_kept_out_of_the_observed_files():
    rows = [{"date": "2025-12-31", "variable": "IMF_GDP_GROWTH", "value": "6.5", "transformation": "level"},
            {"date": "2026-12-31", "variable": "IMF_GDP_GROWTH", "value": "4.0",
             "transformation": "IMF WEO estimate/projection (country update 9/24/2026)"},
            {"date": "2026-11-01", "variable": "CPI", "value": "100.6", "transformation": "level"}]
    observed, projections = unified.split_projections(rows)
    assert [r["date"] for r in observed] == ["2025-12-31", "2026-11-01"] and [r["date"] for r in projections] == ["2026-12-31"]


def test_the_committed_files_hold_no_projection_and_the_projection_file_holds_only_projections():
    import csv
    root = Path(__file__).resolve().parents[1] / "data" / "unified"
    with (root / "macro_long.csv").open(encoding="utf-8") as f:
        assert not any(r["transformation"].startswith(unified.PROJECTION_MARK) for r in csv.DictReader(f))
    with (root / "imf_weo_projections.csv").open(encoding="utf-8") as f:
        proj = list(csv.DictReader(f))
    assert proj and all(r["transformation"].startswith(unified.PROJECTION_MARK) and r["variable"].startswith("IMF_") for r in proj)

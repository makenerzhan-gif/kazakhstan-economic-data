"""Build the unified dataset in long and wide format (MASTER TASK section 9).

Long format: date, country, region, frequency, variable, value, unit, source,
             source_version, transformation, last_updated
Wide format: date, <one column per indicator id>

Both are derived purely from data/processed/** + metadata/** — never from raw
directly, and never invent a row for a period that isn't actually in processed data.
"""
from __future__ import annotations

import csv
import hashlib
import json
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_ROOT = REPO_ROOT / "data" / "processed"
UNIFIED_ROOT = REPO_ROOT / "data" / "unified"
METADATA_ROOT = REPO_ROOT / "metadata"
# {indicator: {sha, changed}}: the date each series' content last changed (as lib/dims.CONTENT_DATES_PATH for the
# item-level file). Without it every run re-stamped all 105 thousand rows with the run date and Git stored a new
# 0.8 MB version of macro_long.csv each time.
CONTENT_DATES_PATH = METADATA_ROOT / "content_dates.json"
# IMF WEO estimates and projections -- the years from the vintage's own year on, marked by fetchers/imf.py in the
# `transformation` column -- are not observations: they go to their own file, so that macro_long.csv / macro_wide.csv
# hold only what was observed (before 2026-12-04 the last value of IMF_GDP_GROWTH in macro_latest.csv was 2031).
PROJECTION_MARK = "IMF WEO estimate/projection"
PROJECTIONS_PATH = UNIFIED_ROOT / "imf_weo_projections.csv"

LONG_COLUMNS = [
    "date", "country", "region", "frequency", "variable", "value", "unit",
    "source", "source_version", "transformation", "last_updated",
]


def _load_processed_series(agency: str, indicator_id: str) -> list[dict]:
    path = PROCESSED_ROOT / agency / f"{indicator_id.lower()}.csv"
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def content_fingerprint(records: list[dict]) -> str:
    """A short hash of what a series says (not of when it was fetched)."""
    h = hashlib.sha256()
    for r in sorted(records, key=lambda r: r.get("date") or ""):
        h.update("|".join(str(r.get(k, "")) for k in ("date", "value", "transformation")).encode("utf-8") + b"\n")
    return h.hexdigest()[:16]


def build_long(indicators: list[dict], content_dates_path: Path | None = None, today: date | None = None) -> list[dict]:
    """`indicators` is the parsed config/indicators.yaml `indicators` list.

    With `content_dates_path`, `source_version` and `last_updated` are the date the series' content last changed, kept
    in that JSON file: a run that re-downloads the same figures leaves the rows as they were. A series not yet in the
    file starts from its metadata's last_update_date. Without it they are the metadata's download and update dates."""
    today = today or date.today()
    registry, registry_before = {}, {}
    if content_dates_path is not None and content_dates_path.exists():
        registry_before = json.loads(content_dates_path.read_text(encoding="utf-8"))
        registry = {k: dict(v) for k, v in registry_before.items()}
    rows: list[dict] = []
    for ind in indicators:
        agency, ind_id = ind["agency"], ind["id"]
        meta = json.loads((METADATA_ROOT / agency / f"{ind_id.lower()}.json").read_text(encoding="utf-8")) \
            if (METADATA_ROOT / agency / f"{ind_id.lower()}.json").exists() else {}
        records = _load_processed_series(agency, ind_id)
        version, updated = meta.get("download_date"), meta.get("last_update_date")
        if content_dates_path is not None and records:
            fp = content_fingerprint(records)
            entry = registry.get(ind_id)
            if entry is None:
                registry[ind_id] = {"sha": fp, "changed": updated or today.isoformat()}
            elif entry.get("sha") != fp:
                registry[ind_id] = {"sha": fp, "changed": today.isoformat()}
            version = updated = registry[ind_id]["changed"]
        for rec in records:
            rows.append({
                "date": rec.get("date"),
                "country": ind.get("country", "KZ"),    # WLD for world benchmark prices (OIL_PRICE_BRENT)
                "region": "national",
                "frequency": ind.get("frequency"),
                "variable": ind_id,
                "value": rec.get("value"),
                "unit": ind.get("unit"),
                "source": agency,
                "source_version": version,
                "transformation": rec.get("transformation", "level"),
                "last_updated": updated,
            })
    if content_dates_path is not None and registry != registry_before:
        content_dates_path.parent.mkdir(parents=True, exist_ok=True)
        content_dates_path.write_text(json.dumps(registry, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    rows.sort(key=lambda r: (r["date"] or "", r["variable"]))
    return rows


def split_projections(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """(observed rows, projection rows): a row is a projection when its transformation carries PROJECTION_MARK."""
    observed, projections = [], []
    for r in rows:
        (projections if str(r.get("transformation") or "").startswith(PROJECTION_MARK) else observed).append(r)
    return observed, projections


def write_unified(indicators: list[dict], content_dates_path: Path | None = CONTENT_DATES_PATH) -> list[dict]:
    """macro_long.csv and macro_wide.csv from the observed rows, imf_weo_projections.csv from the projections.
    Returns the observed rows."""
    observed, projections = split_projections(build_long(indicators, content_dates_path=content_dates_path))
    write_long_csv(observed)
    write_long_csv(projections, PROJECTIONS_PATH)
    fieldnames, wide_rows = build_wide(observed)
    write_wide_csv(fieldnames, wide_rows)
    return observed


def write_long_csv(rows: list[dict], path: Path | None = None) -> Path:
    path = path or (UNIFIED_ROOT / "macro_long.csv")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=LONG_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return path


def build_wide(long_rows: list[dict]) -> tuple[list[str], list[dict]]:
    """Pivot long rows to one column per variable, one row per date.
    Returns (fieldnames, rows). Dates with no data for a given variable get ''.
    """
    variables = sorted({r["variable"] for r in long_rows})
    by_date: dict[str, dict] = {}
    for r in long_rows:
        by_date.setdefault(r["date"], {})[r["variable"]] = r["value"]
    fieldnames = ["date"] + variables
    rows = []
    for d in sorted(by_date):
        row = {"date": d}
        for v in variables:
            row[v] = by_date[d].get(v, "")
        rows.append(row)
    return fieldnames, rows


def write_wide_csv(fieldnames: list[str], rows: list[dict], path: Path | None = None) -> Path:
    path = path or (UNIFIED_ROOT / "macro_wide.csv")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return path

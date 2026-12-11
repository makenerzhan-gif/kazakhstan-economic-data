"""Dimensional series: one value per (date, region, variable, item).

The scalar layers (processed/<agency>/, macro_long.csv) promise one value per date
and variable; a national-accounts breakdown by ОКЭД section, expenditure component,
ownership form — or by region — does not fit that promise, so it gets a parallel
layer with the same shape and the same rules:

  raw            data/raw/<agency>/<agency>_<id>_<date>.xlsx  (append-only, lib/raw_store)
  processed      data/processed/dims/<id>.csv                 date,region,item_code,item_name,value,transformation
  metadata       metadata/<agency>/<id>.json                  (lib/metadata.DatasetMetadata)
  revisions      metadata/revisions/<id>_revisions.jsonl      period is "<date> <item_code>[ @<region>]"
  unified        data/unified/macro_dims_long.csv.gz          macro_long's columns + item_code, item_name (gzip)

`region` is "national" for the country total (the value macro_long.csv uses) and a
code from dictionaries/regions.csv otherwise; the World Bank and EIA datasets, which
are not about Kazakhstan at all, carry region "world" and country "WLD" (set per
dataset in dims.yaml — the rest default to KZ). Item codes come from
dictionaries/<name>.csv: code, name_ru, match (a case-insensitive regex applied to
the normalised label). Matching is strict: a data row that matches no entry, or more
than one, is a structural change and stops the dataset loudly.
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import itertools
import json
import re
from datetime import date
from pathlib import Path

import yaml

from . import revisions, run_report, validation

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = REPO_ROOT / "config" / "dims.yaml"
DICT_ROOT = REPO_ROOT / "dictionaries"
PROCESSED_ROOT = REPO_ROOT / "data" / "processed" / "dims"
METADATA_ROOT = REPO_ROOT / "metadata"
UNIFIED_PATH = REPO_ROOT / "data" / "unified" / "macro_dims_long.csv.gz"
CONTENT_DATES_PATH = METADATA_ROOT / "dims_content_dates.json"

NATIONAL = "national"
PROCESSED_COLUMNS = ["date", "region", "item_code", "item_name", "value", "transformation"]
LONG_COLUMNS = [
    "date", "country", "region", "frequency", "variable", "item_code", "item_name", "value",
    "unit", "source", "source_version", "transformation", "last_updated",
]
MAX_WARNINGS = 30
_FOOTNOTE = re.compile(r"\s*\d\)\s*|\*+$")
# Kazakh letters as BNS spells region names (Жетісу, Ұлытау), and Latin letters that
# BNS occasionally types inside Cyrillic words ("Cнабжение" with a Latin C).
_KAZAKH = str.maketrans({"і": "и", "ұ": "у", "ү": "у", "ғ": "г", "қ": "к", "ң": "н", "ө": "о", "һ": "х", "ә": "а"})
_HOMOGLYPHS = str.maketrans({"a": "а", "c": "с", "e": "е", "o": "о", "p": "р", "x": "х", "y": "у", "k": "к", "b": "в", "h": "н", "m": "м", "t": "т"})


def load_config(path: Path = CONFIG_PATH) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def normalise_label(label) -> str:
    """Lower-case, single-spaced, footnote markers ('1)', trailing '*') removed,
    ё -> е, Kazakh letters and Latin look-alikes folded to their Russian shapes."""
    s = _FOOTNOTE.sub(" ", str(label or ""))
    s = re.sub(r"\s+", " ", s).strip().lower().replace("ё", "е")
    s = s.translate(_KAZAKH).translate(_HOMOGLYPHS)
    # Column headers wrapped mid-word ("Горнодобы-вающая", "промышлен-\nность"): a hyphen
    # between two letters is dropped, so every dictionary regex is written hyphen-free
    # or with an optional hyphen (косвенно-измеряемые, Западно-Казахстанская).
    return re.sub(r"(?<=[а-я])-\s*(?=[а-я])", "", s)


def normalise_region_label(label) -> str:
    """As normalise_label, with the word «область» dropped: BNS writes «Акмолинская»,
    «Акмолинская область» and «Область Абай» for the same region — and «город Астана»
    (471384) folded to the dictionary's «г. Астана»."""
    s = normalise_label(label).replace("область", " ")
    s = re.sub(r"^\s*город\s+", "г. ", s)
    return re.sub(r"\s+", " ", s).strip()


_FOOTNOTE_EN = re.compile(r"\s*\d/\s*|\s*\*+\s*$")


def normalise_label_en(label) -> str:
    """For English-language sources (World Bank, EIA): lower-case, single-spaced
    (header cells wrap with newlines), footnote markers ('1/', trailing '**') removed.
    Deliberately NOT normalise_label — that one folds Latin letters into Cyrillic."""
    s = _FOOTNOTE_EN.sub(" ", str(label or ""))
    return re.sub(r"\s+", " ", s).strip().lower()


_DICT_CACHE: dict[str, list[dict]] = {}


def load_dictionary(name: str) -> list[dict]:
    if name not in _DICT_CACHE:
        with (DICT_ROOT / f"{name}.csv").open(encoding="utf-8") as f:
            entries = list(csv.DictReader(f))
        for e in entries:
            e["regex"] = re.compile(e["match"])
        _DICT_CACHE[name] = entries
    return _DICT_CACHE[name]


def match_item(label, dictionary: list[dict], normaliser=normalise_label) -> tuple[str, str] | None:
    """(code, canonical name) for a label, None when nothing matches.
    Two matches is a dictionary defect, not a data fact — raise."""
    norm = normaliser(label)
    if not norm:
        return None
    hits = [e for e in dictionary if e["regex"].search(norm)]
    if len(hits) > 1:
        raise ValueError(f"label {label!r} matches several dictionary codes: {[h['code'] for h in hits]}")
    return (hits[0]["code"], hits[0]["name_ru"]) if hits else None


def match_region(label) -> tuple[str, str] | None:
    """(region code, canonical name) for a region label; the country total is coded 'national'."""
    hit = match_item(label, load_dictionary("regions"), normalise_region_label)
    if hit is None:
        return None
    code, name = hit
    return (NATIONAL if code == "KZ" else code, name)


def normalise_code(cell) -> str | None:
    """Item codes as they sit in a sheet: numbers become two-digit strings ('5' -> '05')."""
    if cell is None:
        return None
    if isinstance(cell, (int, float)) and not isinstance(cell, bool):
        return f"{int(cell):02d}"
    s = str(cell).strip()
    return s or None


# ---------------------------------------------------------------- processed layer

def write_processed(dataset_id: str, records: list[dict], transformation: str = "level") -> Path:
    """A record may carry its own `transformation` ('forecast' for the months past EIA's
    last historical month, for the World Bank outlook years); `transformation` is the
    default for the rest."""
    PROCESSED_ROOT.mkdir(parents=True, exist_ok=True)
    path = PROCESSED_ROOT / f"{dataset_id.lower()}.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=PROCESSED_COLUMNS)
        writer.writeheader()
        for r in records:
            writer.writerow({"date": r["date"], "region": r.get("region") or NATIONAL, "item_code": r["item_code"],
                             "item_name": r["item_name"], "value": r["value"],
                             "transformation": r.get("transformation") or transformation})
    return path


def load_processed(dataset_id: str) -> list[dict]:
    path = PROCESSED_ROOT / f"{dataset_id.lower()}.csv"
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r.setdefault("region", NATIONAL)
        r["region"] = r["region"] or NATIONAL
    return rows


def _key(r: dict) -> tuple[str, str, str]:
    return (r["date"], r.get("region") or NATIONAL, r["item_code"])


# ---------------------------------------------------------------- validation and revisions

def validate(records: list[dict], dataset_id: str, frequency: str,
             cumulation: str | None = None, no_jump_check: list[str] | None = None) -> validation.ValidationResult:
    """The scalar checks, applied per (region, item): types on every row, duplicates on
    (date, region, item), frequency gaps and outliers within each series. Warnings are
    capped per dataset — a regional breakdown has hundreds of series. `cumulation`
    ("year_to_date" for the quarterly flow tables) makes the outlier check compare
    own-period contributions, as it does for the scalar year-to-date series. `no_jump_check`: regexes
    (fullmatch) of item codes left out of the outlier check -- gaps and balances that cross zero, where a
    percentage change means nothing (OUTPUT_GAP, CREDIT_GAP; added 2026-11-10)."""
    result = validation.ValidationResult(indicator_id=dataset_id)
    if not records:
        result.add_error("No records to validate (empty dataset).")
        return result
    missing = {"date", "item_code", "value"} - set(records[0].keys())
    if missing:
        result.add_error(f"Missing expected columns: {missing}")
        return result
    types = validation.validate_types(records, dataset_id)
    result.errors.extend(types.errors)
    seen, dupes = set(), set()
    for r in records:
        k = _key(r)
        if k in seen:
            dupes.add(k)
        seen.add(k)
    if dupes:
        result.add_error(f"Duplicate (date, region, item) keys: {sorted(dupes)[:10]}")
    by_series: dict[tuple[str, str], list[dict]] = {}
    for r in records:
        by_series.setdefault((r.get("region") or NATIONAL, r["item_code"]), []).append(r)
    warnings: list[str] = []
    for (region, code), rows in by_series.items():
        tag = code if region == NATIONAL else f"{code}@{region}"
        checks = [validation.validate_frequency(rows, dataset_id, frequency)]
        if not any(re.fullmatch(p, code) for p in no_jump_check or []):
            checks.append(validation.validate_outliers(rows, dataset_id, cumulation=cumulation))
        for sub in checks:
            warnings.extend(f"[{tag}] {w}" for w in sub.warnings)
    if len(warnings) > MAX_WARNINGS:
        # newest first, so the cap never hides a warning about a point published today
        warnings.sort(key=run_report.latest_date, reverse=True)
        warnings = warnings[:MAX_WARNINGS] + [f"... {len(warnings) - MAX_WARNINGS} more warnings not listed"]
    result.warnings.extend(warnings)
    result.ok = result.ok and not result.errors
    return result


def detect_revisions(dataset_id: str, source: str, old_records: list[dict], new_records: list[dict],
                     detected_date: date, skip_latest_period: bool = False) -> list[revisions.Revision]:
    """Same contract as lib/revisions.detect_revisions, keyed on (date, region, item).

    `skip_latest_period` (dims.yaml `revisions_skip_latest_period: true`): the latest date of the new records is a period
    still being filled -- a year-to-date total that every edition raises, as Damu's approvals of the current year -- and
    its changes are additions, not revisions; they are not logged. Every earlier date is compared as usual."""
    old = {_key(r): r.get("value") for r in old_records}
    latest = max((r["date"] for r in new_records), default=None) if skip_latest_period else None
    out = []
    for r in new_records:
        if latest is not None and r["date"] == latest:
            continue
        old_val, new_val = old.get(_key(r)), r.get("value")
        if old_val not in (None, "") and new_val is not None and revisions.changed(old_val, new_val):
            region = r.get("region") or NATIONAL
            period = f"{r['date']} {r['item_code']}" + ("" if region == NATIONAL else f" @{region}")
            out.append(revisions.Revision(indicator_id=dataset_id, period=period, old_value=float(old_val),
                                          new_value=float(new_val), detected_date=detected_date.isoformat(), source=source))
    return out


# ---------------------------------------------------------------- unified layer

def content_fingerprint(records: list[dict]) -> str:
    """A short hash of what a dataset says (not of when it was fetched)."""
    h = hashlib.sha256()
    for r in sorted(records, key=lambda r: (r["item_code"], r["region"], r["date"])):
        h.update("|".join(str(r.get(k, "")) for k in ("date", "region", "item_code", "item_name", "value", "transformation")).encode("utf-8") + b"\n")
    return h.hexdigest()[:16]


def build_long(datasets: list[dict], content_dates_path: Path | None = None, today: date | None = None) -> list[dict]:
    """The rows of every dataset. With `content_dates_path`, `source_version` and `last_updated` are the date the dataset's
    content last changed (kept in that JSON file: {dataset: {sha, changed}}), not the date of the run -- a run that
    re-downloads the same figures leaves the rows as they were. Without it they are the metadata's download and update dates."""
    today = today or date.today()
    registry, registry_before = {}, {}
    if content_dates_path is not None and content_dates_path.exists():
        registry_before = json.loads(content_dates_path.read_text(encoding="utf-8"))
        registry = {k: dict(v) for k, v in registry_before.items()}
    rows: list[dict] = []
    for ds in datasets:
        meta_path = METADATA_ROOT / ds["agency"] / f"{ds['id'].lower()}.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        records = load_processed(ds["id"])
        version, updated = meta.get("download_date"), meta.get("last_update_date")
        if content_dates_path is not None:
            fp = content_fingerprint(records)
            if registry.get(ds["id"], {}).get("sha") != fp:
                registry[ds["id"]] = {"sha": fp, "changed": today.isoformat()}
            version = updated = registry[ds["id"]]["changed"]
        for rec in records:
            rows.append({
                "date": rec["date"], "country": ds.get("country", "KZ"), "region": rec["region"], "frequency": ds["frequency"],
                "variable": ds["id"], "item_code": rec["item_code"], "item_name": rec["item_name"],
                "value": rec["value"], "unit": ds["unit"], "source": ds["agency"],
                "source_version": version, "transformation": rec.get("transformation", "level"),
                "last_updated": updated,
            })
    if content_dates_path is not None and registry != registry_before:
        content_dates_path.parent.mkdir(parents=True, exist_ok=True)
        content_dates_path.write_text(json.dumps(registry, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    rows.sort(key=lambda r: (r["variable"], r["item_code"], r["region"], r["date"]))
    return rows


def open_unified(path: Path, mode: str = "r"):
    """Open the unified item-level file for text I/O — gzip-compressed when its name ends in
    .gz (the committed form since 2026-09-23: 2.9 million rows are 744 MB uncompressed, past
    GitHub's file size limit; write_long_csv writes it as one gzip member per dataset)."""
    if str(path).endswith(".gz"):
        return gzip.open(path, mode + "t", newline="", encoding="utf-8")
    return path.open(mode, newline="", encoding="utf-8")


def _gzip_member(text: str) -> bytes:
    """One gzip member with no timestamp and no file name: the same text gives the same bytes on every run."""
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, compresslevel=9, mtime=0) as gz:
        gz.write(text.encode("utf-8"))
    return buf.getvalue()


def write_long_csv(rows: list[dict], path: Path | None = None) -> Path:
    """The unified item-level file. A .gz file is written as one gzip member per dataset (`variable`), without timestamps:
    gzip.open and pandas read the members as one stream, and a dataset that did not change is the same bytes as before,
    which Git then stores once (a single stream rewritten by every run cost 16-24 MB of history each time)."""
    path = path or UNIFIED_PATH
    path.parent.mkdir(parents=True, exist_ok=True)

    def render(chunk, header: bool) -> str:
        out = io.StringIO(newline="")
        writer = csv.DictWriter(out, fieldnames=LONG_COLUMNS)
        if header:
            writer.writeheader()
        writer.writerows(chunk)
        return out.getvalue()

    if str(path).endswith(".gz"):
        groups = [list(g) for _, g in itertools.groupby(rows, key=lambda r: r["variable"])] or [[]]
        with open(path, "wb") as f:
            for i, chunk in enumerate(groups):
                f.write(_gzip_member(render(chunk, header=(i == 0))))
    else:
        with open_unified(path, "w") as f:
            f.write(render(rows, header=True))
    return path

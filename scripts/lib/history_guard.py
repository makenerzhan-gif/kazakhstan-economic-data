"""What a run did to the history that was already stored -- not to the new points.

The validators look at a series as it is; nothing compared it with what was there before the
run. So on 2026-10..11 four ARDFM series grew by 66 months of one repeated value (the stored
rows were shifted a month back on every run, scripts/fetchers/ardfm.py) and it was found by
hand. This module compares every processed file the run changed with the committed one
(`git show HEAD:<file>`) and reports:

  start     the first observation moved into the past
  inserted  observations appeared inside the span that was already stored (scalar series only)
  removed   observations that were stored are gone
  flat      (scalar series only) a run of identical values inside the old span is now longer than any before
            (FLAT_MIN points or more, and FLAT_GROWTH longer than the old longest run)

The findings go into the run report (## Stored history changed shape) and from there into the
run's issue (scripts/run_issue.py). A source does publish back history, and a history load by hand
shows here too, so `start`, `inserted` and `flat` are a report only.

`removed` blocks (enforce(), added 2026-12-29). In the fourteen runs before that date eight files
lost stored observations: seven through a fault -- six tourism series cut to their last years on
2026-12-19, and the 462 TOTAL observations of INVESTMENT_BY_SOURCE_BY_REGION on 2026-12-28, when
Taldau answered one item with an empty tree -- and one because the source withdrew values (the
World Bank, WDI_KAZ). Each fault was reported here and repaired by hand days later. Now a
processed file that loses stored observations in a run is put back as it was committed, with its
revision log, and the dataset is listed among the run's failures: the previous data is kept,
nothing else of the run is held back. Not blocked:

  * a derived series (data/processed/derived, or agency `derived` / `derived_from` in the config):
    it is recomputed from its inputs and has to follow them -- except in a run where another file
    was put back, when it may have been computed from the damaged input and is put back too;
  * a series whose config entry carries `history_removal_ok: "<why>"`, optionally with
    `history_removal_ok_until: YYYY-MM-DD` -- for a source that withdraws what it published, or
    for the one run after a fault was traced to the source.

VALUES block too, in three narrow shapes (value_faults(), added 2026-12-29) -- each the signature of a
fault in a reader, none of them something a statistical revision produces:

  shifted   (scalar series) the stored values moved one observation along the dates: at least SHIFT_MIN
            dates carry the value their neighbour had (the ARDFM fault of 2026-10..11);
  flat      (scalar series) the `flat` finding above;
  scale     at least SCALE_MIN stored observations, nine in ten of the file, changed by one and the same
            power of ten (thousand read as million, a unit taken from the wrong header).

A revision of any size, a rebasing of an index, a new seasonal adjustment do not match; a general
"values changed too much" rule is deliberately absent -- sources do revise history, and the revisions
are recorded (metadata/revisions) and shown in the run report. The exemption is `history_change_ok:
"<why>"` (optionally `history_change_ok_until`); `history_removal_ok` covers removals only.

Only update_all enforces; a backfill or a load by hand writes what it reads.
"""
from __future__ import annotations

import csv
import io
import subprocess
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PROCESSED = "data/processed"
FLAT_MIN, FLAT_GROWTH = 6, 3
SHIFT_MIN, SHIFT_SHARE = 12, 0.9        # dates that must carry their neighbour's value, and their share of those that can
SCALE_MIN, SCALE_SHARE = 12, 0.9        # stored observations changed by one power of ten, and their share of the file


def _rows(text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(text)))


def _key(r: dict) -> tuple:
    return (r.get("region", ""), r.get("item_code", ""))


def _longest_flat(values: list[str]) -> int:
    best = cur = 0
    prev = object()
    for v in values:
        cur = cur + 1 if v == prev and v not in ("", "nan") else 1
        best, prev = max(best, cur), v
    return best


def compare(old_text: str, new_text: str) -> list[str]:
    """The findings for one processed file (scalar: date,value; item-level: + region,item_code)."""
    old, new = _rows(old_text), _rows(new_text)
    if not old or not new or "date" not in old[0] or "date" not in new[0]:
        return []
    old_keys = {(r["date"],) + _key(r) for r in old}
    new_keys = {(r["date"],) + _key(r) for r in new}
    old_first, old_last = min(r["date"] for r in old), max(r["date"] for r in old)
    new_first = min(r["date"] for r in new)
    out = []
    added = new_keys - old_keys
    before = sum(1 for k in added if k[0] < old_first)
    inside = sum(1 for k in added if old_first <= k[0] <= old_last)
    removed = old_keys - new_keys
    if new_first < old_first:
        out.append(f"start moved back from {old_first} to {new_first} ({before} observations before the old start)")
    scalar = "item_code" not in new[0]   # an item-level file gains items at its latest dates all the time
    if inside and scalar:
        dates = sorted(k[0] for k in added if old_first <= k[0] <= old_last)
        out.append(f"{inside} observations inserted inside the stored span ({dates[0]}..{dates[-1]})")
    if removed:
        dates = sorted(k[0] for k in removed)
        out.append(f"{len(removed)} stored observations removed ({dates[0]}..{dates[-1]})")
    if scalar:
        flat_old = _longest_flat([r.get("value", "") for r in sorted(old, key=lambda r: r["date"])])
        flat_new = _longest_flat([r.get("value", "") for r in sorted(new, key=lambda r: r["date"]) if r["date"] <= old_last])
        if flat_new >= FLAT_MIN and flat_new >= flat_old + FLAT_GROWTH:
            out.append(f"{flat_new} identical values in a row inside the old span (the longest run before was {flat_old})")
    return out


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout


def findings(base: str = "HEAD", head: str | None = None) -> list[dict]:
    """Findings for every processed CSV that differs between `base` and the working tree
    (or the commit `head`). [] when git is not available -- the guard never fails a run."""
    try:
        names = _git("diff", "--name-only", base, *([head] if head else []), "--", PROCESSED).split("\n")
    except (OSError, subprocess.CalledProcessError):
        return []
    out = []
    for name in sorted(n for n in names if n.endswith(".csv")):
        try:
            old_text = _git("show", f"{base}:{name}")
            new_text = _git("show", f"{head}:{name}") if head else (REPO_ROOT / name).read_text(encoding="utf-8")
        except (OSError, subprocess.CalledProcessError):
            continue                     # a new file, or one the run removed
        for line in compare(old_text, new_text):
            out.append({"file": name[len(PROCESSED) + 1:], "finding": line})
    return out


def removed_keys(old_text: str, new_text: str) -> list[tuple]:
    """(date, region, item_code) of the stored observations the new file no longer has, sorted."""
    old, new = _rows(old_text), _rows(new_text)
    if not old or "date" not in old[0]:
        return []
    return sorted({(r["date"],) + _key(r) for r in old} - {(r["date"],) + _key(r) for r in new})


def _float(text) -> float | None:
    try:
        v = float(text)
    except (TypeError, ValueError):
        return None
    return v if v == v else None


def _same(a: float, b: float) -> bool:
    return abs(a - b) <= 1e-9 * max(abs(a), abs(b), 1.0)


def value_faults(old_text: str, new_text: str) -> list[str]:
    """The reader faults the stored VALUES show (module docstring: shifted, flat, scale); [] for anything a
    source's revision can produce."""
    import math
    old, new = _rows(old_text), _rows(new_text)
    if not old or not new or "date" not in old[0] or "date" not in new[0]:
        return []
    out = []
    scalar = "item_code" not in new[0]
    new_by = {(r["date"],) + _key(r): _float(r.get("value")) for r in new}
    pairs = sorted((k, a, new_by[k]) for r in old
                   if (k := (r["date"],) + _key(r)) in new_by and (a := _float(r.get("value"))) is not None and new_by[k] is not None)
    if scalar and len(pairs) >= SHIFT_MIN:
        a, b = [p[1] for p in pairs], [p[2] for p in pairs]
        for step, name in ((1, "earlier"), (-1, "later")):
            can = [i for i in range(len(a)) if 0 <= i + step < len(a) and not _same(a[i], a[i + step])]
            hit = [i for i in can if _same(b[i], a[i + step]) and not _same(b[i], a[i])]
            if len(hit) >= SHIFT_MIN and len(hit) >= SHIFT_SHARE * len(can):
                out.append(f"the stored values moved one observation {name}: {len(hit)} of {len(can)} dates carry the value "
                           f"their neighbour had ({pairs[hit[0]][0][0]}..{pairs[hit[-1]][0][0]})")
        out += [f for f in compare(old_text, new_text) if "identical values in a row" in f]
    changed = [(k, math.log10(abs(b / a))) for k, a, b in pairs if a and b and a * b > 0 and not _same(a, b)]
    powers = {round(x) for _, x in changed if abs(x - round(x)) < 5e-4}
    if (len(changed) >= SCALE_MIN and len(changed) >= SCALE_SHARE * len(pairs) and len(powers) == 1 and 0 not in powers
            and all(abs(x - round(x)) < 5e-4 for _, x in changed)):
        k = powers.pop()
        out.append(f"{len(changed)} of {len(pairs)} stored observations changed by a factor of 10^{k} "
                   f"({changed[0][0][0]}..{changed[-1][0][0]}): a unit was read differently")
    return out


def exemptions(today: date | None = None, flag: str = "history_removal_ok") -> dict[str, str]:
    """{processed file stem: why its stored observations may go (or, with flag `history_change_ok`, may change
    shape)} from config/indicators.yaml and config/dims.yaml: derived series, and entries with `flag` that still holds."""
    import yaml
    today = today or date.today()
    out: dict[str, str] = {}
    for name, key in (("indicators.yaml", "indicators"), ("dims.yaml", "datasets")):
        try:
            entries = yaml.safe_load((REPO_ROOT / "config" / name).read_text(encoding="utf-8"))[key]
        except (OSError, KeyError, TypeError, yaml.YAMLError):
            continue
        for e in entries:
            stem = str(e.get("id", "")).lower()
            if e.get("agency") == "derived" or e.get("derived_from"):
                out[stem] = "derived"
            elif e.get(flag) and str(e.get(f"{flag}_until") or "9999-12-31") >= today.isoformat():
                out[stem] = str(e[flag])
    return out


def enforce(base: str = "HEAD", today: date | None = None) -> list[dict]:
    """Put back every processed CSV that lost stored observations since `base`, or whose stored values show a
    reader fault (value_faults), unless it is exempt. [{file, agency, dataset, error}] for the files put back.
    [] when git is not available."""
    try:
        names = _git("diff", "--name-only", base, "--", PROCESSED).split("\n")
    except (OSError, subprocess.CalledProcessError):
        return []
    allowed = exemptions(today)
    may_change = exemptions(today, "history_change_ok")
    out: list[dict] = []
    # The inputs first, the derived series after them: a derived series follows its inputs, so it may lose
    # observations -- but not in a run where an input was just put back, when it was computed from the damage.
    ordered = sorted((n for n in names if n.endswith(".csv")),
                     key=lambda n: (Path(n).parent.name == "derived" or allowed.get(Path(n).stem) == "derived", n))
    for name in ordered:
        path = REPO_ROOT / name
        stem = path.stem
        derived = path.parent.name == "derived" or allowed.get(stem) == "derived"
        if derived and not out:
            continue
        try:
            old_text, new_text = _git("show", f"{base}:{name}"), path.read_text(encoding="utf-8")
        except (OSError, subprocess.CalledProcessError):
            continue                     # a new file, or one the run removed
        gone = [] if stem in allowed and not derived else removed_keys(old_text, new_text)
        faults = [] if derived or stem in may_change else value_faults(old_text, new_text)
        if not gone and not faults:
            continue
        items = sorted({k[2] for k in gone if k[2]})
        what = "; ".join(
            ([f"{len(gone)} stored observations would be removed ({gone[0][0]}..{gone[-1][0]}"
              + (f"; items {', '.join(items[:6])}{' …' if len(items) > 6 else ''}" if items else "") + ")"] if gone else [])
            + faults)
        try:
            _git("checkout", base, "--", name)
            revisions = f"metadata/revisions/{stem}_revisions.jsonl"
            if (REPO_ROOT / revisions).exists():
                if _git("ls-tree", "--name-only", base, "--", revisions).strip():
                    _git("checkout", base, "--", revisions)
                else:
                    (REPO_ROOT / revisions).unlink()          # written by this run only
        except (OSError, subprocess.CalledProcessError) as exc:
            what += f" -- and the file could not be put back: {exc}"
        out.append({"file": name[len(PROCESSED) + 1:], "agency": path.parent.name, "dataset": stem.upper(),
                    "error": f"history guard: {what}; the file is kept as committed. If the source did "
                             + ("withdraw them, set history_removal_ok" if gone else "change its history so, set history_change_ok")
                             + " on the series in the config."})
    return out


def report_lines(found: list[dict]) -> list[str]:
    if not found:
        return []
    lines = ["## Stored history changed shape", "",
             "Compared with the data committed before this run (scripts/lib/history_guard.py). A source may have "
             "published back history; a fetcher may also have damaged what was stored -- look at each.", ""]
    lines += [f"- **{f['file']}**: {f['finding']}" for f in found]
    lines.append("")
    return lines

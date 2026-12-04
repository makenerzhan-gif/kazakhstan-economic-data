"""Series whose newest observation is older than their frequency allows (added 2026-11-13).

A run reports a dataset `ok` when the source answered and the file parsed -- also when the
source has simply stopped adding observations (a form frozen since 2024, a report filed
under a new heading). On 2026-11-13 thirty of 561 scalar series were in that state and
nothing in the report said so. This check compares each series' last date with today:

    daily      20 days        monthly    150 days
    quarterly  330 days       annual     700 days

The limits leave room for ordinary publication lags (annual national accounts arrive up to
a year and a half after the year ends) -- a series past them needs a look, not a fix by
default. Projections are skipped. From 2026-11-22 the item-level datasets of config/dims.yaml are checked too (stale_datasets).
An indicator whose stop is understood stays in the report
but in a separate, quiet list (`known`), so it is not forgotten and does not raise the warning:
  * `lifecycle:` (superseded / superseded_not_spliceable / stale_source, with its note) -- the
    series is finished, config/indicators.yaml names the replacement;
  * `stale_ok: "<reason>"` -- the source is late or paused and nothing in the fetcher is wrong
    (Minfin has posted no National Fund statement since 1 July 2026). Remove the key when the
    source resumes: a second stop should be noticed again.
  * `stale_after_days: N` (added 2026-12-04) -- the limit of a source whose publication lag is longer than its
    frequency's and permanent (EIA's International Energy Statistics run 4-5 months behind): the series is checked
    against N days instead, so a real stop is still noticed.
  * `stale_ok_until: YYYY-MM-DD` next to `stale_ok` (added 2026-12-04) -- the reason holds until that
    date (the source's next release, or a date to look again when the release date is unknown). After it
    the series raises the warning again, so an expected release that does not come is noticed; nobody has
    to remember to remove the key.
"""
from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
LIMIT_DAYS = {"daily": 20, "monthly": 150, "quarterly": 330, "annual": 700}
SKIP_CATEGORIES = {"international_projection"}


def stale_reason(entry: dict, today: date) -> str | None:
    """The `stale_ok` reason while it holds: always without `stale_ok_until`, up to and including that date with it."""
    reason = entry.get("stale_ok")
    until = entry.get("stale_ok_until")
    if not reason:
        return None
    if until:
        if today > date.fromisoformat(str(until)):
            return None
        return f"{reason} (expected by {until})"
    return reason


def last_date(path: Path) -> date | None:
    if not path.exists():
        return None
    last = None
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("value") not in (None, "") and (last is None or row["date"] > last):
                last = row["date"]
    return date.fromisoformat(last[:10]) if last else None


def stale_series(indicators: list[dict], today: date | None = None, processed_root: Path | None = None) -> list[dict]:
    """[{id, agency, frequency, last, days}] for the scalar indicators past their limit, oldest first."""
    today = today or date.today()
    root = processed_root or REPO_ROOT / "data" / "processed"
    out = []
    for ind in indicators:
        limit = ind.get("stale_after_days") or LIMIT_DAYS.get(ind.get("frequency"))
        if limit is None or ind.get("category") in SKIP_CATEGORIES:
            continue
        last = last_date(root / ind["agency"] / f"{ind['id'].lower()}.csv")
        if last is not None and (today - last).days > limit:
            known = stale_reason(ind, today) or (f"{ind['lifecycle']}" + (f", see {ind['superseded_by']}" if ind.get("superseded_by") else "")
                                            if ind.get("lifecycle") else None)
            out.append({"id": ind["id"], "agency": ind["agency"], "frequency": ind["frequency"],
                        "last": last.isoformat(), "days": (today - last).days, "known": known})
    return sorted(out, key=lambda r: r["last"])


def stale_datasets(datasets: list[dict] | None = None, today: date | None = None, processed_root: Path | None = None) -> list[dict]:
    """The same check for the item-level datasets of config/dims.yaml (added 2026-11-22: two Taldau regional
    datasets had stopped at 2026-06 and nothing said so). `stale_ok` works as for indicators."""
    if datasets is None:
        import yaml
        datasets = yaml.safe_load((REPO_ROOT / "config" / "dims.yaml").read_text(encoding="utf-8"))["datasets"]
    today = today or date.today()
    root = processed_root or REPO_ROOT / "data" / "processed" / "dims"
    out = []
    for ds in datasets:
        limit = ds.get("stale_after_days") or LIMIT_DAYS.get(ds.get("frequency"))
        if limit is None or ds.get("category") in SKIP_CATEGORIES:
            continue
        last = last_date(root / f"{ds['id'].lower()}.csv")
        if last is not None and (today - last).days > limit:
            out.append({"id": ds["id"], "agency": ds.get("agency", "dims"), "frequency": ds["frequency"],
                        "last": last.isoformat(), "days": (today - last).days, "known": stale_reason(ds, today)})
    return sorted(out, key=lambda r: r["last"])


def unexplained(stale: list[dict]) -> list[dict]:
    return [r for r in stale if not r.get("known")]


def report_lines(stale: list[dict]) -> list[str]:
    new, known = unexplained(stale), [r for r in stale if r.get("known")]
    lines = []
    if new:
        lines += ["## Series with no new observations for longer than their frequency allows", "",
                  "The source answered, but its newest observation is old: it may have stopped publishing, moved, or "
                  "the fetcher reads a superseded document. Fix the fetcher, or say why in config/indicators.yaml or "
                  "config/dims.yaml (`stale_ok: \"reason\"`, or a `lifecycle`; scripts/lib/staleness.py).", ""]
        lines += [f"- **{r['agency']}/{r['id']}** ({r['frequency']}): last observation {r['last']}, {r['days']} days ago" for r in new]
        lines.append("")
    if known:
        lines += ["## Stopped series with a known reason", ""]
        lines += [f"- {r['agency']}/{r['id']}: last {r['last']} — {' '.join(str(r['known']).split())[:220]}" for r in known]
        lines.append("")
    return lines

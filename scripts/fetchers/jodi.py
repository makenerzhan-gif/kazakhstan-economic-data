"""JODI-Oil World Database (Joint Organisations Data Initiative, https://www.jodidata.org): Kazakhstan's monthly oil
statistics as the government reports them to the initiative -- crude oil and natural gas liquids (NGL, which for
Kazakhstan is the gas condensate) apart, crude exports and refinery output by product, in thousand tonnes, from 2002.

The downloads are the annual all-country CSV files,
    primary    .../annual-csv/primary/<YYYY>.csv         (2026: primaryyear2026.csv)   8-12 MB
    secondary  .../annual-csv/secondary/<YYYY>.csv       (2026: secondaryyear2026.csv) 19-26 MB
with the columns REF_AREA, TIME_PERIOD (YYYY-MM), ENERGY_PRODUCT, FLOW_BREAKDOWN, UNIT_MEASURE, OBS_VALUE, ASSESSMENT_CODE.
Only Kazakhstan (KZ), thousand tonnes (KTONS) and the product/flow pairs in WANTED are kept, in
data/raw/jodi/jodi_kz_ktons.csv: the history comes from the all-years archives (world_primary_csv.zip,
world_secondary_csv.zip, `load_world_csv`), and a run refreshes the current year (and the previous one until March,
when JODI still revises it) and replaces the rows of those periods. If JODI cannot be reached the stored history stands.

OBS_VALUE «-» (no data), «x» (confidential) and «N/A» are missing, never zero. ASSESSMENT_CODE is stored and not
interpreted here: 59 384 of the 59 400 Kazakhstan primary rows carry code 3.
"""
from __future__ import annotations

import csv
import io
import time
from datetime import date
from pathlib import Path

import requests

from lib import validation

BASE = "https://www.jodidata.org/_resources/files/downloads/oil-data"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; KZEconDataPipeline/1.0; +https://github.com/)"}
STORE = Path(__file__).resolve().parents[2] / "data" / "raw" / "jodi" / "jodi_kz_ktons.csv"
FIELDS = ["kind", "product", "flow", "period", "value", "assessment"]
AREA, UNIT = "KZ", "KTONS"

# (kind, ENERGY_PRODUCT, FLOW_BREAKDOWN)
WANTED = {
    ("primary", "CRUDEOIL", "INDPROD"), ("primary", "CRUDEOIL", "TOTEXPSB"), ("primary", "NGL", "INDPROD"),
    ("secondary", "TOTPRODS", "REFGROUT"), ("secondary", "GASOLINE", "REFGROUT"), ("secondary", "GASDIES", "REFGROUT"),
    ("secondary", "JETKERO", "REFGROUT"), ("secondary", "RESFUEL", "REFGROUT"),
}


def year_url(kind: str, year: int) -> str:
    name = f"{kind}year{year}.csv" if year == date.today().year else f"{year}.csv"
    return f"{BASE}/annual-csv/{kind}/{name}"


def _number(value: str) -> float | None:
    try:
        return float(value)
    except ValueError:
        return None


def kz_rows(kind: str, lines) -> list[dict]:
    """The wanted Kazakhstan rows of one JODI CSV (an iterable of text lines)."""
    reader = csv.reader(lines)
    header = next(reader)
    if header[:7] != ["REF_AREA", "TIME_PERIOD", "ENERGY_PRODUCT", "FLOW_BREAKDOWN", "UNIT_MEASURE", "OBS_VALUE", "ASSESSMENT_CODE"]:
        raise validation.StructuralChangeError("\n".join([
            "STRUCTURAL CHANGE DETECTED in jodi (annual CSV)", f"WHAT CHANGED: header is {header[:8]}",
            "EXPECTED: REF_AREA,TIME_PERIOD,ENERGY_PRODUCT,FLOW_BREAKDOWN,UNIT_MEASURE,OBS_VALUE,ASSESSMENT_CODE",
            "ACTION REQUIRED: inspect the file and update scripts/fetchers/jodi.py"]))
    out = []
    for row in reader:
        if len(row) >= 7 and row[0] == AREA and row[4] == UNIT and (kind, row[2], row[3]) in WANTED:
            out.append({"kind": kind, "product": row[2], "flow": row[3], "period": row[1], "value": row[5], "assessment": row[6]})
    return out


def read_store() -> dict[tuple, dict]:
    if not STORE.exists():
        return {}
    with STORE.open(encoding="utf-8") as f:
        return {(r["kind"], r["product"], r["flow"], r["period"]): r for r in csv.DictReader(f)}


def write_store(rows: dict[tuple, dict]) -> None:
    STORE.parent.mkdir(parents=True, exist_ok=True)
    with STORE.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        for key in sorted(rows):
            w.writerow(rows[key])


def merge(store: dict[tuple, dict], new_rows: list[dict]) -> dict[tuple, dict]:
    """The new rows replace the stored rows of the periods they cover (a period JODI no longer lists for a
    product stays out); rows of other periods are kept."""
    covered = {(r["kind"], r["period"]) for r in new_rows}
    merged = {k: v for k, v in store.items() if (k[0], k[3]) not in covered}
    for r in new_rows:
        merged[(r["kind"], r["product"], r["flow"], r["period"])] = r
    return merged


def load_world_csv(kind: str, path: Path) -> int:
    """Rebuild the history from an all-years file (the unzipped world_<kind>_csv.zip); returns the rows kept."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = kz_rows(kind, f)
    write_store(merge(read_store(), rows))
    return len(rows)


_REFRESHED = False
_STATUS = ""


def refresh(today: date | None = None) -> str:
    """Download the current year's files (and last year's until March) and merge them into the store. Returns a
    short status for the manifest; a failed download leaves the store as it was."""
    global _REFRESHED, _STATUS
    if _REFRESHED:
        return _STATUS
    today = today or date.today()
    years = [today.year] + ([today.year - 1] if today.month <= 3 else [])
    store, status = read_store(), []
    for year in years:
        for kind in ("primary", "secondary"):
            url = year_url(kind, year)
            for attempt in range(3):
                try:
                    resp = requests.get(url, headers=HEADERS, timeout=180)
                    resp.raise_for_status()
                    store = merge(store, kz_rows(kind, io.StringIO(resp.content.decode("utf-8-sig"), newline="")))
                    status.append(f"{kind} {year}: ok")
                    break
                except requests.RequestException as exc:
                    if attempt == 2:
                        status.append(f"{kind} {year}: not downloaded ({type(exc).__name__}), stored history used")
                    else:
                        time.sleep(5 * (attempt + 1))
    write_store(store)
    _REFRESHED, _STATUS = True, "; ".join(status)
    return _STATUS


def series(kind: str, product: str, flow: str, first: str | None = None) -> dict[str, float]:
    """{first day of month: thousand tonnes} of one stored pair; missing observations are left out. `first`
    (YYYY-MM) drops the months before it."""
    out = {}
    for (k, p, fl, period), row in read_store().items():
        if (k, p, fl) == (kind, product, flow) and (first is None or period >= first):
            v = _number(row["value"])
            if v is not None:
                out[f"{period}-01"] = v
    return dict(sorted(out.items()))


def fetch_pair(indicator_id: str, kind: str, product: str, flow: str, note: str, first: str | None = None):
    def fetch() -> tuple[list[dict], dict]:
        status = refresh()
        values = series(kind, product, flow, first)
        if not values:
            raise validation.StructuralChangeError("\n".join([
                f"STRUCTURAL CHANGE DETECTED in jodi/{indicator_id}", f"WHAT CHANGED: no stored or downloaded value for {product} {flow} (Kazakhstan, KTONS)",
                "ACTION REQUIRED: check data/raw/jodi/jodi_kz_ktons.csv and the JODI files"]))
        records = [{"date": d, "value": v} for d, v in values.items()]
        return records, {"frequency": "monthly", "source_url": f"{BASE}/annual-csv/{kind}/",
                         "dataset_id": f"jodi-{kind}-{product}-{flow}", "note": f"{note} Refresh: {status}."}
    fetch.__name__ = f"fetch_{indicator_id.lower()}"
    return fetch


_COMMON = ("Thousand tonnes, Kazakhstan as reported to JODI-Oil (country-reported, assessment code stored in "
           "data/raw/jodi). Months JODI shows as «-», «x» or «N/A» are missing. JODI's May 2017 production and refinery "
           "values repeat April 2017 (config/source_issues.yaml, jodi_2017_05_copied_april).")

fetch_oil_crude_production_jodi = fetch_pair(
    "OIL_CRUDE_PRODUCTION_JODI", "primary", "CRUDEOIL", "INDPROD",
    "Crude oil production, without gas condensate, from 2002; gaps in 2005-09..11, 2010-01..2012-12 and 2013-11. " + _COMMON)
fetch_oil_ngl_production_jodi = fetch_pair(
    "OIL_NGL_PRODUCTION_JODI", "primary", "NGL", "INDPROD",
    "Natural gas liquids production = gas condensate, from 2016-01: in 2014-2015 the figures are partial (585 and 251 thousand "
    "tonnes for the two years; crude + NGL falls 10-17 % below BNS's oil with condensate in those months, within 0.5 % from 2016 "
    "but 2017-05 and 2025-11), so the earlier months are not taken. " + _COMMON, first="2016-01")
fetch_oil_exports_jodi = fetch_pair(
    "OIL_EXPORTS_JODI", "primary", "CRUDEOIL", "TOTEXPSB",
    "Crude oil exports from 2002, volume; against BNS's OIL_EXPORTS_VOLUME (2015 on) the median is -0.4 %, range -10.2 to +1.8 %. " + _COMMON)
fetch_refined_products_output_jodi = fetch_pair(
    "REFINED_PRODUCTS_OUTPUT_JODI", "secondary", "TOTPRODS", "REFGROUT",
    "Refinery gross output, all products, from 2002. BNS's total shows spikes in 2022-05..07 and 2023-01 that JODI does not "
    "(JODI is 32-36 % below BNS there). " + _COMMON)
fetch_gasoline_output_jodi = fetch_pair(
    "GASOLINE_OUTPUT_JODI", "secondary", "GASOLINE", "REFGROUT", "Motor and aviation gasoline refinery output from 2002. " + _COMMON)
fetch_diesel_output_jodi = fetch_pair(
    "DIESEL_OUTPUT_JODI", "secondary", "GASDIES", "REFGROUT",
    "Gas/diesel oil refinery output from 2002; 6-17 % above BNS's diesel in most months of 2015-2016 (definitions differ). " + _COMMON)
fetch_jet_fuel_output_jodi = fetch_pair(
    "JET_FUEL_OUTPUT_JODI", "secondary", "JETKERO", "REFGROUT", "Jet kerosene refinery output, from 2014-02. " + _COMMON)
fetch_fuel_oil_output_jodi = fetch_pair(
    "FUEL_OIL_OUTPUT_JODI", "secondary", "RESFUEL", "REFGROUT", "Residual fuel oil refinery output from 2002. " + _COMMON)

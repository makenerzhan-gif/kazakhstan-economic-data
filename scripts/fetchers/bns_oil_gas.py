"""Oil, refined products and gas in physical units, from Taldau index 701608 and its predecessors.

Taldau 701608 («Произведено продукции в натуральном выражении») is cut into two segments by the
region/ОКЭД dictionary BNS used while it kept the table:

    January 2014 - December 2019   dictionaries 68,776,1973   terms 741880,741917,<product>
    January 2020 onward            dictionaries 68,90,1973    terms 741880,741927,<product>

The segments do not overlap and are laid end to end (the later one stands where both have a month).
Products are the BNS classifier terms below; a product a segment does not carry returns an empty
node, which simply starts that series later (diesel 2015, jet fuel 2019). A segment that returns
nothing although the stored series has its years is an outage (_segment_values).

Oil with condensate for January-December 2013 is from index 702142 (monthly, crude 3993707 and
condensate 3993712 apart); their sums for 2014 and 2016 equal 701608 to the last digit, and 2013
is 0.07 % below the annual 81 786.7 thousand tonnes of 701608 (checked in tests). 702142 stops in
2017 and misses September 2017, so 701608 stands from 2014.

The bulletin «Основные показатели работы промышленности» (sheet 3) fills the months Taldau has not
yet loaded (fetchers/bns.py::_fetch_oil_production_bulletin); on 2026-12-03 Taldau and the bulletin
carried the same October 2026 figure, 8 556.7.
"""
from __future__ import annotations

import calendar
import csv
import json
import re
from pathlib import Path

import requests

from fetchers import bns
from lib import validation

INDEX_PHYSICAL = "701608"
INDEX_PHYSICAL_OLD = "702142"
SEGMENTS = (("68,776,1973", "741880,741917,{t}", (2014, 2019)),
            ("68,90,1973", "741880,741927,{t}", (2020, 9999)))
PROCESSED_BNS = Path(__file__).resolve().parents[2] / "data" / "processed" / "bns"
PERIOD_MONTH, PERIOD_YEAR = "4", "7"

TERM_OIL = "4659551"            # «Нефть, включая конденсат газовый» (thousand tonnes)
TERM_OIL_ANNUAL_2009_12 = "4126868"
TERM_GAS = "4659552"            # «Газ природный» (million m3)
TERM_GAS_ASSOCIATED = "18749737"
TERM_PRODUCTS = "4659584"       # «Продукты переработки нефти в общем объёме»
TERM_GASOLINE = "4121800"
TERM_DIESEL = "4123349"
TERM_FUEL_OIL = "4123355"
TERM_JET = "20353836"           # «Керосин, включая топливо реактивное»

OLD_CRUDE, OLD_CONDENSATE = "3993707", "3993712"
OLD_DICS = "67,2968"

EI_FILE = Path(__file__).resolve().parents[2] / "data" / "raw" / "resource_history" / "manual_uploads" / \
    "energy_institute_2026_kazakhstan_narrow.csv"


def _root_values(index_id: str, period_id: str, dic_ids: str, terms: str, indicator_id: str,
                 measure_id: str = "1", *, node_id: str = bns.NATIONAL_TERM_ID, parent_id: str = "",
                 pos: str = "0", root_term: str = bns.NATIONAL_TERM_ID) -> dict[str, float]:
    """One node's values of a Taldau segment, keyed by ISO date: month start for monthly periods, period end
    otherwise. By default the national root; with `parent_id` the children of that node are requested (dimension
    at position `pos`, rooted at `root_term`) and `node_id` picks one of them. An empty dict is a segment the
    table does not carry."""
    body = {"p_parent_id": parent_id, "p_index_id": index_id, "p_keyword": "", "p_period_id": period_id,
            "p_measure_id": measure_id, "p_term_id": root_term, "p_terms": terms,
            "p_dicIds": dic_ids, "idx": pos, "filter": '[{"property":null,"value":null}]', "id": ""}
    resp = requests.post(bns.TALDAU_TREE_DATA_URL, data=body,
                         headers={**bns.HEADERS, "X-Requested-With": "XMLHttpRequest"}, timeout=60)
    resp.raise_for_status()
    raw_name = re.sub(r"\W+", "-", f"{indicator_id}_{index_id}_{period_id}_{dic_ids}_{terms}_{parent_id}").strip("-")
    bns._save_raw(raw_name, resp.content, "json", {
        "source_url": bns.TALDAU_TREE_DATA_URL, "index_id": index_id, "request_body": body})
    nodes = json.loads(resp.content)
    root = next((n for n in nodes if n.get("id") == node_id), None)
    if root is None:
        if not nodes:
            return {}
        raise validation.StructuralChangeError("\n".join([
            f"STRUCTURAL CHANGE DETECTED in bns/{indicator_id}",
            f"WHAT CHANGED: no tree node with id={node_id!r} in the response",
            "EXPECTED: the node the series is read from",
            f"ACTUAL: {[n.get('id') for n in nodes]}",
            f"ACTION REQUIRED: inspect {bns.TALDAU_TREE_DATA_URL} (index_id={index_id}, terms={terms}) "
            "and update scripts/fetchers/bns_oil_gas.py"]))
    out: dict[str, float] = {}
    for key, value in root.items():
        if not (isinstance(key, str) and key.startswith("y") and key[1:].isdigit() and len(key) == 7):
            continue
        month, year = int(key[1:3]), int(key[3:])
        try:
            v = float(value)
        except (TypeError, ValueError):
            continue
        if not 1 <= month <= 12:
            continue
        day = 1 if period_id == PERIOD_MONTH else calendar.monthrange(year, month)[1]
        out[f"{year:04d}-{month:02d}-{day:02d}"] = v
    return out


def _stored_years(indicator_id: str) -> set[int]:
    path = PROCESSED_BNS / f"{indicator_id.lower()}.csv"
    if not path.exists():
        return set()
    with path.open(encoding="utf-8") as f:
        return {int(r["date"][:4]) for r in csv.DictReader(f)}


def _segment_values(index_id: str, period_id: str, dic_ids: str, terms: str, indicator_id: str,
                    years: tuple[int, int]) -> dict[str, float]:
    """_root_values of a segment that covers `years`. A segment that answers with nothing although
    the stored series has those years is an outage, not a segment the table does not carry: on
    2026-12-26 Taldau answered the 2020-onward segment of oil with an empty tree, the monthly
    bulletin took over July-November 2025 with its preliminary figures and the EI figures took over
    2000-2002 of the annual series; two days later Taldau answered again and both went back -- 16
    false revisions. RuntimeError keeps the stored data."""
    values = _root_values(index_id, period_id, dic_ids, terms, indicator_id)
    if not values and any(years[0] <= y <= years[1] for y in _stored_years(indicator_id)):
        raise RuntimeError(f"taldau.stat.gov.kz answered index {index_id}, terms {terms} with no value, though "
                           f"{indicator_id} has stored history in {years[0]}-{min(years[1], 2100)} -- an outage, "
                           "not a segment the table does not carry")
    return values


def monthly_product(term: str, indicator_id: str) -> dict[str, float]:
    """One product of 701608, both segments laid end to end, thousand tonnes or million m3."""
    out: dict[str, float] = {}
    for dics, terms, years in SEGMENTS:
        out.update(_segment_values(INDEX_PHYSICAL, PERIOD_MONTH, dics, terms.format(t=term), indicator_id, years))
    return out


def monthly_oil_2013() -> dict[str, float]:
    """January-December 2013, crude plus condensate from the predecessor index 702142."""
    crude = _segment_values(INDEX_PHYSICAL_OLD, PERIOD_MONTH, OLD_DICS, f"741880,{OLD_CRUDE}", "OIL_PRODUCTION", (2013, 2013))
    cond = _segment_values(INDEX_PHYSICAL_OLD, PERIOD_MONTH, OLD_DICS, f"741880,{OLD_CONDENSATE}", "OIL_PRODUCTION", (2013, 2013))
    return {d: round(v + cond[d], 1) for d, v in crude.items() if d.startswith("2013-") and d in cond}


def _records(values: dict[str, float]) -> list[dict]:
    return [{"date": d, "value": v} for d, v in sorted(values.items())]


def _monthly_manifest(index_id: str, note: str) -> dict:
    return {"frequency": "monthly", "source_url": bns.TALDAU_TREE_DATA_URL,
            "dataset_id": f"taldau-index-{index_id}", "note": note}


def _product_fetcher(indicator_id: str, term: str, note: str):
    def fetch() -> tuple[list[dict], dict]:
        values = monthly_product(term, indicator_id)
        if not values:
            raise validation.StructuralChangeError("\n".join([
                f"STRUCTURAL CHANGE DETECTED in bns/{indicator_id}",
                f"WHAT CHANGED: Taldau {INDEX_PHYSICAL} returned no month for term {term}",
                "ACTION REQUIRED: inspect the index and update scripts/fetchers/bns_oil_gas.py"]))
        return _records(values), _monthly_manifest(INDEX_PHYSICAL, note)
    fetch.__name__ = f"fetch_{indicator_id.lower()}"
    return fetch


_SEG_NOTE = ("Taldau 701608 («Произведено продукции в натуральном выражении»), national; the table is "
             "kept in two segments, 2014-2019 and 2020 onward, laid end to end.")

fetch_refined_products_output = _product_fetcher(
    "REFINED_PRODUCTS_OUTPUT", TERM_PRODUCTS,
    "Thousand tonnes. Petroleum products in total (Продукты переработки нефти в общем объёме) from 2014-01. " + _SEG_NOTE)
fetch_gasoline_output = _product_fetcher(
    "GASOLINE_OUTPUT", TERM_GASOLINE, "Thousand tonnes. Motor gasoline from 2014-01. " + _SEG_NOTE)
fetch_diesel_output = _product_fetcher(
    "DIESEL_OUTPUT", TERM_DIESEL, "Thousand tonnes. Diesel fuel from 2015-01 (the 2014 months are empty in the source). " + _SEG_NOTE)
fetch_jet_fuel_output = _product_fetcher(
    "JET_FUEL_OUTPUT", TERM_JET, "Thousand tonnes. Kerosene including jet fuel from 2019-01. " + _SEG_NOTE)
fetch_fuel_oil_output = _product_fetcher(
    "FUEL_OIL_OUTPUT", TERM_FUEL_OIL, "Thousand tonnes. Fuel oil (мазут) from 2014-01. " + _SEG_NOTE)
fetch_gas_production = _product_fetcher(
    "GAS_PRODUCTION", TERM_GAS,
    "Million cubic metres. Natural gas, gross output (includes associated gas) from 2014-01; marketable gas is "
    "smaller, injected and flared gas are not published here. " + _SEG_NOTE)
fetch_gas_production_associated = _product_fetcher(
    "GAS_PRODUCTION_ASSOCIATED", TERM_GAS_ASSOCIATED,
    "Million cubic metres. Associated petroleum gas from 2015-01 (part of GAS_PRODUCTION). " + _SEG_NOTE)


def fetch_oil_production() -> tuple[list[dict], dict]:
    """Crude oil with gas condensate, thousand tonnes, monthly from 2013-01.

    2014 onward is Taldau 701608; 2013 is the sum of crude and condensate of 702142; the monthly
    bulletin fills the months after Taldau's last one. Taldau stands wherever it has a value."""
    values = monthly_oil_2013()
    values.update(monthly_product(TERM_OIL, "OIL_PRODUCTION"))
    try:
        bulletin = {r["date"]: r["value"] for r in bns._fetch_oil_production_bulletin()[0]}
    except validation.StructuralChangeError:
        raise
    except Exception:  # noqa: BLE001 -- the bulletin only extends the series; Taldau and the stored history remain
        bulletin = {}
    last = max(values) if values else ""
    values.update({d: v for d, v in bulletin.items() if d > last})
    if not values:
        raise validation.StructuralChangeError("STRUCTURAL CHANGE DETECTED in bns/OIL_PRODUCTION: no month from Taldau or the bulletin")
    note = ("Thousand tonnes. Crude oil including gas condensate. 2014 onward: Taldau 701608 (national, two "
            "segments laid end to end); 2013: crude plus condensate of Taldau 702142 (0.07 % below the annual 81 786.7 "
            "of 701608); months after Taldau's last one: the monthly BNS bulletin «Основные показатели работы "
            "промышленности», sheet 3. Crude and condensate apart: JODI series (OIL_CRUDE_PRODUCTION_JODI, "
            "OIL_NGL_PRODUCTION_JODI).")
    return _records(values), _monthly_manifest(INDEX_PHYSICAL, note)


def fetch_refining_ratio() -> tuple[list[dict], dict]:
    """Petroleum products output as a percentage of oil production, monthly from 2014-01.

    A proxy of how much of the oil produced goes through Kazakhstan's refineries: BNS does not publish
    the crude actually refined, so the numerator is the output of petroleum products (a mass of products,
    not of crude refined) and the ratio is not a throughput share."""
    oil = monthly_oil_2013()
    oil.update(monthly_product(TERM_OIL, "REFINING_RATIO"))
    products = monthly_product(TERM_PRODUCTS, "REFINING_RATIO")
    ratio = {d: round(100.0 * v / oil[d], 2) for d, v in products.items() if oil.get(d)}
    if not ratio:
        raise validation.StructuralChangeError("STRUCTURAL CHANGE DETECTED in bns/REFINING_RATIO: no month where both series exist")
    note = ("Per cent: REFINED_PRODUCTS_OUTPUT / OIL_PRODUCTION x 100 (Taldau 701608, both from the same table), from 2014-01. "
            "Proxy only -- the crude actually refined is not published by BNS or JODI. The products total carries source "
            "errors in 2022-05..07 and 2023-01 (config/source_issues.yaml, refined_products_total_2022_2023), which show as "
            "ratios of 32-44 % against a median of 22 %.")
    return _records(ratio), _monthly_manifest(INDEX_PHYSICAL, note)


# --- annual oil with condensate from 1991 -------------------------------------------------------

def _energy_institute_oil() -> dict[int, float]:
    """Energy Institute Statistical Review, Kazakhstan oil production incl. condensate, thousand tonnes
    by year (the file stores million tonnes with two decimals)."""
    out: dict[int, float] = {}
    with EI_FILE.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("Var") == "oilprod_mt":
                out[int(row["Year"])] = round(float(row["Value"]) * 1000, 1)
    if not out:
        raise validation.StructuralChangeError(f"STRUCTURAL CHANGE DETECTED in bns/OIL_PRODUCTION_ANNUAL: no oilprod_mt rows in {EI_FILE.name}")
    return out


def annual_bns() -> dict[int, float]:
    """BNS annual oil with condensate, thousand tonnes: 2000-2002, 2009-2012 and 2013 onward (three Taldau
    segments of 701608; 2003-2008 are empty in every segment)."""
    out: dict[int, float] = {}
    segs = (("68,776,2813,59,60,1973", f"741880,741917,3629946,741907,741908,{TERM_OIL}", (2000, 2002)),
            ("68,90,1973", f"741880,741927,{TERM_OIL_ANNUAL_2009_12}", (2009, 2012)),
            ("68,90,1973", f"741880,741927,{TERM_OIL}", (2013, 9999)))
    for dics, terms, years in segs:
        for d, v in _segment_values(INDEX_PHYSICAL, PERIOD_YEAR, dics, terms, "OIL_PRODUCTION_ANNUAL", years).items():
            out[int(d[:4])] = v
    return out


def fetch_oil_production_annual() -> tuple[list[dict], dict]:
    """Oil with condensate, thousand tonnes, annual from 1991: BNS where Taldau has the year, otherwise the
    Energy Institute figure. The two agree to the rounding of EI (10 thousand tonnes) in every year both
    have, except 2025 (EI 99 375.6, BNS 99 556.6)."""
    ei, bns_years = _energy_institute_oil(), annual_bns()
    years = {y: v for y, v in ei.items() if y >= 1991}
    years.update(bns_years)
    from_ei = sorted(y for y in years if y not in bns_years)
    note = ("Thousand tonnes. Crude oil including gas condensate, calendar year. BNS (Taldau 701608) for "
            f"{', '.join(str(y) for y in sorted(bns_years)[:3])}, 2009 onward; Energy Institute Statistical Review 2026 "
            f"(data/raw/resource_history/manual_uploads) for {from_ei[0]}-{from_ei[-1]} except the BNS years: "
            f"{', '.join(str(y) for y in from_ei)}. EI's own series equals BNS to its rounding (10 thousand tonnes) in "
            "2000-2002 and 2009-2024; for 2025 EI reads 99 375.6 and BNS 99 556.6.")
    records = [{"date": f"{y}-12-31", "value": v} for y, v in sorted(years.items())]
    return records, {"frequency": "annual", "source_url": bns.TALDAU_TREE_DATA_URL,
                     "dataset_id": f"taldau-index-{INDEX_PHYSICAL}+energy-institute", "note": note}


def fetch_oil_production_ei() -> tuple[list[dict], dict]:
    """Energy Institute Statistical Review of World Energy: Kazakhstan oil production, thousand tonnes, 1985-."""
    ei = _energy_institute_oil()
    records = [{"date": f"{y}-12-31", "value": v} for y, v in sorted(ei.items())]
    return records, {"frequency": "annual", "source_url": "https://www.energyinst.org/statistical-review",
                     "dataset_id": EI_FILE.name,
                     "note": "Thousand tonnes (EI: million tonnes, two decimals). Crude oil including condensate and NGL "
                             "as EI defines production. Manual download (energyinst.org refuses automated requests), "
                             "Statistical Review 2026, years 1985-2025."}

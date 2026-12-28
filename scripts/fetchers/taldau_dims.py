"""Item-level series from Taldau (taldau.stat.gov.kz), BNS's indicator database: one
dimension of an index expanded into its children (ОКЭД sections, asset types …), national.

Added 2026-09-25 for the production function (capital by section and by asset type,
employment by section back to 2001). Mechanism as in fetchers/bns.py
`_fetch_taldau_annual_index`, with the tree opened one level: POST GetIndexTreeData with
`p_parent_id` = `p_term_id` = the root term of the dimension to expand and `idx` = that
dimension's position in `p_dicIds`; the answer is the list of child nodes, each carrying
the usual 'yMMYYYY' value keys. The total comes from the same call without a parent. The
children are checked to add up to the total in the latest year before anything is kept.

Dataset keys (config/dims.yaml, fetcher: taldau): index_id, period_id, measure_id, dic_ids,
terms, expand_pos (the dimension's position), expand_term (its root term), dictionary
(okved_sections, or from_table: the Taldau term id is the code), term_codes ({term id: code},
in place of a dictionary; an unlisted child stops the dataset), scale (divide by), sum_check
(false for ratios). Monthly values are dated the first day of the month.
"""
from __future__ import annotations

import calendar
import gzip
import io
import json
import sys
import time
from datetime import date, datetime
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib import dims, raw_store, validation  # noqa: E402

TREE_URL = "https://taldau.stat.gov.kz/ru/NewIndex/GetIndexTreeData"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; KZEconDataPipeline/1.0; +https://github.com/)",
           "X-Requested-With": "XMLHttpRequest"}
NATIONAL_TERM = "741880"
# An answer without the national node is asked again after this pause (seconds): on 2026-12-23,
# while Taldau timed out on other calls, it answered seven regional indexes with no national node
# for any item; the same calls answered in full an hour later (identical bytes to 2026-11-25).
EMPTY_ANSWER_RETRIES, EMPTY_ANSWER_PAUSE = 2, 10.0


def _tree(ds: dict, parent: str = "", pos: str = "0", term: str = NATIONAL_TERM) -> list[dict]:
    body = {"p_parent_id": parent, "p_index_id": ds["index_id"], "p_keyword": "", "p_period_id": ds.get("period_id", "7"),
            "p_measure_id": ds["measure_id"], "p_term_id": term, "p_terms": ds["terms"], "p_dicIds": ds["dic_ids"],
            "idx": pos, "filter": '[{"property":null,"value":null}]', "id": ""}
    resp = requests.post(TREE_URL, data=body, headers=HEADERS, timeout=60)
    resp.raise_for_status()
    today = date.today()
    name = f"{ds['id']}_{'children' if parent else 'total'}"
    path = raw_store.save_raw_bytes("bns", name, today, "json", resp.content)
    raw_store.write_download_manifest("bns", name, today, {
        "downloaded_at": datetime.now().isoformat(), "raw_file": path.name, "source_url": TREE_URL, "request_body": body})
    return json.loads(resp.content)


def node_values(node: dict, frequency: str) -> dict[str, float]:
    """{date: value} from a node's 'yMMYYYY' keys; annual and quarterly dated at period end
    here, as fetchers/bns.py does (update_dims does not restate dates; annual stays YYYY-12-31)."""
    out = {}
    for k, v in node.items():
        if not (isinstance(k, str) and len(k) == 7 and k[0] == "y" and k[1:].isdigit()) or v in (None, ""):
            continue
        month, year = int(k[1:3]), int(k[3:])
        try:
            value = float(v)
        except (TypeError, ValueError):
            continue
        if frequency == "weekly":
            # 'yWWYYYY', WW the ISO week (period_id 2): dated its Wednesday, the day BNS registers the
            # weekly food prices (y442026 = the bulletin «на 28 октября 2026»). Added 2026-11-13.
            try:
                out[date.fromisocalendar(year, month, 3).isoformat()] = value
            except ValueError:
                continue
        elif frequency == "quarterly":
            out[f"{year:04d}-{month - 2:02d}-01"] = value      # the quarter's first day, the dims convention
        elif frequency == "monthly":
            out[f"{year:04d}-{month:02d}-01"] = value          # the month's first day, as the CPI detail
        else:
            out[f"{year:04d}-{month:02d}-{calendar.monthrange(year, month)[1]:02d}"] = value
    return out


def _structural(ds: dict, what: str) -> None:
    raise validation.StructuralChangeError("\n".join([
        f"STRUCTURAL CHANGE DETECTED in bns/{ds['id']}", f"WHAT CHANGED: {what}",
        f"ACTION REQUIRED: inspect {TREE_URL} (index {ds['index_id']}) and update config/dims.yaml / scripts/fetchers/taldau_dims.py"]))


def fetch(ds: dict) -> tuple[list[dict], dict]:
    freq = ds["frequency"]
    scale = float(ds.get("scale", 1))
    total_nodes = [n for n in _tree(ds) if n.get("id") == NATIONAL_TERM]
    if not total_nodes:
        _structural(ds, "no national root node")
    total = node_values(total_nodes[0], freq)
    children = _tree(ds, parent=ds["expand_term"], pos=str(ds["expand_pos"]), term=ds["expand_term"])
    dictionary = None if ds.get("dictionary", "from_table") == "from_table" else dims.load_dictionary(ds["dictionary"])
    records = []
    for node in children:
        values = node_values(node, freq)
        if not values:
            continue
        label = " ".join(str(node.get("text", "")).split())
        if ds.get("term_codes"):
            code = ds["term_codes"].get(int(node["id"]))
            if code is None:
                _structural(ds, f"child {node['id']} {label!r} is not in the dataset's term_codes")
            name = label
        elif dictionary is None:
            code, name = str(node["id"]), label
        else:
            hit = dims.match_item(label, dictionary)
            if hit is None:
                _structural(ds, f"child {label!r} matches no entry of dictionaries/{ds['dictionary']}.csv")
            code, name = hit[0], label
        records += [{"date": d, "region": dims.NATIONAL, "item_code": code, "item_name": name, "value": round(v / scale, 6)}
                    for d, v in values.items()]
    if len({r["item_code"] for r in records}) < ds.get("min_items", 3):
        _structural(ds, f"only {len({r['item_code'] for r in records})} children with data")
    if ds.get("sum_check", True):
        latest = max(total)
        parts = sum(r["value"] for r in records if r["date"] == latest) * scale
        if abs(parts - total[latest]) > 1e-4 * abs(total[latest]):
            _structural(ds, f"children sum to {parts:.0f} in {latest}, the total is {total[latest]:.0f}")
    records += [{"date": d, "region": dims.NATIONAL, "item_code": "TOTAL", "item_name": "Всего", "value": round(v / scale, 6)}
                for d, v in total.items()]
    records.sort(key=lambda r: (r["item_code"], r["date"]))
    return records, {"frequency": freq, "source_url": TREE_URL, "dataset_id": f"taldau-index-{ds['index_id']}",
                     "note": ds.get("note", "")}


# ---------------------------------------------------------------- regional × item, monthly (fetcher: taldau_regional)
#
# Added 2026-09-27 for industry by region: an index with a region dimension and an item
# dimension (ОКЭД activity, industrial product, shipment direction …). For each configured
# item two calls: the national node, then the region dimension opened one level (the oblasts
# and the three cities). Items are listed in config/dims.yaml (`items`: Taldau term id and
# code), so the dataset does not drift when BNS adds terms. Other dimensions stay at the
# segment's defaults (`terms`); `fixed` pins extra positions per item group (e.g. the
# shipment direction). Monthly values are dated the first day of the month (the dims
# convention for flows); the raw answers of a run are archived as one gzipped JSON file.

def _post(ds: dict, terms: str, parent: str = "", pos: str = "0", term: str = NATIONAL_TERM) -> list[dict]:
    body = {"p_parent_id": parent, "p_index_id": ds["index_id"], "p_keyword": "", "p_period_id": ds.get("period_id", "4"),
            "p_measure_id": ds.get("measure_id", "0"), "p_term_id": term, "p_terms": terms, "p_dicIds": ds["dic_ids"],
            "idx": pos, "filter": '[{"property":null,"value":null}]', "id": ""}
    last = None
    for attempt in range(3):
        try:
            resp = requests.post(TREE_URL, data=body, headers=HEADERS, timeout=120)
            resp.raise_for_status()
            return json.loads(resp.content)
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout, ValueError) as exc:
            last = exc
    raise last  # type: ignore[misc]


def monthly_values(node: dict) -> dict[str, float]:
    """{YYYY-MM-01: value} from a node's 'yMMYYYY' keys (period 4 = month)."""
    return {d[:8] + "01": v for d, v in node_values(node, "monthly").items()}


def _region_values(node: dict, frequency: str) -> dict[str, float]:
    """Monthly and quarterly values on the period's first day, annual on 31 December."""
    if frequency == "monthly":
        return monthly_values(node)
    return node_values(node, frequency)


def fetch_regional(ds: dict) -> tuple[list[dict], dict]:
    """`refresh_days` (default 0): the stored records are returned while the last download is
    younger -- a product dataset takes a few hundred calls and Taldau updates monthly.

    Added 2026-11-07 (housing, agricultural and construction prices, tariffs, legal entities,
    regional wages):
      item `index_id`  an item from another index with the same dimensions (registered and
                       active legal entities, 701159 / 701160);
      `frequency`      quarterly and annual values as node_values dates them;
      `flat_regions`   the root answer itself lists the national node and the regional ones
                       (the housing indices 703083 / 703116 list 21 cities, not oblasts);
                       `region_terms` {term id: region code, or null to drop} then maps them,
                       an unlisted term stops the dataset;
      `segments`       [{dic_ids, terms}]: the same items under several dimension sets, later
                       segments winning on a common date (freight tariffs, 703062, changed
                       its classification in 2026); a segment may set its own `region_pos` and
                       `national_term` (from 2025 some indices use region dictionary 4843, whose
                       national node is 77397431, not 741880 -- added 2026-11-10), its own
                       `item_pos`, and `items` (the item codes it carries);
      item `measure_id` overrides the dataset's (items from indices with other units);
      `frequency: weekly` (period_id 2) dates each ISO week at its Wednesday; `national_only: true`
                       keeps the national node and does not expand the regions (2026-11-13).
    """
    if ds.get("refresh_days"):
        from fetchers import imf_dims
        fresh = imf_dims.stored_if_fresh(ds, "bns", ds["id"])
        if fresh:
            return fresh
    today = date.today()
    freq = ds["frequency"]
    scale = float(ds.get("scale", 1))
    rp, ip = int(ds.get("region_pos", 0)), int(ds["item_pos"])
    variants = ds.get("variants") or [{"suffix": "", "fixed": {}}]
    segments = ds.get("segments") or [{"dic_ids": ds["dic_ids"], "terms": ds["terms"]}]
    region_terms = {str(k): v for k, v in (ds.get("region_terms") or {}).items()}
    out: dict[tuple[str, str, str], dict] = {}
    raw, unknown, missing, empty = [], set(), [], []
    for seg in segments:
        base = seg["terms"].split(",")
        nt = str(seg.get("national_term", ds.get("national_term", NATIONAL_TERM)))   # 77397431 under region dictionary 4843 (2025+)
        rp = int(seg.get("region_pos", ds.get("region_pos", 0)))
        ip = int(seg.get("item_pos", ds["item_pos"]))
        for item in ds["items"]:
            if seg.get("items") and item["code"] not in seg["items"]:
                continue                                  # a segment can carry only some of the items
            ids = {**ds, "dic_ids": seg["dic_ids"], "index_id": item.get("index_id", ds["index_id"]),
                   "measure_id": str(item.get("measure_id", ds.get("measure_id", "0")))}
            for var in variants:
                terms = list(base)
                terms[ip], terms[rp] = str(item["term"]), nt
                for p, t in (var.get("fixed") or {}).items():
                    terms[int(p)] = str(t)
                tstr = ",".join(terms)
                code = f"{item['code']}{var['suffix']}"
                root = _post(ids, tstr, term=nt)
                top = [n for n in root if str(n.get("id")) == nt]
                for _ in range(EMPTY_ANSWER_RETRIES if not top else 0):
                    time.sleep(EMPTY_ANSWER_PAUSE)
                    root = _post(ids, tstr, term=nt)
                    top = [n for n in root if str(n.get("id")) == nt]
                    if top:
                        break
                if not top and not root:
                    empty.append(code)
                if ds.get("flat_regions"):
                    regions = [n for n in root if str(n.get("id")) != nt]
                elif ds.get("national_only"):
                    regions = []                         # the regional nodes are not wanted (or not regions)
                elif top and str(top[0].get("leaf")).lower() != "true":
                    regions = _post(ids, tstr, parent=nt, pos=str(rp), term=nt)
                else:
                    regions = []
                raw.append({"code": code, "index_id": ids["index_id"], "terms": tstr, "national": top, "regions": regions})
                if not top:
                    missing.append(code)
                    continue
                name = " ".join(str(item["name"]).split())      # the node's own text is the region's
                unit = top[0].get("measureName")
                name = f"{name}{var.get('name', '')}" + (f", {unit.lower()}" if unit and ds.get("unit_in_name") else "")
                for d, v in _region_values(top[0], freq).items():
                    out[(d, dims.NATIONAL, code)] = {"date": d, "region": dims.NATIONAL, "item_code": code, "item_name": name,
                                                     "value": round(v / scale, 6)}
                for node in regions:
                    if region_terms:
                        if str(node.get("id")) not in region_terms:
                            unknown.add(f"{node.get('id')} {node.get('text')}")
                            continue
                        reg = region_terms[str(node.get("id"))]
                        if reg is None:
                            continue
                    else:
                        hit = dims.match_region(node.get("text", ""))
                        if hit is None:
                            unknown.add(node.get("text"))
                            continue
                        reg = hit[0]
                    for d, v in _region_values(node, freq).items():
                        out[(d, reg, code)] = {"date": d, "region": reg, "item_code": code, "item_name": name,
                                               "value": round(v / scale, 6)}
    if unknown:
        where = "the dataset's region_terms" if region_terms else "dictionaries/regions.csv"
        _structural(ds, f"region nodes matching no entry of {where}: {sorted(unknown)}")
    # An item with stored history that comes back with nothing at all is never a quiet warning: on
    # 2026-12-28 Taldau answered TOTAL of INVESTMENT_BY_SOURCE_BY_REGION with an empty tree, one item
    # of eight was under the 20 % threshold below, and the dataset was written without its 462 TOTAL
    # observations. (A code missing in one segment but read from another still has records.)
    got = {k[2] for k in out}
    lost = sorted({c for c in missing if c not in got} & {r["item_code"] for r in dims.load_processed(ds["id"])})
    if lost:
        if all(c in empty for c in lost):
            raise RuntimeError(f"taldau.stat.gov.kz answered with an empty tree for {lost}, which have stored history "
                               f"(also after {EMPTY_ANSWER_RETRIES} retries) -- an outage, not a change of the index")
        _structural(ds, f"no national node for {lost}, which have stored history")
    if len(missing) > len(ds["items"]) * len(variants) * len(segments) * 0.2:
        if empty and len(empty) == len(missing):
            # every miss was an empty tree, not a tree without the node: Taldau did not answer
            raise RuntimeError(f"taldau.stat.gov.kz answered with an empty tree for {missing} "
                               f"(also after {EMPTY_ANSWER_RETRIES} retries) -- an outage, not a change of the index")
        _structural(ds, f"no national node for {missing}")
    records = sorted(out.values(), key=lambda r: (r["item_code"], r["region"], r["date"]))
    # gzip with a fixed mtime: an unchanged answer gives identical bytes (raw_store dedups them)
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
        gz.write(json.dumps(raw, ensure_ascii=False).encode())
    path = raw_store.save_raw_bytes("bns", ds["id"], today, "json.gz", buf.getvalue())
    raw_store.write_download_manifest("bns", ds["id"], today, {
        "downloaded_at": datetime.now().isoformat(), "raw_file": path.name, "source_url": TREE_URL, "index_id": ds["index_id"]})
    warnings = [f"no national node (term not in this index any more?): {missing}"] if missing else []
    return records, {"frequency": freq, "source_url": TREE_URL, "dataset_id": f"taldau-index-{ds['index_id']}",
                     "note": ds.get("note", ""), "warnings": warnings}

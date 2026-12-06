"""Kazakhstan's oil and gas reserves (BNS SEEA asset account) and the Energy Institute Statistical Review series.

Both read files that are already in the repository (added 2026-12-06, issue #54 item 17 and the EI proposal):

* OIL_GAS_RESERVES -- data/raw/bns_seea/seea_mineral_asset_account_long.csv, the BNS mineral and energy asset account
  (SEEA, «Счёт активов минеральных и энергетических ресурсов»), written by scripts/fetch_natural_capital.py. The
  international «proved reserves» figure has no open source: the Energy Institute dropped reserves from the Statistical
  Review, the EIA international bulk file keeps only coal reserves (checked 2026-12-06), OPEC's ASB refuses automated
  downloads, and the Oil & Gas Journal figure carried by bp/EIA/OWID has been 30 bn barrels since 2007. The BNS account
  is the official series: commercially recoverable reserves at the end of the year, with the year's flows.
* EI_ENERGY -- data/raw/resource_history/manual_uploads/energy_institute_<year>_kazakhstan_narrow.csv, the Kazakhstan
  rows of the Statistical Review's narrow file, downloaded by hand (energyinst.org refuses automated requests).
"""
from __future__ import annotations

import csv
from pathlib import Path

from lib import dims, validation

REPO_ROOT = Path(__file__).resolve().parents[2]

SEEA_PATH = "data/raw/bns_seea/seea_mineral_asset_account_long.csv"
SEEA_RESOURCES = {"Нефть (млн. тонн)": ("OIL", "нефть, млн т"), "Конденсат (млн. тонн)": ("CONDENSATE", "конденсат, млн т"),
                  "Газ (млрд.м³)": ("GAS", "газ, млрд м³")}
SEEA_FLOWS = {
    "Запасы минеральных и энергетических ресурсов на начало периода": ("OPENING", "запасы на начало года"),
    "Добавление к запасам": ("ADDITIONS", "добавление к запасам"),
    "Открытие новых запасов": ("DISCOVERIES", "открытие новых запасов"),
    "Переоценка в сторону увеличения": ("REAPPRAISAL_UP", "переоценка в сторону увеличения"),
    "Выбытие из запасов": ("REDUCTIONS", "выбытие из запасов"),
    "Добыча": ("EXTRACTION", "добыча"),
    "Экстраординарные потери": ("CATASTROPHIC_LOSSES", "экстраординарные потери"),
    "Переоценка в сторону уменьшения": ("REAPPRAISAL_DOWN", "переоценка в сторону уменьшения"),
    "Запасы минеральных и энергетических ресурсов на конец периода": ("CLOSING", "запасы на конец года"),
}


def _structural(ds: dict, what: str, expected: str = "", actual: str = "") -> None:
    raise validation.StructuralChangeError("\n".join([
        f"STRUCTURAL CHANGE DETECTED in {ds['agency']}/{ds['id']}", f"WHAT CHANGED: {what}",
        f"EXPECTED: {expected}", f"ACTUAL: {actual}", "ACTION REQUIRED: inspect the file and scripts/fetchers/energy_resources.py"]))


def _record(year: int, code: str, name: str, value: float, ndigits: int = 4) -> dict:
    return {"date": f"{year}-12-31", "region": dims.NATIONAL, "item_code": code, "item_name": name, "value": round(value, ndigits)}


def seea_account(path: Path) -> dict[tuple[str, str], dict[int, float]]:
    """{(resource code, flow code): {year: value}} for oil, condensate and gas."""
    out: dict[tuple[str, str], dict[int, float]] = {}
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            res, flow = SEEA_RESOURCES.get(row["resource"]), SEEA_FLOWS.get(row["item"])
            if res and flow and row["value"] not in ("", None):
                out.setdefault((res[0], flow[0]), {})[int(row["year"])] = float(row["value"])
    return out


def seea_records(acc: dict[tuple[str, str], dict[int, float]], ds: dict) -> list[dict]:
    """The account's flows, OIL_CONDENSATE (= oil + condensate) and the reserves-to-extraction ratio in years.
    Every year must close: opening + additions - reductions = closing (to 0.15, the account's rounding)."""
    names = {code: label for code, label in SEEA_RESOURCES.values()}
    flows = {code: label for code, label in SEEA_FLOWS.values()}
    records: list[dict] = []
    for res in ("OIL", "CONDENSATE", "GAS"):
        for year in sorted(acc.get((res, "CLOSING"), {})):
            get = lambda flow: acc.get((res, flow), {}).get(year)  # noqa: E731
            opening, add, red, closing = get("OPENING"), get("ADDITIONS"), get("REDUCTIONS"), get("CLOSING")
            if None not in (opening, add, red) and abs(opening + add - red - closing) > 0.15:
                _structural(ds, f"{res} {year}: the account does not close", f"opening + additions - reductions = {closing}",
                            f"{opening} + {add} - {red} = {opening + add - red:.1f}")
            for flow, label in flows.items():
                v = get(flow)
                if v is not None:
                    records.append(_record(year, f"{res}.{flow}", f"{names[res]}: {label}", v))
            extraction = get("EXTRACTION")
            if extraction:
                records.append(_record(year, f"{res}.RP_YEARS", f"{names[res]}: кратность запасов (запасы на конец года / добыча года), лет",
                                       closing / extraction, 1))
    oil, cond = acc.get(("OIL", "CLOSING"), {}), acc.get(("CONDENSATE", "CLOSING"), {})
    oil_x, cond_x = acc.get(("OIL", "EXTRACTION"), {}), acc.get(("CONDENSATE", "EXTRACTION"), {})
    for year in sorted(set(oil) & set(cond)):
        records.append(_record(year, "OIL_CONDENSATE.CLOSING", "нефть и конденсат, млн т: запасы на конец года", oil[year] + cond[year]))
        if oil_x.get(year) and cond_x.get(year) is not None:
            extraction = oil_x[year] + cond_x[year]
            records.append(_record(year, "OIL_CONDENSATE.EXTRACTION", "нефть и конденсат, млн т: добыча", extraction))
            records.append(_record(year, "OIL_CONDENSATE.RP_YEARS",
                                   "нефть и конденсат: кратность запасов (запасы на конец года / добыча года), лет",
                                   (oil[year] + cond[year]) / extraction, 1))
    return records


def fetch_seea_reserves(ds: dict) -> tuple[list[dict], dict]:
    path = REPO_ROOT / ds.get("file", SEEA_PATH)
    records = seea_records(seea_account(path), ds)
    if len({r["item_code"] for r in records}) < ds.get("min_items", 1):
        _structural(ds, "too few items", f">= {ds.get('min_items', 1)}", str(len({r['item_code'] for r in records})))
    return records, {"frequency": ds["frequency"], "source_url": "https://stat.gov.kz (BNS, SEEA asset account; scripts/fetch_natural_capital.py)",
                     "dataset_id": str(path.relative_to(REPO_ROOT)), "note": ds.get("note", "")}


def ei_values(path: Path) -> dict[str, dict[int, float]]:
    """{EI variable: {year: value}} from the narrow file (columns Year, Var, Value)."""
    out: dict[str, dict[int, float]] = {}
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row.get("Value") not in ("", None):
                out.setdefault(row["Var"], {})[int(row["Year"])] = float(row["Value"])
    return out


def fetch_energy_institute(ds: dict) -> tuple[list[dict], dict]:
    """The items of the dataset (config: items = {item code: {var: EI variable, name: ...}}). A configured variable
    missing from the file is a structural change: EI renames variables between editions."""
    path = REPO_ROOT / ds["file"]
    values = ei_values(path)
    missing = [spec["var"] for spec in ds["items"].values() if spec["var"] not in values]
    if missing:
        _structural(ds, "variables missing from the Energy Institute file", ", ".join(missing), f"{len(values)} variables in {path.name}")
    start = ds.get("start_year", 1985)
    records = [_record(year, code, spec["name"], v) for code, spec in ds["items"].items()
               for year, v in sorted(values[spec["var"]].items()) if year >= start]
    records += ei_derived(values, real_gdp(), start, ds.get("intensity_base_year", 2010))
    return records, {"frequency": ds["frequency"], "source_url": "https://www.energyinst.org/statistical-review",
                     "dataset_id": str(path.relative_to(REPO_ROOT)), "note": ds.get("note", "")}


REAL_GDP_PATH = "data/processed/imf/imf_real_gdp.csv"


def real_gdp(path: Path | None = None) -> dict[int, float]:
    """IMF WEO real GDP in national currency, outturns only: the WEO's own estimates and projections are left out."""
    path = path or REPO_ROOT / REAL_GDP_PATH
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as fh:
        return {int(r["date"][:4]): float(r["value"]) for r in csv.DictReader(fh)
                if r.get("value") and r.get("transformation", "level") == "level"}


def _share(part: dict[int, float], total: dict[int, float]) -> dict[int, float]:
    return {y: part[y] / total[y] * 100 for y in part if total.get(y)}


def ei_derived(values: dict[str, dict[int, float]], gdp: dict[int, float], start: int, base: int) -> list[dict]:
    """Shares in generation and primary energy, and intensities of real GDP as indices (base year = 100): the
    constant-price base of the WEO series is not stated, so a level per tenge would carry an arbitrary unit."""
    out: list[dict] = []
    elect = values.get("elect_twh", {})
    tes = values.get("tes_ej", {})
    shares = {
        "ELECTRICITY.COAL_SHARE_PCT": ("electbyfuel_coal", elect, "Доля угля в выработке электроэнергии, %"),
        "ELECTRICITY.GAS_SHARE_PCT": ("electbyfuel_gas", elect, "Доля газа в выработке электроэнергии, %"),
        "ELECTRICITY.HYDRO_SHARE_PCT": ("hydro_twh", elect, "Доля ГЭС в выработке электроэнергии, %"),
        "ELECTRICITY.RENEWABLES_SHARE_PCT": ("ren_power_twh", elect, "Доля ВИЭ (без ГЭС) в выработке электроэнергии, %"),
        "ENERGY.COAL_SHARE_PCT": ("coal_tes_ej", tes, "Доля угля в первичном потреблении энергии, %"),
        "ENERGY.OIL_SHARE_PCT": ("oil_tes_ej", tes, "Доля нефти в первичном потреблении энергии, %"),
        "ENERGY.GAS_SHARE_PCT": ("gas_tes_ej", tes, "Доля газа в первичном потреблении энергии, %"),
    }
    for code, (var, total, name) in shares.items():
        for y, v in sorted(_share(values.get(var, {}), total).items()):
            if y >= start:
                out.append(_record(y, code, name, v, 2))
    intensities = {
        "ENERGY.INTENSITY_INDEX": ("tes_ej", f"Энергоёмкость ВВП: первичное потребление энергии / реальный ВВП (МВФ), {base} = 100"),
        "CO2.INTENSITY_INDEX": ("co2_mtco2", f"Углеродоёмкость ВВП: выбросы CO₂ / реальный ВВП (МВФ), {base} = 100"),
    }
    for code, (var, name) in intensities.items():
        ratio = {y: v / gdp[y] for y, v in values.get(var, {}).items() if gdp.get(y)}
        if base in ratio:
            for y, r in sorted(ratio.items()):
                if y >= start:
                    out.append(_record(y, code, name, r / ratio[base] * 100, 2))
    return out

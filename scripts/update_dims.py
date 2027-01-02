#!/usr/bin/env python3
"""Update pipeline for the dimensional (item-level) datasets in config/dims.yaml.

Same shape as update_bns.py — fetch, validate, record revisions, write processed,
write metadata, log — but every record carries an item_code, and the result goes
to data/unified/macro_dims_long.csv.gz (gzip) rather than macro_long.csv (see lib/dims.py).
Each dataset names its agency; the fetcher is chosen by it (bns, wb, eia).

    python scripts/update_dims.py                 # every dataset
    python scripts/update_dims.py --only wb eia   # by agency or dataset id
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import dims, metadata, pipeline_logging, revisions, validation  # noqa: E402
from fetchers import analytics, nbk_deposits, bns_balances, bns_cpi, cisstat, comtrade, cpi_weights, gdp_discrete, krem_tariffs, minfin_quasifiscal, nbk_balance_groups, nbk_records, tariff_jumps, damu, gfss, minfin_regions, neer_import, kase_ifrs, nbk_expectations, nbk_fx, bns_dims, bns_living, bns_resource_use, bns_trade, eia, gravity, imf_dims, kase_dims, kase_eurobonds, kmg, manual_vintages, nbk_cube, nbk_operations, nbk_dims, regional_balance, taldau_dims, wb, world_misc  # noqa: E402
from fetchers import budget_law, cpc, energy_resources, kgd_nf, krem_orders, local_budget_programmes, lpg_caps, minfin_budget_plan, minfin_execution, minfin_classification, tax_by_industry  # noqa: E402
from fetchers import nbk, nbk_dims_fallback  # noqa: E402

# Keyed by a dataset's `fetcher` when it names one, else by its agency.
AGENCY_FETCHERS = {"bns": bns_dims.fetch, "bns_trade": bns_trade.fetch, "wb": wb.fetch, "eia": eia.fetch, "eia_intl": eia.fetch_intl,
                   "gravity": gravity.fetch, "taldau": taldau_dims.fetch,
                   "nbk_survey": nbk_dims.fetch, "nbk_debt_schedule": nbk_dims.fetch_debt_schedule,
                   "nbk_classified": nbk_dims.fetch_classified, "nbk_cube": nbk_cube.fetch, "manual_vintages": manual_vintages.fetch, "sovereign_ratings": manual_vintages.fetch_ratings, "manual_table": manual_vintages.fetch_table,
                   "nbk_interventions": nbk_operations.fetch_interventions, "nbk_open_position": nbk_operations.fetch_open_position,
                   "nbk_deposit_auctions": nbk_operations.fetch_deposit_auctions,
                   "kase_indices": kase_dims.fetch_indices, "kase_bond_volumes": kase_dims.fetch_bond_volumes,
                   "minfin_economic": minfin_classification.fetch_economic, "minfin_economic_old": minfin_classification.fetch_economic_old, "minfin_resource": minfin_classification.fetch_resource, "minfin_receipts": minfin_classification.fetch_receipts, "kgd_nf": kgd_nf.fetch,
                   "bns_env_taxes": tax_by_industry.fetch_env_taxes, "tax_industry_structure": tax_by_industry.fetch_industry_structure,
                   "kmg": kmg.fetch, "fao": world_misc.fetch_fao, "un_wpp": world_misc.fetch_wpp,
                   "bns_living": bns_living.fetch, "kase_eurobonds": kase_eurobonds.fetch, "bns_cpi": bns_cpi.fetch,
                   "imf_sdmx": imf_dims.fetch, "bns_resource_use": bns_resource_use.fetch,
                   "bns_balances": bns_balances.fetch, "taldau_regional": taldau_dims.fetch_regional,
                   "regional_balance": regional_balance.fetch, "damu": damu.fetch,
                   "nbk_expectations": nbk_expectations.fetch, "kase_ifrs": kase_ifrs.fetch,
                   "nbk_fx": nbk_fx.fetch, "comtrade": comtrade.fetch,
                   "gfss": gfss.fetch, "neer_import": neer_import.fetch,
                   "local_budget_programmes": local_budget_programmes.fetch, "minfin_regions": minfin_regions.fetch,
                   "cpi_weights": cpi_weights.fetch,
                   "gdp_discrete": gdp_discrete.fetch,
                   "minfin_quasifiscal": minfin_quasifiscal.fetch,
                   "minfin_budget_plan": minfin_budget_plan.fetch,
                   "budget_law": budget_law.fetch,
                   "minfin_execution": minfin_execution.fetch,
                   "nbk_records": nbk_records.fetch, "nbk_balance_groups": nbk_balance_groups.fetch,
                   "cpc_shipments": cpc.fetch_shipments, "cpc_stoppages": cpc.fetch_stoppages, "lpg_caps": lpg_caps.fetch, "krem_orders": krem_orders.fetch,
                   "krem_tariffs": krem_tariffs.fetch, "tariff_jumps": tariff_jumps.fetch,
                   "cisstat": cisstat.fetch, "analytics": analytics.fetch, "nbk_deposits": nbk_deposits.fetch,
                   "seea_reserves": energy_resources.fetch_seea_reserves, "energy_institute": energy_resources.fetch_energy_institute}
METHODOLOGY = {"bns": "Bureau of National Statistics official methodology",
               "wb": "World Bank Commodity Markets (Pink Sheet / Commodity Markets Outlook), nominal US dollars",
               "eia": "U.S. EIA Short-Term Energy Outlook, monthly release; EIA International Energy Statistics (bulk file)",
               "wits": "World Bank WITS TradeStats (UN Comtrade / TRAINS data)",
               "nbk": "National Bank of Kazakhstan, enterprise monitoring survey",
               "kase": "Kazakhstan Stock Exchange settlement-price valuation; issuer financial statements (IFRS and Minfin Form 1) and key indicators",
               "krem": "Committee for Regulation of Natural Monopolies (КРЕМ МНЭ РК) and its regional departments: tariff orders and press releases (gov.kz); Ministry of Energy price-cap orders (adilet)",
               "imf": "IMF statistical datasets (SDMX 3.0 API), as reported by the Kazakh authorities",
               "cisstat": "Interstate Statistical Committee of the CIS (CIS Stat), database «Статистика СНГ», national data as reported by the member states",
               "comtrade": "UN Comtrade (reporter Kazakhstan), BEC rev.4 conversion by UN Statistics",
               "gfss": "State Social Insurance Fund (ГФСС), form 5-СО",
               "minfin": "Ministry of Finance, monthly Statistical Bulletin (budget execution)",
               "kgd": "State Revenue Committee of the Ministry of Finance: receipts by budget code, cash basis",
               "vap": "Supreme Audit Chamber (ВАП) conclusions on the execution of the republican budget; the chart's source is the Ministry of Finance",
               "fao": "FAO Food Price Index (nominal, 2014-2016 = 100), monthly",
               "un": "United Nations, World Population Prospects 2024 (Population Division, DESA)",
               "kmg": "KazMunayGas quarterly databook (investor reporting), KMG's equity share unless stated",
               "cpc": "Caspian Pipeline Consortium (КТК), press releases on cpc.ru",
               "opec": "OPEC+ statements on required production and compensation plans, transcribed from news agencies",
               "energo": "Ministry of Energy of Kazakhstan, announced output plans, transcribed from news agencies",
               "mne": "Ministry of National Economy, «Прогноз социально-экономического развития» (transcribed vintages, config/gov_forecast_vintages.yaml)",
               "ratings": "Sovereign credit ratings of S&P Global Ratings, Moody's and Fitch Ratings (long-term foreign currency), transcribed from the agencies' announcements",
               "quasi": "Supreme Audit Chamber reports and national holdings' consolidated IFRS statements (hand-transcribed annual figures)",
               "legal": "Republican budget laws (adilet.zan.kz) as tabulated by the Ministry of Labour (gov.kz); hand-transcribed; 2003, 2005 and 2010 checked against the law texts",
               "derived": "Derived by this repository from the pipeline's own series (scripts/fetchers/analytics.py); not published by any source",
               "damu": "Damu Entrepreneurship Development Fund, project-level subsidy report (sums of project rows)"}
CONFIG = dims.load_config()
DATASETS = {d["id"]: d for d in CONFIG["datasets"]}
DATASET_IDS = list(DATASETS)
FETCHERS = {ds_id: (lambda ds=ds: AGENCY_FETCHERS[ds.get("fetcher", ds["agency"])](ds)) for ds_id, ds in DATASETS.items()}


def _fetch(ds_id: str) -> tuple[list[dict], dict]:
    """The dataset's fetcher; for an NBK dataset with a site fallback (fetchers/nbk_dims_fallback.py), NBK's main site
    when the open-data API does not answer."""
    try:
        return FETCHERS[ds_id]()
    except Exception as exc:  # noqa: BLE001
        if DATASETS[ds_id]["agency"] == "nbk" and nbk_dims_fallback.has_fallback(ds_id) and nbk._api_down(exc):
            return nbk_dims_fallback.fallback(DATASETS[ds_id], exc)
        raise


def _geography(ds: dict, records: list[dict]) -> str:
    if ds.get("geography"):
        return ds["geography"]
    regional = any((r.get("region") or dims.NATIONAL) != dims.NATIONAL for r in records)
    return "Kazakhstan (national and regions)" if regional else "Kazakhstan (national)"


def run(run_logger: pipeline_logging.RunLogger, only: set[str] | None = None) -> None:
    today = date.today()
    for ds_id in DATASET_IDS:
        ds = DATASETS[ds_id]
        agency = ds["agency"]
        if only and ds_id not in only and agency not in only:
            continue
        try:
            records, manifest_info = _fetch(ds_id)
        except validation.StructuralChangeError as exc:
            run_logger.log(pipeline_logging.LogEntry(
                timestamp=datetime.now().isoformat(), source=agency, dataset=ds_id,
                action="fetch", status="structural_change", errors=[str(exc)]))
            continue
        except Exception as exc:  # noqa: BLE001
            run_logger.log(pipeline_logging.LogEntry(
                timestamp=datetime.now().isoformat(), source=agency, dataset=ds_id,
                action="fetch", status="error", errors=[str(exc)]))
            continue

        result = dims.validate(records, ds_id, ds["frequency"], cumulation=ds.get("cumulation"),
                               no_jump_check=ds.get("no_jump_check"))
        warnings = list(manifest_info.get("warnings", [])) + result.warnings
        if not result.ok:
            run_logger.log(pipeline_logging.LogEntry(
                timestamp=datetime.now().isoformat(), source=agency, dataset=ds_id,
                action="validate", status="error", errors=result.errors, warnings=warnings))
            continue

        revs = dims.detect_revisions(ds_id, agency, dims.load_processed(ds_id), records, today,
                                     skip_latest_period=bool(ds.get("revisions_skip_latest_period")))
        if revs:
            revisions.append_revisions(revs)
        dims.write_processed(ds_id, records, ds.get("transformation", "level"))
        metadata.DatasetMetadata(
            source=agency,
            source_url=manifest_info.get("source_url", ""),
            dataset_id=manifest_info.get("dataset_id", ""),
            indicator_id=ds_id,
            indicator_name=ds["name_en"],
            description=ds["name_ru"],
            frequency=ds["frequency"],
            unit=ds["unit"],
            currency="KZT" if "KZT" in ds["unit"] else ("USD" if "USD" in ds["unit"] or "$" in ds["unit"] else ""),
            geography=_geography(ds, records),
            methodology=manifest_info.get("note") or METHODOLOGY[agency],
            publication_date=manifest_info.get("release"),
            last_update_date=today.isoformat(),
            download_date=today.isoformat(),
            period_start=min(r["date"] for r in records),
            period_end=max(r["date"] for r in records),
            next_update_date=manifest_info.get("next_update") or ds.get("next_update"),
            transformation=manifest_info.get("transformation") or ds.get("transformation") or "level",
            revision_status="revised" if revs else "original",
        ).write()
        run_logger.log(pipeline_logging.LogEntry(
            timestamp=datetime.now().isoformat(), source=agency, dataset=ds_id,
            action="fetch+validate+process", status="ok",
            records_downloaded=len(records), records_processed=len(records), warnings=warnings))


def build_unified() -> Path:
    return dims.write_long_csv(dims.build_long(CONFIG["datasets"], content_dates_path=dims.CONTENT_DATES_PATH))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--only", nargs="*", help="dataset ids or agencies to update (default: all)")
    args = ap.parse_args()
    logger = pipeline_logging.RunLogger(run_timestamp=datetime.now().isoformat())
    run(logger, set(args.only) if args.only else None)
    if logger.has_errors():
        sys.exit(1)
    path = build_unified()
    print(f"update_dims: {sum(1 for e in logger.entries if e.status == 'ok')}/{len(logger.entries)} datasets ok; wrote {path}")

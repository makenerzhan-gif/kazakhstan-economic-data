#!/usr/bin/env python3
"""Update pipeline for Bureau of National Statistics (BNS) indicators.

Each indicator has a fetch function registered in FETCHERS. A fetch function
is only added once config/sources.yaml has a *confirmed* (not pending_research)
entry for it, backed by a real verified URL. Until then the indicator is
reported as skipped — this script never fabricates a downloader against a
guessed endpoint.
"""
from __future__ import annotations

import csv
import sys
import yaml
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import periods, metadata, pipeline_logging, processed_store, revisions, validation  # noqa: E402
from fetchers import bns as bns_fetchers  # noqa: E402
from fetchers import bns_oil_gas, bns_oil_sector  # noqa: E402

AGENCY = "bns"
REPO_ROOT = Path(__file__).resolve().parents[1]

FETCHERS = {
    "CPI": bns_fetchers.fetch_cpi,
    "UNEMPLOYMENT": bns_fetchers.fetch_unemployment,
    "GDP_REAL": bns_fetchers.fetch_gdp_real,
    "IMPORTS": bns_fetchers.fetch_imports,
    "GDP_PER_CAPITA": bns_fetchers.fetch_gdp_per_capita,
    "GDP_DEFLATOR": bns_fetchers.fetch_gdp_deflator,
    "GFCF": bns_fetchers.fetch_gfcf,
    "GFCF_VOLUME_INDEX": bns_fetchers.fetch_gfcf_volume_index,
    "NET_EXPORTS": bns_fetchers.fetch_net_exports,
    "HOUSEHOLD_CONSUMPTION": bns_fetchers.fetch_household_consumption,
    "COMPENSATION_EMPLOYEES": bns_fetchers.fetch_compensation_employees,
    "AVG_WAGE": bns_fetchers.fetch_avg_wage,
    "GDP_INCOME_METHOD": bns_fetchers.fetch_gdp_income_method,
    "GROSS_OUTPUT": bns_fetchers.fetch_gross_output,
    "TAXES_ON_PRODUCTS": bns_fetchers.fetch_taxes_on_products,
    "NET_TAXES_ON_PRODUCTS": bns_fetchers.fetch_net_taxes_on_products,
    "SUBSIDIES": bns_fetchers.fetch_subsidies,
    "INTERMEDIATE_CONSUMPTION": bns_fetchers.fetch_intermediate_consumption,
    "GROSS_ACCUMULATION": bns_fetchers.fetch_gross_accumulation,
    "IMPORT_VOLUME_INDEX": bns_fetchers.fetch_import_volume_index,
    "EXPORT_VOLUME_INDEX": bns_fetchers.fetch_export_volume_index,
    "TOTAL_CONSUMPTION_EXPENDITURE": bns_fetchers.fetch_total_consumption_expenditure,
    "CAPITAL_CONSUMPTION": bns_fetchers.fetch_capital_consumption,
    "RETAIL_TRADE": bns_fetchers.fetch_retail_trade,
    "CONSTRUCTION": bns_fetchers.fetch_construction,
    "REAL_WAGE_INDEX": bns_fetchers.fetch_real_wage_index,
    "BIRTHS_TOTAL": bns_fetchers.fetch_births_total,
    "DEATHS_TOTAL": bns_fetchers.fetch_deaths_total,
    "HOUSING_COMMISSIONED": bns_fetchers.fetch_housing_commissioned,
    "PPI": bns_fetchers.fetch_ppi,
    "WHOLESALE_TRADE": bns_fetchers.fetch_wholesale_trade,
    "RETAIL_TRADE_VOLUME_INDEX": bns_fetchers.fetch_retail_trade_volume_index,
    "EMISSIONS": bns_fetchers.fetch_emissions,
    "FREIGHT_TURNOVER": bns_fetchers.fetch_freight_turnover,
    "PASSENGER_TURNOVER": bns_fetchers.fetch_passenger_turnover,
    "AGRICULTURE_OUTPUT": bns_fetchers.fetch_agriculture_output,
    "PER_CAPITA_INCOME": bns_fetchers.fetch_per_capita_income,
    "REAL_INCOME_INDEX": bns_fetchers.fetch_real_income_index,
    "TELECOM_SERVICES": bns_fetchers.fetch_telecom_services,
    "DOCTORS_TOTAL": bns_fetchers.fetch_doctors_total,
    "ENERGY_INTENSITY": bns_fetchers.fetch_energy_intensity,
    "ENERGY_CONSUMPTION": bns_fetchers.fetch_energy_consumption,
    "FINAL_ENERGY_CONSUMPTION": bns_fetchers.fetch_final_energy_consumption,
    "RENEWABLE_ENERGY_SHARE": bns_fetchers.fetch_renewable_energy_share,
    "POVERTY_HEADCOUNT": bns_fetchers.fetch_poverty_headcount,
    "MIGRATION_ARRIVALS": bns_fetchers.fetch_migration_arrivals,
    "MIGRATION_DEPARTURES": bns_fetchers.fetch_migration_departures,
    "LABOR_PRODUCTIVITY": bns_fetchers.fetch_labor_productivity,
    "TOURISM_VALUE_ADDED": bns_fetchers.fetch_tourism_value_added,
    "TOURISM_GDP_SHARE": bns_fetchers.fetch_tourism_gdp_share,
    "TOURISM_EMPLOYMENT": bns_fetchers.fetch_tourism_employment,
    "TOURISM_EMPLOYMENT_SHARE": bns_fetchers.fetch_tourism_employment_share,
    "TOURISM_INBOUND_CONSUMPTION": bns_fetchers.fetch_tourism_inbound_consumption,
    "TOURISM_OUTBOUND_CONSUMPTION": bns_fetchers.fetch_tourism_outbound_consumption,
    "TOURISM_INBOUND_TRIPS": bns_fetchers.fetch_tourism_inbound_trips,
    "TOURISM_DOMESTIC_TRIPS": bns_fetchers.fetch_tourism_domestic_trips,
    "TOURISM_OUTBOUND_TRIPS": bns_fetchers.fetch_tourism_outbound_trips,
    "TOURISM_INBOUND_NIGHTS": bns_fetchers.fetch_tourism_inbound_nights,
    "LIFE_EXPECTANCY": bns_fetchers.fetch_life_expectancy,
    "CRUDE_BIRTH_RATE": bns_fetchers.fetch_crude_birth_rate,
    "TOTAL_FERTILITY_RATE": bns_fetchers.fetch_total_fertility_rate,
    "CRUDE_DEATH_RATE": bns_fetchers.fetch_crude_death_rate,
    "INFANT_MORTALITY_RATE": bns_fetchers.fetch_infant_mortality_rate,
    "UNDER5_MORTALITY_RATE": bns_fetchers.fetch_under5_mortality_rate,
    "STILLBIRTH_RATE": bns_fetchers.fetch_stillbirth_rate,
    "INNOVATION_EXPENDITURE": bns_fetchers.fetch_innovation_expenditure,
    "ORGANIZATIONS_USING_COMPUTERS": bns_fetchers.fetch_organizations_using_computers,
    "COMPUTERS_IN_ORGANIZATIONS": bns_fetchers.fetch_computers_in_organizations,
    "COMPUTERS_INTERNET_CONNECTED": bns_fetchers.fetch_computers_internet_connected,
    "WORKERS_USING_COMPUTERS": bns_fetchers.fetch_workers_using_computers,
    "WORKERS_USING_INTERNET": bns_fetchers.fetch_workers_using_internet,
    "ECOMMERCE_RETAIL_ORDERS": bns_fetchers.fetch_ecommerce_retail_orders,
    "ECOMMERCE_SERVICES_VALUE": bns_fetchers.fetch_ecommerce_services_value,
    "DOCTORS_PER_10K": bns_fetchers.fetch_doctors_per_10k,
    "HOSPITAL_BEDS": bns_fetchers.fetch_hospital_beds,
    "HOSPITAL_BEDS_PER_10K": bns_fetchers.fetch_hospital_beds_per_10k,
    "SME_GDP_SHARE": bns_fetchers.fetch_sme_gdp_share,
    "SMALL_BUSINESS_GDP_SHARE": bns_fetchers.fetch_small_business_gdp_share,
    "MEDIUM_BUSINESS_GDP_SHARE": bns_fetchers.fetch_medium_business_gdp_share,
    "SMALL_BUSINESS_VALUE_ADDED": bns_fetchers.fetch_small_business_value_added,
    "MEDIUM_BUSINESS_VALUE_ADDED": bns_fetchers.fetch_medium_business_value_added,
    "HOUSING_INVESTMENT": bns_fetchers.fetch_housing_investment,
    "ICT_SPECIALISTS": bns_fetchers.fetch_ict_specialists,
    "GRADUATES_HIRED": bns_fetchers.fetch_graduates_hired,
    "OIL_PRODUCTION": bns_oil_gas.fetch_oil_production,
    "OIL_PRODUCTION_ANNUAL": bns_oil_gas.fetch_oil_production_annual,
    "OIL_PRODUCTION_EI": bns_oil_gas.fetch_oil_production_ei,
    "REFINED_PRODUCTS_OUTPUT": bns_oil_gas.fetch_refined_products_output,
    "GASOLINE_OUTPUT": bns_oil_gas.fetch_gasoline_output,
    "DIESEL_OUTPUT": bns_oil_gas.fetch_diesel_output,
    "JET_FUEL_OUTPUT": bns_oil_gas.fetch_jet_fuel_output,
    "FUEL_OIL_OUTPUT": bns_oil_gas.fetch_fuel_oil_output,
    "REFINING_RATIO": bns_oil_gas.fetch_refining_ratio,
    "INVESTMENT_OIL_GAS": bns_oil_sector.fetch_investment_oil_gas,
    "INVESTMENT_OIL_GAS_VOLUME_INDEX": bns_oil_sector.fetch_investment_oil_gas_volume_index,
    "EMPLOYEES_OIL_GAS": bns_oil_sector.fetch_employees_oil_gas,
    "EMPLOYEES_OIL_GAS_QUARTERLY": bns_oil_sector.fetch_employees_oil_gas_quarterly,
    "PPI_OIL_EXTRACTION_MOM": bns_oil_sector.fetch_ppi_oil_extraction_mom,
    "PPI_OIL_EXTRACTION_YOY": bns_oil_sector.fetch_ppi_oil_extraction_yoy,
    "PPI_OIL_EXTRACTION_DEC_ANNUAL": bns_oil_sector.fetch_ppi_oil_extraction_dec_annual,
    "PPI_OIL_EXTRACTION_AVG_ANNUAL": bns_oil_sector.fetch_ppi_oil_extraction_avg_annual,
    "GAS_PRODUCTION": bns_oil_gas.fetch_gas_production,
    "GAS_PRODUCTION_ASSOCIATED": bns_oil_gas.fetch_gas_production_associated,
    "INDUSTRIAL_OUTPUT": bns_fetchers.fetch_industrial_output,
    "INDUSTRIAL_PRODUCTION_INDEX": bns_fetchers.fetch_industrial_production_index,
    "MINING_OUTPUT": bns_fetchers.fetch_mining_output,
    "MANUFACTURING_OUTPUT": bns_fetchers.fetch_manufacturing_output,
    "INVESTMENT_FIXED_CAPITAL": bns_fetchers.fetch_investment_fixed_capital,
    "INVESTMENT_INDEX": bns_fetchers.fetch_investment_index,
    "RETAIL_TRADE_MONTHLY": bns_fetchers.fetch_retail_trade_monthly,
    "WHOLESALE_TRADE_MONTHLY": bns_fetchers.fetch_wholesale_trade_monthly,
    "RETAIL_TRADE_INDEX_MONTHLY": bns_fetchers.fetch_retail_trade_index_monthly,
    "RETAIL_TRADE_INDEX_FOOD_MONTHLY": bns_fetchers.fetch_retail_trade_index_food_monthly,
    "RETAIL_TRADE_INDEX_NONFOOD_MONTHLY": bns_fetchers.fetch_retail_trade_index_nonfood_monthly,
    "RETAIL_TRADE_INDEX_YTD": bns_fetchers.fetch_retail_trade_index_ytd,
    "WHOLESALE_TRADE_INDEX_MONTHLY": bns_fetchers.fetch_wholesale_trade_index_monthly,
    "CONSTRUCTION_OUTPUT": bns_fetchers.fetch_construction_output,
    "CONSTRUCTION_INDEX": bns_fetchers.fetch_construction_index,
    "LABOR_FORCE": bns_fetchers.fetch_labor_force,
    "LABOR_FORCE_PARTICIPATION_RATE": bns_fetchers.fetch_labor_force_participation_rate,
    "EMPLOYED_QUARTERLY": bns_fetchers.fetch_employed_quarterly,
    "UNEMPLOYED_PERSONS": bns_fetchers.fetch_unemployed_persons,
    "YOUTH_UNEMPLOYMENT_RATE": bns_fetchers.fetch_youth_unemployment_rate,
    "LONG_TERM_UNEMPLOYMENT_RATE": bns_fetchers.fetch_long_term_unemployment_rate,
    "AVG_WAGE_QUARTERLY": bns_fetchers.fetch_avg_wage_quarterly,
    "REAL_WAGE_INDEX_QUARTERLY": bns_fetchers.fetch_real_wage_index_quarterly,
    "FREIGHT_TURNOVER_MONTHLY": bns_fetchers.fetch_freight_turnover_monthly,
    "PASSENGER_TURNOVER_MONTHLY": bns_fetchers.fetch_passenger_turnover_monthly,
    "FREIGHT_CARRIED": bns_fetchers.fetch_freight_carried,
    "PASSENGERS_CARRIED": bns_fetchers.fetch_passengers_carried,
    "GINI_COEFFICIENT": bns_fetchers.fetch_gini_coefficient,
    "DECILE_INCOME_RATIO": bns_fetchers.fetch_decile_income_ratio,
    "POVERTY_DEPTH": bns_fetchers.fetch_poverty_depth,
    "POVERTY_SEVERITY": bns_fetchers.fetch_poverty_severity,
    "CORE_CPI_YOY_EX3": bns_fetchers.fetch_core_cpi_yoy_ex3,
    "CORE_CPI_MOM_EX3": bns_fetchers.fetch_core_cpi_mom_ex3,
    "CORE_CPI_YOY_EX7": bns_fetchers.fetch_core_cpi_yoy_ex7,
    "CORE_CPI_MOM_EX7": bns_fetchers.fetch_core_cpi_mom_ex7,
    "AVG_WAGE_MINING": bns_fetchers.fetch_avg_wage_mining,
    "REAL_WAGE_INDEX_MINING": bns_fetchers.fetch_real_wage_index_mining,
    "AVG_WAGE_MANUFACTURING": bns_fetchers.fetch_avg_wage_manufacturing,
    "REAL_WAGE_INDEX_MANUFACTURING": bns_fetchers.fetch_real_wage_index_manufacturing,
    "AVG_WAGE_AGRICULTURE": bns_fetchers.fetch_avg_wage_agriculture,
    "REAL_WAGE_INDEX_AGRICULTURE": bns_fetchers.fetch_real_wage_index_agriculture,
    "AVG_WAGE_CONSTRUCTION": bns_fetchers.fetch_avg_wage_construction,
    "REAL_WAGE_INDEX_CONSTRUCTION": bns_fetchers.fetch_real_wage_index_construction,
    "AVG_WAGE_FINANCE": bns_fetchers.fetch_avg_wage_finance,
    "REAL_WAGE_INDEX_FINANCE": bns_fetchers.fetch_real_wage_index_finance,
    "AVG_WAGE_EDUCATION": bns_fetchers.fetch_avg_wage_education,
    "REAL_WAGE_INDEX_EDUCATION": bns_fetchers.fetch_real_wage_index_education,
    "EXPORT_PRICE_INDEX": bns_fetchers.fetch_export_price_index,
    "IMPORT_PRICE_INDEX": bns_fetchers.fetch_import_price_index,
    "CPI_YOY": bns_fetchers.fetch_cpi_yoy,
    "CPI_FOOD": bns_fetchers.fetch_cpi_food,
    "CPI_FOOD_YOY": bns_fetchers.fetch_cpi_food_yoy,
    "CPI_NONFOOD": bns_fetchers.fetch_cpi_nonfood,
    "CPI_NONFOOD_YOY": bns_fetchers.fetch_cpi_nonfood_yoy,
    "CPI_SERVICES": bns_fetchers.fetch_cpi_services,
    "CPI_SERVICES_YOY": bns_fetchers.fetch_cpi_services_yoy,
    "CPI_UTILITIES": bns_fetchers.fetch_cpi_utilities,
    "CPI_UTILITIES_YOY": bns_fetchers.fetch_cpi_utilities_yoy,
    "CPI_REGULATED_UTILITIES": bns_fetchers.fetch_cpi_regulated_utilities,
    "CPI_REGULATED_UTILITIES_YOY": bns_fetchers.fetch_cpi_regulated_utilities_yoy,
    "PPI_MONTHLY": bns_fetchers.fetch_ppi_monthly,
    "PPI_YOY_MONTHLY": bns_fetchers.fetch_ppi_yoy_monthly,
    "IND_PROD_MONTHLY_YOY": bns_fetchers.fetch_ind_prod_monthly_yoy,
    "IND_PROD_MONTHLY_MOM": bns_fetchers.fetch_ind_prod_monthly_mom,
    "IND_PROD_YTD_YOY": bns_fetchers.fetch_ind_prod_ytd_yoy,
    "FIXED_ASSETS_GROSS": bns_fetchers.fetch_fixed_assets_gross,
    "FIXED_ASSETS_GROSS_START": bns_fetchers.fetch_fixed_assets_gross_start,
    "FIXED_ASSETS_NET": bns_fetchers.fetch_fixed_assets_net,
    "FIXED_ASSETS_COMMISSIONED": bns_fetchers.fetch_fixed_assets_commissioned,
    "FIXED_ASSETS_DEPRECIATION": bns_fetchers.fetch_fixed_assets_depreciation,
    "FIXED_ASSETS_WEAR": bns_fetchers.fetch_fixed_assets_wear,
    "FIXED_ASSETS_RENEWAL": bns_fetchers.fetch_fixed_assets_renewal,
    "HOURS_WORKED": bns_fetchers.fetch_hours_worked,
    "HOURS_WORKED_QUARTERLY": bns_fetchers.fetch_hours_worked_quarterly,
    "HOURS_PER_EMPLOYEE": bns_fetchers.fetch_hours_per_employee,
    "GINI_COEFFICIENT_ANNUAL": bns_fetchers.fetch_gini_coefficient_annual,
    "DECILE_INCOME_RATIO_ANNUAL": bns_fetchers.fetch_decile_income_ratio_annual,
    "AVG_WAGE_1T_QUARTERLY": bns_fetchers.fetch_avg_wage_1t_quarterly,
    "CPI_YTD": bns_fetchers.fetch_cpi_ytd,
}

INDICATOR_IDS = [
    "GDP_REAL", "CPI", "UNEMPLOYMENT",
    "IMPORTS",
    "GDP_PER_CAPITA", "GDP_DEFLATOR", "GFCF", "GFCF_VOLUME_INDEX",
    "NET_EXPORTS", "HOUSEHOLD_CONSUMPTION", "COMPENSATION_EMPLOYEES", "AVG_WAGE",
    "GDP_INCOME_METHOD", "GROSS_OUTPUT", "TAXES_ON_PRODUCTS", "NET_TAXES_ON_PRODUCTS",
    "SUBSIDIES", "INTERMEDIATE_CONSUMPTION", "GROSS_ACCUMULATION",
    "IMPORT_VOLUME_INDEX", "EXPORT_VOLUME_INDEX", "TOTAL_CONSUMPTION_EXPENDITURE",
    "CAPITAL_CONSUMPTION", "RETAIL_TRADE",
    "CONSTRUCTION", "REAL_WAGE_INDEX", "BIRTHS_TOTAL", "DEATHS_TOTAL", "HOUSING_COMMISSIONED", "PPI",
    "WHOLESALE_TRADE", "RETAIL_TRADE_VOLUME_INDEX", "EMISSIONS",
    "FREIGHT_TURNOVER", "PASSENGER_TURNOVER",
    "AGRICULTURE_OUTPUT", "PER_CAPITA_INCOME", "REAL_INCOME_INDEX",
    "TELECOM_SERVICES", "DOCTORS_TOTAL",
    "ENERGY_INTENSITY", "ENERGY_CONSUMPTION", "FINAL_ENERGY_CONSUMPTION", "RENEWABLE_ENERGY_SHARE", "POVERTY_HEADCOUNT",
    "MIGRATION_ARRIVALS", "MIGRATION_DEPARTURES", "LABOR_PRODUCTIVITY",
    "TOURISM_VALUE_ADDED",
    "TOURISM_GDP_SHARE",
    "TOURISM_EMPLOYMENT",
    "TOURISM_EMPLOYMENT_SHARE",
    "TOURISM_INBOUND_CONSUMPTION",
    "TOURISM_OUTBOUND_CONSUMPTION",
    "TOURISM_INBOUND_TRIPS",
    "TOURISM_DOMESTIC_TRIPS",
    "TOURISM_OUTBOUND_TRIPS",
    "TOURISM_INBOUND_NIGHTS",
    "LIFE_EXPECTANCY",
    "CRUDE_BIRTH_RATE",
    "TOTAL_FERTILITY_RATE",
    "CRUDE_DEATH_RATE",
    "INFANT_MORTALITY_RATE",
    "UNDER5_MORTALITY_RATE",
    "STILLBIRTH_RATE",
    "INNOVATION_EXPENDITURE",
    "ORGANIZATIONS_USING_COMPUTERS",
    "COMPUTERS_IN_ORGANIZATIONS",
    "COMPUTERS_INTERNET_CONNECTED",
    "WORKERS_USING_COMPUTERS",
    "WORKERS_USING_INTERNET",
    "ECOMMERCE_RETAIL_ORDERS",
    "ECOMMERCE_SERVICES_VALUE",
    "DOCTORS_PER_10K",
    "HOSPITAL_BEDS",
    "HOSPITAL_BEDS_PER_10K",
    "SME_GDP_SHARE",
    "SMALL_BUSINESS_GDP_SHARE",
    "MEDIUM_BUSINESS_GDP_SHARE",
    "SMALL_BUSINESS_VALUE_ADDED",
    "MEDIUM_BUSINESS_VALUE_ADDED",
    "HOUSING_INVESTMENT",
    "ICT_SPECIALISTS",
    "GRADUATES_HIRED",
    "OIL_PRODUCTION",
    "OIL_PRODUCTION_ANNUAL",
    "OIL_PRODUCTION_EI",
    "REFINED_PRODUCTS_OUTPUT",
    "GASOLINE_OUTPUT",
    "DIESEL_OUTPUT",
    "JET_FUEL_OUTPUT",
    "FUEL_OIL_OUTPUT",
    "REFINING_RATIO",
    "INVESTMENT_OIL_GAS",
    "INVESTMENT_OIL_GAS_VOLUME_INDEX",
    "EMPLOYEES_OIL_GAS",
    "EMPLOYEES_OIL_GAS_QUARTERLY",
    "PPI_OIL_EXTRACTION_MOM",
    "PPI_OIL_EXTRACTION_YOY",
    "PPI_OIL_EXTRACTION_DEC_ANNUAL",
    "PPI_OIL_EXTRACTION_AVG_ANNUAL",
    "GAS_PRODUCTION",
    "GAS_PRODUCTION_ASSOCIATED",
    "INDUSTRIAL_OUTPUT",
    "INDUSTRIAL_PRODUCTION_INDEX",
    "MINING_OUTPUT",
    "MANUFACTURING_OUTPUT",
    "INVESTMENT_FIXED_CAPITAL",
    "INVESTMENT_INDEX",
    "RETAIL_TRADE_MONTHLY",
    "WHOLESALE_TRADE_MONTHLY",
    "RETAIL_TRADE_INDEX_MONTHLY",
    "RETAIL_TRADE_INDEX_FOOD_MONTHLY",
    "RETAIL_TRADE_INDEX_NONFOOD_MONTHLY",
    "RETAIL_TRADE_INDEX_YTD",
    "WHOLESALE_TRADE_INDEX_MONTHLY",
    "CONSTRUCTION_OUTPUT",
    "CONSTRUCTION_INDEX",
    "LABOR_FORCE",
    "LABOR_FORCE_PARTICIPATION_RATE",
    "EMPLOYED_QUARTERLY",
    "UNEMPLOYED_PERSONS",
    "YOUTH_UNEMPLOYMENT_RATE",
    "LONG_TERM_UNEMPLOYMENT_RATE",
    "AVG_WAGE_QUARTERLY",
    "REAL_WAGE_INDEX_QUARTERLY",
    "FREIGHT_TURNOVER_MONTHLY",
    "PASSENGER_TURNOVER_MONTHLY",
    "FREIGHT_CARRIED",
    "PASSENGERS_CARRIED",
    "GINI_COEFFICIENT",
    "DECILE_INCOME_RATIO",
    "POVERTY_DEPTH",
    "POVERTY_SEVERITY",
    "CORE_CPI_YOY_EX3",
    "CORE_CPI_MOM_EX3",
    "CORE_CPI_YOY_EX7",
    "CORE_CPI_MOM_EX7",
    "AVG_WAGE_MINING",
    "REAL_WAGE_INDEX_MINING",
    "AVG_WAGE_MANUFACTURING",
    "REAL_WAGE_INDEX_MANUFACTURING",
    "AVG_WAGE_AGRICULTURE",
    "REAL_WAGE_INDEX_AGRICULTURE",
    "AVG_WAGE_CONSTRUCTION",
    "REAL_WAGE_INDEX_CONSTRUCTION",
    "AVG_WAGE_FINANCE",
    "REAL_WAGE_INDEX_FINANCE",
    "AVG_WAGE_EDUCATION",
    "REAL_WAGE_INDEX_EDUCATION",
    "EXPORT_PRICE_INDEX",
    "IMPORT_PRICE_INDEX",
    "CPI_YOY",
    "CPI_YTD",
    "CPI_FOOD", "CPI_FOOD_YOY", "CPI_NONFOOD", "CPI_NONFOOD_YOY", "CPI_SERVICES", "CPI_SERVICES_YOY", "CPI_UTILITIES", "CPI_UTILITIES_YOY", "CPI_REGULATED_UTILITIES", "CPI_REGULATED_UTILITIES_YOY", "PPI_MONTHLY", "PPI_YOY_MONTHLY", "IND_PROD_MONTHLY_YOY", "IND_PROD_MONTHLY_MOM", "IND_PROD_YTD_YOY", "AVG_WAGE_1T_QUARTERLY",
    "FIXED_ASSETS_GROSS", "FIXED_ASSETS_GROSS_START", "FIXED_ASSETS_NET", "FIXED_ASSETS_COMMISSIONED",
    "FIXED_ASSETS_DEPRECIATION", "FIXED_ASSETS_WEAR", "FIXED_ASSETS_RENEWAL",
    "HOURS_WORKED", "HOURS_WORKED_QUARTERLY", "HOURS_PER_EMPLOYEE",
    "GINI_COEFFICIENT_ANNUAL", "DECILE_INCOME_RATIO_ANNUAL",
]


def _indicator_meta(indicator_id: str) -> dict:
    indicators = yaml.safe_load((REPO_ROOT / "config" / "indicators.yaml").read_text(encoding="utf-8"))["indicators"]
    return next(i for i in indicators if i["id"] == indicator_id)


def _load_old_processed(indicator_id: str) -> list[dict]:
    path = REPO_ROOT / "data" / "processed" / AGENCY / f"{indicator_id.lower()}.csv"
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def keep_dropped_dates(records: list[dict], old_records: list[dict]) -> tuple[list[dict], list[str]]:
    """Put back the stored dates a release no longer carries (indicators with `keep_dropped_dates`).

    Taldau sometimes stops returning older years of a series without changing the
    years it still returns; the stored values are the source's own earlier release,
    so they stay. Dates the release does carry are taken from the release."""
    have = {r["date"] for r in records}
    kept = [{"date": r["date"], "value": float(r["value"])} for r in old_records
            if r.get("date") and r["date"] not in have and r.get("value") not in (None, "")]
    return sorted(records + kept, key=lambda r: r["date"]), [r["date"] for r in kept]


def run(run_logger: pipeline_logging.RunLogger) -> None:
    today = date.today()
    for indicator_id in INDICATOR_IDS:
        fetch = FETCHERS.get(indicator_id)
        if fetch is None:
            run_logger.log(pipeline_logging.LogEntry(
                timestamp=datetime.now().isoformat(),
                source=AGENCY,
                dataset=indicator_id,
                action="fetch",
                status="skipped",
                warnings=["No confirmed source yet for this indicator (see config/sources.yaml "
                          "agencies.bns.endpoints). Run/extend the source-research step before enabling."],
            ))
            continue

        try:
            records, manifest_info = fetch()
        except validation.StructuralChangeError as exc:
            run_logger.log(pipeline_logging.LogEntry(
                timestamp=datetime.now().isoformat(),
                source=AGENCY, dataset=indicator_id, action="fetch", status="structural_change",
                errors=[str(exc)],
            ))
            continue
        except Exception as exc:  # noqa: BLE001
            run_logger.log(pipeline_logging.LogEntry(
                timestamp=datetime.now().isoformat(),
                source=AGENCY, dataset=indicator_id, action="fetch", status="error",
                errors=[str(exc)],
            ))
            continue

        # Normalise BEFORE validating, so the validator judges what will actually
        # be stored. Validating first made validate_period_convention warn about
        # dates the very next step was about to fix -- 24 false warnings on the
        # first run after the convention change. write_processed still
        # normalises as a backstop for any other caller.
        _meta = _indicator_meta(indicator_id)
        records = periods.normalise(
            records, manifest_info.get("frequency") or _meta["frequency"],
            _meta.get("observation_type"))
        kept_warnings: list[str] = []
        if _meta.get("keep_dropped_dates"):
            records, kept = keep_dropped_dates(records, _load_old_processed(indicator_id))
            if kept:
                kept_warnings.append(f"{len(kept)} stored date(s) the source no longer returns are kept "
                                     f"({kept[0]}..{kept[-1]}; keep_dropped_dates in config/indicators.yaml)")
        result = validation.run_all(records, indicator_id, expected_frequency=manifest_info.get("frequency", "monthly"),
                                     cumulation=_meta.get("cumulation"))
        result.warnings[:0] = kept_warnings
        if not result.ok:
            run_logger.log(pipeline_logging.LogEntry(
                timestamp=datetime.now().isoformat(),
                source=AGENCY, dataset=indicator_id, action="validate", status="error",
                errors=result.errors, warnings=result.warnings,
            ))
            continue

        old_records = _load_old_processed(indicator_id)
        revs = revisions.detect_revisions(indicator_id, AGENCY, old_records, records, today)
        if revs:
            revisions.append_revisions(revs)

        transformation = manifest_info.get("transformation", "level")
        processed_store.write_processed(
            AGENCY, indicator_id, records, transformation=transformation,
            frequency=manifest_info.get("frequency") or _indicator_meta(indicator_id)["frequency"])

        ind = _indicator_meta(indicator_id)
        metadata.DatasetMetadata(
            source=AGENCY,
            source_url=manifest_info.get("source_url", ""),
            dataset_id=manifest_info.get("dataset_id", ""),
            indicator_id=indicator_id,
            indicator_name=ind["name_en"],
            description=ind["name_ru"],
            frequency=manifest_info.get("frequency", ind["frequency"]),
            unit=ind["unit"],
            currency="KZT" if "KZT" in ind["unit"] else "",
            geography="Kazakhstan (national)",
            methodology=manifest_info.get("note", "Bureau of National Statistics official methodology"),
            publication_date=None,
            last_update_date=today.isoformat(),
            download_date=today.isoformat(),
            period_start=records[0]["date"] if records else None,
            period_end=records[-1]["date"] if records else None,
            next_update_date=None,
            transformation=transformation,
            revision_status="revised" if revs else "original",
        ).write()

        run_logger.log(pipeline_logging.LogEntry(
            timestamp=datetime.now().isoformat(),
            source=AGENCY, dataset=indicator_id, action="fetch+validate+process", status="ok",
            records_downloaded=len(records), records_processed=len(records), warnings=result.warnings,
        ))


if __name__ == "__main__":
    logger = pipeline_logging.RunLogger(run_timestamp=datetime.now().isoformat())
    run(logger)
    if logger.has_errors():
        sys.exit(1)

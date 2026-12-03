"""Oil and gas extraction (ОКЭД 06) in Taldau: investment in fixed capital, its volume index, headcount of employees
and the producer price index. The node «Добыча сырой нефти и природного газа» (term 447291) sits under the section
B node «Горнодобывающая промышленность» (447279) of the ОКЭД dictionary; the children of 447279 are requested and
06 is picked out (fetchers/bns_oil_gas.py::_root_values with `parent_id`).

Investment (Taldau 701830, KZT, divided by 10**6) is kept in two segments by the table's dictionaries:
2003-2012 and 2013 onward; the five children of B (coal 05, oil and gas 06, ores 07, other 08, services 09) add up to
B (tests/test_oil_sector.py). The volume index (701852) is published for 2004-2008, 2010-2011 and 2013 onward -- 2009
and 2012 are not in the table.

Headcount: 702894 «Списочная численность работников в среднем за отчетный период», the payroll of enterprises
(not the labour-force survey's employed): annual from 2018, quarterly from 2015Q1 -- the two do not agree at the
December of a year (2025: 49 216 against 48 773 in the fourth quarter), so they are separate series.

Producer prices: 703039, the ОКЭД node 15697864 «Добыча сырой нефти и природного газа» selected in the terms; month
on month and against the same month of the previous year, from 2011-01.
"""
from __future__ import annotations

from fetchers import bns, bns_oil_gas as g
from lib import validation

OKED_B = "447279"
OKED_06 = "447291"
OKED_ROOT = "741885"

INVESTMENT_INDEX, INVESTMENT_VOLUME_INDEX = "701830", "701852"
INVESTMENT_SEGMENTS = (("68,859,776,90,59,459", "741880,741885,741917,741927,741907,807855", "1"),   # 2003-2012
                       ("68,776,59,459,3028", "741880,741917,741907,807855,741885", "4"))             # 2013 onward
VOLUME_DICS, VOLUME_TERMS, VOLUME_POS = "68,859,776,59,848", "741880,741885,741917,741907,2695730", "1"

EMPLOYEES_INDEX = "702894"
EMPLOYEES_ANNUAL = ("68,859,2813,59", "741880,741885,3629946,741907", "1")
EMPLOYEES_QUARTERLY = ("68,859,776,2813", "741880,741885,741917,3629946", "1")

PPI_INDEX = "703039"
PPI_DICS = "67,848,2513,2854,3068"
PPI_TERMS = "741880,{cmp},4150464,15697864,18716910"
PPI_MOM, PPI_YOY = "2695730", "2695732"


def _child(index, period, dics, terms, pos, indicator_id, measure="1", parent=OKED_B, node=OKED_06) -> dict[str, float]:
    return g._root_values(index, period, dics, terms, indicator_id, measure,
                          node_id=node, parent_id=parent, pos=pos, root_term=OKED_ROOT)


def _records(values: dict[str, float]) -> list[dict]:
    return [{"date": d, "value": v} for d, v in sorted(values.items())]


def _need(values: dict, indicator_id: str, what: str) -> None:
    if not values:
        raise validation.StructuralChangeError("\n".join([
            f"STRUCTURAL CHANGE DETECTED in bns/{indicator_id}", f"WHAT CHANGED: Taldau returned no value for {what}",
            "ACTION REQUIRED: inspect the index and update scripts/fetchers/bns_oil_sector.py"]))


def _manifest(index_id: str, frequency: str, note: str) -> dict:
    return {"frequency": frequency, "source_url": bns.TALDAU_TREE_DATA_URL, "dataset_id": f"taldau-index-{index_id}", "note": note}


def fetch_investment_oil_gas() -> tuple[list[dict], dict]:
    values: dict[str, float] = {}
    for dics, terms, pos in INVESTMENT_SEGMENTS:
        values.update(_child(INVESTMENT_INDEX, g.PERIOD_YEAR, dics, terms, pos, "INVESTMENT_OIL_GAS"))
    _need(values, "INVESTMENT_OIL_GAS", "ОКЭД 06")
    values = {d: round(v / 1e6, 3) for d, v in values.items()}
    return _records(values), _manifest(INVESTMENT_INDEX, "annual",
        "Million KZT, current prices: investment in fixed capital in ОКЭД 06 «Добыча сырой нефти и природного газа», "
        "Taldau 701830, 2003 onward (two dictionary segments laid end to end). The five children of section B add up to B.")


def fetch_investment_oil_gas_volume_index() -> tuple[list[dict], dict]:
    values = _child(INVESTMENT_VOLUME_INDEX, g.PERIOD_YEAR, VOLUME_DICS, VOLUME_TERMS, VOLUME_POS,
                    "INVESTMENT_OIL_GAS_VOLUME_INDEX", measure="7")
    _need(values, "INVESTMENT_OIL_GAS_VOLUME_INDEX", "ОКЭД 06")
    return _records(values), _manifest(INVESTMENT_VOLUME_INDEX, "annual",
        "Index, previous year = 100: physical volume of investment in fixed capital in ОКЭД 06, Taldau 701852. "
        "2009 and 2012 are not in the table.")


def fetch_employees_oil_gas() -> tuple[list[dict], dict]:
    dics, terms, pos = EMPLOYEES_ANNUAL
    values = _child(EMPLOYEES_INDEX, g.PERIOD_YEAR, dics, terms, pos, "EMPLOYEES_OIL_GAS")
    _need(values, "EMPLOYEES_OIL_GAS", "ОКЭД 06, annual")
    return _records(values), _manifest(EMPLOYEES_INDEX, "annual",
        "Persons, average for the year: payroll headcount of enterprises in ОКЭД 06 (Taldau 702894 «Списочная численность "
        "работников в среднем за отчетный период»), 2018 onward. Not the employed of the labour-force survey, and not the "
        "same as the fourth quarter of the quarterly series (EMPLOYEES_OIL_GAS_QUARTERLY).")


def fetch_employees_oil_gas_quarterly() -> tuple[list[dict], dict]:
    dics, terms, pos = EMPLOYEES_QUARTERLY
    values = _child(EMPLOYEES_INDEX, "5", dics, terms, pos, "EMPLOYEES_OIL_GAS_QUARTERLY")
    _need(values, "EMPLOYEES_OIL_GAS_QUARTERLY", "ОКЭД 06, quarterly")
    return _records(values), _manifest(EMPLOYEES_INDEX, "quarterly",
        "Persons, average for the quarter: payroll headcount of enterprises in ОКЭД 06 (Taldau 702894), 2015Q1 onward. "
        "Monthly 2011-2014 exists in the same table and is not taken.")


def _ppi(cmp_term: str, indicator_id: str, what: str):
    def fetch() -> tuple[list[dict], dict]:
        values = g._root_values(PPI_INDEX, g.PERIOD_MONTH, PPI_DICS, PPI_TERMS.format(cmp=cmp_term), indicator_id, "7")
        _need(values, indicator_id, "ОКЭД 06 producer prices")
        return _records(values), _manifest(PPI_INDEX, "monthly",
            f"Index, {what} = 100: producer prices in ОКЭД 06 «Добыча сырой нефти и природного газа» "
            "(Taldau 703039, ОКЭД node 15697864), from 2011-01. Annual December-on-December of the same table equals "
            "element 1626 of stat.gov.kz in all 15 years.")
    fetch.__name__ = f"fetch_{indicator_id.lower()}"
    return fetch


fetch_ppi_oil_extraction_mom = _ppi(PPI_MOM, "PPI_OIL_EXTRACTION_MOM", "previous month")
fetch_ppi_oil_extraction_yoy = _ppi(PPI_YOY, "PPI_OIL_EXTRACTION_YOY", "same month of the previous year")

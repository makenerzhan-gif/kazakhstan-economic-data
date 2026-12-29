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

import io

import openpyxl

from fetchers import bns, bns_oil_gas as g
from lib import validation

OKED_B = "447279"
OKED_06 = "447291"
OKED_ROOT = "741885"

INVESTMENT_INDEX, INVESTMENT_VOLUME_INDEX = "701830", "701852"
INVESTMENT_SEGMENTS = (("68,859,776,90,59,459", "741880,741885,741917,741927,741907,807855", "1", (2003, 2012)),
                       ("68,776,59,459,3028", "741880,741917,741907,807855,741885", "4", (2013, 9999)))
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


def _outage(values: dict, indicator_id: str, what: str, years: tuple[int, int] = (0, 9999)) -> None:
    """An empty answer for years the stored series has is an outage, not a table that changed: on 2026-12-26
    Taldau answered one segment of oil production with an empty tree and its history was replaced from other
    sources (fetchers/bns_oil_gas.py::_segment_values). Here one empty segment of investment would have cut the
    series to the other segment's years. RuntimeError keeps the stored data and reads as a failed source."""
    if not values and any(years[0] <= y <= years[1] for y in g._stored_years(indicator_id)):
        raise RuntimeError(f"taldau.stat.gov.kz answered {what} of {indicator_id} with no value, though the series has stored "
                           f"history in {years[0] or 'its'}-{years[1] if years[1] < 9999 else 'latest'} years -- an outage, not a changed table")


def _need(values: dict, indicator_id: str, what: str) -> None:
    _outage(values, indicator_id, what)
    if not values:
        raise validation.StructuralChangeError("\n".join([
            f"STRUCTURAL CHANGE DETECTED in bns/{indicator_id}", f"WHAT CHANGED: Taldau returned no value for {what}",
            "ACTION REQUIRED: inspect the index and update scripts/fetchers/bns_oil_sector.py"]))


def _manifest(index_id: str, frequency: str, note: str) -> dict:
    return {"frequency": frequency, "source_url": bns.TALDAU_TREE_DATA_URL, "dataset_id": f"taldau-index-{index_id}", "note": note}


def fetch_investment_oil_gas() -> tuple[list[dict], dict]:
    values: dict[str, float] = {}
    for dics, terms, pos, years in INVESTMENT_SEGMENTS:
        segment = _child(INVESTMENT_INDEX, g.PERIOD_YEAR, dics, terms, pos, "INVESTMENT_OIL_GAS")
        _outage(segment, "INVESTMENT_OIL_GAS", f"the {years[0]}-{'onward' if years[1] == 9999 else years[1]} segment of ОКЭД 06", years)
        values.update(segment)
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


# --- annual producer price index of ОКЭД 06 from 1992: stat.gov.kz element 1626, sheet «ИЦП_ВЭД» ---------------------------------------
PPI_ANNUAL_URL = "https://stat.gov.kz/api/iblock/element/1626/file/ru/"
PPI_ANNUAL_SHEET = "ИЦП_ВЭД"
PPI_OIL_ROW = "Добыча сырой нефти и природного газа"
PPI_BLOCKS = {"dec": "На конец периода к декабрю предыдущего года", "avg": "К предыдущему году"}


def parse_ppi_oil_annual(content: bytes) -> dict[str, dict[str, float]]:
    """{'dec': {date: index}, 'avg': {date: index}} of the oil and gas row in the two blocks of the sheet: December against the
    previous December (1992-) and the year against the previous year (1998-; «…» before is not a value). Dated 31 December."""
    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    if PPI_ANNUAL_SHEET not in wb.sheetnames:
        raise validation.StructuralChangeError(f"STRUCTURAL CHANGE DETECTED in bns/PPI_OIL_EXTRACTION annual: no sheet {PPI_ANNUAL_SHEET!r} in element 1626 ({wb.sheetnames})")
    rows = [list(r) for r in wb[PPI_ANNUAL_SHEET].iter_rows(values_only=True)]
    year_row = next((r for r in rows if sum(1 for c in r if str(c).strip().isdigit() and 1990 < int(str(c).strip()) < 2100) >= 20), None)
    if year_row is None:
        raise validation.StructuralChangeError("STRUCTURAL CHANGE DETECTED in bns/PPI_OIL_EXTRACTION annual: no row of years in element 1626")
    out: dict[str, dict[str, float]] = {}
    for key, header in PPI_BLOCKS.items():
        start = next((i for i, r in enumerate(rows) if r and isinstance(r[0], str) and r[0].strip() == header), None)
        row = next((r for r in rows[start + 1:start + 60] if r and isinstance(r[0], str) and r[0].strip() == PPI_OIL_ROW), None) if start is not None else None
        if row is None:
            raise validation.StructuralChangeError(f"STRUCTURAL CHANGE DETECTED in bns/PPI_OIL_EXTRACTION annual: no row {PPI_OIL_ROW!r} under {header!r} in element 1626")
        values = {}
        for year, cell in zip(year_row, row):
            if str(year).strip().isdigit() and isinstance(cell, (int, float)):
                values[f"{int(str(year).strip())}-12-31"] = float(cell)
        out[key] = values
    return out


def _ppi_annual(key: str, indicator_id: str, note: str):
    def fetch() -> tuple[list[dict], dict]:
        content = bns._download(PPI_ANNUAL_URL)
        bns._save_raw(indicator_id, content, "xlsx", {"source_url": PPI_ANNUAL_URL, "element_id": 1626})
        values = parse_ppi_oil_annual(content)[key]
        _need(values, indicator_id, "ОКЭД 06 annual producer prices")
        return _records(values), _manifest("element-1626", "annual", note)
    fetch.__name__ = f"fetch_{indicator_id.lower()}"
    return fetch


fetch_ppi_oil_extraction_dec_annual = _ppi_annual(
    "dec", "PPI_OIL_EXTRACTION_DEC_ANNUAL",
    "Index, December against the previous December = 100: producer prices in ОКЭД 06 «Добыча сырой нефти и природного газа», stat.gov.kz "
    "element 1626 (sheet «ИЦП_ВЭД», block «На конец периода к декабрю предыдущего года»), 1992 onward; 1992-1996 are the years of high inflation "
    "(1992: 10 773.4). December of the monthly PPI_OIL_EXTRACTION_YOY equals it in 2011-2025.")
fetch_ppi_oil_extraction_avg_annual = _ppi_annual(
    "avg", "PPI_OIL_EXTRACTION_AVG_ANNUAL",
    "Index, the year against the previous year = 100: producer prices in ОКЭД 06, stat.gov.kz element 1626 (sheet «ИЦП_ВЭД», block «К предыдущему "
    "году»), 1998 onward («…» before). Not the mean of twelve monthly year-on-year indices (2022: 137.6 against 140.3), another definition.")

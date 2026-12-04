"""The National Fund's annual reports 2001-2002 and 2004-2007 (data/reference/nf_annual_reports.csv): the identities each report satisfies,
and the agreement of the 2007 report with the KGD-based monthly series."""
import csv
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _reports():
    out = defaultdict(dict)
    with open(ROOT / "data/reference/nf_annual_reports.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[int(r["year"])][r["item_code"]] = int(r["value_thousand_kzt"])
    return out


RECEIPT_LINES = ("OIL_CIT", "OIL_VAT", "OIL_EXCESS_PROFIT_TAX", "OIL_BONUSES", "OIL_ROYALTY", "OIL_PSA_SHARE", "OIL_RENT_TAX_EXPORT",
                 "OIL_PSA_ADDITIONAL_PAYMENT", "OIL_OTHER_RECEIPTS", "OFFICIAL_TRANSFERS", "OFFICIAL_TRANSFERS_10PCT", "OFFICIAL_TRANSFERS_2004", "PRIVATIZATION",
                 "LAND_SALES", "INVESTMENT_INCOME", "OTHER_RECEIPTS")


def test_receipts_are_the_sum_of_their_lines_and_the_balance_closes():
    rep = _reports()
    assert sorted(rep) == [2001, 2002, 2004, 2005, 2006, 2007]          # 2003: decree 1381/2004 published without the report
    for y, r in rep.items():
        assert sum(r.get(k, 0) for k in RECEIPT_LINES) == r["RECEIPTS"], y
        assert r["OPENING"] + r["RECEIPTS"] - r["USE"] == r["CLOSING"], y
        assert sum(r.get(k, 0) for k in ("USE_GUARANTEED_TRANSFERS", "USE_BUDGET_COMPENSATION", "USE_TARGETED_TRANSFERS",
                                         "USE_MANAGEMENT_COSTS")) == r["USE"], y


def test_one_year_closes_where_the_next_opens_within_the_noted_376_thousand():
    rep = _reports()
    for y in (2001, 2004, 2005, 2006):
        assert abs(rep[y]["CLOSING"] - rep[y + 1]["OPENING"]) in (0, 376), y          # 2005 -> 2006: a receivable of 376 thousand tenge


def test_the_2007_report_equals_the_kgd_series_to_the_thousand():
    """CIT, excess profit tax, bonuses and the PSA share of December 2007 in data/processed/minfin (million KZT, three decimals) are the
    report's figures; royalty (171 238 124) is not in those series -- the mineral extraction tax series starts in 2009."""
    rep = _reports()[2007]
    for name, code in (("nf_oil_cit_ytd", "OIL_CIT"), ("nf_excess_profit_tax_ytd", "OIL_EXCESS_PROFIT_TAX"), ("nf_bonuses_ytd", "OIL_BONUSES"),
                       ("nf_psa_share_ytd", "OIL_PSA_SHARE")):
        with open(ROOT / "data/processed/minfin" / f"{name}.csv", encoding="utf-8") as f:
            value = {r["date"]: float(r["value"]) for r in csv.DictReader(f)}["2007-12-01"]
        assert round(value * 1000) == rep[code], name


def test_the_2001_oil_lines_are_the_raw_material_sector_receipts_of_section_3():
    """Decree 867/2002, section 3: 88 528 743 thousand tenge reached the fund from raw-material sector organisations in 2001 -- the
    above-plan part of their taxes (CIT 67 777 053 incl. withholding, VAT 16 859, bonuses 72 291, royalty 20 662 540)."""
    r = _reports()[2001]
    assert sum(r[k] for k in ("OIL_CIT", "OIL_VAT", "OIL_BONUSES", "OIL_ROYALTY")) == 88528743

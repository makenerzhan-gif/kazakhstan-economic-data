"""Investment, headcount and producer prices of ОКЭД 06 (scripts/fetchers/bns_oil_sector.py), FDI into mining and
fuel prices (derived): the splicing and the identities the published series satisfy."""
import csv
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fetchers import bns_oil_gas as g, bns_oil_sector as s  # noqa: E402
from lib import validation  # noqa: E402
sys.path.insert(0, str(ROOT / "scripts"))


def _series(agency, name):
    with open(ROOT / "data" / "processed" / agency / f"{name}.csv", encoding="utf-8") as f:
        return {r["date"]: float(r["value"]) for r in csv.DictReader(f)}


def test_investment_segments_are_laid_end_to_end_and_scaled_to_million(monkeypatch):
    calls = []

    def fake(index_id, period_id, dics, terms, indicator_id, measure_id="1", **kw):
        calls.append((index_id, kw["parent_id"], kw["node_id"], kw["pos"], kw["root_term"]))
        return {"2012-12-31": 1000161071000.0} if kw["pos"] == "1" else {"2013-12-31": 1115633739000.0}
    monkeypatch.setattr(g, "_root_values", fake)
    records, manifest = s.fetch_investment_oil_gas()
    assert records == [{"date": "2012-12-31", "value": 1000161.071}, {"date": "2013-12-31", "value": 1115633.739}]
    assert all(c[:3] == ("701830", "447279", "447291") and c[4] == "741885" for c in calls)
    assert manifest["frequency"] == "annual"


def test_ppi_asks_for_the_oil_extraction_node_with_the_right_comparison(monkeypatch):
    seen = {}

    def fake(index_id, period_id, dics, terms, indicator_id, measure_id="1", **kw):
        seen[indicator_id] = (index_id, period_id, terms, measure_id)
        return {"2011-01-01": 100.0}
    monkeypatch.setattr(g, "_root_values", fake)
    s.fetch_ppi_oil_extraction_mom()
    s.fetch_ppi_oil_extraction_yoy()
    assert seen["PPI_OIL_EXTRACTION_MOM"][2] == "741880,2695730,4150464,15697864,18716910"
    assert seen["PPI_OIL_EXTRACTION_YOY"][2] == "741880,2695732,4150464,15697864,18716910"
    assert seen["PPI_OIL_EXTRACTION_YOY"][1] == "4" and seen["PPI_OIL_EXTRACTION_YOY"][3] == "7"


def test_an_empty_node_is_a_structural_change_for_a_series_with_no_history(monkeypatch):
    monkeypatch.setattr(g, "_root_values", lambda *a, **k: {})
    monkeypatch.setattr(g, "_stored_years", lambda indicator_id: set())
    with pytest.raises(validation.StructuralChangeError):
        s.fetch_employees_oil_gas_quarterly()


def test_an_empty_answer_for_stored_years_is_an_outage_and_keeps_the_series(monkeypatch):
    """Taldau's empty tree of 2026-12-26: one empty segment of investment would cut the series to the other's years."""
    monkeypatch.setattr(g, "_stored_years", lambda indicator_id: set(range(2003, 2026)))
    monkeypatch.setattr(g, "_root_values", lambda *a, **kw: {} if kw.get("pos") == "1" else {"2013-12-31": 1115633739000.0})
    with pytest.raises(RuntimeError, match="the 2003-2012 segment of ОКЭД 06 of INVESTMENT_OIL_GAS"):
        s.fetch_investment_oil_gas()
    monkeypatch.setattr(g, "_root_values", lambda *a, **kw: {"2012-12-31": 1.0} if kw.get("pos") == "1" else {})
    with pytest.raises(RuntimeError, match="2013-onward segment"):
        s.fetch_investment_oil_gas()
    monkeypatch.setattr(g, "_root_values", lambda *a, **kw: {})
    for fetch in (s.fetch_employees_oil_gas, s.fetch_employees_oil_gas_quarterly, s.fetch_investment_oil_gas_volume_index,
                  s.fetch_ppi_oil_extraction_mom, s.fetch_ppi_oil_extraction_yoy):
        with pytest.raises(RuntimeError, match="an outage, not a changed table"):
            fetch()
    # a segment the stored series does not reach is not an outage: a series that starts in 2013 may lack 2003-2012
    monkeypatch.setattr(g, "_stored_years", lambda indicator_id: {2013, 2014})
    monkeypatch.setattr(g, "_root_values", lambda *a, **kw: {} if kw.get("pos") == "1" else {"2013-12-31": 2e6})
    assert s.fetch_investment_oil_gas()[0] == [{"date": "2013-12-31", "value": 2.0}]


def test_oil_and_gas_investment_is_a_part_of_section_b():
    import pandas as pd
    inv = _series("bns", "investment_oil_gas")
    b = pd.read_csv(ROOT / "data/processed/dims/investment_by_section.csv")
    b = b[(b.item_code == "B") & (b.region == "national")].set_index("date").value
    assert sorted(inv) == [f"{y}-12-31" for y in range(2003, 2003 + len(inv))] and len(inv) >= 23      # no year missing
    for d, v in inv.items():
        assert 0.5 < v / b[d] < 0.9, d             # 52.7 % (2025) to 85.7 % (2018) on 2026-12-03


def test_twelve_months_of_ppi_chain_to_the_year_on_year_index():
    mom, yoy = _series("bns", "ppi_oil_extraction_mom"), _series("bns", "ppi_oil_extraction_yoy")
    dates = sorted(mom)
    assert dates[0] == "2011-01-01" and len(dates) == len(yoy)
    for i in range(11, len(dates)):
        chain = 100.0
        for d in dates[i - 11:i + 1]:
            chain *= mom[d] / 100
        assert abs(chain - yoy[dates[i]]) < 0.6, dates[i]          # largest gap 0.25 on 2026-12-03


def test_headcount_is_about_fifty_thousand_and_the_series_start_where_the_source_does():
    annual, quarterly = _series("bns", "employees_oil_gas"), _series("bns", "employees_oil_gas_quarterly")
    assert min(annual) == "2018-12-31" and min(quarterly) == "2015-01-01"
    assert all(40000 < v < 60000 for v in list(annual.values()) + list(quarterly.values()))


def test_fdi_into_oil_and_gas_is_in_mining_data_and_the_quarters_are_complete():
    mining, oil = _series("nbk", "fdi_gross_inflow_mining"), _series("nbk", "fdi_gross_inflow_oil_gas")
    # complete whatever the length: the count was fixed at 86 and stopped the run that added 2026 Q3 (2026-12-30)
    quarters = [f"{2005 + i // 4}-{3 * (i % 4) + 1:02d}-01" for i in range(len(mining))]
    assert set(mining) == set(oil) and sorted(mining) == quarters and len(mining) >= 86
    # B.OIL_GAS exceeds B only where the other sub-sectors are negative; checked for the years no release revises
    assert [d for d in sorted(oil) if d < "2024" and oil[d] > mining[d] + 1e-6] == ["2009-01-01", "2010-07-01", "2015-10-01", "2017-07-01"]


def test_fuel_prices_are_ordered_and_diesel_winter_has_gaps_outside_the_season():
    ai92, ai95 = _series("bns", "fuel_price_ai92"), _series("bns", "fuel_price_ai95")
    assert all(ai95[d] >= ai92[d] for d in ai95 if d in ai92)
    assert min(ai92) == "2011-01-01" and len(_series("bns", "fuel_price_diesel_winter")) < len(_series("bns", "fuel_price_diesel_summer"))


def test_annual_export_shares_run_from_1995_and_miss_only_2022():
    for name in ("exports_fuels_share_annual", "exports_oil_share_annual"):
        s = _series("bns", name)
        assert set(s) == {f"{y}-12-31" for y in range(1995, 2026)} - {"2022-12-31"}, name
        assert all(0 < v < 100 for v in s.values())


def test_comtrade_reference_agrees_with_bns_where_its_total_is_whole():
    """2015-2019 and 2023-2025: the shares from the two sources match to 0.3 points; 2020-2022 Comtrade's total is
    12-14 % low (so its share is 8-12 points high) and the pipeline does not use it there."""
    with open(ROOT / "data/reference/comtrade_kz_exports_fuels.csv", encoding="utf-8") as f:
        ref = {int(r["year"]): r for r in csv.DictReader(f)}
    fuels, oil = _series("bns", "exports_fuels_share_annual"), _series("bns", "exports_oil_share_annual")
    for y in (2015, 2016, 2017, 2018, 2019, 2023, 2024, 2025):
        r = ref[y]
        assert abs(100 * float(r["hs27_usd"]) / float(r["total_usd"]) - fuels[f"{y}-12-31"]) < 0.3, y
        assert abs(100 * float(r["hs2709_usd"]) / float(r["total_usd"]) - oil[f"{y}-12-31"]) < 0.3, y
    assert 100 * float(ref[2021]["hs27_usd"]) / float(ref[2021]["total_usd"]) - fuels["2021-12-31"] > 5


def test_a_share_of_two_lines_is_ratio_in_percent_and_needs_twelve_months(monkeypatch):
    import update_derived
    rows = [{"date": f"2015-{m:02d}-01", "region": "national", "item_code": it, "value": v}
            for m in range(1, 13) for it, v in (("HS27", 30.0), ("TOTAL", 60.0))]
    rows += [{"date": "2016-01-01", "region": "national", "item_code": "HS27", "value": 1.0},
             {"date": "2016-01-01", "region": "national", "item_code": "TOTAL", "value": 4.0}]
    ind = {"derived_from": {"dataset": "D", "item": "HS27", "over": "TOTAL", "region": "national"}}
    assert [r["value"] for r in update_derived.derive(ind, rows) if r["date"] == "2016-01-01"] == [25.0]
    ind["derived_from"]["annual"] = True
    assert update_derived.derive(ind, rows) == [{"date": "2015-12-31", "value": 50.0, "transformation": "level"}]


def _ppi_workbook(oil_row_avg=True):
    import io
    import openpyxl
    years = list(range(1992, 2026))                                             # the sheet's 34 columns
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = s.PPI_ANNUAL_SHEET
    ws.append(["title"])
    ws.append([None] * 33 + ["в процентах"])
    ws.append([None] + [str(y) for y in years])
    ws.append([s.PPI_BLOCKS["dec"]])
    ws.append(["Промышленная продукция"] + [1.0] * 34)
    ws.append([s.PPI_OIL_ROW + " "] + [110.7 if y == 1996 else 114.0 if y == 1997 else 78.5 if y == 1998 else 100.0 for y in years])
    ws.append([s.PPI_BLOCKS["avg"]])
    ws.append(["Промышленная продукция"] + ["…" if y < 1998 else 100.8 for y in years])
    if oil_row_avg:
        ws.append([s.PPI_OIL_ROW + " "] + ["…" if y < 1998 else 95.9 if y == 1998 else 101.0 for y in years])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_annual_ppi_blocks_are_read_by_their_headers_and_the_dots_are_not_values():
    parsed = s.parse_ppi_oil_annual(_ppi_workbook())
    assert len(parsed["dec"]) == 34 and parsed["dec"]["1996-12-31"] == 110.7 and parsed["dec"]["1998-12-31"] == 78.5
    assert min(parsed["avg"]) == "1998-12-31" and len(parsed["avg"]) == 28 and parsed["avg"]["1998-12-31"] == 95.9


def test_a_missing_oil_row_is_a_structural_change():
    with pytest.raises(validation.StructuralChangeError):
        s.parse_ppi_oil_annual(_ppi_workbook(oil_row_avg=False))


def test_annual_ppi_covers_1992_and_1998_and_december_equals_the_monthly_year_on_year():
    dec, avg = _series("bns", "ppi_oil_extraction_dec_annual"), _series("bns", "ppi_oil_extraction_avg_annual")
    assert min(dec) == "1992-12-31" and min(avg) == "1998-12-31" and max(dec) == max(avg)
    monthly = _series("bns", "ppi_oil_extraction_yoy")
    for year in range(2011, 2026):
        assert abs(dec[f"{year}-12-31"] - monthly[f"{year}-12-01"]) < 0.06, year

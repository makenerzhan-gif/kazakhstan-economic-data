"""Oil, refined products and gas from Taldau 701608 (scripts/fetchers/bns_oil_gas.py): the splicing of
segments and sources, and the identities the published series have to satisfy."""
import csv
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fetchers import bns, bns_oil_gas as g  # noqa: E402
from lib import validation  # noqa: E402


def _series(name):
    with open(ROOT / "data" / "processed" / "bns" / f"{name}.csv", encoding="utf-8") as f:
        return {r["date"]: float(r["value"]) for r in csv.DictReader(f)}


# ----------------------------------------------------------------------------- fetch logic (offline)

def _fake_root(monkeypatch, table):
    """table: {(index_id, terms-suffix): {date: value}} -- the last term decides the segment's content."""
    def fake(index_id, period_id, dic_ids, terms, indicator_id, measure_id="1"):
        return dict(table.get((index_id, period_id, dic_ids, terms), {}))
    monkeypatch.setattr(g, "_root_values", fake)


def test_segments_are_laid_end_to_end_and_the_later_one_stands(monkeypatch):
    t = g.TERM_GASOLINE
    _fake_root(monkeypatch, {
        ("701608", "4", "68,776,1973", f"741880,741917,{t}"): {"2019-11-01": 1.0, "2019-12-01": 2.0},
        ("701608", "4", "68,90,1973", f"741880,741927,{t}"): {"2019-12-01": 9.0, "2020-01-01": 3.0},
    })
    assert g.monthly_product(t, "X") == {"2019-11-01": 1.0, "2019-12-01": 9.0, "2020-01-01": 3.0}


def _stored(monkeypatch, tmp_path, **series):
    for name, dates in series.items():
        (tmp_path / f"{name.lower()}.csv").write_text("date,value,transformation\n" + "".join(f"{d},1.0,level\n" for d in dates), encoding="utf-8")
    monkeypatch.setattr(g, "PROCESSED_BNS", tmp_path)


def test_a_segment_answering_nothing_is_an_outage_when_the_series_has_its_years(monkeypatch, tmp_path):
    """2026-12-26: the 2020-onward segment of oil came back empty and the bulletin took over 2025."""
    t = g.TERM_OIL
    old = {("701608", "4", "68,776,1973", f"741880,741917,{t}"): {"2019-12-01": 2.0}}
    _fake_root(monkeypatch, old)
    _stored(monkeypatch, tmp_path, OIL_PRODUCTION=["2019-12-01", "2025-07-01"])
    with pytest.raises(RuntimeError, match="stored history in 2020-2100 -- an outage"):
        g.monthly_product(t, "OIL_PRODUCTION")
    _stored(monkeypatch, tmp_path, OIL_PRODUCTION=["2019-12-01"])              # nothing stored after 2019: a series that ends there
    assert g.monthly_product(t, "OIL_PRODUCTION") == {"2019-12-01": 2.0}


def test_a_product_that_starts_later_may_have_an_empty_first_segment(monkeypatch, tmp_path):
    t = g.TERM_JET
    _fake_root(monkeypatch, {("701608", "4", "68,90,1973", f"741880,741927,{t}"): {"2020-01-01": 3.0}})
    _stored(monkeypatch, tmp_path, JET_FUEL_OUTPUT=["2020-01-01", "2026-10-01"])
    assert g.monthly_product(t, "JET_FUEL_OUTPUT") == {"2020-01-01": 3.0}


def test_an_empty_annual_segment_does_not_hand_the_years_to_the_energy_institute(monkeypatch, tmp_path):
    """2026-12-26: 2000-2002 went from the BNS figures to the rounded EI ones and back."""
    _fake_root(monkeypatch, {
        ("701608", "7", "68,90,1973", f"741880,741927,{g.TERM_OIL_ANNUAL_2009_12}"): {"2009-12-31": 76482.8},
        ("701608", "7", "68,90,1973", f"741880,741927,{g.TERM_OIL}"): {"2025-12-31": 99556.6}})
    _stored(monkeypatch, tmp_path, OIL_PRODUCTION_ANNUAL=["2000-12-31", "2009-12-31", "2025-12-31"])
    with pytest.raises(RuntimeError, match="stored history in 2000-2002"):
        g.annual_bns()


def test_oil_2013_is_crude_plus_condensate_and_only_2013(monkeypatch):
    _fake_root(monkeypatch, {
        ("702142", "4", "67,2968", "741880,3993707"): {"2013-01-01": 5883.3, "2014-01-01": 1.0},
        ("702142", "4", "67,2968", "741880,3993712"): {"2013-01-01": 1098.9, "2014-01-01": 1.0},
    })
    assert g.monthly_oil_2013() == {"2013-01-01": 6982.2}


def test_oil_production_takes_taldau_over_2013_source_and_bulletin_only_after_taldau(monkeypatch):
    monkeypatch.setattr(g, "monthly_oil_2013", lambda: {"2013-12-01": 7090.5, "2014-01-01": 1.0})
    monkeypatch.setattr(g, "monthly_product", lambda term, ind: {"2014-01-01": 6994.9, "2014-02-01": 6251.3})
    monkeypatch.setattr(bns, "_fetch_oil_production_bulletin",
                        lambda: ([{"date": "2014-02-01", "value": 1.0}, {"date": "2014-03-01", "value": 6942.0}], {}))
    records, manifest = g.fetch_oil_production()
    assert {r["date"]: r["value"] for r in records} == {
        "2013-12-01": 7090.5, "2014-01-01": 6994.9, "2014-02-01": 6251.3, "2014-03-01": 6942.0}
    assert manifest["frequency"] == "monthly"


def test_oil_production_survives_a_failing_bulletin(monkeypatch):
    monkeypatch.setattr(g, "monthly_oil_2013", lambda: {})
    monkeypatch.setattr(g, "monthly_product", lambda term, ind: {"2014-01-01": 6994.9})

    def boom():
        raise OSError("stat.gov.kz is down")
    monkeypatch.setattr(bns, "_fetch_oil_production_bulletin", boom)
    assert g.fetch_oil_production()[0] == [{"date": "2014-01-01", "value": 6994.9}]


def test_annual_series_takes_bns_where_it_has_the_year_and_ei_elsewhere(monkeypatch):
    monkeypatch.setattr(g, "_energy_institute_oil", lambda: {1990: 25000.0, 1991: 26600.0, 2002: 47271.0, 2025: 99375.6})
    monkeypatch.setattr(g, "annual_bns", lambda: {2002: 47270.7, 2025: 99556.6})
    records, manifest = g.fetch_oil_production_annual()
    assert {r["date"]: r["value"] for r in records} == {
        "1991-12-31": 26600.0, "2002-12-31": 47270.7, "2025-12-31": 99556.6}          # 1990 is before 1991
    assert "1991" in manifest["note"] and manifest["frequency"] == "annual"


def test_refining_ratio_is_percent_of_oil_and_skips_months_without_oil(monkeypatch):
    monkeypatch.setattr(g, "monthly_oil_2013", lambda: {})
    monkeypatch.setattr(g, "monthly_product", lambda term, ind: {
        g.TERM_OIL: {"2014-01-01": 6994.9, "2014-02-01": 0.0},
        g.TERM_PRODUCTS: {"2014-01-01": 1287.0, "2014-02-01": 1227.7, "2014-03-01": 5.0}}[term])
    assert g.fetch_refining_ratio()[0] == [{"date": "2014-01-01", "value": 18.4}]


def test_an_empty_product_node_is_a_structural_change_not_an_empty_series(monkeypatch):
    monkeypatch.setattr(g, "monthly_product", lambda term, ind: {})
    with pytest.raises(validation.StructuralChangeError):
        g.fetch_gasoline_output()


# ----------------------------------------------------------------------------- the published series

def test_monthly_oil_adds_up_to_the_annual_figure():
    """The months are first prints and the year is revised afterwards: 0.23 % at most in 2013-2025."""
    monthly, annual = _series("oil_production"), _series("oil_production_annual")
    for year in range(2013, 2026):
        months = [v for d, v in monthly.items() if d.startswith(str(year))]
        assert len(months) == 12, year
        gap = sum(months) / annual[f"{year}-12-31"] - 1
        assert abs(gap) < 0.003, (year, gap)


def test_annual_oil_starts_in_1991_and_has_no_missing_year():
    annual = _series("oil_production_annual")
    years = sorted(int(d[:4]) for d in annual)
    assert years[0] == 1991 and years == list(range(1991, years[-1] + 1))


def test_bns_and_energy_institute_agree_where_both_have_the_year():
    """EI rounds to 10 thousand tonnes; only 2025 differs (EI = sum of the months, BNS = the revised year)."""
    annual, ei = _series("oil_production_annual"), _series("oil_production_ei")
    for d, v in annual.items():
        if d in ei and not d.startswith("2025"):
            assert abs(v / ei[d] - 1) < 0.0005, (d, v, ei[d])


def test_associated_gas_is_part_of_gross_gas_and_months_are_complete():
    gross, assoc = _series("gas_production"), _series("gas_production_associated")
    assert all(assoc[d] <= gross[d] for d in assoc)
    for name in ("gas_production", "gasoline_output", "fuel_oil_output", "refined_products_output"):
        months = sorted(_series(name))
        assert months[0] == "2014-01-01" and len(months) == (int(months[-1][:4]) - 2014) * 12 + int(months[-1][5:7]), name


def test_the_four_products_are_below_their_total():
    total = _series("refined_products_output")
    products = [_series(n) for n in ("gasoline_output", "diesel_output", "fuel_oil_output", "jet_fuel_output")]
    for d in sorted(total):
        if d < "2020-01-01":
            continue
        assert sum(p[d] for p in products) < total[d], d

"""NF_OIL_RECEIPTS_ANNUAL (fetchers/minfin.py): the annual reports 2001-2002 and 2004-2007 followed by the December values of the NF series."""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fetchers import minfin  # noqa: E402

SIX = ["NF_OIL_CIT_YTD", "NF_EXCESS_PROFIT_TAX_YTD", "NF_BONUSES_YTD", "NF_MET_YTD", "NF_RENT_TAX_EXPORT_YTD", "NF_PSA_SHARE_YTD"]


def test_reports_stand_for_their_years_and_the_minfin_total_for_later_ones():
    december = {n: {2009: 1.0, 2018: 1.0} for n in SIX}
    out = minfin.nf_oil_receipts_annual({2007: 1037094.009}, december, {2018: 99.0})
    assert out == {2007: 1037094.009, 2009: 6.0, 2018: 99.0}                # 2009: the sum of the six; 2018: the report's own total


def test_a_year_without_one_of_the_six_taxes_is_left_out():
    december = {n: {2008: 1.0} for n in SIX if n != "NF_MET_YTD"}            # the royalty (MET from 2009) is not there
    assert minfin.nf_oil_receipts_annual({}, december, {}) == {}


def _fake_fetch(series_id):
    with open(ROOT / "data/processed/minfin" / f"{series_id.lower()}.csv", encoding="utf-8") as f:
        return [{"date": r["date"], "value": float(r["value"])} for r in csv.DictReader(f)], {}


def test_the_whole_series_from_the_stored_nf_series(monkeypatch):
    monkeypatch.setattr(minfin, "_fetch_nf", _fake_fetch)
    records, manifest = minfin.fetch_nf_oil_receipts_annual()
    values = {r["date"][:4]: r["value"] for r in records}
    assert sorted(values) == [str(y) for y in [2001, 2002, 2004, 2005, 2006, 2007] + list(range(2009, 2026))]
    assert manifest["frequency"] == "annual" and all(r["date"].endswith("-12-31") for r in records)
    assert abs(values["2007"] - 1037094.009) < 1e-6 and abs(values["2005"] - 343635.415) < 1e-6        # the reports, million KZT
    assert abs(values["2006"] - 672113.949) < 1e-6 and abs(values["2004"] - 120792.925) < 1e-6
    assert abs(values["2022"] - 6398366.444) < 1e-3                                                      # the Minfin total
    assert abs(values["2001"] - 88528.743) < 1e-6 and abs(values["2002"] - 39781.113) < 1e-6        # decrees 867/2002, 1072/2003
    assert "2003" not in values and "2008" not in values


def test_kgd_taxes_sum_to_the_minfin_total_where_both_exist():
    """2018-2025: seven taxes in December = direct taxes of the Minfin report (rounding of the thousands)."""
    total = {r["date"][:4]: r["value"] for r in _fake_fetch("NF_OIL_DIRECT_TAXES_YTD")[0] if r["date"][5:7] == "12"}
    parts = [{r["date"][:4]: r["value"] for r in _fake_fetch(n)[0] if r["date"][5:7] == "12"} for n in minfin.NF_OIL_TAX_SERIES]
    for year in range(2018, 2026):
        assert abs(sum(p.get(str(year), 0.0) for p in parts) - total[str(year)]) < 0.1, year


def test_the_oil_taxes_of_2005_to_2007_include_royalty_which_the_kgd_series_lack_before_2009():
    parts = {r["date"][:4]: r["value"] for r in _fake_fetch("NF_MET_YTD")[0] if r["date"][5:7] == "12"}
    assert min(parts) == "2009"

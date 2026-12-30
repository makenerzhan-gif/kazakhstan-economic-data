"""GVA of the oil-and-gas sector and of oil and gas extraction (BNS 4445 and 5931), as scalar series:
the identities the published figures have to satisfy."""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _series(name):
    with open(ROOT / "data" / "processed" / "bns" / f"{name}.csv", encoding="utf-8") as f:
        return {r["date"]: float(r["value"]) for r in csv.DictReader(f)}


def test_the_sector_contains_extraction_and_extraction_contains_the_pure_06_line():
    sector, extraction, only06 = _series("gva_oil_gas_sector"), _series("gva_mining_oil"), _series("gva_mining_oil_06")
    assert min(sector) == "2010-12-31" and min(extraction) == "2010-12-31" and min(only06) == "2013-12-31"
    assert all(extraction[d] < sector[d] for d in extraction)
    assert all(only06[d] < extraction[d] for d in only06)


def test_06_plus_09_of_table_5931_equals_4445_except_in_the_registered_2017():
    """06 + 09 of 5931 is the line of 4445; 2017 is a stale vintage in 5931 (source_issues: gva_oil_06_2017)."""
    import pandas as pd
    div = pd.read_csv(ROOT / "data/processed/dims/gva_nominal_industry_divisions.csv", dtype={"item_code": str})
    div = div[(div.region == "national") & div.item_code.isin(["06", "09"])].groupby("date").value.sum()
    extraction = _series("gva_mining_oil")
    for d, v in div.items():
        gap = v - extraction[d]
        if d == "2017-12-31":
            assert abs(gap + 131279.2) < 1, gap
        else:
            assert abs(gap) < 1, (d, gap)


def test_shares_follow_gva_over_gdp_within_the_gdp_vintage_difference():
    gdp = _series("gdp_nominal_annual")
    for gva, share in (("gva_oil_gas_sector", "gva_oil_gas_sector_gdp_share"), ("gva_mining_oil", "gva_mining_oil_gdp_share")):
        g, s = _series(gva), _series(share)
        for d in s:
            assert abs(100 * g[d] / gdp[d] - s[d]) < 0.35, (gva, d)


def test_volume_indices_are_around_100_and_complete():
    for name in ("gva_oil_gas_sector_volume_index", "gva_mining_oil_volume_index"):
        s = _series(name)
        assert sorted(s) == [f"{y}-12-31" for y in range(2010, 2010 + len(s))] and len(s) >= 16, name
        assert all(80 < v < 130 for v in s.values()), name

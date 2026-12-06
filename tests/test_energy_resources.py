"""OIL_GAS_RESERVES (BNS SEEA asset account) and EI_ENERGY (Energy Institute Statistical Review), both read from files in
the repository (scripts/fetchers/energy_resources.py)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fetchers import energy_resources as er  # noqa: E402
from lib import validation  # noqa: E402
import update_dims  # noqa: E402

DS = update_dims.DATASETS


def _by(records):
    return {(r["item_code"], r["date"][:4]): r["value"] for r in records}


def test_reserves_the_account_and_the_ratio():
    records, manifest = er.fetch_seea_reserves(DS["OIL_GAS_RESERVES"])
    v = _by(records)
    assert v[("OIL.CLOSING", "2024")] == 2850.2 and v[("CONDENSATE.CLOSING", "2024")] == 299.5 and v[("GAS.CLOSING", "2024")] == 1303.5
    assert v[("OIL.CLOSING", "2014")] == 3205.9 and v[("OIL.EXTRACTION", "2024")] == 78.1
    assert v[("OIL_CONDENSATE.CLOSING", "2024")] == pytest.approx(3149.7)
    assert v[("OIL.RP_YEARS", "2024")] == 36.5 and v[("GAS.RP_YEARS", "2024")] == 37.9
    assert v[("OIL_CONDENSATE.RP_YEARS", "2024")] == pytest.approx(3149.7 / 86.3, abs=0.05)
    assert all(r["date"].endswith("-12-31") for r in records) and "seea" in manifest["dataset_id"]


def test_an_account_that_does_not_close_stops_the_fetch():
    acc = {("OIL", "OPENING"): {2024: 2887.3}, ("OIL", "ADDITIONS"): {2024: 41.0}, ("OIL", "REDUCTIONS"): {2024: 78.1},
           ("OIL", "CLOSING"): {2024: 2900.0}}
    with pytest.raises(validation.StructuralChangeError):
        er.seea_records(acc, {"agency": "bns", "id": "OIL_GAS_RESERVES"})


def test_energy_institute_items_and_derived_series():
    records, _ = er.fetch_energy_institute(DS["EI_ENERGY"])
    v = _by(records)
    assert v[("REFINING.CAPACITY_KBD", "2025")] == 420.0 and v[("OIL.PRODUCTION_MT", "2025")] == pytest.approx(99.3756, abs=1e-4)
    assert v[("ELECTRICITY.COAL_SHARE_PCT", "2025")] == pytest.approx(72.542 / 124.371 * 100, abs=0.01)
    assert v[("ENERGY.INTENSITY_INDEX", "2010")] == 100.0 and v[("CO2.INTENSITY_INDEX", "2010")] == 100.0
    assert 80 < v[("ENERGY.INTENSITY_INDEX", "2025")] < 95
    assert min(int(y) for _, y in v) == 1985


def test_a_variable_renamed_in_a_new_edition_is_a_structural_change():
    ds = dict(DS["EI_ENERGY"], items={"X.Y": {"var": "no_such_var", "name": "x"}})
    with pytest.raises(validation.StructuralChangeError):
        er.fetch_energy_institute(ds)


def test_intensity_uses_outturns_only(tmp_path):
    gdp = tmp_path / "gdp.csv"
    gdp.write_text("date,value,transformation\n2010-12-31,100,level\n2011-12-31,110,level\n"
                   "2012-12-31,120,IMF WEO estimate/projection (x)\n", encoding="utf-8")
    out = er.ei_derived({"tes_ej": {2010: 2.0, 2011: 2.2, 2012: 2.4}}, er.real_gdp(gdp), 1985, 2010)
    got = {(r["item_code"], r["date"][:4]): r["value"] for r in out}
    assert got == {("ENERGY.INTENSITY_INDEX", "2010"): 100.0, ("ENERGY.INTENSITY_INDEX", "2011"): 100.0}

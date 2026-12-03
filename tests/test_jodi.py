"""JODI-Oil series for Kazakhstan (scripts/fetchers/jodi.py): parsing, merging, and the checks against BNS."""
import csv
import io
import sys
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fetchers import jodi  # noqa: E402
from lib import validation  # noqa: E402

HEADER = "REF_AREA,TIME_PERIOD,ENERGY_PRODUCT,FLOW_BREAKDOWN,UNIT_MEASURE,OBS_VALUE,ASSESSMENT_CODE\n"


def _lines(*rows):
    return io.StringIO(HEADER + "".join(",".join(r) + "\n" for r in rows), newline="")


def test_only_kazakhstan_thousand_tonnes_of_the_wanted_pairs_are_kept():
    rows = jodi.kz_rows("primary", _lines(
        ("KZ", "2026-01", "CRUDEOIL", "INDPROD", "KTONS", "7000.0000", "3"),
        ("KZ", "2026-01", "CRUDEOIL", "INDPROD", "KBD", "1700", "3"),             # other unit
        ("RU", "2026-01", "CRUDEOIL", "INDPROD", "KTONS", "40000", "3"),          # other country
        ("KZ", "2026-01", "CRUDEOIL", "STOCKCH", "KTONS", "5", "3"),              # not wanted
        ("KZ", "2026-01", "NGL", "INDPROD", "KTONS", "-", "3")))
    assert [(r["product"], r["flow"], r["value"]) for r in rows] == [("CRUDEOIL", "INDPROD", "7000.0000"), ("NGL", "INDPROD", "-")]


def test_a_changed_header_is_a_structural_change():
    with pytest.raises(validation.StructuralChangeError):
        jodi.kz_rows("primary", io.StringIO("COUNTRY,PERIOD\nKZ,2026-01\n"))


def test_new_rows_replace_the_periods_they_cover_and_keep_the_other_periods():
    old = {("primary", "CRUDEOIL", "INDPROD", p): {"kind": "primary", "product": "CRUDEOIL", "flow": "INDPROD", "period": p, "value": v, "assessment": "3"}
           for p, v in (("2025-12", "1"), ("2026-01", "2"), ("2026-02", "3"))}
    new = [{"kind": "primary", "product": "CRUDEOIL", "flow": "INDPROD", "period": "2026-01", "value": "20", "assessment": "3"}]
    merged = jodi.merge(old, new)
    assert {k[3]: r["value"] for k, r in merged.items()} == {"2025-12": "1", "2026-01": "20", "2026-02": "3"}


def test_missing_markers_are_not_zeros(monkeypatch, tmp_path):
    monkeypatch.setattr(jodi, "STORE", tmp_path / "s.csv")
    rows = {("primary", "NGL", "INDPROD", p): {"kind": "primary", "product": "NGL", "flow": "INDPROD", "period": p, "value": v, "assessment": "3"}
            for p, v in (("2015-12", "5"), ("2016-01", "100.5"), ("2016-02", "-"), ("2016-03", "x"), ("2016-04", "N/A"), ("2016-05", "0"))}
    jodi.write_store(rows)
    assert jodi.series("primary", "NGL", "INDPROD", first="2016-01") == {"2016-01-01": 100.5, "2016-05-01": 0.0}


def test_a_failed_download_leaves_the_stored_history(monkeypatch, tmp_path):
    monkeypatch.setattr(jodi, "STORE", tmp_path / "s.csv")
    monkeypatch.setattr(jodi, "_REFRESHED", False)
    jodi.write_store({("primary", "CRUDEOIL", "INDPROD", "2026-01"): {"kind": "primary", "product": "CRUDEOIL", "flow": "INDPROD", "period": "2026-01", "value": "7", "assessment": "3"}})

    def down(*a, **k):
        raise requests.ConnectionError("down")
    monkeypatch.setattr(requests, "get", down)
    monkeypatch.setattr(jodi.time, "sleep", lambda s: None)
    status = jodi.refresh()
    assert "not downloaded" in status and jodi.series("primary", "CRUDEOIL", "INDPROD") == {"2026-01-01": 7.0}


# ----------------------------------------------------------------------------- the stored series

def _series(agency, name):
    with open(ROOT / "data" / "processed" / agency / f"{name}.csv", encoding="utf-8") as f:
        return {r["date"]: float(r["value"]) for r in csv.DictReader(f)}


def test_crude_plus_condensate_equals_bns_oil_from_2016_except_registered_months():
    crude, ngl, bns = _series("jodi", "oil_crude_production_jodi"), _series("jodi", "oil_ngl_production_jodi"), _series("bns", "oil_production")
    assert min(ngl) == "2016-01-01"
    gaps = {d: crude[d] + ngl[d] - bns[d] for d in bns if d in crude and d in ngl}
    assert len(gaps) > 120
    assert all(abs(g) / bns[d] < 0.02 for d, g in gaps.items())                  # 2017-05: -1.84 %, 2025-11: -1.1 %


def test_may_2017_repeats_april_in_every_production_flow():
    for name in ("oil_crude_production_jodi", "oil_ngl_production_jodi", "gasoline_output_jodi", "diesel_output_jodi",
                 "fuel_oil_output_jodi", "jet_fuel_output_jodi", "refined_products_output_jodi"):
        s = _series("jodi", name)
        assert s["2017-05-01"] == s["2017-04-01"], name
    exports = _series("jodi", "oil_exports_jodi")
    assert exports["2017-05-01"] != exports["2017-04-01"]


def test_jodi_does_not_have_the_bns_products_spikes():
    """BNS's total is 2.1-2.2 times its components in 2022-05..07 and 2023-01 (source_issues); JODI is 32-36 % below it."""
    jodi_total, bns_total = _series("jodi", "refined_products_output_jodi"), _series("bns", "refined_products_output")
    for d in ("2022-05-01", "2022-06-01", "2022-07-01", "2023-01-01"):
        assert jodi_total[d] / bns_total[d] < 0.7, d


def test_crude_exports_are_close_to_bns_tonnes():
    exp, bns = _series("jodi", "oil_exports_jodi"), _series("bns", "oil_exports_volume")
    ratios = sorted(exp[d] * 1000 / bns[d] for d in bns if d in exp)
    assert len(ratios) > 100 and 0.85 < ratios[0] and ratios[-1] < 1.05 and 0.98 < ratios[len(ratios) // 2] < 1.01

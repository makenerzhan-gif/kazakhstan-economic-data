"""CPI months that Taldau does not carry yet come from the BNS publication Т-15-02-М (scripts/fetchers/bns.py,
«TALDAU LAGS THE RELEASE»). On 2026-12-11 Taldau ended at October 2026 and the publication had November."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fetchers import bns  # noqa: E402


def _months(n: int, last: str = "2026-10-01") -> list[str]:
    y, m = int(last[:4]), int(last[5:7])
    out = []
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}-01")
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return sorted(out)


TALDAU = [{"date": d, "value": 100.5} for d in _months(30)]


def test_a_month_taldau_lacks_is_taken_from_the_publication():
    publication = {r["date"]: r["value"] for r in TALDAU} | {"2026-11-01": 100.8}
    records, note = bns.extend_from_publication("CPI", TALDAU, publication)
    assert records[-1] == {"date": "2026-11-01", "value": 100.8} and records[:-1] == TALDAU
    assert note.startswith("2026-11 from the BNS publication")


def test_taldau_keeps_its_own_months():
    publication = {r["date"]: r["value"] for r in TALDAU}
    assert bns.extend_from_publication("CPI", TALDAU, publication) == (TALDAU, "")


def test_a_disagreement_on_recent_months_leaves_the_taldau_series_as_it_is():
    publication = {r["date"]: r["value"] for r in TALDAU} | {"2026-09-01": 100.7, "2026-11-01": 100.8}
    records, note = bns.extend_from_publication("CPI", TALDAU, publication)
    assert records == TALDAU and "not extended" in note and "2026-09-01" in note


def test_a_publication_that_cannot_be_read_does_not_cost_the_taldau_series(monkeypatch):
    def broken(measure, item):
        raise ConnectionError("stat.gov.kz did not answer")
    monkeypatch.setattr(bns, "cpi_publication_series", broken)
    manifest = {"note": "Taldau."}
    assert bns._extend_cpi("CPI_YOY", TALDAU, manifest) == (TALDAU, manifest)


def test_every_extended_indicator_names_a_publication_row():
    assert set(bns.CPI_PUBLICATION_ITEMS) == {"CPI", "CPI_YOY", "CPI_YTD", "CPI_FOOD", "CPI_FOOD_YOY", "CPI_NONFOOD",
                                             "CPI_NONFOOD_YOY", "CPI_SERVICES", "CPI_SERVICES_YOY"}
    assert {m for m, _ in bns.CPI_PUBLICATION_ITEMS.values()} == {"mom", "yoy", "ytd"}

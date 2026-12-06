"""GOV_DEBT: the Russian and Kazakh editions of the quarterly debt table (2020-2023) are read like the English one.
The files are the ones run 122 (2026-12-05) archived as skipped; the values are their «Всего ... (I + II + III)» row,
тыс. тенге -> млн тенге."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fetchers import minfin  # noqa: E402

RAW = ROOT / "data" / "raw" / "minfin"
EXPECTED = {   # doc id: (as-of date, million KZT)
    "47876": ("2020-01-01", 17285958.184319454), "29643": ("2020-04-01", 18667925.98093842),
    "52793": ("2020-07-01", 19091458.608), "80683": ("2020-10-01", 20606276.05680397),
    "80760": ("2020-10-01", 20606276.05680397), "260596": ("2022-01-01", 23174765.045613106),
    "367079": ("2022-10-01", 25262908.775650696), "547622": ("2023-10-01", 30560958.24553676),
}


@pytest.mark.parametrize("doc_id", sorted(EXPECTED))
def test_a_russian_or_kazakh_edition_gives_its_date_and_total(doc_id, monkeypatch):
    path = next(RAW.glob(f"minfin_gov_debt_skipped_{doc_id}_*.xls*"), None)
    if path is None:
        pytest.skip("archived edition not in the checkout")
    monkeypatch.setattr(minfin, "_download", lambda file_path: path.read_bytes())
    out = minfin._parse_debt_document({"id": int(doc_id), "full_text": [{"document": path.name}]})
    date, value = EXPECTED[doc_id]
    assert out["date"] == date and out["value"] == pytest.approx(value, rel=1e-12)


def test_the_heading_date_is_read_in_three_languages():
    assert minfin._debt_as_of("(as of October 1, 2023)") == "2023-10-01"
    assert minfin._debt_as_of("(по состоянию на 1 января 2022 года)") == "2022-01-01"
    assert minfin._debt_as_of("  (2020 жылғы 1 қазандағы жағдай бойынша)") == "2020-10-01"
    assert minfin._debt_as_of("(2020 жылғы 1 сәуірдегі жағдай бойынша)") == "2020-04-01"
    assert minfin._debt_as_of("периодичность: квартальная") is None


COMPONENTS = {   # archived file: (as-of date, internal, external), million KZT
    "minfin_gov_debt_2019-01-01_2026-08-30.xlsx": ("2019-01-01", 6032811.265, 5641351.958),     # English, label in column 2
    "minfin_gov_debt_2021-07-01_2026-08-30.xlsx": ("2021-07-01", 10305122.873, 7491981.064672005),      # English, label in column 1
    "minfin_gov_debt_skipped_52793_2026-12-05.xls": ("2020-07-01", 8371051.157, 5998155.641),   # Russian
    "minfin_gov_debt_skipped_80760_2026-12-05.xlsx": ("2020-10-01", 9208018.283, 6494661.145),  # Kazakh
}


@pytest.mark.parametrize("name", sorted(COMPONENTS))
def test_domestic_and_external_rows_in_every_template(name, monkeypatch):
    path = RAW / name
    if not path.exists():
        pytest.skip("archived edition not in the checkout")
    monkeypatch.setattr(minfin, "_download", lambda file_path: path.read_bytes())
    doc = {"id": 0, "full_text": [{"document": name}]}
    dom = minfin._parse_debt_component_document(doc, minfin.DOMESTIC_DEBT_LABEL)
    ext = minfin._parse_debt_component_document(doc, minfin.EXTERNAL_DEBT_LABEL)
    date, internal, external = COMPONENTS[name]
    assert dom["date"] == ext["date"] == date
    assert dom["value"] == pytest.approx(internal, abs=0.01) and ext["value"] == pytest.approx(external, abs=0.01)

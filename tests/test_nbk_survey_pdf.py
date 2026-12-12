"""NBK's enterprise survey read from its PDFs (scripts/fetchers/nbk_survey_pdf.py) for the site fallbacks. The texts are the
pypdf extractions of the editions of 2026 (whitespace collapsed), trimmed."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fetchers import nbk_scalar_fallback as sf, nbk_survey_pdf as p  # noqa: E402
from lib import validation  # noqa: E402

Q3_2026 = (
    "ДИНАМИКА СПРОСА НА ГОТОВУЮ ПРОДУКЦИЮ4 В III квартале 2026 года спрос на готовую продукцию уменьшился. Диффузионный индекс "
    "(далее – ДИ) по общей выборке составил 48,7 Ответы предприятий, % 1 кв. 2 кв. 3 кв. 4 кв.* "
    "Увеличение 16,0 21,8 13,2 20,9 18,5 14,8 Практически без изменения 56,7 56,5 56,7 55,8 57,3 43,0 "
    "Снижение 22,6 16,7 23,5 17,0 17,1 11,9 Не знаю 4,8 5,0 6,7 6,3 7,1 30,3 "
    "Диффузионн ый Индекс, ДИ=стр1+0,5* (стр2+стр4) 46,7 52,5 44,9 52,0 50,7 51,4 ДИ, сезонно- очищенный 51,6 50,9 49,5 "
    "Среднеарифметическое взвешенное** значение долговой нагрузки составляет 16,1%. "
    "26,2% респондентов импортировали продукцию для осуществления своей деятельности, 6,4% экспортировали, 13,5% "
    "экспортировали и импортировали. приемлемая процентная ставка по кредитам в теңге составляет 7,9%, а по кредитам в "
    "инвалюте – 3,0%")


def test_titles_with_cyrillic_numerals_and_months():
    assert p.quarter_of("IІI квартал 2026г.") == (2026, 3) and p.quarter_of("ІІ квартал 2025г.") == (2025, 2)
    assert p.quarter_of("IV квартал 2021 г") == (2021, 4) and p.quarter_of("Дашборд и ряды данных") is None
    assert p.month_of("Ноябрь 2026г.") == (2026, 11) and p.month_of("Дашборд и ряды данных") is None


def test_an_edition_gives_the_demand_row_dated_a_quarter_later_and_the_text_figures():
    v = p.edition_values(Q3_2026, 2026, 3)
    assert v["DEMAND_DIFFUSION_INDEX"] == {"2026-10-01": 50.7, "2026-07-01": 52.0, "2026-04-01": 44.9, "2026-01-01": 52.5,
                                           "2025-10-01": 46.7}
    assert v["DEMAND_EXPECTATIONS_DIFFUSION_INDEX"] == {"2026-10-01": 51.4}
    assert v["ENTERPRISE_DEBT_BURDEN"] == {"2026-10-01": 16.1}
    assert v["IMPORTERS_SHARE"] == {"2026-10-01": 26.2} and v["EXPORTERS_SHARE"] == {"2026-10-01": 6.4}
    assert v["LOAN_RATE_ACCEPTABLE_FX"] == {"2026-10-01": 3.0}


def test_a_demand_row_that_does_not_follow_its_definition_stops():
    with pytest.raises(validation.StructuralChangeError):
        p.demand_table(Q3_2026.replace("50,7 51,4", "55,7 51,4"), 2026, 3)


@pytest.mark.parametrize("text, value", [
    ("Индекс деловой активности2 Ноябрь 2026 В ноябре … График 1. Индекс деловой активности составил 51,8. В производстве 52,7", "51,8"),
    ("В сентябре 2026 года индекс деловой активности (ИДА) сохранился в положительной зоне, составив 50,4. График 1.", "50,4"),
    ("В мае 2026 года деловая активность заметно улучшилась, показатель поднялся до отметки 51,6. График 1.", "51,6"),
])
def test_the_business_activity_index_is_the_first_figure_given(text, value):
    import re
    assert re.search(p.BAI_PATTERN, text).group(1) == value


def test_a_first_release_never_revises_the_stored_figure():
    stored = {"2026-04-01": 8.0196, "2026-07-01": 7.920698, "2026-10-01": 7.9}
    with pytest.raises(validation.StructuralChangeError):          # LOAN_RATE_ACCEPTABLE_FX: every shared date must agree
        sf.merge_release("LOAN_RATE_ACCEPTABLE_FX", stored, {"2026-07-01": 8.6, "2026-10-01": 7.9}, 0.051)
    merged, added, revised = sf.merge_release("ENTERPRISE_DEBT_BURDEN", {"2026-07-01": 16.614375, "2026-10-01": 16.143018},
                                              {"2026-07-01": 16.6, "2026-10-01": 16.1, "2027-01-01": 15.9}, 0.051)
    assert added == ["2027-01-01"] and revised == [] and merged["2026-10-01"] == 16.143018

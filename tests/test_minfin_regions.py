"""fetchers/minfin_regions.py: three things the budget identities showed on 2026-12-29."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from fetchers import minfin_regions as mr  # noqa: E402

HEAD = [["12.1-кесте", None, None, "Таблица 12.1"], ["АҚМОЛА ОБЛЫСЫ", None, None, "ИСПОЛНЕНИЕ БЮДЖЕТА"],
        ["БЮДЖЕТІНІҢ АТҚАРЫЛУЫ", None, None, "АКМОЛИНСКАЯ ОБЛАСТЬ"],
        ["Атауы", "2025 ж. есеп/ 2025 г. отчет", "2026 ж. қантар-қазан есеп/январь-октябрь отчет 2026 г.", "Наименование"]]


def _sheet(lines, head=HEAD):
    return head + [[kz, annual, period, ru] for kz, annual, period, ru in lines]


BODY = [("I. КІРІСТЕР", 700.0, 520.0, "I. ДОХОДЫ"), ("Салықтық түсімдер", 220.0, 190.0, "  Налоговые поступления,_x000D_ в том числе:"),
        ("Салықтық емес түсімдер", 20.0, 12.0, "  Неналоговые поступления"),
        ("Негізгі капиталды сатудан", 12.0, 5.0, "  Поступления от продажи основного капитала"),
        ("Арнаулы түсімдер", 0, 3.0, "Специальные поступления"), ("Трансферттердің түсімдері", 448.0, 310.0, "Поступления трансфертов"),
        ("II. ШЫҒЫНДАР", 690.0, 500.0, "II. ЗАТРАТЫ"), ("   4. Бiлiм беру", 300.0, 280.0, "   4. Образование"),
        ("   5. Денсаулық сақтау", 390.0, 220.0, "   5. Здравоохранение"),
        ("III. ТАЗА БЮДЖЕТТІК КРЕДИТ БЕРУ", 4.0, 6.0, "III. ЧИСТОЕ БЮДЖЕТНОЕ КРЕДИТОВАНИЕ"),
        ("V. БЮДЖЕТТІҢ ТАПШЫЛЫҒЫ", 6.0, 14.0, "V. ДЕФИЦИТ (ПРОФИЦИТ) БЮДЖЕТА")]


def test_special_receipts_are_a_kind_of_revenue_from_2026():
    lines = mr.budget_lines(_sheet(BODY), 2)
    assert lines["REV.SPECIAL"] == ("Специальные поступления", 3.0)
    kinds = sum(lines[k][1] for k in ("REV.TAX", "REV.NONTAX", "REV.CAPITAL", "REV.SPECIAL", "REV.TRANSFERS"))
    assert kinds == lines["REV"][1] == 520.0


def test_groups_are_read_when_the_total_of_expenditure_is_not_printed():
    """January-August 2019: «II. ЗАТРАТЫ» has no value in the period column of the region sheets."""
    body = [(kz, a, None if ru == "II. ЗАТРАТЫ" else p, ru) for kz, a, p, ru in BODY]
    lines = mr.budget_lines(_sheet(body), 2)
    assert "EXP" not in lines and lines["EXP.04"][1] == 280.0 and lines["EXP.05"][1] == 220.0
    assert "EXP.04" not in mr.budget_lines(_sheet([b for b in BODY if b[3] != "II. ЗАТРАТЫ"]), 2)      # no section, no groups


def test_a_table_12_without_revenue_is_not_a_budget_table():
    """«табл 12» of 2013-01 … 2014-11 is another table; its «социальный налог» row was stored as national."""
    other = [["12-кесте", None, None, "Таблица 12"], ["Атауы", "2025 г. отчет", "январь-октябрь отчет 2026 г.", "Наименование"],
             ["әлеуметтік салық", 30.0, 23.0, "  социальный налог"]]
    d, records, notes = mr.edition_records({"табл 12": other, "табл 12.1": _sheet(BODY)})
    assert d == "2026-10-01" and {r["region"] for r in records} == {"AKM"}
    assert any("no «I. ДОХОДЫ»" in n and "табл 12" in n for n in notes)

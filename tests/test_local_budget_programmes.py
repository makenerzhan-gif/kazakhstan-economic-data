"""Agricultural subsidies in local budgets by region (scripts/fetchers/local_budget_programmes.py, added 2027-01-02)."""
from __future__ import annotations

import io
import re
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from fetchers import local_budget_programmes as lbp  # noqa: E402
from lib import validation  # noqa: E402

HEADER = ["Коды бюджетной классификации", None, "Наименование", "Утвержденный бюджет", "Уточненный бюджет", "Скорректированный бюджет",
          "Неоплаченные обязательства", "Исполнение поступлений бюджета и/или оплаченных обязательств", "Исп-е к скорректированному бюджету, %"]
FERTILISER = "Субсидирование стоимости удобрений (за исключением органических)"
INVESTMENT = "Возмещение части расходов, понесенных субъектом агропромышленного комплекса, при инвестиционных вложениях"


def sheet(*rows, heading="Отчет об исполнении бюджета области на 1 января 2023 годa"):
    return [[heading], HEADER, *rows]


@pytest.mark.parametrize("text, year", [
    ("Отчет об исполнении бюджета области на 1 января 2023 годa", 2022),  # the source's Latin «a»
    ("Отчет об исполнении бюджета города Астаны за 2024 год", 2024),
    ("отчет об исполнении бюджета на 01.01.2026г.", 2025),
    ("2021 жылғы 1 қаңтарға арналған облыстық бюджеттің атқарылуы туралы есеп", 2020),
    ("Информация об освоении бюджета на 31.12.2023", 2023),
    ("Отчет об исполнении бюджета области на 1 октября 2023 года", None),
    ("Отчет об исполнении бюджета за 9 месяцев 2023 года", None),
])
def test_report_year(text, year):
    assert lbp.report_year(text) == year


def test_row_needs_both_code_and_name():
    rows = sheet(["", "ІІ", "II. ЗАТРАТЫ", 100, 100, 100, 0, 90, 90],
                 ["255", "047", FERTILISER, 1, 2, 3, 0, 2.5, 83],
                 ["255", "104", "Субсидирование стоимости удобрений за счет трансфертов", 9, 9, 9, 0, 9, 100],
                 ["255", "050", "Целевые текущие трансферты районным бюджетам", 7, 7, 7, 0, 7, 100])
    report = lbp.parse_sheet(rows)
    assert report["year"] == 2022 and report["budget"] == "region" and report["spending"] == 90
    assert report["values"] == {"FERTILISER": {"code": "047", "approved": 1, "specified": 2, "adjusted": 3, "executed": 2.5}}


def test_cities_use_044_for_fertilisers():
    other = ["349", "047", "Обезвреживание животных", 5, 5, 5, 0, 5, 100]
    own = ["349", "044", FERTILISER, 1, 1, 1, 0, 1, 100]
    assert lbp.parse_sheet(sheet(other, own), city=True)["values"]["FERTILISER"]["code"] == "044"
    assert lbp.parse_sheet(sheet(other, own), city=False) is None


def test_two_different_values_stop_the_dataset():
    with pytest.raises(validation.StructuralChangeError):
        lbp.parse_sheet(sheet(["255", "050", INVESTMENT, 1, 1, 1, 0, 1, 100], ["741", "050", INVESTMENT, 2, 2, 2, 0, 2, 100]))


def test_file_of_another_year_is_refused(monkeypatch):
    """Pavlodar's document 115003 is titled «на 1 января 2021 года» and holds the report as of 1 January 2022."""
    monkeypatch.setattr(lbp, "_sheets", lambda content: [sheet(["255", "047", FERTILISER, 1, 1, 1, 0, 1, 100])])
    assert lbp.read_file(b"", "xls", "PVL", 2021) == (None, "the file is for 2022")
    assert lbp.read_file(b"", "xls", "PVL", 2022)[0]["values"]


def test_zip_names_and_problems():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("отчет/бюджет области.xlsx", b"x")
        z.writestr("отчет/справка.doc", b"y")
    assert lbp.unpack(buffer.getvalue(), "zip") == [("отчет/бюджет области.xlsx", b"x")]
    assert lbp.problems({"values": {"INTEREST": {"adjusted": 10.0, "executed": 20.0}}})
    assert not lbp.problems({"values": {"INTEREST": {"adjusted": 2000.0, "executed": 2000.0}}})


def test_search_day_is_a_day_of_the_scheduled_run():
    """Until 2027-01-02 the search was set to Monday, and the scheduled run is on Wednesdays and Saturdays: it would never have run."""
    workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "update.yml").read_text(encoding="utf-8")
    days = re.search(r'cron: "\S+ \S+ \S+ \S+ ([\d,]+)"', workflow)[1].split(",")
    assert (lbp.SEARCH_WEEKDAY + 1) % 7 in {int(d) % 7 for d in days}  # cron counts from Sunday = 0


def test_program_that_writes_empty_files_is_passed_over(monkeypatch):
    def run(command, **kwargs):
        empty = command[0] == "7z"
        out = Path(command[3][2:]) if empty else Path(command[command.index("-o") + 1])
        (out / "бюджет.xlsx").write_bytes(b"" if empty else b"x")

    monkeypatch.setattr(lbp.shutil, "which", lambda name: name if name in ("7z", "unar") else None)
    monkeypatch.setattr(lbp.Path, "exists", lambda self: False)
    monkeypatch.setattr(lbp.subprocess, "run", run)
    assert lbp.unpack(b"rar", "rar") == [("бюджет.xlsx", b"x")]
    monkeypatch.setattr(lbp.shutil, "which", lambda name: name if name == "7z" else None)
    with pytest.raises(RuntimeError, match="tried: 7z"):
        lbp.unpack(b"rar", "rar")


def test_stored_table():
    rows = lbp._load(lbp.TABLE)
    assert len(rows) >= 239 and len({(r["region"], r["year"]) for r in rows}) >= 86
    assert len({(r["region"], r["year"], r["programme"]) for r in rows}) == len(rows)
    for r in rows:
        assert r["file_url"].startswith("https://www.gov.kz/uploads/") and len(r["sha256"]) == 64
        region_code, city_code, _ = lbp.PROGRAMMES[r["programme"]]
        assert r["code"] == (city_code if r["region"] in lbp.CITIES else region_code)
        assert r["adjusted"] and r["executed"] and 0 <= float(r["executed"]) <= float(r["adjusted"]) * 1.001 + 1
    values = {(r["region"], r["year"], r["programme"]): r for r in rows}
    zko = values["ZKO", "2022", "INVESTMENT"]
    assert [zko[s] for s in lbp.STAGES] == ["3604163", "4899872", "4649872", "4443491.9261"]


def test_reports_of_the_agriculture_departments():
    """Region-years whose finance departments print no programmes. Three programmes cannot exceed the region's whole spending
    on agriculture in the Statistical Bulletin."""
    agriculture = {(r["region"], r["date"][:4]): float(r["value"]) * 1000 for r in lbp.dims.load_processed("REGIONAL_BUDGETS_YTD")
                   if r["item_code"] == "EXP.10" and r["date"][5:7] == "12"}
    paid: dict = {}
    for r in lbp._load(lbp.TABLE):
        if "agriculture department" in r["member"]:
            assert not r["approved"] and not r["total_spending"] and r["budget"] == "oblast"
            paid[r["region"], r["year"]] = paid.get((r["region"], r["year"]), 0) + float(r["executed"])
    assert {"KRG", "KZL", "ALA", "AKT", "ATY", "KST", "MNG", "SHM"} == {region for region, _ in paid} and len(paid) == 25
    assert all(value < agriculture[key] for key, value in paid.items())


def test_total_spending_equals_the_statistical_bulletin():
    checked, off = 0, set()
    for r in lbp._load(lbp.TABLE):
        if r["budget"] != "region" or not r["total_spending"]:
            continue
        bulletin = lbp.bulletin_spending(r["region"], int(r["year"]))
        checked += 1
        if abs(float(r["total_spending"]) / bulletin - 1) > 0.001:
            off.add((r["region"], r["year"]))
    assert checked > 90
    assert off <= {("VKO", "2025")}  # its «Расходы» also holds loans issued and repaid and assets bought


def test_missing_stage_gives_no_record():
    row = {"region": "ATY", "year": "2022", "programme": "FERTILISER", "approved": "", "specified": "", "adjusted": "68654", "executed": "0"}
    assert [(r["item_code"], r["value"]) for r in lbp.to_records([row])] == [("FERTILISER.ADJUSTED", 68.654), ("FERTILISER.EXECUTED", 0.0)]

"""Tariff levels read in the scanned orders of КРЕМ and the change of a decision (fetchers/krem_orders.py, added 2027-01-01).
The texts are tesseract's output for real orders, shortened."""
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fetchers import krem_orders as ko  # noqa: E402

SEWER = """[[PAGE]]
Тарифная смета на услуги по отводу сточных вод на период 2025 год.
у Всего доходов тыс.тенге 82 903,51
УГ — Объём оказываемых услуг тыс. куб м. 97,888
УШ Тариф без НДС р тенге за м3 846,92
"""
YEARS = """[[PAGE]]
УТ. — Всего доходов тлг 29826 562,36 32 467 880,89 34 530 342,74 35 400 650,83 36 322 118,72
УП. Объем предоставляемых услуг т,кВт.ч. 1549 002,05 1549 034,05 1549 247,05 1549 462.05 1 549 568.05
1Х. Тариф без ИДС тг/кВтч 19,26 20,96 22,29 22,85 23,44
"""


def test_a_level_is_taken_where_income_over_volume_gives_it():
    assert ko.read_order(SEWER, "SEWER") | {"evidence": ""} == {"kind": "ESTIMATE", "level": 846.92, "levels": [846.92], "no_change": False,
                                                                 "evidence": "", "rows": 1}
    assert ko.read_order(SEWER.replace("846,92", "896,92").replace("97,888", "197,888"), "SEWER")["kind"] is None      # nothing agrees


def test_an_estimate_of_several_years_keeps_its_columns():
    assert ko.read_order(YEARS, "ELEC_TRANS")["levels"] == [19.26, 20.96, 22.29, 22.85, 23.44]


def test_unjustified_income_is_taken_off_and_one_misread_digit_is_repaired():
    text = ("[[PAGE]]\nУ. Всего доходов тыс.тенге 40 238,87 в\nСумма необоснованно полученного дохода тыс.тенге 695,94 ]\n"
            "УГ Объём оказываемых услуг тыс.м3 22,63\nУП. Тариф (без НДС) тенге/м3 1747,37 и")
    assert ko.read_order(text, "SEWER")["level"] == 1747.37
    text = "[[PAGE]]\nУ Всего доходов тыс. тенге 687 650,57 —\nУГ Объём реализации тыс. Гкал 59,70\nУШ Тариф (без НДС) тенге/Гкал. 21 518,44"
    assert ko.read_order(text, "HEAT")["level"] == 11518.44


def test_a_tariff_of_the_text_must_be_named_twice():
    once = "[[PAGE]]\n1) тариф в размере 10,70 тенге/м3 без НДС;"
    assert ko.read_order(once, "WATER")["kind"] is None
    assert ko.read_order(once + "\n1 м3 үшін 10,70 теңге мөлшерінде", "WATER")["level"] == 10.7
    assert ko.read_order(once.replace("[[PAGE]]", "[[DIGITAL]]"), "WATER")["level"] == 10.7          # a text layer is not misread
    assert ko.read_order("[[DIGITAL]]\nтариф 4 860,33 тенге/тыс. м3", "GAS_DISTR")["level"] == 4860.33
    assert ko.read_order("[[DIGITAL]]\nтариф 4 860,33 тенге/Гкал", "WATER")["kind"] is None           # the unit of another service


def test_the_average_is_taken_from_a_text_that_goes_on_with_the_groups():
    text = "[[DIGITAL]]\nтариф в размере 3146,32 тенге за Гкал без НДС, в том числе дифференцированные: 2873,68 тенге/Гкал; 3831,57 тенге/Гкал"
    assert ko.read_order(text, "HEAT")["levels"] == [3146.32]
    got = ko.read_order(text.replace("в том числе дифференцированные", "а также"), "HEAT")
    assert len(got["levels"]) == 3 and ko.level_in(_row("3146.32;2873.68;3831.57", method="TEXT"), 2026) is None


def test_a_year_is_not_a_tariff_and_a_temporary_tariff_is_no_rise():
    assert ko.read_order("[[DIGITAL]]\nна 2026 тенге/м3, тариф 13,90 тенге/м3", "WATER")["levels"] == [13.9]
    recs = [_decision(1, "2025-01-01"), _decision(2, "2026-01-01", "TEMP_COMP")]
    assert ko.changes(recs, {("1", "WATER"): _row("100"), ("2", "WATER"): _row("180")}) == {}


def test_an_order_on_two_services_gives_each_the_estimate_headed_with_it():
    two = SEWER + "[[PAGE]]\nТарифная смета на услугу по подаче воды по распределительным сетям\nВсего доходов тыс. тенге 1 000,00\nОбъем услуг тыс. м3 10,00\nТариф тенге/м3 100,00"
    assert ko.read_order(two, "SEWER", False)["level"] == 846.92 and ko.read_order(two, "WATER", False)["level"] == 100.0


def test_an_estimate_changed_without_raising_the_tariff_is_a_zero():
    got = ko.read_order("[[PAGE]]\nвнести изменения в тарифную смету без повышения тарифов на 2024 год на услуги", "WATER")
    assert got["kind"] == "NO_CHANGE" and got["no_change"]


def _decision(doc, when, kind="AMEND", company="ГКП «Комхоз»", region="AKM"):
    return {"date": when, "region": region, "item_code": f"{region}.WATER.{kind}.D{doc}", "value": math.nan,
            "item_name": f"водоснабжение | изменение | {company} | приказ №1 от {when} | размер изменения не указан | опубл. {when} | url"}


def _row(levels, period="", obj="", method="ESTIMATE", no_change=""):
    return {"method": method, "period": period, "levels": levels, "object": obj, "no_change": no_change}


def test_the_change_is_taken_against_the_last_level_of_the_same_object():
    recs = [_decision(1, "2025-01-01"), _decision(2, "2025-06-01"), _decision(3, "2026-01-01"), _decision(4, "2026-02-01", "TEMP_COMP"),
            _decision(5, "2026-06-01"), _decision(6, "2026-07-01")]
    store = {("1", "WATER"): _row("100"), ("2", "WATER"): _row("300", obj="technical"), ("3", "WATER"): _row("110"), ("4", "WATER"): _row("99"),
             ("5", "WATER"): _row("121;130;140", "2026-2028"), ("6", "WATER"): _row("121", no_change="1")}
    got = {c[-1]: v[0] for c, v in ko.changes(recs, store).items()}
    assert got == {"3": 10.0, "4": -10.0, "5": 10.0, "6": 0.0}          # not against the other water, nor against the temporary tariff


def test_no_change_is_given_where_the_base_is_unclear():
    store = {("1", "WATER"): _row("100"), ("2", "WATER"): _row("150"), ("3", "WATER"): _row("110")}
    recs = [_decision(1, "2025-01-01"), _decision(2, "2025-01-01"), _decision(3, "2026-01-01")]
    assert ko.changes(recs, store) == {}                                 # two tariffs of one month
    assert ko.changes([_decision(1, "2025-01-01"), _decision(3, "2026-01-01")], {("1", "WATER"): _row("100;105"), ("3", "WATER"): _row("110")}) == {}


def test_changes_are_written_once_and_taken_back_when_no_longer_found():
    recs = [_decision(1, "2025-01-01"), _decision(3, "2026-01-01")]
    store = {("1", "WATER"): _row("100"), ("3", "WATER"): _row("110")}
    for _ in range(2):
        assert ko.apply_changes(recs, store) == 1
        assert recs[1]["value"] == 10.0 and recs[1]["item_name"].count("100 -> 110 (+10.0 %) по приказам") == 1
    ko.apply_changes(recs, {})
    assert math.isnan(recs[1]["value"]) and "размер изменения не указан" in recs[1]["item_name"]


def test_titles_tell_objects_and_periods_apart():
    a = ko.title_object("услугу по подаче воды по распределительным сетям с. Каменка ГКП «Комхоз»")
    b = ko.title_object("по распределительным сетям сел Жанатурмыс, Новый Колутон ГКП «Комхоз»")
    assert a and b and a != b
    assert ko.title_object("подача технической воды") == "technical"
    assert ko.title_period("на 2022-2026 годы", 5) == "2022-2026" and ko.title_period("на 2022-2026 годы", 3) == ""


def test_new_orders_wait_quietly_where_tesseract_is_missing(monkeypatch):
    monkeypatch.setattr(ko, "load_store", lambda: {})
    monkeypatch.setattr(ko, "can_read", lambda: False)
    docs = [{"id": 7, "title": "t", "full_text": [{"document": "/uploads/x.pdf"}]}]
    assert "not read" in ko.refresh([_decision(7, "2026-01-01")], docs)[0]


def test_refresh_stops_when_the_host_asks_to_wait(monkeypatch):
    class Answer:
        status_code = 429
    saved = {}
    monkeypatch.setattr(ko, "load_store", lambda: {})
    monkeypatch.setattr(ko, "save_store", lambda rows: saved.update(rows))
    monkeypatch.setattr(ko, "can_read", lambda: True)
    monkeypatch.setattr(ko.requests.Session, "get", lambda self, url, timeout: Answer())
    notes = ko.refresh([_decision(7, "2026-01-01")], [{"id": 7, "title": "t", "files": ["/uploads/x.pdf"]}])
    assert "429" in notes[0] and not saved
    Answer.status_code = 404                                      # gone for good: recorded and not asked for again
    monkeypatch.setattr(ko.time, "sleep", lambda s: None)
    ko.refresh([_decision(7, "2026-01-01")], [{"id": 7, "title": "t", "files": ["/uploads/x.pdf"]}])
    assert saved[("7", "WATER")]["evidence"] == "file not read"


@pytest.mark.skipif(not ko.can_read(), reason="tesseract, poppler or opencv is not installed")
def test_the_ruling_lines_of_a_table_are_removed():
    import numpy as np
    page = np.full((900, 900), 255, np.uint8)
    page[300:303, 50:850] = 0
    page[100:800, 400:403] = 0
    assert (ko.without_rules(page) == 255).all()

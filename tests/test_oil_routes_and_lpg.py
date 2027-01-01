"""CPC shipments and stoppages, OPEC+ targets, oil plans and LPG price caps (added 2027-01-01)."""
import csv
import math
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import pytest
import requests
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fetchers import cpc, lpg_caps, manual_vintages  # noqa: E402
from lib import validation  # noqa: E402

OCT_2020 = ("За октябрь 2020 года на Морском терминале (МТ) КТК отгружено 4 802 760 тонн (37 986 700 баррелей) нефти брутто. Из отгруженных в "
            "октябре 2020 года 4 802 760 тонн нефти 2 105 801 тонна – это нефть месторождения Тенгиз, 914 551 тонна – нефть месторождения "
            "Карачаганак, 1 113 780 тонн – нефть Кашаганского месторождения, а также 9 904 тонны нефти от других казахстанских производителей. "
            "Всего казахстанские грузоотправители отгрузили за октябрь 4 144 036 тонн нефти, еще 658 724 тонн отгруженной нефти поступило с территории России.")
JUN_2018 = ("За июнь 2018 года на Морском терминале АО «КТК-Р» отгружено 5 015 401 тонн нефти брутто (39 682 867 баррелей). Из отгруженных 5 015 401 "
            "тонн нефти 2 098 281 тонн – это нефть месторождения Тенгиз, 877 122 тонн – нефть месторождения Карачаганак, 1 164 946 тонн – нефть "
            "Кашаганского месторождения, а также 875 052 тонн нефти от других производителей. Российские грузоотправители по нефтепроводной "
            "системе АО «КТК-Р» в июне экспортировали 669 245 тонн брутто.")


def test_shipments_split_by_field_and_other_producers_without_russia():
    got = cpc.parse_shipments(OCT_2020)
    assert got[("2020-10-01", "TOTAL")] == 4802760 and got[("2020-10-01", "KASHAGAN")] == 1113780
    assert got[("2020-10-01", "KZ")] == 4144036 and got[("2020-10-01", "RU")] == 658724
    got = cpc.parse_shipments(JUN_2018)                     # «других производителей» of early 2018 includes Russia
    assert got[("2018-06-01", "OTHER_KZ")] == 875052 - 669245


def test_a_split_that_does_not_add_up_is_dropped_and_two_months_keep_their_totals():
    assert set(cpc.parse_shipments(OCT_2020.replace("2 105 801", "3 105 801"))) == {("2020-10-01", "TOTAL")}
    two = ("В августе-сентябре 2021 года на Морском терминале КТК отгружено 8 581 744 тонны нефти брутто (за август объемы перевалки составили "
           "4 158 288 тонн, за сентябрь – 4 423 456 тонн). 3 275 981 тонна – это нефть месторождения Тенгиз")
    assert cpc.parse_shipments(two) == {("2021-08-01", "TOTAL"): 4158288, ("2021-09-01", "TOTAL"): 4423456}


def test_stored_shipments_add_up_by_origin_and_to_the_yearly_totals_of_cpc():
    v = defaultdict(dict)
    for r in csv.DictReader((ROOT / "data/reference/cpc_shipments_monthly.csv").open(encoding="utf-8")):
        v[r["date"]][r["item_code"]] = int(r["tonnes"])
    split = [m for m in v.values() if "TENGIZ" in m]
    assert len(split) == 39
    for m in split:
        assert abs(m["TENGIZ"] + m["KARACHAGANAK"] + m["KASHAGAN"] + m["OTHER_KZ"] - m["KZ"]) <= 1 and abs(m["KZ"] + m["RU"] - m["TOTAL"]) <= 1
    for year, total in (("2018", 61084031), ("2019", 63256105), ("2020", 59027273), ("2021", 60727798)):
        assert sum(m["TOTAL"] for d, m in v.items() if d.startswith(year)) == total


def test_a_planned_stop_is_read_from_the_usual_wording():
    got = cpc.parse_planned_stop("10 апреля 2026 года после 72-часовой плановой остановки запущена в работу нефтепроводная система КТК.")
    assert got == {"start": date(2026, 4, 7), "end": date(2026, 4, 10), "hours": 72}
    got = cpc.parse_planned_stop("6 октября 2026 года после 12-часовой плановой остановки запущен в работу нефтепровод.")
    assert got["start"] == got["end"] == date(2026, 10, 6)
    assert cpc.parse_planned_stop("30.07.2026 г. танкер подвергся атаке. Погрузка нефти остановлена.") is None


def test_stoppages_file_is_valid_and_lengths_come_from_the_release_or_the_dates():
    doc = yaml.safe_load((ROOT / "config/cpc_stoppages.yaml").read_text(encoding="utf-8"))
    recs = cpc.event_records(doc["events"])
    assert len(recs) == len({(r["date"], r["item_code"]) for r in recs}) >= 45
    by = {(r["date"], r["item_code"]): r["value"] for r in recs}
    assert by[("2024-04-09", "PLANNED.PIPELINE")] == 63 and by[("2023-02-19", "WEATHER.TERMINAL")] == 72
    assert by[("2026-07-20", "ATTACK.TERMINAL")] == 168 and math.isnan(by[("2025-11-29", "ATTACK.SPM2")])
    with pytest.raises(validation.StructuralChangeError):
        cpc.event_records([{"type": "PLANNED", "scope": "PIPELINE", "start": date(2026, 4, 7), "end": date(2026, 4, 1), "url": "u"}])


def test_new_stop_releases_are_added_when_planned_and_warned_about_otherwise(monkeypatch):
    texts = {"u1": "5 мая 2027 года после 72-часовой плановой остановки запущена в работу система.", "u2": "Перевалка остановлена."}
    monkeypatch.setattr(cpc, "recent_releases", lambda today: {"u1": "Об объеме работ в ходе плановой остановки", "u2": "О приостановке перевалки нефти",
                                                               "u3": "В школах открыты кабинеты"})
    monkeypatch.setattr(cpc, "_get", lambda url: texts[url])
    records, info = cpc.fetch_stoppages({"file": "config/cpc_stoppages.yaml", "frequency": "irregular"}, date(2027, 5, 6))
    assert records[-1]["date"] == "2027-05-02" and records[-1]["value"] == 72
    assert len(info["warnings"]) == 1 and "u2" in info["warnings"][0]


def test_the_page_of_a_new_year_may_be_missing_in_january_only(monkeypatch):
    def listing(year):
        if year == 2027:
            response = requests.Response()
            response.status_code = 404
            raise requests.HTTPError(response=response)
        return {"u": "t"}
    monkeypatch.setattr(cpc, "listing", listing)
    monkeypatch.setattr(cpc, "_LISTINGS", {})
    assert cpc.recent_releases(date(2027, 1, 3)) == {"u": "t"}
    monkeypatch.setattr(cpc, "_LISTINGS", {})
    with pytest.raises(requests.HTTPError):
        cpc.recent_releases(date(2027, 4, 3))


def _table(name):
    ds = {"id": name, "file": f"config/{name}.yaml", "step": "monthly"}
    return manual_vintages.step_records(yaml.safe_load((ROOT / ds["file"]).read_text(encoding="utf-8")), ds, "2027-01-15")


def test_opec_targets_hold_between_changes_and_compensation_plans_add_up_to_the_published_sums():
    recs = _table("opec_plus_kazakhstan")
    by = defaultdict(dict)
    for r in recs:
        by[r["item_code"]][r["date"]] = r["value"]
    target = by["TARGET"]
    assert target["2024-07-01"] == 1468 and target["2026-02-01"] == 1569 and target["2026-12-01"] == target["2027-01-01"] == 1628
    assert sum(by["COMPENSATION.V2026_01"].values()) == 3536 and sum(by["COMPENSATION.V2026_02"].values()) == 3488
    assert target["2025-12-01"] - by["COMPENSATION.V2026_01"]["2025-12-01"] == 1438             # both quoted by Reuters
    assert target["2026-03-01"] - by["COMPENSATION.V2026_04"]["2026-03-01"] == 950
    assert max(d for c, v in by.items() if c != "TARGET" for d in v) == "2026-06-01"


def _act(period, note="", heading="Приказ Министра энергетики Республики Казахстан от 27 июля 2012 года № 980"):
    return (f"TITLE: x HEADING: {heading} BODY: 1. Утвердить предельную цену оптовой реализации сжиженного нефтяного газа на внутреннем рынке "
            f"Республики Казахстан на период {period} тенге за тонну без учета налога на добавленную стоимость. {note}")


def test_wholesale_lpg_period_from_the_act_its_amendment_or_its_date():
    a = lpg_caps.parse_wholesale(_act("с 1 июля 2024 по 31 декабря 2024 года в размере 45 158,00 (сорок пять тысяч)"), "A")
    assert (a["start"], a["end"], a["value"]) == (date(2024, 7, 1), date(2024, 12, 1), 45158.0)
    a = lpg_caps.parse_wholesale(_act("с 1 июля по 30 сентября 2018 года в размере 38 701,67"), "B")
    assert a["start"] == date(2018, 7, 1) and a["value"] == 38701.67
    a = lpg_caps.parse_wholesale(_act("по 30 сентября 2012 года в размере 35 805"), "C")
    assert a["start"] == date(2012, 8, 1) and a["basis"].startswith("оценка")
    a = lpg_caps.parse_wholesale(_act("по 31 марта 2015 года в размере 11 033,91", "Сноска. Пункт 1 в редакции приказа Министра энергетики РК от "
                                      "27.02.2015 № 156 (вводится в действие со дня его первого официального опубликования)."), "D")
    assert a["start"] == date(2015, 3, 1) and a["amended"]
    with pytest.raises(validation.StructuralChangeError):
        lpg_caps.parse_wholesale("HEADING: BODY: О правилах", "E")


REGIONS = ["г. Астана", "г. Алматы", "Актюбинская область", "Атырауская область", "Акмолинская область", "Алматинская область", "Восточно-Казахстанская область",
           "Жамбылская область", "Западно-Казахстанская область", "Костанайская область", "Кызылординская область", "Карагандинская область",
           "Мангистауская область", "Павлодарская область", "Северно-Казахстанская область", "Туркестанская область", "г. Шымкент", "область Абай",
           "область Жетісу", "область Ұлытау"]


def test_retail_lpg_table_maps_every_region_and_keeps_the_remote_price_apart():
    page = "<table>" + "".join(f"<tr><td>{i}.</td><td>{r}</td><td>{100 + i}</td><td>{'-' if r.startswith('г.') else 105 + i}</td></tr>"
                               for i, r in enumerate(REGIONS, 1)) + "</table>"
    got = lpg_caps.parse_retail(page, "X", date(2025, 8, 1))
    assert len(got) == 20 and got["AST"] == (101.0, None) and got["MNG"] == (113.0, 118.0) and got["ABY"] == (118.0, 123.0)
    with pytest.raises(validation.StructuralChangeError):
        lpg_caps.parse_retail("<table><tr><td>1.</td><td>г. Астана</td><td>нет</td></tr></table>", "X", date(2025, 8, 1))


def test_lpg_months_stop_at_today_and_the_later_period_wins():
    w = [{"start": date(2026, 7, 1), "end": date(2026, 12, 1), "value": 1.0}, {"start": date(2026, 11, 1), "end": date(2027, 6, 1), "value": 2.0}]
    got = {r["date"]: r["value"] for r in lpg_caps.build(w, [], date(2027, 1, 5))}
    assert got["2026-10-01"] == 1.0 and got["2026-11-01"] == 2.0 and max(got) == "2027-01-01"

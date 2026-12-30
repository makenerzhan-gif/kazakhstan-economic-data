"""Site fallbacks for NBK item-level datasets (scripts/fetchers/nbk_dims_fallback.py), used by update_dims when the API does
not answer. Grids are trimmed to the layout of the files read on 2026-12-11; figures are those files' own."""
import sys
from datetime import datetime
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import update_dims  # noqa: E402
from fetchers import nbk_dims_fallback as fb  # noqa: E402
from lib import preflight, validation  # noqa: E402

MATURITY = [["Ставки вознаграждения* по кредитам, выданным БВУ"], [None], ["в процентах"], [None],
            [None, " 01.97", None] + [x for m in range(2, 13) for x in (f" {m:02d}.97", None)] + [datetime(2026, 10, 1), None],
            [None] * 27,
            [None] + ["KZT", " СКВ"] * 12 + ["в нац.валюте", "в ин.валюте"],
            ["Кредиты "],
            ["юридическим лицам", 36.2, 20.7] + [1.0] * 22 + [19.067607519369744, 6.881707276656372],
            ["из них сроком:"],
            ["  до 1 месяца", 47.7, 25.1] + [1.0] * 22 + [19.40012107822074, 5.39147726748772],
            ["  от 1 года до 3 лет***", "-", "-"] + ["-"] * 24,
            ["Кредиты"],
            ["физическим лицам**", 32.6, 18.0] + [1.0] * 22 + [21.465984486813255, 6.371419280598406],
            ["  свыше 5 лет", "-", "-"] + [1.0] * 22 + [15.5071083644379, 7.25139753277852]]

PURPOSE = [["Ставки вознаграждения по кредитам, выданным банковским сектором экономике"], [None], ["ставка, в %"],
           [None, "за сентябрь 2026", None, "за октябрь 2026", None],
           [None, "в национальной валюте", "в иностранной валюте", "в национальной валюте", "в иностранной валюте"],
           ["По всем кредитам:", 20.5, 6.6, 20.4190303856461, 6.8525535781349],
           ["в том числе:"],
           ["по кредитам, выданным субъектам предпринимательства", 20.9, 6.6, 20.8098878953449, 6.85494504623848],
           ["в том числе по срокам погашения"],
           ["  до 1 месяца", 17.0, 5.0, 17.7437661754407, 5.39147726748766],
           ["субъектам крупного предпринимательства", 18.0, 6.4, 18.2446208658557, 6.71064554182525],
           [" краткосрочные", 18.1, 6.4, 18.3642690516756, 6.80070707092701],
           [" долгосрочные", 17.0, 6.6, 16.8475950811105, 6.31359522473225],
           ["по кредитам, выданным населению", 20.0, 3.0, 20.0726192445339, 3.75507373130725],
           ["по ипотечным займам", 11.0, None, 11.0417711395796, 10.887774104292],
           [" краткосрочные", 20.6, None, 20.6107260894633, 19.9341372626756]]

INDUSTRY_STOCK = [["Кредиты банковского сектора субъектам предпринимательства по видам экономической деятельности"], [None],
                  [" млн. теңге, на конец периода"], [None, "01.09.26", "01.10.26", "01.11.26"],
                  ["Всего кредиты субъектам предпринимательства ", 0.0, 19769758.7, 20184635.6], ["из них по отраслям экономики:"],
                  [" Промышленность ", 0.0, 7384594.03756, 7515943.8], ["в том числе:"],
                  ["1. Горнодобывающая промышленность и разработка карьеров", 0.0, 1149903.0, 1198565.1],
                  ["2. Обрабатывающая промышленность ", 0.0, 4771100.9, 4835634.8], ["3. Прочие отрасли промышленности", 0.0, 1463590.1, 1481743.9],
                  ["Сельское, лесное и рыбное хозяйство ", 0.0, 645663.7047180008, 658687.0], [" Строительство", 0.0, 1745753.3, 1914403.8],
                  [" Транспорт и складирование", 0.0, 1187573.2, 1200000.0], [" Информация и связь", 0.0, 439927.6, 442979.0],
                  ["Оптовая и розничная торговля; ремонт автомобилей и мотоциклов", 0.0, 4345834.8, 4400000.0],
                  [" Другие (непроизводственная сфера, индивидуальная предпринимательская деятельность)", 0.0, 4020412.1, 4017950.1],
                  ["Краткосрочные кредиты субъектам предпринимательства"],
                  ["Сельское, лесное и рыбное хозяйство ", 0.0, 1.0, 2.0]]


def test_rates_by_maturity_read_both_currencies_and_the_buckets():
    out = fb.parse_rates_by_maturity(MATURITY)
    assert out[("1997-01-01", "KZT.LEGAL.ALL")] == 36.2 and out[("1997-01-01", "FX.LEGAL.ALL")] == 20.7
    assert out[("2026-10-01", "KZT.LEGAL.M0_1")] == 19.40012107822074
    assert out[("2026-10-01", "FX.HH.ALL")] == 6.371419280598406 and out[("2026-10-01", "KZT.HH.Y5")] == 15.5071083644379
    assert not any(k[1].endswith("Y1_3_OLD") for k in out)               # «-» is no value


def test_rates_by_purpose_keep_the_term_rows_under_their_parent_and_skip_maturity_buckets():
    out = fb.parse_rates_by_purpose(PURPOSE)
    assert out[("2026-10-01", "KZT.ALL")] == 20.4190303856461
    assert out[("2026-10-01", "KZT.BUS.LARGE.ST")] == 18.3642690516756 and out[("2026-10-01", "FX.BUS.LARGE.LT")] == 6.31359522473225
    assert out[("2026-10-01", "FX.HH.MORTGAGE")] == 10.887774104292 and ("2026-09-01", "FX.HH.MORTGAGE") not in out
    assert out[("2026-10-01", "KZT.HH.MORTGAGE.ST")] == 20.6107260894633
    assert not any("M0_1" in k[1] or k[1].endswith("BUS.ST") for k in out)


def test_industry_sheet_reads_the_first_block_only():
    out = fb.parse_industry_sheet(INDUSTRY_STOCK)
    assert out[("2026-10-01", "AGRICULTURE")] == 645663.7047180008 and out[("2026-11-01", "AGRICULTURE")] == 658687.0
    assert out[("2026-10-01", "INDUSTRY")] == 7384594.03756 and ("2026-10-01", "OTHER") in out
    with pytest.raises(validation.StructuralChangeError):
        fb.parse_industry_sheet([r for r in INDUSTRY_STOCK if "Строительство" not in str(r[0])])


STORED = [{"date": "2026-09-01", "region": "national", "item_code": "KZT.ALL", "item_name": "в тенге | все заёмщики",
           "value": "20.5", "transformation": "level"},
          {"date": "2026-09-01", "region": "national", "item_code": "FX.ALL", "item_name": "в иностранной валюте | все заёмщики",
           "value": "6.6", "transformation": "level"}]


def test_extend_dims_adds_later_dates_of_known_items_only():
    site = {("2026-09-01", "KZT.ALL"): 20.5, ("2026-10-01", "KZT.ALL"): 20.42, ("2026-10-01", "FX.ALL"): 6.85,
            ("2026-10-01", "NEW.ITEM"): 1.0}
    records, added, _ = fb.extend_dims("X", STORED, site, 1e-6)
    assert added == ["2026-10-01"]
    assert {(r["date"], r["item_code"]) for r in records} == {("2026-09-01", "KZT.ALL"), ("2026-09-01", "FX.ALL"),
                                                              ("2026-10-01", "KZT.ALL"), ("2026-10-01", "FX.ALL")}
    assert all("transformation" not in r and isinstance(r["value"], float) for r in records)
    assert next(r for r in records if r["date"] == "2026-10-01" and r["item_code"] == "FX.ALL")["item_name"] == "в иностранной валюте | все заёмщики"
    with pytest.raises(validation.StructuralChangeError):
        fb.extend_dims("X", STORED, {("2026-09-01", "KZT.ALL"): 20.6}, 1e-6)


def _down():
    raise preflight.HostUnreachable("data.nationalbank.kz unreachable at the start of the run (preflight probe failed; not requested)")


def test_update_dims_falls_back_only_for_registered_datasets_and_only_on_an_outage(monkeypatch):
    monkeypatch.setitem(update_dims.FETCHERS, "LOAN_RATES_BY_PURPOSE", _down)
    monkeypatch.setattr(fb, "fallback", lambda ds, exc: (["site"], {"note": ds["id"]}))
    assert update_dims._fetch("LOAN_RATES_BY_PURPOSE") == (["site"], {"note": "LOAN_RATES_BY_PURPOSE"})
    monkeypatch.setitem(update_dims.FETCHERS, "LOAN_PORTFOLIO_QUALITY", _down)
    with pytest.raises(requests.ConnectionError):                                 # no site source: fails as before
        update_dims._fetch("LOAN_PORTFOLIO_QUALITY")

    def not_found():
        resp = requests.Response()
        resp.status_code = 404
        raise requests.HTTPError(response=resp)
    monkeypatch.setitem(update_dims.FETCHERS, "LOAN_RATES_BY_PURPOSE", not_found)
    with pytest.raises(requests.HTTPError):                                       # an answer, not an outage
        update_dims._fetch("LOAN_RATES_BY_PURPOSE")


def test_gs_stock_total_is_the_sum_of_the_instruments_and_nulls_are_zero():
    recs = [{"reporting_date": "2026-11-30", **{f: None for f in fb.GS_STOCK_FIELDS}, "meykam_volume": 23594075, "mekkam_volume": 400000,
             "total_gs": 1}]
    out = fb.gs_stock_values(recs)
    assert out[("2026-12-01", "MEUKAM")] == 23594075.0 and out[("2026-12-01", "MAOKO")] == 0.0
    assert out[("2026-12-01", "TOTAL")] == 23994075.0


def test_gs_primary_instrument_totals_are_sums_of_terms():
    out = fb.gs_primary_values([{"reporting_date": "2026-11-30", "meukam_72": 10.0, "meukam_96": 5.0, "nsc_sheet_music": 100.0,
                                 "icb_120": 1.0, "meukam": None, "total_gs": None}])
    assert out[("2026-11-01", "MEUKAM")] == 15.0 and out[("2026-11-01", "MEUKAM.T72M")] == 10.0
    assert out[("2026-11-01", "NBK_NOTES")] == 100.0 and out[("2026-11-01", "OTHER")] == 1.0
    assert out[("2026-11-01", "TOTAL")] == 116.0


FDI_IND = [["Валовый приток прямых инвестиций по видам экономической деятельности"], [None],
           ["Наименование", "Код", 2025, "1 кв 2025", "2 кв 2025", "3 кв 2025", "4 кв 2025", 2026, "1 кв 2026", "2 кв 2026",
            "3 кв 2026", "4 кв 2026", "1 кв 2024"],
           ["Всего", None, 1, 100.0, 110.0, 120.0, 130.0, 1, 140.0, 150.0, None, None, 90.0],
           ["Торговля", "G", 1, 10.0, 11.0, 12.0, 13.0, 1, 14.0, 15.0, None, None, 9.0],
           ["Торговля автомобилями", "GB1", 1, 1.0, 1.0, 2.0, 3.0, 1, 4.0, 0.0, None, None, 1.0],
           ["Добыча угля", "BA", 1, 0.0, 0.5, 0.0, 0.0, 1, 0.0, 0.0, None, None, 0.0]]


def test_fdi_industry_maps_sub_codes_derives_g_other_and_skips_annual_columns():
    out = fb.parse_fdi_industry(FDI_IND)
    assert out[("2026-04-01", "TOTAL")] == 150.0 and out[("2026-01-01", "G")] == 14.0
    assert out[("2026-01-01", "G.OTHER")] == 10.0 and out[("2025-04-01", "B.COAL")] == 0.5
    assert all(d.endswith("-01") and d[5:7] in ("01", "04", "07", "10") for d, _ in out)


def test_fdi_country_uses_stored_names_then_aliases():
    grid = [["Валовый приток … по странам"], [None], FDI_IND[2],
            ["РОССИЙСКАЯ ФЕДЕРАЦИЯ", None, 1, 5.0, 6.0, 7.0, 8.0, 1, 9.0, 10.0, None, None, 4.0],
            ["НИДЕРЛАНДЫ*", None, 1, 50.0, 60.0, 70.0, 80.0, 1, 90.0, 99.0, None, None, 40.0],
            ["НЕИЗВЕСТНАЯ СТРАНА", None, 1, 1.0, 1.0, 1.0, 1.0, 1, 1.0, 1.0, None, None, 1.0]]
    out = fb.parse_fdi_country(grid, {"нидерланды": "NLD"})
    assert out[("2026-04-01", "RUS")] == 10.0 and out[("2026-04-01", "NLD")] == 99.0
    assert not any(code not in ("RUS", "NLD") for _, code in out)


def test_monetary_survey_lines_carry_the_form_signs():
    assert fb.FORM50_FROM_CB["n_i_r_scv_minus"] == ("1.1.2", -1) and fb.FORM50_FROM_CB["n_d_a_fund_national_fund"] == ("2.2", -1)
    assert len({line for line, _ in fb.FORM50_FROM_CB.values()}) == 26


def _schedule_grid(d="01.07.2026", total=None):
    """The sheet «1. график ВД»: each sector's principal is 10 per horizon, interest 1 in the eight quarterly columns."""
    head = [["График платежей по обслуживанию внешнего долга"], [], [None] * 14 + ["млн. долл. США"],
            [None, f"Внешний долг на {d} г.", "в т.ч."],
            [None, None, "до востре-бования", "подлежащий погашению в течение (месяцев)"] + [None] * 10 + ["нет инфор-мации"],
            [None, None, None, "1-3", "4-6", "3-4 кв 2026", "7-9", "10-12", "13-15", "16-18", "2027", "19-21", "22-24", "после 30.06.2028"]]
    principal = [None, 10.0, 10.0, 10.0, 20.0, 10.0, 10.0, 10.0, 10.0, 40.0, 10.0, 10.0, 10.0, 10.0]
    interest = [None, 0, 1.0, 1.0, 2.0, 1.0, 1.0, 1.0, 1.0, 4.0, 1.0, 1.0]
    rows = [["ВСЕГО ВД", 550.0 if total is None else total], ["Основная сумма"] + principal, ["Проценты"] + interest]
    for name in ("Органы государственного управления", "Центральный банк", "Банки", "Другие сектора",
                 "Прямые инвестиции: межфирменная задолженность"):
        rows += [[name, 110.0], ["Основная сумма"] + principal, ["Проценты"] + interest]
    rows.append(["Справочно: Из них погашение внешнего долга товарами", 99.0, None, 3.0, 3.0, 6.0, 3.0, 3.0, 3.0, 3.0, 12.0, 3.0, 3.0, 5.0, 0])
    return head + rows


def test_debt_schedule_reads_sectors_kinds_and_horizons_and_skips_the_half_year_and_year_columns():
    out = fb.parse_debt_schedule(_schedule_grid())
    assert len(out) == 121 and {d for d, _ in out} == {"2026-07-01"}
    assert out[("2026-07-01", "GG_PRINCIPAL_ON_DEMAND")] == 10.0 and out[("2026-07-01", "BANKS_PRINCIPAL_M04_06")] == 10.0
    assert out[("2026-07-01", "FDI_LOANS_PRINCIPAL_AFTER_2Y")] == 10.0 and out[("2026-07-01", "OTHER_PRINCIPAL_NO_INFO")] == 10.0
    assert out[("2026-07-01", "CB_INTEREST_M22_24")] == 1.0
    assert out[("2026-07-01", "CB_INTEREST_AFTER_2Y")] == 0.0 and out[("2026-07-01", "CB_INTEREST_NO_INFO")] == 0.0     # empty cells
    assert out[("2026-07-01", "MEMO_GOODS_M01_03")] == 3.0 and out[("2026-07-01", "MEMO_GOODS_AFTER_2Y")] == 5.0
    assert out[("2026-07-01", "MEMO_GOODS_ON_DEMAND")] == 0.0
    assert not any(v in (20.0, 40.0, 2.0, 4.0, 6.0, 12.0) for v in out.values())          # «3-4 кв 2026» and «2027» are sums
    assert not any(item.startswith(("TOTAL", "ВСЕГО")) for _, item in out)                # the «ВСЕГО ВД» block is not a sector


def test_debt_schedule_must_add_up_to_the_total_of_the_sheet():
    with pytest.raises(validation.StructuralChangeError):
        fb.parse_debt_schedule(_schedule_grid(total=600.0))
    with pytest.raises(validation.StructuralChangeError):
        fb.parse_debt_schedule([row for row in _schedule_grid() if row[:1] != ["Банки"]][:-4])


def test_a_one_date_source_adds_its_new_quarter_without_a_shared_point():
    old = fb.parse_debt_schedule(_schedule_grid())
    stored = [{"date": d, "region": "national", "item_code": item, "item_name": item.lower(), "value": v} for (d, item), v in old.items()]
    new = fb.parse_debt_schedule(_schedule_grid("01.10.2026"))
    records, added, _ = fb.extend_dims("EXTERNAL_DEBT_SERVICE_SCHEDULE", stored, new, 0.01)
    assert added == ["2026-10-01"] and len(records) == 242
    _, same, _ = fb.extend_dims("EXTERNAL_DEBT_SERVICE_SCHEDULE", stored, old, 0.01)        # the file not replaced yet: nothing to add
    assert same == []
    with pytest.raises(validation.StructuralChangeError):                                 # the same quarter, other numbers
        fb.extend_dims("EXTERNAL_DEBT_SERVICE_SCHEDULE", stored, {k: v + 1 for k, v in old.items()}, 0.01)
    with pytest.raises(validation.StructuralChangeError):                                 # any other dataset still needs shared points
        fb.extend_dims("LOAN_RATES_BY_PURPOSE", stored, new, 0.01)


def test_fdi_accepts_a_revision_of_the_latest_quarters_only():
    ds = "FDI_GROSS_INFLOW_BY_INDUSTRY"
    quarters = [f"{y}-{m:02d}-01" for y in (2023, 2024, 2025) for m in (1, 4, 7, 10)]
    stored = [{"date": d, "region": "national", "item_code": "B", "item_name": "Mining", "value": 10.0} for d in quarters]
    site = {(d, "B"): 10.0 for d in quarters} | {("2025-10-01", "B"): 0.0, ("2026-01-01", "B"): 12.0}
    records, added, revised = fb.extend_dims(ds, stored, site, 0.01)
    assert added == ["2026-01-01"] and revised == ["2025-10-01"]
    assert [r["value"] for r in records[-2:]] == [0.0, 12.0] and len(records) == 13
    with pytest.raises(validation.StructuralChangeError):                  # older than the latest eight quarters
        fb.extend_dims(ds, stored, site | {("2023-10-01", "B"): 11.0}, 0.01)
    with pytest.raises(validation.StructuralChangeError):                  # a dataset not listed as revisable
        fb.extend_dims("LOAN_RATES_BY_PURPOSE", stored, site, 0.01)

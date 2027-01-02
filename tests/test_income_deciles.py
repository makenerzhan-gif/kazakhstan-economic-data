"""Income by decile (fetchers/bns_living.py, 2026-09-25)."""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fetchers import bns_living  # noqa: E402


def test_edition_period_from_the_cover():
    assert bns_living.edition_period([[None, "Дата опубликования: 28.04.2026"], ["2025 год"]]) == ("annual", 2025, 12)
    assert bns_living.edition_period([["за 2022 год"]]) == ("annual", 2022, 12)
    assert bns_living.edition_period([["I квартал 2026 года"]]) == ("quarterly", 2026, 1)
    assert bns_living.edition_period([["IV квартал 2025 года"]]) == ("quarterly", 2025, 4)


def test_decile_table_both_layouts():
    header = ["Децили", "Границы интервалов по доходу населения, тенге", "Доля дохода в интервале, в процентах",
              "Среднемесячный доход на душу населения в интервале, тенге"]
    rows = [["6. Распределение доходов по 10-процентным группам населения"], header,
            ["1", "0-54 440", "4.09", "44360"]] + [[str(i), f"{i}0-{i}9", "10", "1"] for i in range(2, 11)] + [["Итого", None, "100"]]
    got = bns_living.parse_decile_table(rows)
    assert len(got) == 10 and got["D01"] == {"share": 4.09, "mean": 44360.0, "lower": 0.0, "upper": 54440.0}
    # the 2022 edition: an empty column between the decile number and the bounds
    shifted = [[r[0], None] + r[1:] if isinstance(r, list) and len(r) > 1 else r for r in rows]
    assert bns_living.parse_decile_table(shifted)["D01"]["upper"] == 54440.0


def test_poverty_table_national_row_in_kazakh_or_russian():
    head = [None, "Глубина бедности, в процентах", "Острота бедности, в процентах", "Коэффициент Джини, по 10% группам",
            "Коэффициент Джини, по 20% группам", "Соотношение 10% наиболее и 10% наименее"]
    for label in ("Қазақстан Республикасы ", "Республика Казахстан"):
        got = bns_living.parse_poverty_table([["5. Основные показатели бедности"], head,
                                              [label, "0.9", "0.2", "0.283", "0.269", "5.66"], ["Абай", 1, 1, 1, 1, 1]])
        assert got == {"depth": 0.9, "severity": 0.2, "gini10": 0.283, "gini20": 0.269, "ratio": 5.66}


def test_taldau_quarter_keys_become_quarter_starts():
    node = {"y032011": "4.2", "y122024": "3.91", "id": "742657"}
    assert bns_living.taldau_values(node, "quarterly") == {"2011-01-01": 4.2, "2024-10-01": 3.91}
    assert bns_living.taldau_values({"y122024": "4.03"}, "annual") == {"2024-12-31": 4.03}


# ---------------------------------------------------------------- corrections of 2027-01-02
def _processed(name):
    with (ROOT / "data" / "processed" / f"{name}.csv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _expenditure_rows():
    head = [None, "10% наименее \nобеспеченного \nнаселения", "10% наиболее \nобеспеченного \nнаселения",
            "10% наименее \nобеспеченного \nнаселения"]
    body = [["  Денежные расходы\n  (тенге, на 100 членов\n  домашних хозяйств)", 4368438, 26300702, 1], ["  Потребительские расходы", 4216432, 23070523, 1],
            ["Продовольственные\nтовары", 2598663, 12022257, 1], ["Питание вне дома", 35669, 731432, 1],
            ["Непродовольственные\nтовары", 815119, 6043685, 1], ["Платные услуги", 802650, 5004581, 1],
            ["Материальная помощь\nродственникам,\nзнакомым, алименты", 35718, 796800, 1],
            ["Налоги, платежи и другие\nвыплаты", 3598, 49913, 1], ["Погашение кредита и долга", 112690, 2383466, 1]]
    return [["10. Денежные расходы домашних хозяйств, их структура по децильным группам населения"], [None, "Все домашние хозяйства"], head] + body


def test_expenditure_table_reads_all_households_only():
    got = bns_living.parse_expenditure_table(_expenditure_rows())
    assert len(got) == 2 * len(bns_living.EXPENDITURE_ITEMS)
    assert got["D01_MONEY_EXPENDITURE"] == 4368438 and got["D10_DEBT_REPAYMENT"] == 2383466 and got["D01_NONFOOD"] == 815119


def test_sums_up_to_2010_are_annual():
    assert bns_living.monthly_expenditure({"2010-12-31": 9914247.0, "2011-12-31": 1031924.0}) == {"2010-12-31": 826187.25, "2011-12-31": 1031924.0}


def test_stored_expenditure_is_monthly_in_every_year():
    """Consumer expenditure a person against the average income of the country: no break between 2010 and 2011."""
    income = {r["date"]: float(r["value"]) for r in _processed("bns/per_capita_income")}
    share = {(r["item_code"][:3], int(r["date"][:4])): float(r["value"]) / 100 / income[r["date"]]
             for r in _processed("dims/hh_expenditure_bottom_top_decile") if r["item_code"].endswith("CONSUMER_EXPENDITURE")}
    assert max(y for _, y in share) >= 2025
    assert all(0.1 < v < 0.3 for (g, _), v in share.items() if g == "D01")
    assert all(0.8 < share[g, 2011] / share[g, 2010] < 1.25 for g in ("D01", "D10"))


def test_an_edition_with_means_outside_the_intervals_gives_no_bounds():
    good = {"D05": {"share": 7.69, "mean": 69500.0, "lower": 65809.0, "upper": 73701.0}}
    bad = {"D05": {"share": 7.66, "mean": 59645.0, "lower": 86451.0, "upper": 96588.0}}       # edition 37365, 2022
    assert bns_living.decile_bounds_consistent(good) and not bns_living.decile_bounds_consistent(bad)
    mean = {(r["date"], r["item_code"]): float(r["value"]) for r in _processed("dims/income_mean_by_decile")}
    upper = {(r["date"], r["item_code"]): float(r["value"]) for r in _processed("dims/income_upper_bound_by_decile")}
    assert upper and all(mean[k] <= v for k, v in upper.items())


def test_group_cpi_and_its_weights():
    dec = {(r["item_code"], r["date"][:4]): float(r["value"]) for r in _processed("dims/cpi_by_income_decile_dec")}
    w = {(r["item_code"], r["date"][:4]): float(r["value"]) for r in _processed("dims/cpi_weights_by_income_decile")}
    for g in ("D01", "D10"):
        for y in map(str, range(2001, 2023)):
            parts = [(w[f"{g}_{c}", y], dec[f"{g}_{c}", y]) for c in ("FOOD", "NONFOOD", "SERVICES")]
            assert abs(sum(p[0] for p in parts) - 100) < 0.15
            assert min(p[1] for p in parts) - 0.1 <= dec[f"{g}_TOTAL", y] <= max(p[1] for p in parts) + 0.1

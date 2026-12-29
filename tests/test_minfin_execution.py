"""BUDGET_EXECUTION_REPORT_YTD (fetchers/minfin_execution.py): the Treasury's monthly reports on the execution of
the republican and state budgets. Parser tests on the layouts the reports have had; data tests on the processed
file (cross_source: reported by the run, never blocking its commit)."""
import csv
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))
from fetchers import minfin, minfin_execution as mx  # noqa: E402
from lib import validation  # noqa: E402

DIMS = REPO_ROOT / "data" / "processed" / "dims"
PROCESSED = DIMS / "budget_execution_report_ytd.csv"


def _row(codes, label, *values, ncodes=1):
    """A line of the sheet: code columns, the name, then columns 3 … 10 (thousand tenge)."""
    codes = list(codes) + [None] * (ncodes - len(codes))
    return codes + [label] + list(values)


def _report(ncodes=1, heading_codes=False, budget="республиканского", when="на 1 июня 2026 года"):
    """A small report whose numbers satisfy every identity: columns 3, 4, 5 (annual plans), 6 (period plan),
    7-9 (obligations), 10 (execution)."""
    def r(code, label, a, e):          # the three annual plans a, a+10, a+20; period plan e+5; execution e
        return _row([code] if code else [], label, a * 1000, (a + 10) * 1000, (a + 20) * 1000, (e + 5) * 1000, None, None, None, e * 1000, 99.0, 40.0,
                    ncodes=ncodes)
    h = (lambda code: code) if heading_codes else (lambda code: None)
    rows = [[f"Отчет об исполнении {budget} бюджета"], [when], [], ["Единица измерения: тыс. тенге"],
            ["Коды бюджетной классификации"] + [None] * (ncodes - 1) + ["Наименование", "Утвержденный бюджет"],
            ["1"] + [None] * (ncodes - 1) + [str(n) for n in range(2, 13)]]
    rows += [r(h("1"), "I. ДОХОДЫ", 1000, 400), r(h("1"), "НАЛОГОВЫЕ ПОСТУПЛЕНИЯ", 700, 300), r("1", "Налоговые поступления", 700, 300),
             r(h("2"), "НЕНАЛОГОВЫЕ ПОСТУПЛЕНИЯ", 100, 40), r(h("4"), "ПОСТУПЛЕНИЯ ТРАНСФЕРТОВ", 200, 60),
             r(None, "II. ЗАТРАТЫ", 1200, 500)]
    rows += [r(f"{g:02d}", f"Группа {g}", 80, 100 / 3) for g in range(1, 16)]
    if ncodes > 1:                     # the reports of 2023 on go down to administrators and programmes
        rows.insert(-3, _row(["12", "201"], "Министерство", 5000, 5000, 5000, 5000, None, None, None, 5000, ncodes=ncodes))
    rows += [r(None, "III. ЧИСТОЕ БЮДЖЕТНОЕ КРЕДИТОВАНИЕ", 50, 20), r(None, "БЮДЖЕТНЫЕ КРЕДИТЫ", 80, 30), r("10", "Сельское хозяйство", 80, 30),
             r(None, "ПОГАШЕНИЕ БЮДЖЕТНЫХ КРЕДИТОВ", 30, 10),
             r(None, "IV. САЛЬДО ПО ОПЕРАЦИЯМ С ФИНАНСОВЫМИ АКТИВАМИ", 40, 15), r(None, "ПРИОБРЕТЕНИЕ ФИНАНСОВЫХ АКТИВОВ", 40, 15),
             r(None, "V. ДЕФИЦИТ (ПРОФИЦИТ) БЮДЖЕТА", -290, -135), r(None, "VI. НЕНЕФТЯНОЙ ДЕФИЦИТ (ПРОФИЦИТ) БЮДЖЕТА", -490, -195),
             r(None, "VII. ФИНАНСИРОВАНИЕ ДЕФИЦИТА (ИСПОЛЬЗОВАНИЕ ПРОФИЦИТА) БЮДЖЕТА", 290, 135),
             r(None, "ПОСТУПЛЕНИЕ ЗАЙМОВ", 500, 200), r("7", "Поступления займов", 500, 200), r(None, "ПОГАШЕНИЕ ЗАЙМОВ", 210, 100),
             r(None, "ИСПОЛЬЗУЕМЫЕ ОСТАТКИ БЮДЖЕТНЫХ СРЕДСТВ", 0, 35),
             _row([], "Справочно: Остатки бюджетных средств", ncodes=ncodes),
             _row([], "Остатки бюджетных средств на начало года", None, None, None, None, None, None, None, 99000, ncodes=ncodes)]
    for row in rows[6:]:               # the plans of the deficit lines follow the identities, not a + 10
        if row[ncodes] and row[ncodes].startswith(("V. ", "VII. ")):
            sign = -1 if row[ncodes].startswith("V. ") else 1
            row[ncodes + 2], row[ncodes + 3] = sign * 280 * 1000, sign * 270 * 1000
    return rows


def _fix_identities(rows, ncodes):
    """Make the amended and corrected columns of the small report add up as the approved one does."""
    by = {row[ncodes]: row for row in rows[6:] if len(row) > ncodes + 3}
    for col, shift in ((ncodes + 2, 10), (ncodes + 3, 20)):
        by["I. ДОХОДЫ"][col] = (1000 + 3 * shift) * 1000
        by["II. ЗАТРАТЫ"][col] = (1200 + 15 * shift) * 1000
        by["III. ЧИСТОЕ БЮДЖЕТНОЕ КРЕДИТОВАНИЕ"][col] = 50 * 1000
        deficit = (1000 + 3 * shift) - (1200 + 15 * shift) - 50 - (40 + shift)
        for label, sign in (("V. ДЕФИЦИТ (ПРОФИЦИТ) БЮДЖЕТА", 1), ("VII. ФИНАНСИРОВАНИЕ ДЕФИЦИТА (ИСПОЛЬЗОВАНИЕ ПРОФИЦИТА) БЮДЖЕТА", -1)):
            by[label][col] = sign * deficit * 1000
        by["ИСПОЛЬЗУЕМЫЕ ОСТАТКИ БЮДЖЕТНЫХ СРЕДСТВ"][col] = (-deficit - 290) * 1000
    by["I. ДОХОДЫ"][ncodes + 4] = by["II. ЗАТРАТЫ"][ncodes + 4] = None      # the period plan is not checked here
    return rows


@pytest.mark.parametrize("ncodes,heading_codes", [(1, False), (6, False), (4, True)])
def test_a_report_is_read_in_every_layout_it_has_had(ncodes, heading_codes):
    rows = _fix_identities(_report(ncodes, heading_codes), ncodes)
    budget, d, records, notes = mx.report_records(rows)
    assert (budget, d) == ("REP", "2026-05-01")
    v = {r["item_code"]: r["value"] for r in records}
    assert v["REP.REVENUE.APPROVED"] == 1000 and v["REP.REVENUE.EXECUTED"] == 400 and v["REP.TAX.CORRECTED"] == 720
    assert v["REP.EXPENDITURE.APPROVED"] == 1200 and v["REP.EXP.15.APPROVED"] == 80 and v["REP.EXP.01.AMENDED"] == 90
    assert v["REP.LOANS.EXECUTED"] == 30 and v["REP.NET_LENDING.EXECUTED"] == 20 and v["REP.FIN_ACQUISITION.APPROVED"] == 40
    assert v["REP.DEFICIT.EXECUTED"] == -135 and v["REP.NON_OIL_DEFICIT.EXECUTED"] == -195 and v["REP.FINANCING.EXECUTED"] == 135
    assert v["REP.BORROWING.APPROVED"] == 500 and v["REP.DEBT_REPAYMENT.EXECUTED"] == 100 and v["REP.BALANCES_USED.EXECUTED"] == 35
    assert v["REP.TAX.PERIOD_PLAN"] == 305
    assert len([c for c in v if c.startswith("REP.EXP.") and c.endswith(".EXECUTED")]) == 15      # no programme row among them
    assert not any("LOANS" in c and v[c] == 5000 for c in v)
    assert [n for n in notes if "PERIOD_PLAN" not in n] == [], notes


def test_the_month_is_the_last_one_the_report_covers():
    assert mx.as_of("Отчет об исполнении республиканского бюджета на 1 июня 2026 года") == "2026-05-01"
    assert mx.as_of("на 1 января 2027 года") == "2026-12-01"
    assert mx.as_of("на 1 февраля 2019 годa  ") == "2019-01-01"          # the sheets of 2019 end «годa» with a Latin a
    assert mx.as_of("2020 жылғы 1 шілдеге арналған") is None            # a Kazakh sheet: the title decides
    assert mx.budget_of("Отчет об исполнении государственного бюджета") == "STATE"


def test_a_kazakh_sheet_is_read_by_its_headings_and_dated_by_the_title():
    """Document 50417, «на 1 июля 2020» of the republican budget, attaches the Kazakh sheet."""
    rows = _fix_identities(_report(), 1)
    ru_kz = {"I. ДОХОДЫ": "I. КІРІСТЕР", "НАЛОГОВЫЕ ПОСТУПЛЕНИЯ": "САЛЫҚТЫҚ ТҮСІМДЕР", "НЕНАЛОГОВЫЕ ПОСТУПЛЕНИЯ": "САЛЫҚТЫҚ ЕМЕС ТҮСІМДЕР",
             "ПОСТУПЛЕНИЯ ТРАНСФЕРТОВ": "ТРАНСФЕРТТЕРДІҢ ТҮСІМДЕРІ", "II. ЗАТРАТЫ": "II. ШЫҒЫНДАР",
             "III. ЧИСТОЕ БЮДЖЕТНОЕ КРЕДИТОВАНИЕ": "III. ТАЗА БЮДЖЕТТІК КРЕДИТ БЕРУ", "БЮДЖЕТНЫЕ КРЕДИТЫ": "БЮДЖЕТТІК КРЕДИТТЕР",
             "ПОГАШЕНИЕ БЮДЖЕТНЫХ КРЕДИТОВ": "БЮДЖЕТТІК КРЕДИТТЕРДІ ӨТЕУ",
             "IV. САЛЬДО ПО ОПЕРАЦИЯМ С ФИНАНСОВЫМИ АКТИВАМИ": "IV. ҚАРЖЫЛЫҚ АКТИВТЕРМЕН БОЛАТЫН ОПЕРАЦИЯЛАР БОЙЫНША САЛЬДО",
             "ПРИОБРЕТЕНИЕ ФИНАНСОВЫХ АКТИВОВ": "ҚАРЖЫЛЫҚ АКТИВТЕРДІ САТЫП АЛУ", "V. ДЕФИЦИТ (ПРОФИЦИТ) БЮДЖЕТА": "V. БЮДЖЕТТІҢ ТАПШЫЛЫҒЫ (ПРОФИЦИТІ)",
             "VII. ФИНАНСИРОВАНИЕ ДЕФИЦИТА (ИСПОЛЬЗОВАНИЕ ПРОФИЦИТА) БЮДЖЕТА": "VI. БЮДЖЕТТІҢ ТАПШЫЛЫҒЫН ҚАРЖЫЛАНДЫРУ (ПРОФИЦИТТІ ПАЙДАЛАНУ)",
             "ПОСТУПЛЕНИЕ ЗАЙМОВ": "ҚАРЫЗДАР ТҮСІМІ", "ПОГАШЕНИЕ ЗАЙМОВ": "ҚАРЫЗДАРДЫ ӨТЕУ",
             "ИСПОЛЬЗУЕМЫЕ ОСТАТКИ БЮДЖЕТНЫХ СРЕДСТВ": "БЮДЖЕТ ҚАРАЖАТТАРЫНЫҢ ҚОЛДАНЫЛАТЫН ҚАЛДЫҚТАРЫ"}
    rows = [[ru_kz.get(c, c) if isinstance(c, str) else c for c in row] for row in rows if "НЕНЕФТЯНОЙ" not in str(row[1:2])]
    rows[0], rows[1] = ["2020 жылғы 1 шілдеге арналған"], ["республикалық бюджеттің атқарылуы туралы есеп"]
    with pytest.raises(validation.StructuralChangeError):
        mx.report_records(rows)                                   # nothing says which budget and month
    budget, d, records, notes = mx.report_records(rows, "Отчет об исполнении республиканского бюджета на 1 июля 2020 года")
    v = {r["item_code"]: r["value"] for r in records}
    assert (budget, d) == ("REP", "2020-06-01")
    assert v["REP.REVENUE.EXECUTED"] == 400 and v["REP.DEFICIT.EXECUTED"] == -135 and v["REP.FINANCING.APPROVED"] == 290
    assert v["REP.BALANCES_USED.EXECUTED"] == 35 and v["REP.LOAN_REPAYMENT.APPROVED"] == 30
    assert not [n for n in notes if "not recognised" in n], notes


def test_a_broken_identity_is_noted_and_the_numbers_kept_as_printed():
    rows = _fix_identities(_report(), 1)
    next(r for r in rows if r[1:2] == ["ПОСТУПЛЕНИЯ ТРАНСФЕРТОВ"])[9] = 7 * 1000          # as in the state budget of January 2020
    _, _, records, notes = mx.report_records(rows)
    assert {r["item_code"]: r["value"] for r in records}["REP.TRANSFERS.EXECUTED"] == 7
    assert any("EXECUTED: revenue = its kinds: 400.0 against 347.0" in n for n in notes), notes


def test_a_sheet_without_the_numbered_columns_or_the_main_lines_is_refused():
    rows = _report()
    with pytest.raises(validation.StructuralChangeError):
        mx.report_records(rows[:5] + rows[6:])
    with pytest.raises(validation.StructuralChangeError):
        mx.report_records([r for r in rows if r[1:2] != ["II. ЗАТРАТЫ"]])


def _doc(doc_id, title, created, path=None):
    return {"id": doc_id, "title": title, "created_date": created, "full_text": [{"document": path or f"/uploads/{doc_id}.xlsx"}]}


def test_a_run_downloads_only_new_months_and_the_newest_three(monkeypatch):
    months = ["июня", "мая", "апреля", "марта", "февраля"]
    docs = {b: [_doc(f"{b}{n}", f"Отчет об исполнении {w} бюджета на 1 {m} 2026 года", f"2026-{9 - n:02d}-10") for n, m in enumerate(months)]
            for b, w in mx.BUDGETS.items()}
    docs["REP"].append(_doc("old", "Отчет об исполнении республиканского бюджета на 1 июня 2026 года", "2026-06-01"))   # replaced later
    docs["REP"].append(_doc("pdf", "Отчет об исполнении республиканского бюджета на 1 июля 2026 года", "2026-07-10", "/uploads/x.pdf"))
    monkeypatch.setattr(mx, "_listing", lambda title, page: [d for b, ds in docs.items() if mx.BUDGETS[b] in title for d in ds] if page == 1 else [])
    listed, left_out = mx.documents()
    assert [d["id"] for d in listed["REP"]] == ["REP0", "REP1", "REP2", "REP3", "REP4"]
    assert left_out == ["pdf (Отчет об исполнении республиканского бюджета на 1 июля 2026 года): the attachment is not a workbook: /uploads/x.pdf"]
    asked = []

    def download(path):
        asked.append(path)
        return path.encode()

    def workbook(content, hint):
        doc = next(d for ds in docs.values() for d in ds if d["full_text"][0]["document"] == hint)
        b = mx.budget_of(doc["title"])
        rows = _fix_identities(_report(budget=mx.BUDGETS[b], when=doc["title"].split("бюджета ")[1]), 1)
        return "openpyxl", minfin._Sheets({"Отчет": rows})

    monkeypatch.setattr(minfin, "_download", download)
    monkeypatch.setattr(minfin, "_open_workbook", workbook)
    stored = [{"date": d, "region": "national", "item_code": f"{b}.REVENUE.EXECUTED", "item_name": "x", "value": 1.0}
              for b in mx.BUDGETS for d in ("2026-01-01", "2026-02-01", "2026-03-01", "2025-12-01")]
    monkeypatch.setattr(mx.dims, "load_processed", lambda ds_id: stored)
    records, meta = mx.fetch({"id": "BUDGET_EXECUTION_REPORT_YTD"})
    assert sorted(asked) == sorted(f"/uploads/{b}{n}.xlsx" for b in mx.BUDGETS for n in range(3))     # April, May, June; not Feb, March
    got = {(r["item_code"], r["date"]): r["value"] for r in records}
    assert got[("REP.REVENUE.EXECUTED", "2026-05-01")] == 400 and got[("STATE.REVENUE.EXECUTED", "2026-03-01")] == 400
    assert got[("REP.REVENUE.EXECUTED", "2026-02-01")] == 1.0 and got[("STATE.REVENUE.EXECUTED", "2025-12-01")] == 1.0   # stored history kept


# ---------------------------------------------------------------- the processed file

def _load(path):
    with path.open(encoding="utf-8") as f:
        return {(r["item_code"], r["date"]): float(r["value"]) for r in csv.DictReader(f)}


KNOWN_BREAKS = {("STATE", "2020-01-01", "EXECUTED"),                                   # source_issues: execution_report_state_transfers_2020_01
                ("STATE", "2022-07-01", "APPROVED"), ("STATE", "2022-07-01", "AMENDED"),
                ("STATE", "2022-07-01", "CORRECTED")}                                  # source_issues: execution_report_state_deficit_2022_07


@pytest.mark.cross_source
def test_every_stored_report_satisfies_the_identities():
    x = _load(PROCESSED)
    reports = {(c.split(".")[0], d) for c, d in x}
    assert len(reports) >= 200
    broken = set()
    for b, d in reports:
        lines = {}
        for (c, dd), v in x.items():
            if dd == d and c.startswith(b + "."):
                line, m = c[len(b) + 1:].rsplit(".", 1)
                lines.setdefault(line, {})[m] = v
        broken |= {(b, d, m) for m in ("APPROVED", "AMENDED", "CORRECTED", "EXECUTED") if mx.identities(lines, m)}
    assert broken == KNOWN_BREAKS, sorted(broken ^ KNOWN_BREAKS)


@pytest.mark.cross_source
def test_the_approved_budget_is_the_law_as_adopted():
    """APPROVED of the republican budget against the January value of BUDGET_LAW_PLAN (the law as adopted), every
    line the two share, every month of the year."""
    x, law = _load(PROCESSED), _load(DIMS / "budget_law_plan.csv")
    pairs = [(c, d, v, law[(c.rsplit(".", 1)[0], d[:4] + "-01-01")]) for (c, d), v in x.items()
             if c.endswith(".APPROVED") and (c.rsplit(".", 1)[0], d[:4] + "-01-01") in law]
    assert len(pairs) >= 1300
    assert [p for p in pairs if abs(p[2] - p[3]) > 1.0] == []


@pytest.mark.cross_source
def test_execution_equals_the_statistical_bulletin():
    """The state budget's execution against the scalar bulletin series; 2021-09 is where the bulletin breaks its
    own identity (source_issues: state_budget_identity_2021_09) and the report does not."""
    x = _load(PROCESSED)
    for name, line in (("state_budget_revenue_ytd", "REVENUE"), ("state_budget_expenditure_ytd", "EXPENDITURE"),
                       ("state_budget_deficit_ytd", "DEFICIT"), ("state_tax_revenue_ytd", "TAX"),
                       ("state_net_budget_lending_ytd", "NET_LENDING"), ("state_financial_assets_balance_ytd", "FIN_BALANCE")):
        with (REPO_ROOT / "data" / "processed" / "minfin" / f"{name}.csv").open(encoding="utf-8") as f:
            s = {r["date"][:7] + "-01": float(r["value"]) for r in csv.DictReader(f)}
        both = {d: (s[d], x[(f"STATE.{line}.EXECUTED", d)]) for d in s if (f"STATE.{line}.EXECUTED", d) in x}
        assert len(both) >= 95, name
        off = {d for d, (a, b) in both.items() if abs(a - b) > 1.0}
        assert off <= {"2021-09-01"}, (name, sorted(off))


@pytest.mark.cross_source
def test_the_corrected_budget_is_the_plan_the_bulletin_prints():
    """CORRECTED against BUDGET_PLAN_BY_EDITION on the totals; the functional groups differ in a dozen editions of
    2018-2020 (the bulletin and the report were cut on different days), the totals do not."""
    x, plan = _load(PROCESSED), _load(DIMS / "budget_plan_by_edition.csv")
    for line in ("REVENUE", "EXPENDITURE", "TAX"):
        pairs = {(b, d): (plan[(f"{b}.{line}", d)], x[(f"{b}.{line}.CORRECTED", d)]) for b in ("REP", "STATE")
                 for (c, d) in plan if c == f"{b}.{line}" and (f"{b}.{line}.CORRECTED", d) in x}
        assert len(pairs) >= 180, line
        off = {k for k, (a, b) in pairs.items() if abs(a - b) > 1.0}
        assert off <= {("STATE", "2019-11-01"), ("REP", "2019-03-01")}, (line, sorted(off))


def test_the_listing_is_asked_in_russian(monkeypatch):
    """The English listing lacks every report after «на 1 июня 2025»."""
    import requests
    seen = {}

    class Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return [{"id": 1}]

    def get(url, headers=None, params=None, timeout=None):
        seen.update(headers=headers, params=params)
        return Resp()

    monkeypatch.setattr(requests, "get", get)
    assert mx._listing("Отчет об исполнении республиканского бюджета на 1", 2) == [{"id": 1}]
    assert seen["headers"]["Accept-Language"] == "ru" and seen["params"]["page"] == "2" and seen["params"]["projects"] == "minfin"

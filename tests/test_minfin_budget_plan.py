"""BUDGET_PLAN_BY_EDITION (fetchers/minfin_budget_plan.py): the annual plan of the state and republican
budgets from «табл 2» of the Statistical Bulletin. Parser tests on built sheets laid out as the
bulletin (Kazakh label, state block, republican block, Russian label); a test on a bulletin kept in
data/raw; data tests on the processed file when it exists."""
import csv
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))
from fetchers import minfin, minfin_budget_plan as bp  # noqa: E402
from lib import validation  # noqa: E402

PROCESSED = REPO_ROOT / "data" / "processed" / "dims" / "budget_plan_by_edition.csv"
RAW_EDITION = REPO_ROOT / "data" / "raw" / "minfin" / "minfin_customs_duties_2026-05-31_2026-08-30.xlsx"

# (label, state plan, state execution, republican plan, republican execution)
ROWS = [
    ("I. ДОХОДЫ", 32000.0, 12800.0, 22000.0, 9240.0),
    ("  Налоговые поступления,\n в том числе:", 28000.0, 10900.0, 18000.0, 7200.0),
    ("  корпоративный подоходный налог", 7000.0, 2800.0, 5000.0, 1990.0),
    ("  Поступление трансфертов", 2700.0, 1400.0, 3600.0, 1870.0),
    ("II. ЗАТРАТЫ", 36000.0, 13900.0, 26000.0, 10700.0),
    ("   4. Образование", 6900.0, 2770.0, 800.0, 366.0),
    ("   15. Трансферты", None, None, 5100.0, 2240.0),
    ("III. ЧИСТОЕ БЮДЖЕТНОЕ КРЕДИТОВАНИЕ", 1075.0, 73.0, 858.0, 63.0),
    ("  Бюджетные кредиты", 1344.0, 218.0, 1104.5, 195.5),
    ("  Погашение бюджетных кредитов", 269.0, 145.0, 246.5, 132.5),
    ("IV. САЛЬДО ПО ОПЕРАЦИЯМ С ФИНАНСОВЫМИ АКТИВАМИ", 601.0, 369.0, 396.8, 215.3),
    ("  Приобретение финансовых активов", 601.0, 369.0, 396.8, 215.3),
    ("V. ДЕФИЦИТ (ПРОФИЦИТ) БЮДЖЕТА", -5676.0, -1542.0, -5254.8, -1738.3),
    ("VI. НЕНЕФТЯНОЙ ДЕФИЦИТ (ПРОФИЦИТ) БЮДЖЕТА", -9670.0, -3547.0, -9060.0, -3715.0),
]


def _block(plan, done, extra=()):
    if plan is None:
        return [*extra, None, None, None, None]
    return [*extra, plan, done, done / plan * 100, 105.0]


def table2(rows=ROWS, header=True, extra_state=(), wrong_pct=False):
    """«табл 2»: column 0 the Kazakh label, then the state and republican blocks (plan, execution,
    per cent of the plan, growth), then the Russian label. `extra_state` puts columns before the
    state plan (an older layout)."""
    w = 4 + len(extra_state)
    out = [["2-кесте"] + [None] * (w + 4) + ["Таблица - 2"]]
    if header:
        out += [["Атауы", "Мемлекеттік бюджет / Государственный бюджет"] + [None] * (w - 1)
                + ["Республикалық бюджет / Республиканский бюджет", None, None, None, "Наименование"],
                [None] + [None] * len(extra_state) + ["2026 жылға / на 2026 год с учётом корректировки", "исполнение", "%", "%",
                                                      "2026 жылға / на 2026 год с учётом корректировки", "исполнение", "%", "%", None]]
    out.append([str(i) for i in range(1, w + 7)])
    for label, sp, sd, rp, rd in rows:
        r = ["қаз"] + _block(sp, sd, extra_state) + _block(rp, rd) + [label]
        if wrong_pct and label.startswith("II."):
            r[1 + len(extra_state) + 2] += 3.0
        out.append(r)
    return out


def edition(t2=None, period="январь-май отчет 2026 г.", rep_revenue=9240.0, state_revenue=12800.0):
    return {"табл 2 ": t2 if t2 is not None else table2(),
            "табл 4": [[None, None, None, None, "КІРІСТЕР", state_revenue, "ДОХОДЫ"]],
            "табл 7": [["Атауы", "2025 г. отчет", period, "Наименование"]],
            "табл 8 (дох)": [[None, None, None, None, None, "КІРІСТЕР", rep_revenue, "ДОХОДЫ"]]}


def _values(records):
    return {r["item_code"]: r["value"] for r in records}


def test_plan_columns_of_both_budgets_and_the_edition_date():
    d, records, notes = bp.edition_records(edition())
    v = _values(records)
    assert d == "2026-05-01" and notes == []
    assert v["STATE.REVENUE"] == 32000.0 and v["REP.REVENUE"] == 22000.0
    assert v["REP.TRANSFERS"] == 3600.0 and v["REP.TAX"] == 18000.0 and v["REP.CIT"] == 5000.0
    assert v["REP.LOANS"] == 1104.5 and v["REP.LOAN_REPAYMENT"] == 246.5 and v["REP.NET_LENDING"] == 858.0
    assert v["REP.FIN_ACQUISITION"] == 396.8 and v["REP.FIN_BALANCE"] == 396.8
    assert v["REP.DEFICIT"] == -5254.8 and v["REP.NON_OIL_DEFICIT"] == -9060.0
    assert v["REP.EXP.04"] == 800.0 and v["REP.EXP.15"] == 5100.0 and "STATE.EXP.15" not in v     # not printed for the state budget
    assert all(r["region"] == "national" and r["item_name"] == bp.ITEM_NAMES[r["item_code"]] for r in records)


def test_the_plan_is_found_by_the_percentage_when_a_column_stands_before_it():
    """An older layout with, say, the approved plan before the adjusted one: the plan is the column the
    printed percentage refers to, and the edition says so."""
    d, records, notes = bp.edition_records(edition(table2(extra_state=(31000.0,))))
    v = _values(records)
    assert v["STATE.REVENUE"] == 32000.0 and v["REP.REVENUE"] == 22000.0
    assert any("STATE: the plan is column 2, not the block's first (1)" in n for n in notes)


def test_without_a_header_naming_the_budgets_the_blocks_come_from_the_percentages():
    d, records, notes = bp.edition_records(edition(table2(header=False)))
    v = _values(records)
    assert v["STATE.REVENUE"] == 32000.0 and v["REP.REVENUE"] == 22000.0 and v["REP.LOANS"] == 1104.5
    assert any("no header naming the two budgets" in n for n in notes)


def test_an_edition_whose_percentages_do_not_fit_is_refused():
    with pytest.raises(validation.StructuralChangeError, match="not found for \\['STATE'\\]"):
        bp.edition_records(edition(table2(wrong_pct=True)))
    d, records, notes = bp.edition_records(edition(table2(wrong_pct=True)), strict=False)       # archive mode: the other budget stays
    assert {r["item_code"].split(".")[0] for r in records} == {"REP"}
    assert any(n.startswith("STATE left out: 2026-05-01 edition") for n in notes)
    bad = table2(wrong_pct=True)
    for r in bad:
        if r[-1] == "II. ЗАТРАТЫ":
            r[7] += 5.0                                                                       # the republican percentage too
    with pytest.raises(validation.StructuralChangeError, match="not found for \\['STATE', 'REP'\\]"):
        bp.edition_records(edition(bad), strict=False)
    with pytest.raises(validation.StructuralChangeError, match="no «I. ДОХОДЫ» / «II. ЗАТРАТЫ» line"):
        bp.edition_records(edition(table2(rows=[r for r in ROWS if not r[0].startswith("II.")])))


def _with_groups(n=12, state_total=36000.0):
    """ROWS with the functional groups 1..n of the state budget adding up to `state_total`."""
    names = list(bp.EXP_GROUPS.values())
    share = state_total / n
    groups = [(f"   {g}. {names[g - 1].capitalize()}", share, share * 0.4, 100.0, 40.0) for g in range(1, n + 1)]
    return [r for r in ROWS if not r[0].strip()[0].isdigit()][:5] + groups + [r for r in ROWS if r[0].startswith(("III.", "IV.", "V.", "VI."))]


def test_a_misprinted_percentage_is_accepted_only_when_the_groups_add_up_to_the_plan():
    """The state budget of the 2014-10 edition: the percentage of «II. ЗАТРАТЫ» is misprinted."""
    d, records, notes = bp.edition_records(edition(table2(rows=_with_groups(), wrong_pct=True)))        # strict mode too
    v = _values(records)
    assert v["STATE.EXPENDITURE"] == 36000.0 and v["STATE.REVENUE"] == 32000.0 and v["STATE.EXP.04"] == 3000.0
    note = next(n for n in notes if n.startswith("2026-05-01 STATE: the printed percentage of «II. ЗАТРАТЫ»"))
    assert "12 functional groups add up to it" in note and "= 38.6" in note
    with pytest.raises(validation.StructuralChangeError, match=r"not found for \['STATE'\]"):         # groups do not add up
        bp.edition_records(edition(table2(rows=_with_groups(state_total=35000.0), wrong_pct=True)))
    with pytest.raises(validation.StructuralChangeError, match=r"not found for \['STATE'\]"):         # too few groups to tell
        bp.edition_records(edition(table2(rows=_with_groups(n=9), wrong_pct=True)))
    bad = table2(rows=_with_groups(), wrong_pct=True)
    for r in bad:
        if r[-1] == "I. ДОХОДЫ":
            r[3] += 3.0                                                                                # revenue does not fit either
    with pytest.raises(validation.StructuralChangeError, match=r"not found for \['STATE'\]"):
        bp.edition_records(edition(bad))


def test_lines_with_only_the_kazakh_label_are_read():
    """The 2021-10 and 2022-03 editions: the Russian cell of four lines is empty."""
    kazakh = {"индивидуальный подоходный налог": "жеке табыс салығы", "социальный налог": "әлеуметтік салық",
              "Приобретение финансовых активов": "Қаржылық активтерді сатып алу",
              "Поступления от продажи финансовых активов государства": "Мемлекеттің қаржы активтерін сатудан түсетін түсімдер"}
    rows = ROWS[:3] + [("  индивидуальный подоходный налог", 3000.0, 1200.0, None, None),
                       ("  социальный налог", 1500.0, 600.0, None, None)] + ROWS[3:12] + [
        ("  Поступления от продажи финансовых активов государства", 1.0, 0.5, None, None)] + ROWS[12:]
    t2 = table2(rows=rows)
    for r in t2:
        if isinstance(r[-1], str) and r[-1].strip() in kazakh:
            r[0], r[-1] = kazakh[r[-1].strip()], None
    d, records, notes = bp.edition_records(edition(t2))
    v = _values(records)
    assert (v["STATE.PIT"], v["STATE.SOCIAL_TAX"], v["STATE.FIN_ACQUISITION"], v["REP.FIN_ACQUISITION"], v["STATE.FIN_SALES"]) == (
        3000.0, 1500.0, 601.0, 396.8, 1.0)
    assert not any("not recognised" in n for n in notes)


def test_a_second_line_of_an_item_is_reported_not_read():
    rows = ROWS[:9] + [("  Бюджетные кредиты", 7.0, 3.0, 7.0, 3.0)] + ROWS[9:]
    d, records, notes = bp.edition_records(edition(table2(rows=rows)))
    assert _values(records)["STATE.LOANS"] == 1344.0
    assert any("a second line of LOANS, not read" in n for n in notes)


def test_a_second_acquisition_line_is_the_sales_line():
    """The 2021-10 edition: the Kazakh label of the acquisition, then «Приобретение финансовых
    активов» on the line of the sales; the republican acquisition is printed on that second line."""
    rows = ROWS[:10] + [("IV. САЛЬДО ПО ОПЕРАЦИЯМ С ФИНАНСОВЫМИ АКТИВАМИ", 601.0, 369.0, 396.8, 215.3),
                        ("  Қаржылық активтерді сатып алу", 611.0, 370.0, None, None),
                        ("  Приобретение финансовых активов", 10.0, 1.0, 396.8, 215.3)] + ROWS[12:]
    d, records, notes = bp.edition_records(edition(table2(rows=rows)))
    v = _values(records)
    assert (v["STATE.FIN_ACQUISITION"], v["STATE.FIN_SALES"], v["REP.FIN_ACQUISITION"]) == (611.0, 10.0, 396.8)
    assert "REP.FIN_SALES" not in v
    assert any("read as FIN_SALES" in n for n in notes)
    assert any(n.startswith("2026-05-01 REP: the numbers printed on FIN_SALES … FIN_SALES stand one row below") for n in notes)


PLAN = {"REVENUE": 32000.0, "EXPENDITURE": 36000.0, "NET_LENDING": 1075.0, "LOANS": 1344.0, "LOAN_REPAYMENT": 269.0,
        "FIN_BALANCE": 590.0, "FIN_ACQUISITION": 601.0, "FIN_SALES": 11.0, "DEFICIT": -5665.0, "NON_OIL_DEFICIT": -9670.0}


def _shifted(first, last, step, plan=PLAN):
    """PLAN with the numbers of TAIL[first..last] moved `step` rows (as the bulletin misprints them)."""
    vals = [plan.get(c) for c in bp.TAIL]
    new = list(vals)
    new[first:last + 1] = [None] * (last - first + 1)
    for k in range(first, last + 1):
        new[k + step] = vals[k]
    return {**{c: x for c, x in plan.items() if c not in bp.TAIL}, **{c: x for c, x in zip(bp.TAIL, new) if x is not None}}


def test_numbers_one_row_off_their_labels_are_put_back_by_the_identities():
    assert bp.identities(PLAN) == [] and bp.realigned(PLAN) == (PLAN, None)
    up = _shifted(1, 8, -1)                  # 2023-01 state budget: «15. Трансферты» carries the net lending … VI is empty
    assert up["EXP.15"] == 1075.0 and "NON_OIL_DEFICIT" not in up and bp.identities(up)
    fixed, how = bp.realigned(up)
    assert fixed == PLAN and "stand one row above their labels" in how and "EXP.15 … DEFICIT" in how
    part = _shifted(1, 3, -1)                # 2025-11: only the lending lines
    assert bp.realigned(part)[0] == PLAN
    rep = {**PLAN, "EXP.15": 5000.0, "EXPENDITURE": 36000.0}
    rep = {k: v for k, v in rep.items() if k != "FIN_SALES"} | {"FIN_BALANCE": 601.0, "DEFICIT": -5676.0}
    down = _shifted(0, 5, 1, rep)            # 2023-07 republican budget: the numbers stand one row below
    assert "EXP.15" not in down and down["NET_LENDING"] == 5000.0
    fixed, how = bp.realigned(down)
    assert fixed == rep and "stand one row below their labels" in how


def test_a_plan_no_shift_explains_is_left_as_printed_with_a_note():
    blank = {k: v for k, v in PLAN.items() if k != "FIN_ACQUISITION"}        # 2022-02: the acquisition is not printed
    fixed, how = bp.realigned(blank)
    assert fixed == blank and "FIN_BALANCE 590.0 != -11.0" in how and "left as printed" in how
    wrong = {**PLAN, "DEFICIT": -1.0}
    assert bp.realigned(wrong)[0] == wrong
    groups = {f"EXP.{g:02d}": 3000.0 for g in range(1, 13)}
    assert bp.identities({**PLAN, **groups}) == []
    assert bp.identities({**PLAN, **groups, "EXP.13": 5.0}) == ["EXPENDITURE 36000.0 != the sum of its groups 36005.0"]


def test_notes_on_a_revenue_mismatch_an_unknown_line_and_another_year():
    rows = ROWS + [("VII. ФИНАНСИРОВАНИЕ ДЕФИЦИТА", 5200.0, 1520.0, 4595.0, 1689.0)]
    d, records, notes = bp.edition_records(edition(table2(rows=rows), rep_revenue=9000.0))
    assert any("REP: execution of «I. ДОХОДЫ» 9240.0 in «табл 2», «ДОХОДЫ» 9000.0 in «табл 8 (дох)»" in n for n in notes)
    assert any("line not recognised: VII. ФИНАНСИРОВАНИЕ ДЕФИЦИТА" in n for n in notes)
    assert not any("STATE: execution" in n for n in notes)
    d, _, notes = bp.edition_records(edition(period="январь-февраль отчет 2027 г."))
    assert d == "2027-02-01" and any("headed 2026, the edition is of 2027" in n for n in notes)


def test_no_table_2_and_no_period():
    assert bp.edition_records({"табл 7": [["январь-май отчет 2026 г."]]}) == (None, [], [])
    with pytest.raises(validation.StructuralChangeError, match="no January-to-month header"):
        bp.edition_records({"табл 2": table2()})


def test_fetch_keeps_stored_editions_and_skips_a_bad_one_only_in_archive_mode(monkeypatch):
    good, bad = edition(), edition(table2(wrong_pct=True), period="январь-апрель отчет 2026 г.")
    books = {"a.xlsx": good, "b.xlsx": bad}

    class Book:
        def __init__(self, sheets):
            self.sheets, self.sheetnames = sheets, list(sheets)

    monkeypatch.setattr(bp.qf, "_documents", lambda: [{"id": 1, "full_text": [{"document": "a.xlsx"}]},
                                                       {"id": 2, "full_text": [{"document": "b.xlsx"}]}])
    monkeypatch.setattr(minfin, "_download", lambda path: path.encode())
    monkeypatch.setattr(minfin, "_open_workbook", lambda content, hint: ("sheets", Book(books[content.decode()])))
    monkeypatch.setattr(minfin, "_iter_rows", lambda kind, wb, name=None: iter(wb.sheets[name]))
    monkeypatch.setattr(bp.dims, "load_processed", lambda ds_id: [
        {"date": "2025-12-01", "region": "national", "item_code": "REP.REVENUE", "item_name": "x", "value": "21000.0"},
        {"date": "2026-05-01", "region": "national", "item_code": "REP.REVENUE", "item_name": "x", "value": "1.0"}])
    monkeypatch.setattr(minfin, "BULLETIN_ARCHIVE", True)
    records, manifest = bp.fetch({"id": "BUDGET_PLAN_BY_EDITION"})
    rev = {r["date"]: r["value"] for r in records if r["item_code"] == "REP.REVENUE"}
    assert rev == {"2025-12-01": 21000.0, "2026-04-01": 22000.0, "2026-05-01": 22000.0}      # stored kept, re-read replaced
    assert not any(r["item_code"].startswith("STATE.") and r["date"] == "2026-04-01" for r in records)
    assert any(w.startswith("2: STATE left out: 2026-04-01 edition") for w in manifest["warnings"])
    monkeypatch.setattr(minfin, "BULLETIN_ARCHIVE", False)
    with pytest.raises(validation.StructuralChangeError):
        bp.fetch({"id": "BUDGET_PLAN_BY_EDITION"})


@pytest.mark.skipif(not RAW_EDITION.exists(), reason="the January-May 2026 bulletin is not in data/raw")
def test_the_january_may_2026_bulletin():
    import openpyxl
    wb = openpyxl.load_workbook(RAW_EDITION, read_only=True, data_only=True)
    sheets = {n: [list(r) for r in wb[n].iter_rows(values_only=True)] for n in wb.sheetnames if minfin._sheet_key(n) in bp.WANTED}
    wb.close()
    d, records, notes = bp.edition_records(sheets)
    v = _values(records)
    assert d == "2026-05-01" and notes == []
    assert v["STATE.REVENUE"] == pytest.approx(32595213.944) and v["REP.REVENUE"] == pytest.approx(22889278.204)
    assert v["REP.TRANSFERS"] == pytest.approx(3649947.069)
    assert v["REP.LOANS"] == pytest.approx(1104500.0) and v["REP.FIN_ACQUISITION"] == pytest.approx(396775.845)
    assert len([k for k in v if k.startswith("REP.EXP.")]) == 15 and len([k for k in v if k.startswith("STATE.EXP.")]) == 14


@pytest.mark.cross_source   # data, not code: reported by the run, never blocks its commit (run 143 was lost to a blocking data test)
@pytest.mark.skipif(not PROCESSED.exists(), reason="BUDGET_PLAN_BY_EDITION not loaded yet")
def test_processed_plan_agrees_with_the_scalar_plan_series():
    """REP.REVENUE and STATE.REVENUE equal the scalar *_PLAN series (the same sheet read by a fixed
    column) on every common month."""
    with PROCESSED.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert rows and {r["region"] for r in rows} == {"national"}
    for item, scalar in (("REP.REVENUE", "republican_budget_revenue_plan"), ("STATE.REVENUE", "state_budget_revenue_plan")):
        plan = {r["date"][:7]: float(r["value"]) for r in rows if r["item_code"] == item}
        path = REPO_ROOT / "data" / "processed" / "minfin" / f"{scalar}.csv"
        with path.open(encoding="utf-8") as fh:
            old = {r["date"][:7]: float(r["value"]) for r in csv.DictReader(fh)}
        common = sorted(set(plan) & set(old))
        assert len(common) >= 10
        assert [m for m in common if abs(plan[m] - old[m]) > 0.01] == []


# Editions whose printed plan does not satisfy the identities and that no shift explains.
AS_PRINTED = {("2021-07-01", "REP"), ("2022-02-01", "STATE"), ("2022-02-01", "REP"), ("2022-03-01", "STATE"), ("2022-03-01", "REP")}


@pytest.mark.cross_source   # data, not code: reported by the run, never blocks its commit (run 143 was lost to a blocking data test)
@pytest.mark.skipif(not PROCESSED.exists(), reason="BUDGET_PLAN_BY_EDITION not loaded yet")
def test_processed_plan_satisfies_the_identities():
    plans: dict[tuple[str, str], dict[str, float]] = {}
    with PROCESSED.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            budget, code = r["item_code"].split(".", 1)
            plans.setdefault((r["date"], budget), {})[code] = float(r["value"])
    assert len(plans) >= 328 and ("2014-10-01", "STATE") in plans
    assert {k for k, v in plans.items() if bp.identities(v)} == AS_PRINTED
    assert plans[("2025-12-01", "STATE")]["NET_LENDING"] == pytest.approx(349337.4897)       # printed on «15. Трансферты»
    assert "EXP.15" not in plans[("2025-12-01", "STATE")]
    assert plans[("2022-03-01", "STATE")]["PIT"] == pytest.approx(1165738.3002)              # Kazakh label only


def test_the_may_2020_document_is_read_from_its_kazakh_attachment(monkeypatch):
    """Document 37703 («на 1 мая 2020 года») attaches the January-March workbook in Russian and English."""
    wrong = "/uploads/2025/8/18/94b1564fd8b012f2b831f167d21927e8_original.456105.xlsx"
    listing = [{"id": 37703, "title": "Statistical Bulletin as of May 1, 2020", "created_date": "2020-05-29",
                "full_text": [{"document": wrong, "name": "x"}]},
               {"id": 31137, "title": "Statistical Bulletin as of April 1, 2020", "created_date": "2020-05-05",
                "full_text": [{"document": wrong, "name": "y"}]}]
    monkeypatch.setattr(minfin, "_list_documents", lambda **p: listing)
    monkeypatch.setattr(minfin, "BULLETIN_ARCHIVE", False)
    docs = {d["id"]: d["full_text"][0] for d in minfin._bulletin_documents()}
    assert docs[37703] == {"document": minfin.CORRECT_ATTACHMENTS["37703"], "name": "x"}
    assert docs[31137]["document"] == wrong and listing[0]["full_text"][0]["document"] == wrong      # the listing itself is not edited


@pytest.mark.cross_source   # data, not code: reported by the run, never blocks its commit (run 143 was lost to a blocking data test)
@pytest.mark.skipif(not PROCESSED.exists(), reason="BUDGET_PLAN_BY_EDITION not loaded yet")
def test_january_april_2020_is_in_the_processed_plan():
    with PROCESSED.open(encoding="utf-8") as f:
        v = {r["item_code"]: float(r["value"]) for r in csv.DictReader(f) if r["date"] == "2020-04-01"}
    assert v["REP.REVENUE"] == pytest.approx(11721910.617) and v["REP.EXPENDITURE"] == pytest.approx(13827744.872)
    assert v["STATE.EXPENDITURE"] == pytest.approx(16913603.8321)

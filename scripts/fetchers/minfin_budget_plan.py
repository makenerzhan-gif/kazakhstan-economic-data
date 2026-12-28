"""The annual budget plan as every Statistical Bulletin edition prints it (added 2026-12-27).

Sheet «табл 2» of Minfin's monthly Statistical Bulletin, «Сравнительный анализ исполнения
государственного и республиканского бюджетов»: for the state budget (republican plus local) and
for the republican budget, each line's plan for the whole year «с учётом корректировки», its
execution for January-<month>, the execution in per cent of that plan and the growth against the
same period of the previous year. Read through fetchers/minfin, so the archive mode and the cache
of scripts/backfill_minfin_bulletins.py apply (as for fetchers/minfin_quasifiscal.py).

What is stored is the PLAN column only: the plan for the whole year as it stood in the edition
for January-<month>, dated the first day of that month (2026-05-01 = the edition for January-May
2026). It is not a flow and does not cumulate; within a year it moves when the budget is revised.
The bulletin prints no initially approved plan: the January edition is the closest to it. The
execution column serves the checks only -- execution itself is in STATE_BUDGET_*_YTD,
BUDGET_RECEIPTS_BY_CODE_YTD, BUDGET_EXPENDITURE_ECONOMIC_YTD and RB_QUASIFISCAL_YTD.

The scalar series STATE_BUDGET_*_PLAN and REPUBLICAN_BUDGET_*_PLAN (fetchers/minfin.fetch_budget_plan)
read four lines of the same sheet by a fixed column, from the editions the regular run sees
(2025-03 on). This dataset reads every line, finds the columns from the sheet itself and is the
one the bulletin backfill fills from the archive.

Items (million KZT), B in STATE, REP:
  B.REVENUE, B.TAX, B.CIT, B.PIT, B.SOCIAL_TAX, B.VAT, B.EXCISE, B.NONTAX, B.CAPITAL_SALES,
  B.SPECIAL, B.TRANSFERS            revenue and its lines;
  B.EXPENDITURE, B.EXP.01 … B.EXP.15  expenditure («затраты») and its functional groups;
  B.NET_LENDING, B.LOANS, B.LOAN_REPAYMENT            net budget lending, budget loans, repayments;
  B.FIN_BALANCE, B.FIN_ACQUISITION, B.FIN_SALES       balance on financial assets, their
                                                      acquisition and sale;
  B.DEFICIT, B.NON_OIL_DEFICIT      deficit (-) / surplus (+).
An item is absent in an edition that does not print its line; items that are zero in every
edition are dropped.

Checks, per edition:
  * hard (see the exception below): in each budget's block the plan, the execution and the percentage follow one another,
    and execution / plan * 100 equals the printed percentage on both «I. ДОХОДЫ» and «II. ЗАТРАТЫ»
    (0.11 points). This is what tells the plan column from its neighbours whatever the layout. A
    budget that fails is left out of its edition with a note in archive mode; the regular run stops;
  * the exception: a block whose header names the budget, where the percentage fits on
    «I. ДОХОДЫ» but not on «II. ЗАТРАТЫ», is read all the same when the plans of the functional
    groups add up to the plan of «II. ЗАТРАТЫ» (1 mln, at least 10 groups) -- the sheet confirms the
    plan, the misprint is in the percentage (the state budget of the 2014-10 edition: 78.0 %
    printed, 76.3 % computed). Noted per edition;
  * the identities of each budget's plan (identities()): expenditure = the sum of its functional
    groups, net lending = loans - repayments, balance on financial assets = acquisition - sales,
    deficit = revenue - expenditure - net lending - that balance (1 mln). In a dozen editions the
    numbers of the lines from «15. Трансферты» down stand one row off their labels in one budget's
    columns; realigned() puts them back when exactly one shift satisfies all the identities, and
    notes it. A plan no shift explains stays as printed with a note (2022-02 and 2022-03: the
    acquisition of financial assets is not printed; 2021-07: no republican deficit);
  * warning: the republican execution of «I. ДОХОДЫ» equals «ДОХОДЫ» of «табл 8 (дох)», the state
    one «ДОХОДЫ» of «табл 4», in the same edition (1 mln);
  * warning: a line of the sheet no pattern knows; a plan column headed with another year than
    the edition's; columns found by the percentages because no header names the two budgets.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fetchers import minfin, minfin_quasifiscal as qf  # noqa: E402
from lib import dims, validation  # noqa: E402

DATASET_ID = "BUDGET_PLAN_BY_EDITION"
TABLE2 = minfin._sheet_key("табл 2")
TABLE4 = minfin._sheet_key("табл 4")
TABLE8_REVENUE = minfin._sheet_key("табл 8 (дох)")
PERIOD_TABLES = {minfin._sheet_key(n) for n in ("табл 3", "табл 7", "табл 8 (дох)", "табл 8 (расх)", "табл 10")}
WANTED = PERIOD_TABLES | {TABLE2, TABLE4}
BUDGETS = {"STATE": ("государственный бюджет", "Государственный бюджет"),
           "REP": ("республиканский бюджет", "Республиканский бюджет")}
PCT_TOLERANCE = 0.11        # percentage points
CHECK_TOLERANCE = 1.0       # million KZT
MIN_GROUPS = 10             # functional groups needed to confirm a plan of «II. ЗАТРАТЫ» by their sum

_SEC = r"^[ivxіх]+\.?\s*"   # «I.», «II.» … in Latin or Cyrillic letters
# Four lines carry only their Kazakh label in the 2021-10 and 2022-03 editions (the Russian cell is
# empty), so those labels are patterns too. Kazakh letters are matched with their look-alikes
# (і/i, қ/к, ә/ə/а): the bulletins mix them.
LINES = [                   # (item, pattern on the normalised label, name); the first match wins
    ("REVENUE", _SEC + r"доходы", "доходы"),
    ("TAX", r"^налоговые поступления", "налоговые поступления"),
    ("CIT", r"^корпоративный подоходный налог", "корпоративный подоходный налог"),
    ("PIT", r"^(индивидуальный подоходный налог|жеке табыс салы[ғг]ы)", "индивидуальный подоходный налог"),
    ("SOCIAL_TAX", r"^(социальный налог|[әəа]леуметт[іi]к салы[қк])", "социальный налог"),
    ("VAT", r"^[нh]алог на добавленную стоимость", "налог на добавленную стоимость"),     # «hалог» in the 2025-12 and 2026-01 editions
    ("EXCISE", r"^акцизы", "акцизы"),
    ("NONTAX", r"^неналоговые поступления", "неналоговые поступления"),
    ("CAPITAL_SALES", r"^поступлени[ея] от продажи основного капитала", "поступления от продажи основного капитала"),
    ("SPECIAL", r"^специальные поступления", "специальные поступления"),
    ("TRANSFERS", r"^поступлени[ея] (официальных )?трансфертов", "поступления трансфертов"),
    ("EXPENDITURE", _SEC + r"затраты", "затраты"),
    ("NET_LENDING", _SEC + r"чистое бюджетное кредитование", "чистое бюджетное кредитование"),
    ("LOANS", r"^бюджетные кредиты", "бюджетные кредиты"),
    ("LOAN_REPAYMENT", r"^погашение бюджетных кредитов", "погашение бюджетных кредитов"),
    ("FIN_BALANCE", _SEC + r"сальдо по операциям с финансовыми активами", "сальдо по операциям с финансовыми активами"),
    ("FIN_ACQUISITION", r"^(приобретение финансовых активов|[қк]аржылы[қк] активтерд[іi] сатып алу)", "приобретение финансовых активов"),
    ("FIN_SALES", r"^(поступлени[ея] от продажи финансовых активов|мемлекетт[іi][ңн] [қк]аржы активтер[іi]н сатудан т[үу]сет[іi]н т[үу]с[іi]мдер)", "поступления от продажи финансовых активов государства"),
    ("NON_OIL_DEFICIT", _SEC + r"ненефтяной дефицит", "ненефтяной дефицит (профицит)"),
    ("DEFICIT", _SEC + r"дефицит", "дефицит (профицит)"),
]
TAIL = ["EXP.15", "NET_LENDING", "LOANS", "LOAN_REPAYMENT", "FIN_BALANCE", "FIN_ACQUISITION", "FIN_SALES", "DEFICIT", "NON_OIL_DEFICIT"]   # the order of the sheet
SECTIONS = {"REVENUE", "EXPENDITURE", "NET_LENDING", "FIN_BALANCE", "DEFICIT", "NON_OIL_DEFICIT"}
EXP_GROUPS = {
    1: "государственные услуги общего характера", 2: "оборона",
    3: "общественный порядок, безопасность, правовая, судебная, уголовно-исполнительная деятельность",
    4: "образование", 5: "здравоохранение", 6: "социальная помощь и социальное обеспечение",
    7: "жилищно-коммунальное хозяйство", 8: "культура, спорт, туризм и информационное пространство",
    9: "топливно-энергетический комплекс и недропользование",
    10: "сельское, водное, лесное, рыбное хозяйство, особо охраняемые природные территории, охрана окружающей среды и животного мира, земельные отношения",
    11: "промышленность, архитектурная, градостроительная и строительная деятельность",
    12: "транспорт и коммуникации", 13: "прочие", 14: "обслуживание долга", 15: "трансферты",
}
_GROUP_RE = re.compile(r"^(\d{1,2})\.\s*[а-я]")
_YEAR_RE = re.compile(r"\b(20\d{2})\b")


def _num(cell) -> float | None:
    """qf.num, with a cell of blanks only read as empty (qf.num raises on it)."""
    return None if isinstance(cell, str) and not cell.strip() else qf.num(cell)


def item_names() -> dict[str, str]:
    out = {}
    for b, (_, title) in BUDGETS.items():
        for code, _, name in LINES:
            out[f"{b}.{code}"] = f"{title}, план на год: {name}"
        for g, name in EXP_GROUPS.items():
            out[f"{b}.EXP.{g:02d}"] = f"{title}, план на год: затраты, {g}. {name}"
    return out


ITEM_NAMES = item_names()


# ---------------------------------------------------------------- the sheet

def edition_period(sheets: dict[str, list[list]]) -> tuple[int, int] | None:
    """The latest January-to-month header among the execution tables (3, 7, 8, 10): «табл 2» names
    its period in a form no reader knows, and one table's header can be stale."""
    cands = [p for name, rows in sheets.items() if minfin._sheet_key(name) in PERIOD_TABLES
             for row in rows[:15] for c in row or [] if (p := qf.period_of(c))]
    return max(cands) if cands else None


def table_lines(rows: list[list]) -> tuple[dict[str, list], list[str]]:
    """({item: row}, labels of data rows no pattern knows). A functional group («4. Образование»)
    counts only between «II. ЗАТРАТЫ» and the next section."""
    out: dict[str, list] = {}
    unknown: list[str] = []
    in_expenditure = False
    for r in rows:
        if not r:
            continue
        label = minfin._row_label(r)
        n = qf.norm(label)
        if not re.search(r"[а-яіқңғүұһәө]", n):
            continue                                         # the row of column numbers
        code = next((c for c, rx, _ in LINES if re.match(rx, n)), None)
        if code is None and in_expenditure and (m := _GROUP_RE.match(n)) and int(m.group(1)) in EXP_GROUPS:
            code = f"EXP.{int(m.group(1)):02d}"
        if code is None:
            if any(_num(c) is not None for c in r):
                unknown.append(" ".join(label.split())[:80])
            continue
        if code in SECTIONS:
            in_expenditure = code == "EXPENDITURE"
        if code == "FIN_ACQUISITION" and code in out and "FIN_SALES" not in out:
            # the 2021-10 edition: «Қаржылық активтерді сатып алу», then «Приобретение финансовых
            # активов» on the line of the sales -- the second label is the misprint
            unknown.append(f"{' '.join(label.split())[:60]} (a second line of FIN_ACQUISITION, read as FIN_SALES)")
            code = "FIN_SALES"
        if code in out:                                      # the first line wins; a second one with other numbers is reported
            if [_num(c) for c in r] != [_num(c) for c in out[code]]:
                unknown.append(f"{' '.join(label.split())[:60]} (a second line of {code}, not read)")
            continue
        out[code] = r
    return out, unknown


def budget_blocks(rows: list[list]) -> dict[str, int]:
    """{budget: the first column of its block}, from the header row that names both budgets."""
    for r in rows[:15]:
        found: dict[str, int] = {}
        for j, c in enumerate(r or []):
            n = qf.norm(c) if isinstance(c, str) else ""
            for b, (marker, _) in BUDGETS.items():
                if marker in n and b not in found and j not in found.values():
                    found[b] = j
        if len(found) == len(BUDGETS):
            return found
    return {}


def _pct_ok(row: list, c: int) -> bool:
    """Plan, execution and the percentage of the plan in columns c, c+1, c+2 of `row`."""
    if c < 0 or c + 2 >= len(row):
        return False
    plan, done, pct = (_num(row[c + k]) for k in range(3))
    if plan is None or done is None or pct is None or plan <= 0:
        return False
    return abs(done / plan * 100 - pct) <= PCT_TOLERANCE or abs(done / plan - pct) <= PCT_TOLERANCE / 100


def plan_column(lines: dict[str, list], start: int, end: int) -> int | None:
    """The first column of [start, end) from which plan, execution and percentage follow one
    another on both «I. ДОХОДЫ» and «II. ЗАТРАТЫ»."""
    rev, exp = lines.get("REVENUE"), lines.get("EXPENDITURE")
    if rev is None or exp is None:
        return None
    return next((c for c in range(start, end) if _pct_ok(rev, c) and _pct_ok(exp, c)), None)


def misprinted_percentage(lines: dict[str, list], c: int) -> str | None:
    """A note when column c is the plan although the printed percentage of «II. ЗАТРАТЫ» does not
    follow from it, else None. It is the plan when the percentage fits on «I. ДОХОДЫ» and the plans
    of the functional groups in the same column add up to the plan of «II. ЗАТРАТЫ» (1 mln): then
    the plan is confirmed by the sheet itself and the misprint is in the percentage (the state
    budget of the 2014-10 edition: 78.0 % printed, 76.3 % computed)."""
    rev, exp = lines["REVENUE"], lines["EXPENDITURE"]
    if not _pct_ok(rev, c) or c + 2 >= len(exp):
        return None
    plan, done, pct = (_num(exp[c + k]) for k in range(3))
    groups = [v for code, row in lines.items() if code.startswith("EXP.") and c < len(row) and (v := _num(row[c])) is not None]
    if plan is None or done is None or pct is None or plan <= 0 or len(groups) < MIN_GROUPS:
        return None
    if abs(sum(groups) - plan) > CHECK_TOLERANCE:
        return None
    shown = pct if pct > 1.5 else pct * 100
    return (f"the printed percentage of «II. ЗАТРАТЫ» {shown:.1f} does not follow from execution {done:.1f} / plan {plan:.1f} = "
            f"{done / plan * 100:.1f}; the plan is taken: the percentage fits on «I. ДОХОДЫ» and the plans of the "
            f"{len(groups)} functional groups add up to it")


def identities(v: dict[str, float]) -> list[str]:
    """The accounting identities of one budget's plan that do not hold (1 mln): expenditure = the
    sum of its functional groups (when at least 10 are printed); net lending = loans - repayments;
    balance on financial assets = acquisition - sales; deficit = revenue - expenditure - net
    lending - balance on financial assets. A total that is absent while its terms are printed fails."""
    out = []
    groups = [x for code, x in v.items() if code.startswith("EXP.")]
    if "EXPENDITURE" in v and len(groups) >= MIN_GROUPS and abs(sum(groups) - v["EXPENDITURE"]) > CHECK_TOLERANCE:
        out.append(f"EXPENDITURE {v['EXPENDITURE']:.1f} != the sum of its groups {sum(groups):.1f}")
    for total, plus, minus in (("NET_LENDING", ("LOANS",), ("LOAN_REPAYMENT",)),
                               ("FIN_BALANCE", ("FIN_ACQUISITION",), ("FIN_SALES",)),
                               ("DEFICIT", ("REVENUE",), ("EXPENDITURE", "NET_LENDING", "FIN_BALANCE"))):
        if total not in v:
            if total == "DEFICIT" or any(k in v for k in plus + minus):
                out.append(f"{total} absent")
            continue
        got = sum(v.get(k, 0.0) for k in plus) - sum(v.get(k, 0.0) for k in minus)
        if abs(got - v[total]) > CHECK_TOLERANCE:
            out.append(f"{total} {v[total]:.1f} != {got:.1f}")
    return out


def realigned(v: dict[str, float]) -> tuple[dict[str, float], str | None]:
    """(values, note). In a dozen editions (the state budget of 2021-07 … 2021-09, 2023-01 … 2023-06,
    2024-02, 2025-11, 2025-12; the republican one of 2023-07) the numbers of some lines from
    «15. Трансферты» down stand one row above or below their labels: a cell was left out of, or put
    into, one budget's columns. The identities show it and tell where. When they do not hold, every
    shift of a run of consecutive lines of TAIL by one row into an empty neighbour is tried; if
    exactly one result satisfies all the identities, it is taken and noted. Otherwise the values
    stay as printed and the failing identities are noted."""
    broken = identities(v)
    if not broken:
        return v, None
    vals = [v.get(code) for code in TAIL]
    found: dict[tuple, tuple[int, int, int]] = {}
    for a in range(len(TAIL)):
        for b in range(a, len(TAIL)):
            if any(x is None for x in vals[a:b + 1]):
                continue
            for step in (1, -1):                         # +1: the numbers stand one row above their labels
                empty = b + 1 if step == 1 else a - 1
                if not 0 <= empty < len(TAIL) or vals[empty] is not None:
                    continue
                new = list(vals)
                new[a:b + 1] = [None] * (b - a + 1)
                for k in range(a, b + 1):
                    new[k + step] = vals[k]
                cand = {**{c: x for c, x in v.items() if c not in TAIL}, **{c: x for c, x in zip(TAIL, new) if x is not None}}
                if not identities(cand):
                    found.setdefault(tuple(new), (a, b, step))
    if len(found) != 1:
        return v, f"the plan as printed breaks the identities ({'; '.join(broken)}); {len(found)} re-alignments fit, left as printed"
    new, (a, b, step) = next(iter(found.items()))
    out = {**{c: x for c, x in v.items() if c not in TAIL}, **{c: x for c, x in zip(TAIL, new) if x is not None}}
    return out, (f"the numbers printed on {TAIL[a]} … {TAIL[b]} stand one row {'above' if step == 1 else 'below'} their labels "
                 f"and are read as {TAIL[a + step]} … {TAIL[b + step]}: only so the identities hold (as printed: {'; '.join(broken)})")


def _label_col(row: list) -> int:
    return max((j for j, c in enumerate(row) if isinstance(c, str) and c.strip()), default=len(row))


def _header(rows: list[list], col: int) -> str:
    return " | ".join(" ".join(str(r[col]).replace("_x000D_", " ").split())[:70] for r in rows[:12]
                      if r and col < len(r) and isinstance(r[col], str) and r[col].strip())


def _total(rows: list[list] | None, label: str = "доходы") -> float | None:
    """The last number of the row labelled exactly `label` («ДОХОДЫ» of the receipts tables)."""
    for r in rows or []:
        if r and qf.norm(minfin._row_label(r)) == label:
            vals = [v for c in r if (v := _num(c)) is not None]
            return vals[-1] if vals else None
    return None


# ---------------------------------------------------------------- one edition

def edition_records(sheets: dict[str, list[list]], strict: bool = True) -> tuple[str | None, list[dict], list[str]]:
    """(date, records, notes) of one edition; (None, [], []) when it has no «табл 2». Raises
    StructuralChangeError when the plan column of a budget cannot be told by the percentages;
    with strict=False (archive mode) only when that is so for both budgets -- one failing budget
    is left out with a note."""
    name = next((n for n in sheets if minfin._sheet_key(n) == TABLE2), None)
    if name is None:
        return None, [], []
    rows = sheets[name]
    period = edition_period(sheets)
    if period is None:
        raise validation.StructuralChangeError("minfin_budget_plan: no January-to-month header in tables 3, 7, 8, 10")
    year, month = period
    d = f"{year}-{month:02d}-01"
    lines, unknown = table_lines(rows)
    if "REVENUE" not in lines or "EXPENDITURE" not in lines:
        raise validation.StructuralChangeError(
            f"minfin_budget_plan: {d} edition: no «I. ДОХОДЫ» / «II. ЗАТРАТЫ» line in «табл 2»; lines read: "
            f"{sorted(lines)}; not recognised: {unknown[:12]}")
    notes: list[str] = []
    end = _label_col(lines["REVENUE"])
    blocks = budget_blocks(rows)
    cols: dict[str, int | None] = {}
    if blocks:
        order = sorted(blocks, key=blocks.get)
        bounds = {order[0]: (blocks[order[0]], blocks[order[1]]), order[1]: (blocks[order[1]], end)}
        cols = {b: plan_column(lines, *bounds[b]) for b in BUDGETS}
        for b in BUDGETS:
            if cols[b] is None and (why := misprinted_percentage(lines, blocks[b])):
                cols[b] = blocks[b]
                notes.append(f"{d} {b}: {why}")
    else:
        notes.append(f"{d}: no header naming the two budgets; columns taken by the percentages, the first block as the state budget")
        cols["STATE"] = plan_column(lines, 0, end)
        cols["REP"] = plan_column(lines, cols["STATE"] + 3, end) if cols["STATE"] is not None else None
    missing = [b for b in BUDGETS if cols.get(b) is None]
    if missing:
        numbers = [round(v, 1) if (v := _num(c)) is not None else None for c in lines["REVENUE"][:end]]
        problem = (f"{d} edition: plan, execution and percentage not found for {missing} "
                   f"(blocks {blocks or 'not named'}); «I. ДОХОДЫ»: {numbers}; «II. ЗАТРАТЫ»: "
                   f"{[round(v, 1) if (v := _num(c)) is not None else None for c in lines['EXPENDITURE'][:end]]}")
        if strict or len(missing) == len(BUDGETS):
            raise validation.StructuralChangeError(f"minfin_budget_plan: {problem}")
        notes.append(f"{missing[0]} left out: {problem}")
        cols = {b: c for b, c in cols.items() if c is not None}

    records: list[dict] = []
    for b, col in cols.items():
        if blocks and col != blocks[b]:
            notes.append(f"{d} {b}: the plan is column {col}, not the block's first ({blocks[b]}): "
                         f"{' || '.join(_header(rows, j) for j in range(blocks[b], col + 1))}")
        headed = _YEAR_RE.findall(_header(rows, col))
        if headed and str(year) not in headed:
            notes.append(f"{d} {b}: the plan column is headed {', '.join(sorted(set(headed)))}, the edition is of {year}")
        v = {code: x for code, row in lines.items() if col < len(row) and (x := _num(row[col])) is not None}
        v, how = realigned(v)
        if how:
            notes.append(f"{d} {b}: {how}")
        records += [{"date": d, "region": dims.NATIONAL, "item_code": f"{b}.{code}",
                     "item_name": ITEM_NAMES[f"{b}.{code}"], "value": x} for code, x in v.items()]
    for b, key, table in (("REP", TABLE8_REVENUE, "табл 8 (дох)"), ("STATE", TABLE4, "табл 4")):
        if b not in cols:
            continue
        other = _total(next((r for n, r in sheets.items() if minfin._sheet_key(n) == key), None))
        done = _num(lines["REVENUE"][cols[b] + 1])
        if other is not None and done is not None and abs(other - done) > CHECK_TOLERANCE:
            notes.append(f"{d} {b}: execution of «I. ДОХОДЫ» {done:.1f} in «табл 2», «ДОХОДЫ» {other:.1f} in «{table}»")
    notes += [f"{d}: line not recognised: {u}" for u in unknown]
    return d, records, notes


# ---------------------------------------------------------------- fetch

def fetch(ds: dict) -> tuple[list[dict], dict]:
    docs = qf._documents()
    if not docs:
        raise validation.StructuralChangeError("minfin_budget_plan: no Statistical Bulletin in the listing")
    got: dict[str, list[dict]] = {}
    warnings: list[str] = []
    for doc in docs:                          # newest first: an edition already read wins
        path = doc["full_text"][0]["document"]
        kind, wb = minfin._open_workbook(minfin._download(path), path)
        names = wb.sheet_names() if kind == "xlrd" else wb.sheetnames
        wanted = [n for n in names if minfin._sheet_key(n) in WANTED]
        if not any(minfin._sheet_key(n) == TABLE2 for n in wanted):
            warnings.append(f"{doc.get('id')}: no «табл 2»")
            continue
        sheets = {n: list(minfin._iter_rows(kind, wb, n)) for n in wanted}
        try:
            d, records, notes = edition_records(sheets, strict=not minfin.BULLETIN_ARCHIVE)
        except validation.StructuralChangeError as exc:
            if not minfin.BULLETIN_ARCHIVE:
                raise
            warnings.append(f"{doc.get('id')}: skipped: {exc}")
            continue
        if d and d not in got:
            got[d] = records
            warnings += [f"{doc.get('id')}: {n}" for n in notes]
    if not got:
        raise validation.StructuralChangeError("minfin_budget_plan: no «табл 2» read from any bulletin")
    stored = [{**r, "value": float(r["value"])} for r in dims.load_processed(ds.get("id", DATASET_ID)) if r["date"] not in got]
    records = qf.drop_zero_series([r for recs in got.values() for r in recs] + stored)
    from fetchers import minfin_classification      # its EDITION_NOTES is what the backfill report prints in full
    minfin_classification.EDITION_NOTES[ds.get("id", DATASET_ID)] = warnings
    return sorted(records, key=lambda r: (r["item_code"], r["date"])), {
        "frequency": "monthly", "source_url": minfin.LISTING_URL, "dataset_id": "Statistical Bulletin table 2",
        "note": ds.get("note", ""), "warnings": warnings}

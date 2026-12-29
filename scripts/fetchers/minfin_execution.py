"""The Treasury's monthly reports on the execution of the republican and state budgets (added 2026-12-29).

«Отчет об исполнении республиканского бюджета на 1 <месяц> <год>» and «Отчет об исполнении
государственного бюджета на 1 <месяц> <год>», posted by Minfin on gov.kz every month from
«на 1 января 2018» (republican) and «на 1 февраля 2018» (state): one sheet, thousand tenge, each line of the budget's structure with

    APPROVED     «Утвержденный бюджет на отчетный финансовый год»: the budget as approved
                 (the law for the republican budget, the law plus the maslikhats' decisions for
                 the state one);
    AMENDED      «Уточненный бюджет»: after amendments to the law / decisions;
    CORRECTED    «Скорректированный бюджет»: after the Government's and akimats' corrections --
                 the plan the Statistical Bulletin prints «с учётом корректировки»;
    PERIOD_PLAN  «Сводный план поступлений и финансирования по платежам»: the plan for
                 January-<month>;
    EXECUTED     «Исполнение поступлений бюджета и (или) оплаченных обязательств»: execution for
                 January-<month>.

This is the only source that prints the three annual plans side by side, so the amendment and the
correction of the budget can be told apart month by month (BUDGET_PLAN_BY_EDITION holds the
corrected plan only, BUDGET_LAW_PLAN the law only and not by functional group).

A report «на 1 июня 2026» covers January-May 2026 and is dated 2026-05-01; «на 1 января 2027»
covers the whole of 2026 and is dated 2026-12-01. The three annual plans are the plan for the WHOLE
YEAR as it stood in the report (not a flow); PERIOD_PLAN and EXECUTED cumulate from January.

Items, B in REP, STATE, M one of the five measures -- item code B.<LINE>.M, where B.<LINE> is the
code of BUDGET_PLAN_BY_EDITION and BUDGET_LAW_PLAN:
  REVENUE, TAX, NONTAX, CAPITAL_SALES, SPECIAL (from 2026), TRANSFERS;
  EXPENDITURE, EXP.01 … EXP.15;
  NET_LENDING, LOANS, LOAN_REPAYMENT; FIN_BALANCE, FIN_ACQUISITION, FIN_SALES;
  DEFICIT, NON_OIL_DEFICIT; FINANCING, BORROWING, DEBT_REPAYMENT, BALANCES_USED.

The columns are found by the row that numbers them (1 … 12): 2 is the name, 3-5 the three annual
plans, 6 the period plan, 10 the execution. Lines are found by their capital-letter headings,
Russian or Kazakh (the document «на 1 июля 2020» of the republican budget attaches the Kazakh sheet); the
functional groups are the rows under «II. ЗАТРАТЫ» that carry a group code and nothing below it
(the reports of 2023 on go down to programmes; those rows are not read).

Checks, per report and measure (identities(), 1 million): revenue = the sum of its kinds,
expenditure = the sum of the functional groups, net lending = loans - repayments, balance on
financial assets = acquisition - sales, deficit = revenue - expenditure - net lending - that
balance, financing = -deficit, financing = borrowing - repayment + balances used. A report that
breaks one is stored as printed, with a note.

A regular run asks the listing by title (in Russian: _listing), and downloads a report only if its month is not stored
yet or it is one of the RECHECK newest of its budget (a report is sometimes replaced).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fetchers import minfin, minfin_quasifiscal as qf  # noqa: E402
from lib import dims, validation  # noqa: E402

DATASET_ID = "BUDGET_EXECUTION_REPORT_YTD"
BUDGETS = {"REP": "республиканского", "STATE": "государственного"}
TITLES = {b: f"Отчет об исполнении {w} бюджета на 1" for b, w in BUDGETS.items()}
MEASURES = {"APPROVED": ("3", "утверждённый бюджет на год"), "AMENDED": ("4", "уточнённый бюджет на год"),
            "CORRECTED": ("5", "скорректированный бюджет на год"),
            "PERIOD_PLAN": ("6", "план поступлений и финансирования по платежам на период с начала года"),
            "EXECUTED": ("10", "исполнение с начала года")}
ANNUAL = ("APPROVED", "AMENDED", "CORRECTED")
RECHECK = 3                 # newest reports of each budget read again every run
CHECK_TOLERANCE = 1.0       # million KZT
MONTHS = {"января": 1, "февраля": 2, "марта": 3, "апреля": 4, "мая": 5, "июня": 6, "июля": 7, "августа": 8,
          "сентября": 9, "октября": 10, "ноября": 11, "декабря": 12}
_AS_OF = re.compile(r"на\s+1\s+([а-яё]+)\s+(\d{4})", re.IGNORECASE)
_SEC = r"^[ivxіхи]+\.\s*"

HEADINGS = [                # (line, pattern on the normalised heading, Russian or Kazakh, name); the first match wins
    ("REVENUE", _SEC + r"(?:доходы|кирис)", "Доходы"),
    ("TAX", r"^(?:налоговые поступления|салыктык тусимдер)", "Налоговые поступления"),
    ("NONTAX", r"^(?:неналоговые поступления|салыктык емес тусимдер)", "Неналоговые поступления"),
    ("CAPITAL_SALES", r"^(?:поступления от продажи основного капитала|негизги капиталды сатудан)", "Поступления от продажи основного капитала"),
    ("SPECIAL", r"^специальные поступления", "Специальные поступления"),
    ("TRANSFERS", r"^(?:поступления трансфертов|трансферттердин тусимдери)", "Поступления трансфертов"),
    ("EXPENDITURE", _SEC + r"(?:затраты|шыгындар)", "Затраты"),
    ("NET_LENDING", _SEC + r"(?:чистое бюджетное кредитование|таза бюджеттик кредит)", "Чистое бюджетное кредитование"),
    ("LOANS", r"^(?:бюджетные кредиты|бюджеттик кредиттер$)", "Бюджетные кредиты"),
    ("LOAN_REPAYMENT", r"^(?:погашение бюджетных кредитов|бюджеттик кредиттерди отеу)", "Погашение бюджетных кредитов"),
    ("FIN_BALANCE", _SEC + r"(?:сальдо по операциям с финансовыми активами|каржылык активтермен)", "Сальдо по операциям с финансовыми активами"),
    ("FIN_ACQUISITION", r"^(?:приобретение финансовых активов|каржылык активтерди сатып алу)", "Приобретение финансовых активов"),
    ("FIN_SALES", r"^(?:поступления от продажи финансовых активов|мемлекеттин каржы активтерин сатудан)", "Поступления от продажи финансовых активов государства"),
    ("NON_OIL_DEFICIT", _SEC + r"(?:ненефтяной дефицит|мунайга катысты емес)", "Ненефтяной дефицит (профицит) бюджета"),
    ("DEFICIT", _SEC + r"(?:дефицит|бюджеттин тапшылыгы(?!н))", "Дефицит (профицит) бюджета"),
    ("FINANCING", _SEC + r"(?:финансирование дефицита|бюджеттин тапшылыгын каржыландыру)", "Финансирование дефицита (использование профицита) бюджета"),
    ("BORROWING", r"^(?:поступлени[ея] займов|карыздар тусими)", "Поступление займов"),
    ("DEBT_REPAYMENT", r"^(?:погашение займов|карыздарды отеу)", "Погашение займов"),
    ("BALANCES_USED", r"^(?:используемые остатки бюджетных средств|бюджет каражат\w* колданылатын калдыктары)", "Используемые остатки бюджетных средств"),
]
EXP_GROUPS = {
    1: "Государственные услуги общего характера", 2: "Оборона", 3: "Общественный порядок, безопасность, правовая, судебная, уголовно-исполнительная деятельность",
    4: "Образование", 5: "Здравоохранение", 6: "Социальная помощь и социальное обеспечение", 7: "Жилищно-коммунальное хозяйство",
    8: "Культура, спорт, туризм и информационное пространство", 9: "Топливно-энергетический комплекс и недропользование",
    10: "Сельское, водное, лесное, рыбное хозяйство, особо охраняемые природные территории, охрана окружающей среды и животного мира, земельные отношения",
    11: "Промышленность, архитектурная, градостроительная и строительная деятельность", 12: "Транспорт и коммуникации", 13: "Прочие",
    14: "Обслуживание долга", 15: "Трансферты",
}
LINE_NAMES = {**{k: n for k, _, n in HEADINGS}, **{f"EXP.{g:02d}": f"Затраты: {n}" for g, n in EXP_GROUPS.items()}}
REVENUE_KINDS = ("TAX", "NONTAX", "CAPITAL_SALES", "SPECIAL", "TRANSFERS")


def as_of(text: str) -> str | None:
    """«… на 1 июня 2026 года» -> '2026-05-01', the last month the report covers."""
    m = _AS_OF.search(text or "")
    if not m or m.group(1).lower() not in MONTHS:
        return None
    month, year = MONTHS[m.group(1).lower()] - 1, int(m.group(2))
    if month == 0:
        month, year = 12, year - 1
    return f"{year}-{month:02d}-01"


def budget_of(text: str) -> str | None:
    low = (text or "").lower()
    return next((b for b, w in BUDGETS.items() if w in low), None)


def _text(cell) -> str:
    return str(cell).strip() if cell is not None else ""


def columns(rows: list[list]) -> tuple[int, int, dict[str, int]]:
    """(index of the numbering row, name column, {measure: column}) by the row that numbers the columns."""
    for i, row in enumerate(rows[:30]):
        cells = {str(int(float(_text(c)))): j for j, c in enumerate(row) if re.fullmatch(r"\d{1,2}(\.0)?", _text(c))}
        if {"1", "2", "3", "4", "5", "6", "10"} <= set(cells) and len(cells) >= 10:
            return i, cells["2"], {m: cells[n] for m, (n, _) in MEASURES.items()}
    raise validation.StructuralChangeError("minfin_execution: no row numbering the columns 1 … 12")


def report_lines(rows: list[list]) -> tuple[dict[str, dict[str, float]], list[str]]:
    """{line: {measure: million KZT}} of one report, and the capital-letter headings no pattern knows."""
    start, name_col, cols = columns(rows)
    lines: dict[str, dict[str, float]] = {}
    unknown: list[str] = []
    section = None
    for row in rows[start + 1:]:
        label = _text(row[name_col]) if len(row) > name_col else ""
        if not label:
            continue
        codes = [_text(c) for c in row[:name_col]]
        values = {m: v / 1000.0 for m, c in cols.items() if c < len(row) and (v := qf.num(row[c])) is not None}
        norm = dims.normalise_label(label)
        line = next((k for k, rx, _ in HEADINGS if re.search(rx, norm)), None) if label == label.upper() else None
        if line or not any(codes):                        # a heading; two reports of 2022 repeat the code on it
            if label != label.upper():
                continue                                  # «Справочно: остатки …» and the like
            if line is None:
                unknown.append(label)
                continue
            section = line
            if values and line not in lines:
                lines[line] = values
        elif section == "EXPENDITURE" and codes[0] and not any(codes[1:]) and re.fullmatch(r"\d{1,2}(\.0)?", codes[0]):
            group = int(float(codes[0]))
            if group in EXP_GROUPS and values:
                lines.setdefault(f"EXP.{group:02d}", values)
    return lines, unknown


def identities(lines: dict[str, dict[str, float]], measure: str) -> list[str]:
    """The identities the numbers of one measure break (empty: all that can be checked hold)."""
    v = {k: m[measure] for k, m in lines.items() if measure in m}
    out = []

    def check(name: str, left: str, right: float | None):
        if left in v and right is not None and abs(v[left] - right) > CHECK_TOLERANCE:
            out.append(f"{name}: {v[left]:.1f} against {right:.1f}")

    def total(keys, need):
        return sum(v.get(k, 0.0) for k in keys) if all(k in v for k in need) else None

    groups = [k for k in v if k.startswith("EXP.")]
    check("revenue = its kinds", "REVENUE", total(REVENUE_KINDS, ("TAX",)))
    check("expenditure = functional groups", "EXPENDITURE", sum(v[k] for k in groups) if len(groups) >= 10 else None)
    if "LOANS" in v:
        check("net lending = loans - repayments", "NET_LENDING", v["LOANS"] - v.get("LOAN_REPAYMENT", 0.0))
    if "FIN_ACQUISITION" in v or "FIN_SALES" in v:
        check("financial balance = acquisition - sales", "FIN_BALANCE", v.get("FIN_ACQUISITION", 0.0) - v.get("FIN_SALES", 0.0))
    if all(k in v for k in ("REVENUE", "EXPENDITURE")):
        check("deficit = revenue - expenditure - net lending - financial balance", "DEFICIT",
              v["REVENUE"] - v["EXPENDITURE"] - v.get("NET_LENDING", 0.0) - v.get("FIN_BALANCE", 0.0))
    if "DEFICIT" in v:
        check("financing = -deficit", "FINANCING", -v["DEFICIT"])
    if "BORROWING" in v and "BALANCES_USED" in v:
        check("financing = borrowing - repayment + balances used", "FINANCING",
              v["BORROWING"] - v.get("DEBT_REPAYMENT", 0.0) + v["BALANCES_USED"])
    return out


def report_records(rows: list[list], title: str = "") -> tuple[str, str, list[dict], list[str]]:
    """(budget, date, records, notes) of one report; the budget and the month come from the sheet's
    own heading, and from the document's title when the sheet does not say."""
    head = " ".join(_text(c) for row in rows[:6] for c in row if c is not None)
    budget, d = budget_of(head) or budget_of(title), as_of(head) or as_of(title)
    if not budget or not d:
        raise validation.StructuralChangeError(f"minfin_execution: budget or month not found in «{head[:120]}» / «{title}»")
    lines, unknown = report_lines(rows)
    missing = [k for k in ("REVENUE", "EXPENDITURE", "DEFICIT") if "EXECUTED" not in lines.get(k, {})]
    if missing:
        raise validation.StructuralChangeError(f"minfin_execution: {budget} {d}: no execution on {missing}")
    notes = [f"{budget} {d} {m}: {why}" for m in MEASURES for why in identities(lines, m)]
    notes += [f"{budget} {d}: heading not recognised: {u}" for u in unknown]
    if (t := as_of(title)) and t != d:
        notes.append(f"{budget} {d}: the document's title says {t}")
    records = [{"date": d, "region": dims.NATIONAL, "item_code": f"{budget}.{line}.{m}",
                "item_name": f"{'Республиканский' if budget == 'REP' else 'Государственный'} бюджет: {LINE_NAMES[line]} — {MEASURES[m][1]}",
                "value": round(value, 4)}
               for line, by_measure in lines.items() for m, value in by_measure.items()]
    return budget, d, records, notes


# ---------------------------------------------------------------- fetch

def _listing(title: str, page: int) -> list[dict]:
    """One page of the title search, in Russian. Without Accept-Language gov.kz answers with the English version
    of the listing, which on 2026-12-29 held 83 of the 107 reports of the republican budget and none after
    «на 1 июня 2025» (the Kazakh one held 7)."""
    import requests
    resp = requests.get(minfin.LISTING_URL, headers={**minfin.HEADERS, "Accept-Language": "ru"}, timeout=40,
                        params={"sort-by": "created_date:DESC", "page": str(page), "size": "100", "title": title, "projects": "minfin"})
    resp.raise_for_status()
    body = resp.json()
    return body if isinstance(body, list) else []


def documents() -> tuple[dict[str, list[dict]], list[str]]:
    """({budget: its reports, newest first}, notes): one document per month (the newest posted wins); a report
    whose attachment is not a workbook is left out with a note."""
    out: dict[str, list[dict]] = {}
    notes: list[str] = []
    for b, title in TITLES.items():
        found: dict[str, dict] = {}
        odd: list[str] = []
        for page in range(1, 6):
            batch = _listing(title, page)
            for doc in sorted(batch, key=lambda x: x.get("created_date") or "", reverse=True):
                d = as_of(doc.get("title") or "")
                path = str((doc.get("full_text") or [{}])[0].get("document", ""))
                if not d or budget_of(doc.get("title") or "") != b:
                    continue
                if not path.lower().endswith((".xlsx", ".xls")):
                    odd.append(f"{doc.get('id')} ({doc.get('title')}): the attachment is not a workbook: {path or 'none'}")
                else:
                    if d not in found or (doc.get("created_date") or "") > (found[d].get("created_date") or ""):
                        found[d] = doc
            if len(batch) < 100:
                break
        out[b] = [found[d] for d in sorted(found, reverse=True)]
        notes += [n for n in odd if as_of(n) not in found]           # unless another document of the month has the workbook
    return out, notes


def fetch(ds: dict) -> tuple[list[dict], dict]:
    dataset_id = ds.get("id", DATASET_ID)
    stored = [{**r, "value": float(r["value"])} for r in dims.load_processed(dataset_id)]
    have = {(r["item_code"].split(".")[0], r["date"]) for r in stored}
    listed, left_out = documents()
    if not any(listed.values()):
        raise validation.StructuralChangeError("minfin_execution: no execution report in the listing")
    got: dict[tuple[str, str], list[dict]] = {}
    warnings: list[str] = [f"{b}: no report in the listing" for b, docs in listed.items() if not docs] + left_out
    read: list[str] = []
    for b, docs in listed.items():
        for n, doc in enumerate(docs):
            if n >= RECHECK and (b, as_of(doc["title"])) in have:
                continue
            path = doc["full_text"][0]["document"]
            try:
                kind, wb = minfin._open_workbook(minfin._download(path), path)
                budget, d, records, notes = report_records(list(minfin._iter_rows(kind, wb)), doc.get("title") or "")
            except Exception as exc:  # noqa: BLE001 -- one unreadable report must not cost the others
                if n == 0:
                    raise
                warnings.append(f"{doc.get('id')} ({doc.get('title')}): skipped: {type(exc).__name__}: {exc}")
                continue
            if budget != b:
                warnings.append(f"{doc.get('id')}: titled {b}, the sheet says {budget}; skipped")
                continue
            got.setdefault((budget, d), records)
            read.append(f"{budget} {d}")
            warnings += [f"{doc.get('id')}: {note}" for note in notes]
    from fetchers import minfin_classification      # its EDITION_NOTES is what the backfill report prints in full
    minfin_classification.EDITION_NOTES[dataset_id] = (
        [f"{b}: {len(docs)} reports listed, {as_of(docs[-1]['title'])} … {as_of(docs[0]['title'])}" for b, docs in listed.items() if docs]
        + [f"read this run: {', '.join(sorted(read)) or 'none'}"] + warnings)
    records = [r for recs in got.values() for r in recs]
    records += [r for r in stored if (r["item_code"].split(".")[0], r["date"]) not in got]
    return sorted(qf.drop_zero_series(records), key=lambda r: (r["item_code"], r["date"])), {
        "frequency": "monthly", "source_url": minfin.LISTING_URL, "dataset_id": "Treasury execution reports",
        "note": ds.get("note", ""), "warnings": warnings}

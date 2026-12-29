"""The republican budget as the budget law states it, in every version of the law (added 2026-12-28).

Article 1 of each «О республиканском бюджете на Y – Y+2 годы» law gives the first year's budget in
thousand tenge: revenue and its four (from 2026 five) kinds, expenditure, net budget lending with
loans and repayments, the balance on financial assets with acquisitions and sales, the deficit and,
from the 2018 law's April 2018 version, the non-oil deficit (both also in per cent of GDP), and the
financing of the deficit. old.adilet.zan.kz keeps every version of a law: the page «История
изменений» lists them by the date of the change, each earlier one under /rus/archive/docs/<id>/<date>
and the latest under /rus/docs/<id>. (The new adilet.zan.kz is a SPA whose API needs a key.)

What is stored: for each month of each budget year, the version of that year's law in force at the
end of the month, in million tenge -- the law as adopted (dated in November-December of the
previous year) stands from January, a change dated within a month stands from that month; months after the
current one are not written, so a law adopted for the next year appears in January. The
January value is therefore the initially approved budget, which Minfin's Statistical Bulletin does
not print (BUDGET_PLAN_BY_EDITION carries the plan «с учётом корректировки»). Item codes are those
of BUDGET_PLAN_BY_EDITION's republican budget (REP.REVENUE …), so the two join on date and item.
REP.LAW_VERSION is the ordinal of the version in force (1 = as adopted).

Not in the law's Article 1, hence not here: the plan by functional group (annex 1), and changes
made without amending the law -- the «уточнённый бюджет» of April 2020 was set by a decree of the
President, and the Government's corrections («корректировка») move the plan between laws; those are
in the bulletin's column only. A version dated after its budget year is ignored.

Checks, per version (1 million tenge): revenue = the sum of its kinds; net lending = loans -
repayments; balance on financial assets = acquisitions - sales; deficit = revenue - expenditure -
net lending - that balance; financing = -deficit. A deficit printed without its minus sign (the
version of 2013-06-24) is given the sign the identity and the financing show. A version that fails, or lacks revenue,
expenditure or the deficit, stops the dataset (the stored data is kept).
"""
from __future__ import annotations

import calendar
import html
import json
import re
import sys
import time
from datetime import date, datetime
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib import dims, raw_store, validation  # noqa: E402

DATASET_ID = "BUDGET_LAW_PLAN"
BASE = "https://old.adilet.zan.kz"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; KZEconDataPipeline/1.0; +https://github.com/)"}
# budget year -> the law's id on adilet (each title checked on its page, 2026-12-28)
LAWS = {2013: "Z1200000054", 2014: "Z1300000148", 2015: "Z1400000259", 2016: "Z1500000426", 2017: "Z1600000025",
        2018: "Z1700000113", 2019: "Z1800000197", 2020: "Z1900000276", 2021: "Z2000000379", 2022: "Z2100000077",
        2023: "Z2200000163", 2024: "Z2300000043", 2025: "Z2400000141", 2026: "Z2500000239",
        # 30 November 2026, № 14-І: the numbering of laws restarted in autumn 2026 (the last law of the previous
        # convocation is № 352-VIII of 23 July 2026), so the id is not the next after the 2026 law's
        2027: "Z2600000014"}
TOLERANCE = 1.0          # million KZT

_DASH = r"\s*[–—-]?\s*"
_NUM = r"([-–—−]?\s?\d[\d ]*(?:,\d+)?)\s*тысяч[аи]?\s+те[нң]ге"      # «теңге» in the Russian text of the 2027 law
# (item, pattern before the number, name); patterns are tried on the article's normalised text
ITEMS = [
    ("REVENUE", r"1\)\s*доходы", "доходы"),
    ("TAX", r"налоговым поступлениям", "налоговые поступления"),
    ("NONTAX", r"неналоговым поступлениям", "неналоговые поступления"),
    ("CAPITAL_SALES", r"поступлениям от продажи основного капитала", "поступления от продажи основного капитала"),
    ("SPECIAL", r"специальным поступлениям", "специальные поступления"),
    ("TRANSFERS", r"поступлениям трансфертов", "поступления трансфертов"),
    ("EXPENDITURE", r"2\)\s*затраты", "затраты"),
    ("NET_LENDING", r"3\)\s*чистое бюджетное кредитование", "чистое бюджетное кредитование"),
    ("LOANS", r"(?<!погашение )бюджетные кредиты", "бюджетные кредиты"),
    ("LOAN_REPAYMENT", r"погашение бюджетных кредитов", "погашение бюджетных кредитов"),
    ("FIN_BALANCE", r"4\)\s*сальдо по операциям с финансовыми активами", "сальдо по операциям с финансовыми активами"),
    ("FIN_ACQUISITION", r"приобретение финансовых активов", "приобретение финансовых активов"),
    ("FIN_SALES", r"поступления от продажи финансовых активов государства", "поступления от продажи финансовых активов государства"),
    ("DEFICIT", r"(?<!ненефтяной )дефицит(?: бюджета)?", "дефицит (профицит)"),
    ("NON_OIL_DEFICIT", r"ненефтяной дефицит(?: бюджета)?", "ненефтяной дефицит (профицит)"),
    ("FINANCING", r"финансирование дефицита(?: бюджета)?", "финансирование дефицита (использование профицита)"),
]
PERCENTS = {"DEFICIT": ("DEFICIT_PCT_GDP", "дефицит (профицит), % к ВВП"),
            "NON_OIL_DEFICIT": ("NON_OIL_DEFICIT_PCT_GDP", "ненефтяной дефицит (профицит), % к ВВП")}
REVENUE_KINDS = ("TAX", "NONTAX", "CAPITAL_SALES", "SPECIAL", "TRANSFERS")
ITEM_NAMES = {**{c: n for c, _, n in ITEMS}, **{c: n for c, n in PERCENTS.values()},
              "LAW_VERSION": "порядковый номер действующей редакции закона (1 = закон в первоначальной редакции)"}


def clean(page: str) -> str:
    """A page's text on one line."""
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=re.S)
    return re.sub(r"[\s\xa0]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).replace("ё", "е")


def article1(text: str) -> str | None:
    """Article 1 of the law, up to Article 2."""
    m = re.search(r"Статья 1\s*\.\s*Утвердить республиканский бюджет", text)
    if not m:
        return None
    end = re.search(r"Статья 2\s*\.", text[m.start():])
    return text[m.start(): m.start() + end.start()] if end else None


def _number(s: str) -> float:
    s = s.replace(" ", "")
    negative = s[0] in "-–—−"
    v = float(s.lstrip("-–—−").replace(",", "."))
    return -v if negative else v


def parse_article(article: str) -> tuple[int | None, dict[str, float]]:
    """(the budget year, {item: million tenge or per cent}) of Article 1."""
    out: dict[str, float] = {}
    for code, rx, _ in ITEMS:
        m = re.search(rx + _DASH + _NUM, article, flags=re.I)
        if not m:
            continue
        out[code] = _number(m.group(1)) / 1000
        if code in PERCENTS:
            p = re.match(r"\s*,?\s*или\s*([\d,]+)\s*процент", article[m.end():], flags=re.I)
            if p:
                out[PERCENTS[code][0]] = float(p.group(1).replace(",", "."))
    y = re.search(r"в том числе на (\d{4}) год", article)
    return (int(y.group(1)) if y else None), out


def unsigned_deficit(v: dict[str, float]) -> bool:
    """Whether the deficit is printed without its minus sign -- the version of 2013-06-24 reads
    «дефицит – 870 572 907 тысяч тенге» where revenue - expenditure - net lending - the balance on
    financial assets is -870 572.9 and the financing is +870 572.9. If so, the sign is put right in `v`."""
    if not all(k in v for k in ("REVENUE", "EXPENDITURE", "DEFICIT")) or v["DEFICIT"] <= 0:
        return False
    computed = v["REVENUE"] - v["EXPENDITURE"] - v.get("NET_LENDING", 0.0) - v.get("FIN_BALANCE", 0.0)
    if abs(computed + v["DEFICIT"]) > TOLERANCE or abs(v.get("FINANCING", v["DEFICIT"]) - v["DEFICIT"]) > TOLERANCE:
        return False
    v["DEFICIT"] = -v["DEFICIT"]
    return True


def check(v: dict[str, float]) -> list[str]:
    """What is wrong with a version's figures (empty when nothing is)."""
    bad = [f"{c} absent" for c in ("REVENUE", "EXPENDITURE", "DEFICIT") if c not in v]
    if bad:
        return bad

    def differs(a: float, b: float, what: str) -> None:
        if abs(a - b) > TOLERANCE:
            bad.append(f"{what}: {a:.1f} != {b:.1f}")
    kinds = [v[k] for k in REVENUE_KINDS if k in v]
    if kinds:
        differs(v["REVENUE"], sum(kinds), "revenue and the sum of its kinds")
    if "NET_LENDING" in v and "LOANS" in v:
        differs(v["NET_LENDING"], v["LOANS"] - v.get("LOAN_REPAYMENT", 0.0), "net lending and loans - repayments")
    if "FIN_BALANCE" in v and "FIN_ACQUISITION" in v:
        differs(v["FIN_BALANCE"], v["FIN_ACQUISITION"] - v.get("FIN_SALES", 0.0), "financial assets balance and acquisitions - sales")
    differs(v["DEFICIT"], v["REVENUE"] - v["EXPENDITURE"] - v.get("NET_LENDING", 0.0) - v.get("FIN_BALANCE", 0.0),
            "deficit and revenue - expenditure - net lending - financial assets balance")
    if "FINANCING" in v:
        differs(v["FINANCING"], -v["DEFICIT"], "financing and the deficit")
    return bad


def history(page: str, law_id: str) -> list[tuple[str, str]]:
    """[(ISO date of the version, its path)] from the law's «История изменений» page, oldest first.
    Every version but the latest has an archive page; the latest is the law's own page."""
    archived = set(re.findall(rf'href="/rus/archive/docs/{law_id}/(\d\d\.\d\d\.\d{{4}})"', page))
    table = clean(page[page.find("Дата изменения"):] if "Дата изменения" in page else "")
    dates = re.findall(r"\b(\d\d\.\d\d\.\d{4})\s+(?:Новый|Обновленный)\b", table)
    out = []
    for d in dict.fromkeys(dates):
        iso = f"{d[6:]}-{d[3:5]}-{d[:2]}"
        out.append((iso, f"/rus/archive/docs/{law_id}/{d}" if d in archived else f"/rus/docs/{law_id}"))
    out.sort()
    if not out or [p for _, p in out].count(f"/rus/docs/{law_id}") != 1 or out[-1][1] != f"/rus/docs/{law_id}":
        raise validation.StructuralChangeError(
            f"STRUCTURAL CHANGE DETECTED in legal/{DATASET_ID}: the history page of {law_id} does not list its versions as "
            f"expected (dated rows «Новый»/«Обновленный», an archive link for each but the latest): {out}")
    return out


def monthly_records(year: int, versions: list[tuple[str, dict[str, float]]], today: date | None = None) -> list[dict]:
    """The version in force at the end of each month of `year`, up to the current month -- the months to come
    have no version in force yet, so the law of the next year gives nothing before January; `versions` are
    (ISO date, values), oldest first."""
    today = today or date.today()
    out = []
    for month in range(1, 13):
        if (year, month) > (today.year, today.month):
            break
        end = f"{year}-{month:02d}-{calendar.monthrange(year, month)[1]:02d}"
        in_force = [(n, v) for n, (d, v) in enumerate(versions, 1) if d <= end]
        if not in_force:
            continue
        n, v = in_force[-1]
        for code, value in {**v, "LAW_VERSION": float(n)}.items():
            out.append({"date": f"{year}-{month:02d}-01", "region": dims.NATIONAL, "item_code": f"REP.{code}",
                        "item_name": f"Республиканский бюджет на год по закону о бюджете: {ITEM_NAMES[code]}", "value": value})
    return out


def _get(session: requests.Session, path: str) -> str:
    for attempt in range(3):
        try:
            r = session.get(BASE + path, headers=HEADERS, timeout=90)
            r.raise_for_status()
            return r.text
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(3)
    raise AssertionError("unreachable")


def law_versions(session: requests.Session, year: int, law_id: str) -> list[dict]:
    """[{date, path, article}] of the versions of one law dated up to the end of its budget year."""
    out = []
    for iso, path in history(_get(session, f"/rus/docs/{law_id}/history"), law_id):
        if iso > f"{year}-12-31":
            continue
        article = article1(clean(_get(session, path)))
        if article is None:
            raise validation.StructuralChangeError(
                f"STRUCTURAL CHANGE DETECTED in legal/{DATASET_ID}: no «Статья 1. Утвердить республиканский бюджет» in {BASE}{path}")
        out.append({"date": iso, "path": path, "article": article})
    return out


def fetch(ds: dict) -> tuple[list[dict], dict]:
    if ds.get("refresh_days"):
        from fetchers import imf_dims
        fresh = imf_dims.stored_if_fresh(ds, "legal", ds["id"])
        if fresh:
            return fresh
    session = requests.Session()
    today = date.today()
    records: list[dict] = []
    notes: list[str] = []
    for year, law_id in sorted(LAWS.items()):
        found = law_versions(session, year, law_id)
        raw = json.dumps({"law": law_id, "budget_year": year, "versions": found}, ensure_ascii=False, indent=1).encode()
        path = raw_store.save_raw_bytes("legal", f"BUDGET_LAW_{law_id}", today, "json", raw)
        raw_store.write_download_manifest("legal", f"BUDGET_LAW_{law_id}", today, {
            "downloaded_at": datetime.now().isoformat(), "raw_file": path.name, "source_url": f"{BASE}/rus/docs/{law_id}/history"})
        versions = []
        for v in found:
            stated, values = parse_article(v["article"])
            if unsigned_deficit(values):
                notes.append(f"{law_id} as of {v['date']}: the deficit is printed without its minus sign; taken as {values['DEFICIT']:.1f}")
            wrong = check(values) + ([f"the article is for {stated}, not {year}"] if stated != year else [])
            if wrong:
                raise validation.StructuralChangeError(
                    f"STRUCTURAL CHANGE DETECTED in legal/{DATASET_ID}: {law_id} as of {v['date']} ({BASE}{v['path']}): {'; '.join(wrong)}")
            versions.append((v["date"], values))
        if not versions:
            raise validation.StructuralChangeError(f"STRUCTURAL CHANGE DETECTED in legal/{DATASET_ID}: {law_id} has no version up to {year}-12-31")
        notes.append(f"{year} ({law_id}): versions of {', '.join(d for d, _ in versions)}")
        records += monthly_records(year, versions)
    index = json.dumps(notes, ensure_ascii=False, indent=1).encode()        # under the dataset's own name: stored_if_fresh reads its date
    path = raw_store.save_raw_bytes("legal", ds.get("id", DATASET_ID), today, "json", index)
    raw_store.write_download_manifest("legal", ds.get("id", DATASET_ID), today, {
        "downloaded_at": datetime.now().isoformat(), "raw_file": path.name, "source_url": BASE})
    return records, {"source_url": f"{BASE}/rus/docs/{LAWS[max(LAWS)]}", "dataset_id": "adilet-republican-budget-laws",
                     "note": ds.get("note", ""), "warnings": notes}

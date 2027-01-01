"""Price caps on liquefied petroleum gas sold under the supply plan outside the exchanges (LPG_PRICE_CAPS, added 2027-01-01).

Source: the orders on old.adilet.zan.kz (full HTML; the new adilet.zan.kz needs an API key).
  WHOLESALE -- «Об утверждении предельной цены (оптовой реализации) сжиженного нефтяного газа …»: government resolutions
      2012-2014, orders of the Minister of Energy from 2014-12; one national price per period, KZT per tonne without VAT.
      The acts are found by the site's title search (SEARCHES), KNOWN_WHOLESALE being the ones found on 2027-01-01, so a
      search that stops answering loses no history.
  RETAIL, RETAIL_REMOTE -- caps at filling stations by region, KZT per litre with VAT; REMOTE = settlements more than 200 km
      from the oblast centre. The joint order of 03.04.2020 (V2000020293, in force to 01.03.2021) and order № 458 of
      22.12.2023 (G23JVM00458) with its amendments, found on its /links page.
A cap is carried through the months it is in force. Months no act covers stay absent: in between LPG went through the
exchange, or the act is not on the site.

PITFALL: adilet shows a base order in its CURRENT redaction. Where point 1 is «в редакции приказа …» the figure holds from
that amendment, and the one the order was adopted with is lost (WHOLESALE of January 2025 and July 2025; the retail table of
order № 458 before its first amendment). Such an order is dated by its amendment, never by its own date.
"""
from __future__ import annotations

import html
import re
import time
from datetime import date
from urllib.parse import quote

import requests

from fetchers import krem_tariffs as krem
from lib import dims, validation

BASE = "https://old.adilet.zan.kz"
SEARCHES = ("предельной цены оптовой реализации сжиженного нефтяного газа", "сжиженного нефтяного газа вне товарных бирж")
KNOWN_WHOLESALE = (
    "P1200000980 P1200001272 P1200001695 P1300000695 P1300001422 P1400000288 P1400000712 P1400001030 V1400010121 V1500012123 "
    "V1500012504 V1600013728 V1600013909 V1600014226 V1600014533 V1700015243 V1700015828 V1700016103 V1800016602 V1800017111 "
    "V2200027309 V2200028662 V2300032904 G24JVM00232 G24JVM00487 G25JVM00261 G25JVM00489 G26JVM00253 G26JVM00507").split()
RETAIL_2020, RETAIL_BASE = "V2000020293", "G23JVM00458"
WHOLESALE_TITLE = re.compile(r"предельной цены (?:оптовой реализации )?сжиженного нефтяного газа", re.I)
MONTHS = {m: i + 1 for i, m in enumerate("января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split())}
_MON = "|".join(MONTHS)
NAMES = {"WHOLESALE": "Предельная цена оптовой реализации сжиженного нефтяного газа по плану поставки, тенге за тонну без НДС",
         "RETAIL": "Предельная розничная цена сжиженного нефтяного газа на АГЗС, тенге за литр с НДС",
         "RETAIL_REMOTE": "Предельная розничная цена сжиженного нефтяного газа на АГЗС в отдалённых районах (более 200 км от областного центра), "
                          "тенге за литр с НДС"}


def _structural(doc_id: str, what: str) -> None:
    raise validation.StructuralChangeError("\n".join([
        f"STRUCTURAL CHANGE DETECTED in lpg_caps/{doc_id}", f"WHAT CHANGED: {what} ({BASE}/rus/docs/{doc_id})",
        "ACTION REQUIRED: read the act and update scripts/fetchers/lpg_caps.py"]))


def _month_after(d: date) -> date:
    """The month a figure dated only by its act is counted from: the act's own month up to the 15th, else the next."""
    return d.replace(day=1) if d.day <= 15 else krem.next_month(d)


def parse_wholesale(text: str, doc_id: str) -> dict:
    """{start, end (first days of months), value, basis} of an act in krem_tariffs.clean_adilet_html form."""
    body = text.split("BODY:", 1)[-1]
    m = re.search(r"на период\s+(?:с\s+(\d{1,2}) (" + _MON + r")(?: (\d{4}))?(?: года)?\s+)?по\s+(\d{1,2}) (" + _MON + r") (\d{4}) года"
                  r".{0,60}?в размере\s+([\d  ]+(?:,\d+)?)", body, re.S)
    if not m:
        _structural(doc_id, "no «на период … по … в размере …» in the act")
    end = date(int(m.group(6)), MONTHS[m.group(5)], 1)
    value = float(re.sub(r"[  ]", "", m.group(7)).replace(",", "."))
    note = re.search(r"Пункт 1 [–-]? ?в редакции приказа[^.]*?от (\d\d)\.(\d\d)\.(\d{4})[^(]*\(вводится в действие ([^)]*)\)", body)
    if m.group(1):
        start, basis = date(int(m.group(3) or m.group(6)), MONTHS[m.group(2)], 1), "период приказа"
    elif note:
        start, basis = _month_after(date(int(note.group(3)), int(note.group(2)), int(note.group(1)))), "редакция пункта 1"
    else:
        head = re.search(r"от (\d{1,2}) (" + _MON + r") (\d{4}) года", text.split("BODY:", 1)[0])
        if not head:
            _structural(doc_id, "no date of the act and no start of the period")
        start = _month_after(date(int(head.group(3)), MONTHS[head.group(2)], int(head.group(1))))
        basis = "оценка: по дате акта"
    if start > end or not 5_000 <= value <= 500_000:
        _structural(doc_id, f"period {start}..{end}, price {value}")
    return {"doc": doc_id, "start": start, "end": end, "value": value, "basis": basis, "amended": bool(note)}


def parse_retail(page: str, doc_id: str, when: date) -> dict[str, tuple[float, float | None]]:
    """{region code: (cap, cap for remote districts or None)} of the table by region."""
    out: dict[str, tuple[float, float | None]] = {}
    for row in re.findall(r"(?s)<tr.*?</tr>", page):
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in re.findall(r"(?s)<td.*?</td>", row)]
        if len(cells) < 3 or not re.fullmatch(r"\d+\.?", cells[0]):
            continue
        cells = [re.sub("^Северно-", "Северо-", c) for c in cells]             # a misprint of the 2020 order
        i = next((i for i, c in enumerate(cells[1:], 1) if krem.region_of(c, when)), None)
        prices = [re.match(r"(\d+(?:,\d+)?)", c) for c in cells[i + 1:]] if i else []
        if not prices or prices[0] is None:
            _structural(doc_id, f"unreadable row {cells}")
        values = [float(p.group(1).replace(",", ".")) if p else None for p in prices]
        out[krem.region_of(cells[i], when)] = (values[0], values[1] if len(values) > 1 else None)
    if len(out) < 17 or not all(20 <= v <= 1000 for v, _ in out.values()):
        _structural(doc_id, f"{len(out)} regions read, at least 17 expected")
    return out


def month_range(start: date, end: date) -> list[str]:
    out = []
    while start <= end:
        out.append(start.isoformat())
        start = krem.next_month(start)
    return out


def _get(session: requests.Session, url: str) -> str:
    for attempt in range(3):
        try:
            r = session.get(url, timeout=60)
            r.raise_for_status()
            return r.text
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(3)
    raise AssertionError("unreachable")


def search_wholesale(session: requests.Session) -> tuple[list[str], list[str]]:
    """(ids of the acts whose title is a wholesale cap, warnings)."""
    found, warnings = [], []
    for words in SEARCHES:
        for page in (1, 2):
            try:
                text = _get(session, f"{BASE}/rus/search/docs/page={page}&fulltext={quote('+'.join(words.split()), safe='+')}")
            except requests.RequestException as exc:
                warnings.append(f"adilet search did not answer ({type(exc).__name__}); only the known acts are read")
                return found, warnings
            for doc_id, name in re.findall(r'(?s)href="/rus/docs/([PVG][^"#/?]+)"[^>]*>(.*?)</a>', text):
                title = html.unescape(re.sub(r"<[^>]+>", " ", name)).strip()
                # an amending act is read through the order it amends
                if WHOLESALE_TITLE.search(title) and not title.startswith("О внесении") and doc_id not in found:
                    found.append(doc_id)
    if not found:
        warnings.append("adilet search returned no wholesale LPG act; only the known acts are read")
    return found, warnings


def retail_amendments(session: requests.Session) -> list[str]:
    return [d for d, name in krem.adilet_links(session, RETAIL_BASE)
            if re.search(r"внесени\w+ изменени", name) and re.search(r"сжиженного нефтяного газа", name)]


def _effective(text: str, doc_id: str) -> date:
    found = re.findall(r"вводится в действие с (\d{1,2}) (" + _MON + r") (\d{4}) года", text)
    if not found:
        _structural(doc_id, "no date of entry into force")
    d, m, y = found[-1]
    return date(int(y), MONTHS[m], 1)


def build(wholesale: list[dict], retail: list[tuple[date, date, dict]], today: date) -> list[dict]:
    """Monthly records to the current month; where periods overlap, the one that starts later wins."""
    last = today.replace(day=1)
    levels: dict[tuple[str, str, str], float] = {}
    for a in sorted(wholesale, key=lambda a: a["start"]):
        for d in month_range(a["start"], min(a["end"], last)):
            levels[(d, dims.NATIONAL, "WHOLESALE")] = a["value"]
    for start, end, table in sorted(retail, key=lambda t: t[0]):
        for d in month_range(start, min(end, last)):
            for region, (cap, remote) in table.items():
                levels[(d, region, "RETAIL")] = cap
                if remote is not None:
                    levels[(d, region, "RETAIL_REMOTE")] = remote
    return [{"date": d, "region": r, "item_code": i, "item_name": NAMES[i], "value": v} for (d, r, i), v in sorted(levels.items())]


def fetch(ds: dict, today: date | None = None) -> tuple[list[dict], dict]:
    today = today or date.today()
    session = krem._session()
    found, warnings = search_wholesale(session)
    acts = []
    for doc_id in dict.fromkeys([*KNOWN_WHOLESALE, *found]):
        acts.append(parse_wholesale(krem.clean_adilet_html(_get(session, f"{BASE}/rus/docs/{doc_id}")), doc_id))
    warnings += [f"new wholesale act {d}: add it to KNOWN_WHOLESALE" for d in found if d not in KNOWN_WHOLESALE]
    retail = [(date(2020, 4, 1), date(2021, 2, 1), parse_retail(_get(session, f"{BASE}/rus/docs/{RETAIL_2020}"), RETAIL_2020, date(2020, 4, 3)))]
    amendments = retail_amendments(session)
    if not amendments:
        _structural(RETAIL_BASE, "no amendment found on the /links page")
    for doc_id in amendments:
        page = _get(session, f"{BASE}/rus/docs/{doc_id}")
        start = _effective(krem.clean_adilet_html(page), doc_id)
        retail.append((start, today, parse_retail(page, doc_id, start)))
    records = build(acts, retail, today)
    lost = [a["doc"] for a in acts if a["amended"]]
    return records, {"frequency": "monthly", "source_url": BASE, "dataset_id": f"{len(acts)} wholesale acts, {len(retail)} retail tables",
                     "warnings": warnings, "note": f"{ds.get('note', '')} Acts shown in an amended redaction: {', '.join(lost)}."}

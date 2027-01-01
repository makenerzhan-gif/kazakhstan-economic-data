"""Fallback for the NBK open-data API (data.nationalbank.kz): the same figures from NBK's main site,
nationalbank.kz, used only when the API does not answer (added 2026-12-04, while the API had been
down since 2026-11-30 and the main site answered).

BASE_RATE. The page «График принятия решений по базовой ставке 2015–2026» has one page per year,
    https://nationalbank.kz/ru/news/grafik-prinyatiya-resheniy-po-bazovoy-stavke/rubrics/<rubric>
with a table «Дата установления базовой ставки | Размер базовой ставки, % | Коридор базовой ставки, %».
The date column is the API's `effectiveDate`, holds included: on 2026-12-04 the twelve year pages
(81 decisions after normalising dates such as «27.04 .2021») and the 92 stored API decisions agreed on
every shared date, and the page already carried the decision of 04.12.2026 (effective 07.12.2026,
15.75 %) that the API could not deliver. The rubric of each year is read from the page's own year
links, so a new year's page is found without a code change.

FX_RESERVES, NATIONAL_FUND_ASSETS. The site table «Международные резервы и активы Национального фонда
РК» (records JSON, see scripts/load_nbk_reserves_history.py) carries both in whole USD million, one
record per month dated by an irregular `reporting_date` inside the month; the API dates the same
stock on the first day of the next month and the two agree after rounding on all 106 months
2018-01..2026-10 (checked 2026-11-26). The fallback keeps every stored (API) month and adds only the
site's later months, after checking that the shared months still agree. When the API answers again
its unrounded figure replaces the site's (a revision of under 0.5 USD million, logged as such).

REER, NEER and the real rates (2026-12-04), and loans, household deposits, loan rates and inflation expectations
(2026-12-11): see the sections below.
"""
from __future__ import annotations

import html
import json
import re
from datetime import date, datetime

import requests

from lib import raw_store, validation

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; KZEconDataPipeline/1.0; +https://github.com/)"}
SOURCE = "nbk"
SCHEDULE_BASE = "https://nationalbank.kz/ru/news/grafik-prinyatiya-resheniy-po-bazovoy-stavke/rubrics/"
SCHEDULE_ANCHOR_RUBRIC = "2365"          # the 2026 page; every year page links all the others
RESERVES_PAGE = ("https://nationalbank.kz/ru/international-reserve-and-asset/"
                 "mezhdunarodnye-rezervy-i-aktivy-nacionalnogo-fonda-rk")
RESERVES_FIELDS = {"FX_RESERVES": "gross_international_reserve_volume_million_dollar",
                   "NATIONAL_FUND_ASSETS": "national_fund_republic_of_kazakhstan_volume_million_dollar"}

_PAGES: dict[str, str] = {}


GET_TIMEOUT = 40
GET_TRIES = 2         # nationalbank.kz now and then sends nothing for 40 s and answers at once on the next request
                      # (REER 2026-12-06 twice, LOAN_RATES_BY_MATURITY 2026-12-12): one more try on a timeout or a dropped
                      # connection; an HTTP error is an answer and is raised at once


def _get(url: str, params: dict | None = None) -> requests.Response:
    for attempt in range(GET_TRIES):
        try:
            resp = requests.get(url, headers=HEADERS, params=params, timeout=GET_TIMEOUT)
            break
        except (requests.Timeout, requests.ConnectionError):
            if attempt + 1 == GET_TRIES:
                raise
    resp.raise_for_status()
    return resp


def _schedule_page(rubric: str) -> str:
    if rubric not in _PAGES:
        _PAGES[rubric] = _get(SCHEDULE_BASE + rubric).text
    return _PAGES[rubric]


def schedule_rubrics(page_html: str) -> dict[int, str]:
    """{year: rubric id} from a schedule page's year links."""
    found = re.findall(r'grafik-prinyatiya-resheniy-po-bazovoy-stavke/rubrics/(\d+)"[^>]*>\s*(\d{4})\s*<', page_html)
    return {int(year): rubric for rubric, year in found}


def _number(text: str) -> float:
    return float(text.replace("%", "").replace(",", ".").replace(" ", ""))


def parse_schedule(page_html: str) -> dict[str, dict]:
    """{effective date ISO: {rate, lower, upper}} from one year's table."""
    start = page_html.find("<table")
    end = page_html.find("</table>", start)
    header = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", page_html[start:end])).split()) if start >= 0 else ""
    if start < 0 or end < 0 or "Дата установления базовой ставки" not in header:
        raise validation.StructuralChangeError("\n".join([
            "STRUCTURAL CHANGE DETECTED in nbk/BASE_RATE (site schedule)",
            "WHAT CHANGED: no table headed «Дата установления базовой ставки» on the schedule page",
            f"ACTION REQUIRED: inspect {SCHEDULE_BASE}{SCHEDULE_ANCHOR_RUBRIC} and update scripts/fetchers/nbk_site_fallback.py"]))
    out = {}
    for row in re.findall(r"<tr.*?</tr>", page_html[start:end], flags=re.S):
        cells = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split())
                 for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, flags=re.S)]
        if len(cells) < 3:
            continue
        day = re.sub(r"\s+", "", cells[0])[:10]
        if not re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", day):
            continue
        if not cells[1]:              # a date of the year's calendar whose decision has not been taken yet (the 2027 page)
            continue
        corridor = [x for x in re.split(r"\s*[-–]\s*", cells[2].strip()) if x]
        out[f"{day[6:]}-{day[3:5]}-{day[:2]}"] = {
            "rate": _number(cells[1]),
            "lower": _number(corridor[0]) if len(corridor) == 2 else None,
            "upper": _number(corridor[1]) if len(corridor) == 2 else None,
        }
    return out


def base_rate_decisions(stored: dict[str, float], today: date | None = None) -> tuple[dict[str, float], str]:
    """The decisions of this year's and last year's schedule pages, checked against the stored series.
    Returns ({date: rate}, the page URLs read)."""
    today = today or date.today()
    rubrics = schedule_rubrics(_schedule_page(SCHEDULE_ANCHOR_RUBRIC))
    years = [y for y in (today.year - 1, today.year) if y in rubrics]
    if today.year not in rubrics:
        raise validation.StructuralChangeError("\n".join([
            "STRUCTURAL CHANGE DETECTED in nbk/BASE_RATE (site schedule)",
            f"WHAT CHANGED: no year link {today.year} on the schedule page; links found for {sorted(rubrics)}",
            f"ACTION REQUIRED: inspect {SCHEDULE_BASE}{SCHEDULE_ANCHOR_RUBRIC}"]))
    decisions: dict[str, float] = {}
    urls = []
    for year in years:
        page = _schedule_page(rubrics[year])
        raw_store.save_raw_bytes(SOURCE, f"BASE_RATE_SCHEDULE_{year}", today, "html", page.encode("utf-8"))
        raw_store.write_download_manifest(SOURCE, f"BASE_RATE_SCHEDULE_{year}", today, {
            "downloaded_at": datetime.now().isoformat(), "source_url": SCHEDULE_BASE + rubrics[year],
            "read_by": "BASE_RATE (fallback while data.nationalbank.kz does not answer)"})
        decisions.update({d: v["rate"] for d, v in parse_schedule(page).items()})
        urls.append(SCHEDULE_BASE + rubrics[year])
    differ = [(d, stored[d], decisions[d]) for d in sorted(set(stored) & set(decisions)) if abs(stored[d] - decisions[d]) > 1e-9]
    if differ:
        raise validation.StructuralChangeError("\n".join([
            "STRUCTURAL CHANGE DETECTED in nbk/BASE_RATE (site schedule)",
            f"WHAT CHANGED: the schedule page and the stored API series differ on {len(differ)} date(s), first {differ[0]}",
            "ACTION REQUIRED: compare the page with the API before trusting either"]))
    return decisions, ", ".join(urls)


def next_month_start(reporting_date: str) -> str:
    y, m = int(reporting_date[:4]), int(reporting_date[5:7])
    y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return f"{y:04d}-{m:02d}-01"


def reserves_months(indicator_id: str, today: date | None = None) -> dict[str, float]:
    """{first day of the next month: whole USD million} of the site table, this year and last."""
    today = today or date.today()
    key = f"RESERVES_PAGE_{today.isoformat()}"
    if key not in _PAGES:
        params = {"beginMount": 1, "beginYear": today.year - 1, "endMount": 12, "endYear": today.year}
        resp = _get(RESERVES_PAGE + "/records", params)
        raw_store.save_raw_bytes(SOURCE, "RESERVES_PAGE_RECORDS", today, "json", resp.content)
        raw_store.write_download_manifest(SOURCE, "RESERVES_PAGE_RECORDS", today, {
            "downloaded_at": datetime.now().isoformat(), "source_url": RESERVES_PAGE + "/records", "params": params,
            "read_by": "FX_RESERVES, NATIONAL_FUND_ASSETS (fallback while data.nationalbank.kz does not answer)"})
        _PAGES[key] = resp.text
    records = json.loads(_PAGES[key])
    field = RESERVES_FIELDS[indicator_id]
    if not isinstance(records, list) or not records or field not in records[0] or "reporting_date" not in records[0]:
        raise validation.StructuralChangeError("\n".join([
            f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id} (site table)",
            f"WHAT CHANGED: the records no longer carry {field!r} and reporting_date",
            f"ACTION REQUIRED: inspect {RESERVES_PAGE}/records"]))
    out = {}
    for r in records:
        if r.get(field) in (None, ""):
            continue
        d = next_month_start(str(r["reporting_date"]))
        if d in out:
            raise validation.StructuralChangeError(f"nbk/{indicator_id} (site table): two records fall on {d}")
        out[d] = float(r[field])
    return out


def extend_reserves(indicator_id: str, stored: dict[str, float], site: dict[str, float]) -> list[dict]:
    """The stored series plus the site's months after its last date; the shared months must agree after rounding."""
    differ = [(d, stored[d], site[d]) for d in sorted(set(stored) & set(site)) if abs(round(stored[d]) - site[d]) > 0.5]
    if differ:
        raise validation.StructuralChangeError("\n".join([
            f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id} (site table)",
            f"WHAT CHANGED: the site and the stored API series differ on {len(differ)} month(s), first {differ[0]}",
            "ACTION REQUIRED: NBK may have revised the series; compare before extending it"]))
    if not stored:
        raise validation.StructuralChangeError(f"nbk/{indicator_id}: no stored series to extend")
    last = max(stored)
    merged = {**stored, **{d: v for d, v in site.items() if d > last}}
    return [{"date": d, "value": v} for d, v in sorted(merged.items())]


# ---------------------------------------------------------------------------------------------------- effective rates
# REER, NEER and the bilateral real rates (formId=299 of the API) are on the page «Индексы эффективных обменных курсов»
# as one xlsx, «Индексы эффективных обменных курсов тенге», sheet «Ежемесячные»: three blocks side by side, each with its
# own «Период» column, columns titled РЭОК, РЭОК (без учета торговли нефтью), РОК KZT/CNY|EUR|RUB|USD, НЭОК, НЭОК (без
# учета торговли нефтью), each an index (Dec 2016 = 100) followed by MoM %. On 2026-12-04 the 381-382 shared months agreed
# with the stored API series to 1e-4, except 2026-07 and 2026-08 of REER, REER_EX_OIL and RER_RUB, which the file revises
# (REER 2026-08: 132.4104 against 132.39323).
EFFECTIVE_PAGE = "https://nationalbank.kz/ru/news/indeksy-effektivnyh-obmennyh-kursov"
EFFECTIVE_FILE_TITLE = "Индексы эффективных обменных курсов тенге"
EFFECTIVE_COLUMNS = {"РЭОК": "REER", "РЭОК (без учета торговли нефтью)": "REER_EX_OIL", "РОК KZT/CNY": "RER_CNY",
                     "РОК KZT/EUR": "RER_EUR", "РОК KZT/RUB": "RER_RUB", "РОК KZT/USD": "RER_USD", "НЭОК": "NEER",
                     "НЭОК (без учета торговли нефтью)": "NEER_EX_OIL"}


def effective_file_url(page_html: str) -> str:
    """The download link of the indices file on the page (the methodology file beside it is skipped)."""
    for m in re.finditer(r"file/download/(\d+)", page_html):
        window = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", page_html[m.start():m.start() + 800])).split())
        if EFFECTIVE_FILE_TITLE in window and "Методика" not in window[:len(EFFECTIVE_FILE_TITLE) + 40]:
            return f"https://nationalbank.kz/file/download/{m.group(1)}"
    raise validation.StructuralChangeError("\n".join([
        "STRUCTURAL CHANGE DETECTED in nbk/REER (site file)",
        f"WHAT CHANGED: no download titled «{EFFECTIVE_FILE_TITLE}» on {EFFECTIVE_PAGE}",
        "ACTION REQUIRED: inspect the page and update scripts/fetchers/nbk_site_fallback.py"]))


def parse_effective_monthly(grid: list[list]) -> dict[str, dict[str, float]]:
    """{indicator id: {first day of month: index}} from the «Ежемесячные» sheet (a list of rows of cell values)."""
    header = next((i for i, row in enumerate(grid[:10]) if any(" ".join(str(c or "").split()) == "НЭОК" for c in row)), None)
    if header is None:
        raise validation.StructuralChangeError("nbk/REER (site file): no header row with «НЭОК» in the first ten rows")
    columns, period_cols = {}, []
    for j, cell in enumerate(grid[header]):
        title = " ".join(str(cell or "").split())
        if title == "Период":
            period_cols.append(j)
        elif title in EFFECTIVE_COLUMNS:
            left = [p for p in period_cols if p < j]
            if not left:
                raise validation.StructuralChangeError(f"nbk/REER (site file): column «{title}» has no «Период» to its left")
            columns[EFFECTIVE_COLUMNS[title]] = (j, left[-1])
    missing = sorted(set(EFFECTIVE_COLUMNS.values()) - set(columns))
    if missing:
        raise validation.StructuralChangeError(f"nbk/REER (site file): columns not found: {missing}")
    out: dict[str, dict[str, float]] = {k: {} for k in columns}
    for row in grid[header + 2:]:
        for ind, (j, p) in columns.items():
            when, value = (row[p] if p < len(row) else None), (row[j] if j < len(row) else None)
            if isinstance(when, (datetime, date)) and isinstance(value, (int, float)):
                out[ind][f"{when.year:04d}-{when.month:02d}-01"] = float(value)
    return out


def effective_rates(today: date | None = None) -> tuple[dict[str, dict[str, float]], str]:
    """All eight series from the site file, and its URL (downloaded once per run)."""
    from fetchers import bns_dims
    today = today or date.today()
    if "EFFECTIVE" not in _PAGES:
        url = effective_file_url(_get(EFFECTIVE_PAGE).text)
        resp = _get(url)
        raw_store.save_raw_bytes(SOURCE, "EFFECTIVE_RATES_SITE_FILE", today, "xlsx", resp.content)
        raw_store.write_download_manifest(SOURCE, "EFFECTIVE_RATES_SITE_FILE", today, {
            "downloaded_at": datetime.now().isoformat(), "source_url": url, "page": EFFECTIVE_PAGE,
            "read_by": "REER, NEER, REER_EX_OIL, NEER_EX_OIL, RER_* (fallback while data.nationalbank.kz does not answer)"})
        sheets = bns_dims._sheets(resp.content)
        if "Ежемесячные" not in sheets:
            raise validation.StructuralChangeError(f"nbk/REER (site file): no sheet «Ежемесячные» in {url}; sheets {list(sheets)}")
        _PAGES["EFFECTIVE"] = (parse_effective_monthly(sheets["Ежемесячные"]), url)
    return _PAGES["EFFECTIVE"]


def merge_with_revisions(indicator_id: str, stored: dict[str, float], site: dict[str, float],
                         tolerance: float = 1e-4, max_share_differing: float = 0.05, max_gap: float = 0.05) -> list[dict]:
    """The stored series where the site agrees to `tolerance`; the site's figure where it differs (a revision) and for the
    months the store lacks. Stops when the two disagree broadly -- more than 3 months and more than 5 % of the shared months,
    or any month by more than 5 % -- which would mean a wrong column, not a revision."""
    shared = sorted(set(stored) & set(site))
    differing = [d for d in shared if abs(stored[d] - site[d]) > tolerance]
    worst = max((abs(site[d] / stored[d] - 1) for d in differing if stored[d]), default=0.0)
    if not shared or len(differing) > max(3, max_share_differing * len(shared)) or worst > max_gap:
        raise validation.StructuralChangeError("\n".join([
            f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id} (site file)",
            f"WHAT CHANGED: {len(differing)} of {len(shared)} shared months differ, the largest by {worst:.1%}",
            "EXPECTED: the site file equal to the stored API series but for a few revised recent months",
            "ACTION REQUIRED: check the column mapping in scripts/fetchers/nbk_site_fallback.py"]))
    merged = dict(stored)
    merged.update({d: v for d, v in site.items() if d not in stored or d in differing})
    return [{"date": d, "value": v} for d, v in sorted(merged.items())]


# ------------------------------------------------------------------------------------- loans, deposits, expectations
# Added 2026-12-11, the API down since 2026-11-30. Each source below was compared with the stored API series on 2026-12-11:
#   LOANS_BUSINESS_KZT/_FX, LOANS_INDIVIDUALS_KZT/_FX (form 445) -- file «Кредиты банковского сектора экономике» on LOANS_PAGE,
#     one sheet, months 2022-01.. in columns dated as at (the API's report_date): equal on all 45 shared dates (to 1 mln);
#   LOAN_RATE_ISSUED_LEGAL_KZT/_INDIVIDUAL_KZT (form 486) -- file «Ставки вознаграждения по кредитам, выданным БВУ» on the
#     same page, sheet titled «Ставки вознаграждения* по кредитам, выданным БВУ», rows «юридическим лицам» / «физическим
#     лицам**», KZT columns, month m = API report_date m+1: equal on all 335 shared months;
#   LENDING_RATE (form 27) -- sheet «Ставки» of the current year's file «Кредиты банковского сектора экономике, январь-…» on
#     LOANS_ANALYTICS_PAGE, row «По всем кредитам:», tenge: October 2026 = 20.4190303856 = the API's 2026-11-01;
#   HOUSEHOLD_DEPOSITS_* (form 261) -- the records JSON of «Вклады населения в банках Казахстана», month of reporting_date
#     = API report_date of the next month: equal on all 46 shared months, whole million;
#   INFLATION_EXPECTATIONS (form 305) -- MEDIAN.EXPECTED_12M of the survey file (fetchers/nbk_expectations.py) rounded to one
#     decimal, as the API publishes it: equal on all 129 shared months 2016-01..2026-10.
# Every fallback keeps the stored API series, checks the shared dates and adds only the dates after the last stored one.
LOANS_PAGE = "https://nationalbank.kz/ru/news/kredity-bankovskogo-sektora-ekonomike"
LOANS_FILE_TITLE = "Кредиты банковского сектора экономике"
LOAN_RATES_FILE_TITLE = "Ставки вознаграждения по кредитам, выданным БВУ"
LOAN_RATES_SHEET_TITLE = "Ставки вознаграждения* по кредитам, выданным БВУ"
LOANS_ANALYTICS_PAGE = "https://nationalbank.kz/ru/news/banking-sector-loans-to-economy-analytics"
LOANS_ANALYTICS_TITLE = "Кредиты банковского сектора экономике, январь"
INFLATION_EXPECTATIONS_PAGE = "https://nationalbank.kz/ru/page/inflyacionnye-ozhidaniya"
INFLATION_EXPECTATIONS_TITLE = "Результаты опроса по инфляционным ожиданиям"
HOUSEHOLD_DEPOSITS_RECORDS = "https://nationalbank.kz/ru/depositspopulation/vklady-naseleniya-v-bankah-kazahstana/records"
HOUSEHOLD_DEPOSITS_FIELDS = {
    "HOUSEHOLD_DEPOSITS_FIXED_TERM_KZT": "t_d_nc", "HOUSEHOLD_DEPOSITS_FIXED_TERM_FX": "t_d_fc",
    "HOUSEHOLD_DEPOSITS_DEMAND_KZT": "d_d_c_a_nc", "HOUSEHOLD_DEPOSITS_DEMAND_FX": "d_d_c_a_fc",
    "HOUSEHOLD_DEPOSITS_SAVING_KZT": "s_d_n_c", "HOUSEHOLD_DEPOSITS_SAVING_FX": "s_d_f_c"}
LOANS_ROWS = {"кредиты бизнесу": ("LOANS_BUSINESS_KZT", "LOANS_BUSINESS_FX"),
              "кредиты населению": ("LOANS_INDIVIDUALS_KZT", "LOANS_INDIVIDUALS_FX")}
LOAN_RATE_ROWS = {"LOAN_RATE_ISSUED_LEGAL_KZT": "юридическим лицам", "LOAN_RATE_ISSUED_INDIVIDUAL_KZT": "физическим лицам"}
TENGE_LABELS = ("kzt", "в нац.валюте", "в национальной валюте")       # «KZT» to 10.21, «в нац.валюте» from 11.21
RU_MONTHS = {"январь": 1, "февраль": 2, "март": 3, "апрель": 4, "май": 5, "июнь": 6, "июль": 7, "август": 8,
             "сентябрь": 9, "октябрь": 10, "ноябрь": 11, "декабрь": 12}


def _clean(cell) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", str(cell or ""))).split())


def _structural(what: str, where: str) -> None:
    raise validation.StructuralChangeError("\n".join([
        f"STRUCTURAL CHANGE DETECTED in nbk site fallback ({where})", f"WHAT CHANGED: {what}",
        "ACTION REQUIRED: inspect the page or file and update scripts/fetchers/nbk_site_fallback.py"]))


def file_link(page_html: str, title: str, exact: bool = True) -> str:
    """The /file/download link whose anchor text is `title` (exact) or starts with it."""
    for href, text in re.findall(r'<a[^>]+href="(/file/download/\d+)"[^>]*>(.*?)</a>', page_html, flags=re.S):
        text = _clean(text)
        if (text == title) if exact else text.startswith(title):
            return "https://nationalbank.kz" + href
    _structural(f"no download titled «{title}»", "file link")


def _site_file(page: str, title: str, key: str, exact: bool = True) -> tuple[bytes, str]:
    """The file's bytes (archived) and URL, downloaded once per process."""
    if key not in _PAGES:
        url = file_link(_get(page).text, title, exact)
        content = _get(url).content
        today = date.today()
        raw_store.save_raw_bytes(SOURCE, key, today, "xlsx", content)
        raw_store.write_download_manifest(SOURCE, key, today, {
            "downloaded_at": datetime.now().isoformat(), "source_url": url, "page": page,
            "read_by": "site fallback while data.nationalbank.kz does not answer"})
        _PAGES[key] = (content, url)
    return _PAGES[key]


def _grids(content: bytes) -> dict[str, list[list]]:
    from fetchers import bns_dims
    return bns_dims._sheets(content)


def _month(cell) -> tuple[int, int] | None:
    """(year, month) of a header cell: a date, « MM.YY» or «за <месяц> <год>»."""
    if isinstance(cell, (datetime, date)):
        return cell.year, cell.month
    text = _clean(cell).lower()
    m = re.fullmatch(r"(\d{2})\.(\d{2})", text)
    if m:
        yy = int(m.group(2))
        return (1900 + yy if yy >= 90 else 2000 + yy), int(m.group(1))
    m = re.fullmatch(r"(?:за\s+)?([а-я]+)\s+(\d{4})(?:\s*г\.?)?", text)
    if m and m.group(1) in RU_MONTHS:
        return int(m.group(2)), RU_MONTHS[m.group(1)]
    return None


def _iso(ym: tuple[int, int]) -> str:
    return f"{ym[0]:04d}-{ym[1]:02d}-01"


def parse_loans_stock(grid: list[list]) -> dict[str, dict[str, float]]:
    """{indicator id: {as-at date: million KZT}}: the tenge and foreign-currency rows under «кредиты бизнесу» and
    «кредиты населению»; the header row's dates are the as-at dates (the API's report_date)."""
    header = next((r for r in grid[:10] if sum(isinstance(c, (datetime, date)) for c in r) >= 12), None)
    if header is None:
        _structural("no header row of dates in the first ten rows", LOANS_FILE_TITLE)
    out: dict[str, dict[str, float]] = {}
    block = None
    for row in grid:
        label = _clean(row[1] if len(row) > 1 else "").lower()
        if label in LOANS_ROWS:
            block = LOANS_ROWS[label]
            continue
        if block and label in ("в национальной валюте", "в иностранной валюте"):
            ind = block[0] if label == "в национальной валюте" else block[1]
            if ind in out:
                _structural(f"two rows «{label}» under the block of {ind}", LOANS_FILE_TITLE)
            out[ind] = {_iso(_month(h)): float(v) for h, v in zip(header, row)
                        if isinstance(h, (datetime, date)) and isinstance(v, (int, float))}
    missing = sorted({i for pair in LOANS_ROWS.values() for i in pair} - set(out))
    if missing:
        _structural(f"rows not found: {missing}", LOANS_FILE_TITLE)
    return out


def parse_loan_rates_issued(grid: list[list]) -> dict[str, dict[str, float]]:
    """{indicator id: {month: %}} from the sheet «Ставки вознаграждения* по кредитам, выданным БВУ», tenge columns; the
    key is the month the loans were issued (the API dates it a month later)."""
    header = next((i for i, r in enumerate(grid[:10]) if sum(_month(c) is not None for c in r[1:]) >= 12), None)
    if header is None:
        _structural("no header row of months", LOAN_RATES_FILE_TITLE)
    currency = next((r for r in grid[header + 1:header + 4] if any(_clean(c).lower() in TENGE_LABELS for c in r)), None)
    if currency is None:
        _structural("no row of currencies (KZT / СКВ) under the months", LOAN_RATES_FILE_TITLE)
    cols, current = {}, None
    for j, cell in enumerate(grid[header]):
        current = _month(cell) or current
        if current and j < len(currency) and _clean(currency[j]).lower() in TENGE_LABELS:
            cols[j] = _iso(current)
    out: dict[str, dict[str, float]] = {}
    for ind, label in LOAN_RATE_ROWS.items():
        hits = [r for r in grid if _clean(r[0] if r else "").lower().rstrip("*") == label]
        if len(hits) != 1:
            _structural(f"{len(hits)} rows «{label}»", LOAN_RATES_FILE_TITLE)
        out[ind] = {d: float(hits[0][j]) for j, d in cols.items() if j < len(hits[0]) and isinstance(hits[0][j], (int, float))}
    return out


def parse_lending_rate(grid: list[list]) -> dict[str, float]:
    """{month: %} of «По всем кредитам:», tenge, from the sheet «Ставки» of the current year's analytics file."""
    header = next((i for i, r in enumerate(grid[:10]) if sum(_month(c) is not None for c in r) >= 1
                   and any(_clean(c).lower().startswith("за ") for c in r)), None)
    if header is None:
        _structural("no row of months «за <месяц> <год>»", "sheet «Ставки»")
    cols, current = {}, None
    for j, cell in enumerate(grid[header]):
        current = _month(cell) or current
        below = grid[header + 1][j] if j < len(grid[header + 1]) else None
        if current and _clean(below).lower() == "в национальной валюте":
            cols[j] = _iso(current)
    rows = [r for r in grid if _clean(r[0] if r else "").lower().startswith("по всем кредитам")]
    if not cols or len(rows) != 1:
        _structural(f"{len(cols)} tenge columns, {len(rows)} rows «По всем кредитам»", "sheet «Ставки»")
    return {d: float(rows[0][j]) for j, d in cols.items() if j < len(rows[0]) and isinstance(rows[0][j], (int, float))}


def loans_stock() -> tuple[dict[str, dict[str, float]], str]:
    content, url = _site_file(LOANS_PAGE, LOANS_FILE_TITLE, "LOANS_STOCK_SITE_FILE")
    grids = _grids(content)
    return parse_loans_stock(next(iter(grids.values()))), url


def loan_rates_issued() -> tuple[dict[str, dict[str, float]], str]:
    content, url = _site_file(LOANS_PAGE, LOAN_RATES_FILE_TITLE, "LOAN_RATES_ISSUED_SITE_FILE")
    sheet = next((g for g in _grids(content).values() if g and _clean(g[0][0]) == LOAN_RATES_SHEET_TITLE), None)
    if sheet is None:
        _structural(f"no sheet titled «{LOAN_RATES_SHEET_TITLE}»", url)
    return parse_loan_rates_issued(sheet), url


def lending_rate() -> tuple[dict[str, float], str]:
    content, url = _site_file(LOANS_ANALYTICS_PAGE, LOANS_ANALYTICS_TITLE, "LOANS_ANALYTICS_SITE_FILE", exact=False)
    grids = _grids(content)
    if "Ставки" not in grids:
        _structural(f"no sheet «Ставки»; sheets {list(grids)}", url)
    return parse_lending_rate(grids["Ставки"]), url


def household_deposits(today: date | None = None) -> tuple[dict[str, dict[str, float]], str]:
    """{indicator id: {as-at date: million KZT}} from the page's records: the month of reporting_date is the month whose end
    the stock refers to, dated the first day of the next month as the API does."""
    today = today or date.today()
    key = "HOUSEHOLD_DEPOSITS_RECORDS"
    if key not in _PAGES:
        params = {"beginMount": 1, "beginYear": today.year - 2, "endMount": 12, "endYear": today.year}
        resp = _get(HOUSEHOLD_DEPOSITS_RECORDS, params)
        raw_store.save_raw_bytes(SOURCE, key, today, "json", resp.content)
        raw_store.write_download_manifest(SOURCE, key, today, {
            "downloaded_at": datetime.now().isoformat(), "source_url": HOUSEHOLD_DEPOSITS_RECORDS, "params": params,
            "read_by": "HOUSEHOLD_DEPOSITS_* (fallback while data.nationalbank.kz does not answer)"})
        _PAGES[key] = resp.text
    records = json.loads(_PAGES[key])
    if not isinstance(records, list) or not records or "reporting_date" not in records[0] \
            or not set(HOUSEHOLD_DEPOSITS_FIELDS.values()) <= set(records[0]):
        _structural("the records no longer carry reporting_date and " + ", ".join(HOUSEHOLD_DEPOSITS_FIELDS.values()),
                    HOUSEHOLD_DEPOSITS_RECORDS)
    out: dict[str, dict[str, float]] = {k: {} for k in HOUSEHOLD_DEPOSITS_FIELDS}
    for r in records:
        d = next_month_start(str(r["reporting_date"]))
        for ind, field in HOUSEHOLD_DEPOSITS_FIELDS.items():
            if r.get(field) not in (None, ""):
                if d in out[ind]:
                    _structural(f"two records fall on {d}", HOUSEHOLD_DEPOSITS_RECORDS)
                out[ind][d] = float(r[field])
    return out, HOUSEHOLD_DEPOSITS_RECORDS


def inflation_expectations() -> tuple[dict[str, float], str]:
    """{survey month: median expected inflation over the next 12 months, %} from the survey file, unrounded."""
    from fetchers import nbk_expectations
    content, url = _site_file(INFLATION_EXPECTATIONS_PAGE, INFLATION_EXPECTATIONS_TITLE, "INFLATION_EXPECTATIONS_SITE_FILE",
                              exact=False)
    out = {r["date"]: r["value"] for r in nbk_expectations.household_records(content) if r["item_code"] == "MEDIAN.EXPECTED_12M"}
    if not out:
        _structural("no MEDIAN.EXPECTED_12M in the survey file", url)
    return out, url


def extend_series(indicator_id: str, stored: dict[str, float], site: dict[str, float], tolerance: float) -> tuple[list[dict], list[str]]:
    """The stored series plus the site's dates after its last one. Every shared date must agree within `tolerance`:
    a disagreement means a wrong row or column, or a revision the fallback must not paper over."""
    if not stored:
        raise validation.StructuralChangeError(f"nbk/{indicator_id}: no stored series to extend")
    shared = sorted(set(stored) & set(site))
    differ = [(d, stored[d], site[d]) for d in shared if abs(stored[d] - site[d]) > tolerance]
    if not shared or differ:
        raise validation.StructuralChangeError("\n".join([
            f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id} (site fallback)",
            f"WHAT CHANGED: {len(differ)} of {len(shared)} shared dates differ" + (f", first {differ[0]}" if differ else ""),
            "EXPECTED: the site equal to the stored API series on every shared date",
            "ACTION REQUIRED: compare the site with the API before extending the series"]))
    last = max(stored)
    added = sorted(d for d in site if d > last)
    merged = {**stored, **{d: site[d] for d in added}}
    return [{"date": d, "value": v} for d, v in sorted(merged.items())], added

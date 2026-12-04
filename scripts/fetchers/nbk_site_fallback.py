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


def _get(url: str, params: dict | None = None) -> requests.Response:
    resp = requests.get(url, headers=HEADERS, params=params, timeout=40)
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

"""National Bank of Kazakhstan fetcher.

Confirmed live 2026-08-30 (see config/sources.yaml -> agencies.nbk). Open Data
Repository base https://data.nationalbank.kz/api/v1 -- no auth/CAPTCHA on the
data-serving endpoints used here.
"""
from __future__ import annotations

import csv
import json
import re
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib import nbk_pages, raw_store, validation  # noqa: E402
from fetchers import nbk_site_fallback  # noqa: E402

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; KZEconDataPipeline/1.0; +https://github.com/)"}
SOURCE = "nbk"

BASE_RATE_URL = "https://data.nationalbank.kz/api/v1/data/base-rate"
RATES_CFM_URL = "https://nationalbank.kz/rss/get_rates.cfm"
# First date the per-date rates endpoint serves a TRUSTWORTHY value, probed 2026-09-01.
# The window itself opens a few days earlier, but 07.05.2021 is a Kazakhstan public holiday
# for which the endpoint substitutes the latest available rate (464.77, against neighbours of
# 426.99) instead of reporting no data -- so the series deliberately starts after it. The
# window also rolls forward, which is why the fetcher accumulates across runs rather than
# re-pulling a fixed recent window.
EXCHANGE_RATE_EARLIEST = date(2021, 5, 10)


_DOWNLOAD_CACHE: dict[tuple, requests.Response] = {}


def _download(url: str, params: dict | None = None) -> requests.Response:
    """GET once per process per (url, params): one NBK form carries up to seven
    series, each with its own fetcher -- the form used to be downloaded (and
    archived) once per series."""
    key = (url, tuple(sorted((params or {}).items())))
    if key not in _DOWNLOAD_CACHE:
        resp = requests.get(url, headers=HEADERS, params=params, timeout=30)
        resp.raise_for_status()
        _DOWNLOAD_CACHE[key] = resp
    return _DOWNLOAD_CACHE[key]


def fetch_base_rate() -> tuple[list[dict], dict]:
    """Base rate history. Verified live 2026-08-30: full history returned in one
    call (date-filter query params are silently ignored), JSON list of
    {effectiveDate, rate, corridorLower, corridorUpper}. Note this is an
    event-dated series (one row per rate CHANGE, not one row per calendar day) --
    the rate stays constant between MPC decisions, so gaps of several weeks
    between records are expected and not a data quality problem.
    """
    # FULL HISTORY (found 2026-09-25): the endpoint takes `from` and `to` -- BOTH are
    # required; with neither, or `from` alone, it returns the 15 latest decisions,
    # which is what the note below records. With both: 91 decisions from the
    # introduction of the rate on 2015-09-02 (12%, corridor 7-17), holds included.
    params = {"from": "2000-01-01", "to": (date.today().replace(year=date.today().year + 1)).isoformat()}
    try:
        resp = _download(BASE_RATE_URL, params)
    except requests.RequestException as exc:
        if not _api_down(exc):
            raise
        return _base_rate_from_site(exc)
    content = resp.content
    today = date.today()
    raw_store.save_raw_bytes(SOURCE, "BASE_RATE", today, "json", content)
    raw_store.write_download_manifest(SOURCE, "BASE_RATE", today, {
        "downloaded_at": datetime.now().isoformat(), "source_url": BASE_RATE_URL, "params": params,
    })

    data = resp.json()
    if not isinstance(data, list) or not data or "effectiveDate" not in data[0] or "rate" not in data[0]:
        raise validation.StructuralChangeError(
            "\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/BASE_RATE",
                "WHAT CHANGED: response is no longer a list of {effectiveDate, rate, ...} objects",
                "EXPECTED: JSON list with effectiveDate and rate fields",
                f"ACTUAL: {str(data)[:300]}",
                f"ACTION REQUIRED: inspect {BASE_RATE_URL} and update scripts/fetchers/nbk.py",
            ])
        )

    fresh = {row["effectiveDate"]: float(row["rate"]) for row in data}
    # Accumulated: this endpoint returns a FIXED window of the 15 most recent
    # decisions and ignores every paging/date parameter tried (verified 2026-09-01),
    # so without merging, each decision falls out of the series as newer ones land.
    # NOT collapsed: the endpoint returns one row per MPC DECISION, and a decision to
    # hold the rate is itself an event worth keeping. Collapsing repeats here dropped 15
    # decisions to 6 distinct levels, discarding every hold.
    records = _merge_accumulated("BASE_RATE", fresh)
    manifest = {
        "frequency": "irregular",  # MPC decision dates, ~49 days apart -- see the note below
        "source_url": BASE_RATE_URL,
        "dataset_id": "base-rate",
        "note": "event-dated (rate valid until the next MPC decision), not literal daily observations",
    }
    return records, manifest


def _api_down(exc: Exception) -> bool:
    """The API did not answer (no connection, timeout, 5xx) -- the case the site fallback is for. A 4xx is an
    answer: the request or the API changed, and that must surface, not be hidden behind the fallback."""
    if isinstance(exc, requests.HTTPError):
        return exc.response is not None and exc.response.status_code >= 500
    return isinstance(exc, (requests.ConnectionError, requests.Timeout))


def _base_rate_from_site(exc: Exception) -> tuple[list[dict], dict]:
    """BASE_RATE while the API does not answer: the decisions on NBK's schedule page
    (fetchers/nbk_site_fallback.py), merged into the stored series like the API's."""
    decisions, urls = nbk_site_fallback.base_rate_decisions(_load_processed_series("BASE_RATE"))
    records = _merge_accumulated("BASE_RATE", decisions)
    return records, {
        "frequency": "irregular", "source_url": urls, "dataset_id": "base-rate (site schedule fallback)",
        "note": f"event-dated (rate valid until the next MPC decision). The API did not answer ({type(exc).__name__}): "
                "this run read the decisions of this year and last from NBK's page «График принятия решений по базовой "
                "ставке», whose dates are the API's effectiveDate (equal on all 81 shared decisions, checked 2026-12-04).",
    }


# Site fallbacks for the series below (added 2026-12-11, fetchers/nbk_site_fallback.py «loans, deposits, expectations»):
# when the API does not answer, the stored series is kept and the site's later dates are added, after checking that
# the site and the store agree on every shared date. Series with date_basis next_period_start are stored under the
# covered month; they go back to the API's dating (a month later) before the merge, as fresh API records would be.
SITE_FALLBACK_SOURCES = {
    "LENDING_RATE": "sheet «Ставки» of NBK's file «Кредиты банковского сектора экономике, январь-…» (row «По всем кредитам», tenge)",
    "LOAN_RATE_ISSUED": "NBK's file «Ставки вознаграждения по кредитам, выданным БВУ» (tenge columns)",
    "LOANS": "NBK's file «Кредиты банковского сектора экономике» (tenge / foreign-currency rows of business and households)",
    "HOUSEHOLD_DEPOSITS": "the records of NBK's page «Вклады населения в банках Казахстана»",
    "INFLATION_EXPECTATIONS": "MEDIAN.EXPECTED_12M of NBK's survey file «Результаты опроса по инфляционным ожиданиям», "
                              "rounded to one decimal as the API publishes it",
}


def _api_or_site(indicator_id: str, api_call, site_call):
    """The API's series; when the API does not answer, `site_call(exc)`."""
    try:
        return api_call()
    except requests.RequestException as exc:
        if not _api_down(exc):
            raise
        return site_call(exc)


def _series_from_site(indicator_id: str, exc: Exception, site: dict[str, float], url: str, source_key: str,
                      tolerance: float, next_period_dating: bool = False, ndigits: int | None = None) -> tuple[list[dict], dict]:
    """The stored series extended with the site's later dates (nbk_site_fallback.extend_series). `site` is keyed by
    the API's report_date, or by the covered month when `next_period_dating` (then both go a month forward)."""
    from lib import periods
    stored = _load_processed_series(indicator_id)
    if next_period_dating:
        stored = {periods.shift_forward_one_period(d, "monthly"): v for d, v in stored.items()}
        site = {periods.shift_forward_one_period(d, "monthly"): v for d, v in site.items()}
    if ndigits is not None:
        site = {d: round(v, ndigits) for d, v in site.items()}
    records, added = nbk_site_fallback.extend_series(indicator_id, stored, site, tolerance)
    shown = [periods.shift_back_one_period(d, "monthly") for d in added] if next_period_dating else added
    return records, {
        "frequency": "monthly", "source_url": url, "dataset_id": f"site fallback ({source_key})",
        "note": f"The API did not answer ({type(exc).__name__}): the stored API series is kept and "
                f"{', '.join(shown) or 'no date'} added from {SITE_FALLBACK_SOURCES[source_key]} "
                "(equal to the API on every shared date, checked in this run); the API's figure replaces it when the API answers again.",
    }


def _fill_loan_months(indicator_id: str, result: tuple[list[dict], dict]) -> tuple[list[dict], dict]:
    """Months missing inside the form-445 series, from NBK's monthly file «Кредиты банковского сектора экономике»
    (added 2026-12-11): the API gives only quarter ends for 2022-01..2023-07 (2022-01, -04, -07, -10, 2023-01, -04, -07)
    and the file every month from 2022-01, equal to the API on all 45 shared dates to 1 mln KZT. Only months strictly
    between the series' first and last date are added, and only when every shared date agrees; otherwise, or when the
    site cannot be read, the series is returned as it is (with a warning)."""
    records, manifest = result
    try:
        values, url = nbk_site_fallback.loans_stock()
    except Exception as exc:  # noqa: BLE001 -- the fill is a supplement; the series stands without it
        print(f"::warning title=Monthly loans not filled::{indicator_id}: {type(exc).__name__}: {exc}", file=sys.stderr)
        return result
    site = values.get(indicator_id, {})
    own = {r["date"]: float(r["value"]) for r in records}
    shared = set(own) & set(site)
    differ = sorted(d for d in shared if abs(own[d] - site[d]) > 1.0)
    if not shared or differ:
        print(f"::warning title=Monthly loans not filled::{indicator_id}: {len(differ)} of {len(shared)} shared months differ"
              f" from {url}", file=sys.stderr)
        return result
    gaps = sorted(d for d in site if min(own) < d < max(own) and d not in own)
    if not gaps:
        return result
    filled = sorted(records + [{"date": d, "value": site[d]} for d in gaps], key=lambda r: r["date"])
    note = (f"{manifest.get('note', '')} Months the API lacks ({gaps[0][:7]}..{gaps[-1][:7]}, {len(gaps)}) from NBK's monthly "
            f"file «Кредиты банковского сектора экономике» ({url}), equal to the API on all {len(shared)} shared dates.").strip()
    return filled, {**manifest, "note": note}


def _household_deposits_from_site(indicator_id: str, exc: Exception) -> tuple[list[dict], dict]:
    values, url = nbk_site_fallback.household_deposits()
    return _series_from_site(indicator_id, exc, values[indicator_id], url, "HOUSEHOLD_DEPOSITS", 1.0)


def _loans_from_site(indicator_id: str, exc: Exception) -> tuple[list[dict], dict]:
    values, url = nbk_site_fallback.loans_stock()
    return _series_from_site(indicator_id, exc, values[indicator_id], url, "LOANS", 1.0)


def _assert_no_isolated_spike(ordered: list[dict]) -> None:
    """Raise if a point spikes away from both neighbours and back again.

    This guards against the source substituting a wrong LEVEL for a date it does
    not actually publish. Observed live 2026-09-01: 07.05.2021 -- a Kazakhstan
    public holiday, and the first date inside the endpoint's window -- came back
    as 464.77, the latest rate available at request time, instead of the
    "информации нет" the endpoint returns for dates outside the window. Both
    neighbouring days were 426.99. Nothing inside that single response looked
    wrong: it was self-consistent, carrying change=+37.78, which reconstructs
    426.99 exactly.

    An isolated spike is the signature. Real tenge devaluations are sustained
    moves, not one-day round trips -- checked against Feb-Mar 2022, where the
    rate ran 428 -> 503 over two weeks and this check stays silent, and against
    the full 1364-point backfill, where it fires on nothing.
    """
    for i in range(1, len(ordered) - 1):
        a, b, c = ordered[i - 1]["value"], ordered[i]["value"], ordered[i + 1]["value"]
        if not a or not b:
            continue
        left = (b / a - 1) * 100
        right = (c / b - 1) * 100
        if abs(left) > 5 and abs(right) > 5 and left * right < 0:
            raise validation.StructuralChangeError(
                "\n".join([
                    "STRUCTURAL CHANGE DETECTED in nbk/EXCHANGE_RATE",
                    f"WHAT CHANGED: isolated spike at {ordered[i]['date']} -- "
                    f"{a} -> {b} -> {c} ({left:+.2f}% then {right:+.2f}%)",
                    "EXPECTED: the tenge moves in sustained steps, not one-day spikes that reverse",
                    "ACTUAL: this is the signature of the endpoint returning the latest available "
                    "rate for a date it does not publish, instead of reporting no data",
                    f"ACTION REQUIRED: compare {ordered[i]['date']} in {OFFICIAL_RATES_REPORT_URL} with its neighbours, "
                    "compare it against its neighbours, and exclude the date if the source is "
                    "substituting a value",
                ])
            )


# ---------------------------------------------------------------------------
# OFFICIAL RATES FROM THE NBK ARCHIVE REPORT (2026-09-25). The page behind «Ежедневные
# официальные (рыночные) курсы валют» answers a date range for several currencies in
# one request: .../report?rates[]=5&rates[]=6&rates[]=8&rates[]=16&beginDate=DD.MM.YYYY
# &endDate=DD.MM.YYYY -> an HTML table, one row per CALENDAR day (weekend days carry the
# Friday-set rate), a quantity and a rate column per currency. Coverage from 1999-10-19.
# It replaced one-request-per-date get_rates.cfm, whose window only reached back to May
# 2021: all 1 386 points of the accumulated USD series equal the archive, and the archive
# carries 07.05.2021 correctly (426.99, where get_rates.cfm substituted 464.77). The one
# real hole, 2023-07-28..2023-08-21, is a hole in both.
# Each run asks for the last EXCHANGE_RATE_REFRESH_DAYS days and accumulates, so the
# daily raw copy stays small; the history before that was loaded once, on 2026-09-25,
# from the full 1999-2026 report archived under raw/nbk/.
# Weekdays only, as before: weekend rows are the Friday rate carried forward.
# ---------------------------------------------------------------------------
OFFICIAL_RATES_REPORT_URL = ("https://nationalbank.kz/ru/exchangerates/"
                             "ezhednevnye-oficialnye-rynochnye-kursy-valyut/report")
OFFICIAL_RATE_CURRENCIES = {  # code: (the report's currency id, its column header)
    "USD": ("5", "ДОЛЛАР США"), "EUR": ("6", "ЕВРО"),
    "CNY": ("8", "КИТАЙСКИЙ ЮАНЬ"), "RUB": ("16", "РОССИЙСКИЙ РУБЛЬ"),
}
EXCHANGE_RATE_REFRESH_DAYS = 45
# The report's first rows, 1999-10-19..21, are malformed for every currency but USD (EUR
# 54 -> 65 -> 160, CNY 65 -> 4 -> 5.21, RUB 56 -> 5.23) and are followed by a gap to
# 1999-11-17, from which all four run plausibly (EUR 146.76, CNY 16.89, RUB 5.28).
OFFICIAL_RATES_FIRST_DATE = "1999-11-01"
_OFFICIAL_RATES_CACHE: dict[str, dict[str, dict[str, float]]] = {}


def parse_official_rates_report(html: str) -> dict[str, dict[str, float]]:
    """{currency code: {ISO date: KZT per ONE unit}} from the report's table."""
    table = re.search(r"<table[^>]*>(.*?)</table>", html, re.S)
    if not table:
        return {}
    heads = [re.sub(r"\s+", " ", h).strip() for h in re.findall(r"<th[^>]*>(.*?)</th>", table.group(1), re.S)]
    columns = {}  # code -> index of its rate column in a data row
    for code, (_, header) in OFFICIAL_RATE_CURRENCIES.items():
        if header in heads:
            columns[code] = heads.index(header)
    out: dict[str, dict[str, float]] = {code: {} for code in columns}
    for row in re.findall(r"<tr>(.*?)</tr>", table.group(1), re.S):
        cells = [re.sub(r"<[^>]+>", "", c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if not cells or not re.match(r"^\d{4}-\d{2}-\d{2}$", cells[0]):
            continue
        for code, i in columns.items():
            try:
                quantity, rate = float(cells[i - 1].replace(",", ".")), float(cells[i].replace(",", "."))
            except (IndexError, ValueError):
                continue
            if quantity > 0:
                out[code][cells[0]] = round(rate / quantity, 6)
    return out


def _official_rates(begin: date | None = None, end: date | None = None,
                    raw_id: str = "EXCHANGE_RATES_OFFICIAL") -> dict[str, dict[str, float]]:
    """The report for begin..end (default: the last EXCHANGE_RATE_REFRESH_DAYS days to
    today), once per process. `raw_id` keeps a fixed historical window (the archive overlap,
    ARCHIVE_OVERLAP_*) apart from the daily window in the raw store."""
    today = date.today()
    begin = begin or today - timedelta(days=EXCHANGE_RATE_REFRESH_DAYS)
    end = end or today
    key = f"{begin.isoformat()}/{end.isoformat()}"
    if key not in _OFFICIAL_RATES_CACHE:
        params = [("rates[]", cid) for cid, _ in OFFICIAL_RATE_CURRENCIES.values()]
        params += [("beginDate", begin.strftime("%d.%m.%Y")), ("endDate", end.strftime("%d.%m.%Y"))]
        resp = requests.get(OFFICIAL_RATES_REPORT_URL, headers=HEADERS, params=params, timeout=120)
        resp.raise_for_status()
        path = raw_store.save_raw_bytes(SOURCE, raw_id, today, "html", resp.content)
        raw_store.write_download_manifest(SOURCE, raw_id, today, {
            "downloaded_at": datetime.now().isoformat(), "source_url": OFFICIAL_RATES_REPORT_URL,
            "raw_file": path.name, "params": params,
            "read_by": "EXCHANGE_RATE, EXCHANGE_RATE_EUR, EXCHANGE_RATE_CNY, EXCHANGE_RATE_RUB"})
        _OFFICIAL_RATES_CACHE[key] = parse_official_rates_report(resp.content.decode("utf-8", "replace"))
    return _OFFICIAL_RATES_CACHE[key]


def _fetch_official_rate(code: str, indicator_id: str, begin: date | None = None) -> tuple[list[dict], dict]:
    fresh = {d: v for d, v in _official_rates(begin).get(code, {}).items()
             if date.fromisoformat(d).weekday() < 5 and d >= OFFICIAL_RATES_FIRST_DATE}
    # Before the report's first usable day (1999-11-17) the NBK archive 1993-1999 takes over,
    # checked day by day against the report where both publish (see _archive_splice).
    history, history_note = _archive_splice(code, indicator_id)
    # Weekdays only, the stored history included: rows written for a Saturday or Sunday by an
    # earlier fetcher (2026-08-22/23 and 08-29/30 repeated Friday's USD rate) are dropped, so a
    # monthly mean is over the same days as the NBK's.
    records = [r for r in _merge_accumulated(indicator_id, {**history, **fresh})
               if date.fromisoformat(r["date"]).weekday() < 5]
    if not records:
        raise validation.StructuralChangeError("\n".join([
            f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id}",
            f"WHAT CHANGED: no {code} column (header {OFFICIAL_RATE_CURRENCIES[code][1]!r}) or no rows in the report, "
            "and no previously processed history",
            f"ACTION REQUIRED: inspect {OFFICIAL_RATES_REPORT_URL} and update scripts/fetchers/nbk.py",
        ]))
    # The spike guard was written for get_rates.cfm, which substituted the latest rate for a
    # date it did not publish. It runs on the dollar's last 60 days only: over the history it
    # fires on 2015-08-25 (252.47 -> 218.61 -> 230.11), which is real -- EUR, CNY and RUB,
    # cross rates through the dollar, fall in the same proportion that day.
    if code == "USD":
        recent = (date.today() - timedelta(days=60)).isoformat()
        _assert_no_isolated_spike([r for r in records if r["date"] in fresh and r["date"] >= recent])
    manifest = {
        "frequency": "daily", "source_url": OFFICIAL_RATES_REPORT_URL,
        "dataset_id": f"official-rates-report/{code}",
        "history_source_url": OFFICIAL_RATES_ARCHIVE_URL,
        "note": f"Official NBK {code}/KZT rate, KZT per one {code}, weekdays (the rate in force on the day). "
                f"From 1999-11-17: the NBK daily report (its first rows, 1999-10-19..21, are malformed). "
                f"Accumulated: each run reads the last {EXCHANGE_RATE_REFRESH_DAYS} days of the report and merges "
                "them with the processed history, which was loaded in full on 2026-09-25. No rate is published for "
                f"2023-07-28..2023-08-21. {history_note}",
    }
    return records, manifest


# ---------------------------------------------------------------------------
# EXCHANGE_RATE_AVG (added 2026-11-26): the NBK's own published monthly average of the
# official USD/KZT rate, one file per year on «Официальные курсы» (2017-2022 PDF, 2023- xlsx;
# a row per currency: January, February, March, Q1, April, ..., Q4, year). It is not the
# weekday mean of EXCHANGE_RATE: the two differ by up to 0.7 % in volatile months (2020-03),
# and in 2023-08, when the daily report publishes no rate for 2023-07-28..2023-08-21, the
# weekday mean is 459.82 against the NBK's 451.94.
# ---------------------------------------------------------------------------
OFFICIAL_RATES_AVG_PAGE = "https://nationalbank.kz/ru/news/oficialnye-kursy"
OFFICIAL_RATES_AVG_FIRST_YEAR = 2017
_RU_MONTHS = ["январ", "феврал", "март", "апрел", "май", "июн", "июл", "август", "сентябр", "октябр", "ноябр", "декабр"]


def official_avg_year_links(page_html: str) -> dict[int, str]:
    """{year: absolute file URL} for the «YYYY год» links of the page."""
    import html as _html
    out = {}
    for href, text in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', page_html, re.S):
        t = _html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", text))).strip()
        m = re.fullmatch(r"(20\d\d) год", t)
        if m and int(m.group(1)) >= OFFICIAL_RATES_AVG_FIRST_YEAR:
            out.setdefault(int(m.group(1)), href if href.startswith("http") else "https://nationalbank.kz" + href)
    return out


def parse_official_avg_file(content: bytes, year: int, code: str = "USD") -> dict[str, float]:
    """{YYYY-MM-01: monthly average} of one year's file; quarters and the year are not kept."""
    out: dict[str, float] = {}
    if content[:4] == b"%PDF":
        import io
        from pypdf import PdfReader
        text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(content)).pages)
        for line in text.splitlines():
            m = re.search(rf"\b{code}\b\s+(.*)$", line)
            if not m:
                continue
            nums = [float(x.replace(",", ".")) for x in re.findall(r"\d+,\d+", m.group(1))]
            if len(nums) != 17:   # 12 months + 4 quarters + the year, a complete year only
                continue
            months = [v for i, v in enumerate(nums[:16]) if i % 4 != 3]
            out = {f"{year}-{mo:02d}-01": v for mo, v in enumerate(months, 1)}
            break
        return out
    import io
    import openpyxl
    ws = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True).worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    head = next((r for r in rows if any(isinstance(c, str) and c.strip().lower().startswith("январ") for c in r)), None)
    row = next((r for r in rows if any(isinstance(c, str) and c.strip() == code for c in r)), None)
    if head is None or row is None:
        return out
    for i, h in enumerate(head):
        if not isinstance(h, str):
            continue
        mo = next((k for k, stem in enumerate(_RU_MONTHS, 1) if h.strip().lower().startswith(stem)), None)
        v = row[i] if i < len(row) else None
        if mo and isinstance(v, (int, float)):
            out[f"{year}-{mo:02d}-01"] = float(v)
    return out


def fetch_exchange_rate_avg() -> tuple[list[dict], dict]:
    """NBK monthly average of the official USD/KZT rate, from 2017-01."""
    today = date.today()
    resp = requests.get(OFFICIAL_RATES_AVG_PAGE, headers=HEADERS, timeout=120)
    resp.raise_for_status()
    links = official_avg_year_links(resp.content.decode("utf-8", "replace"))
    missing = [y for y in range(OFFICIAL_RATES_AVG_FIRST_YEAR, today.year) if y not in links]
    if missing:
        raise validation.StructuralChangeError("\n".join([
            "STRUCTURAL CHANGE DETECTED in nbk/EXCHANGE_RATE_AVG",
            f"WHAT CHANGED: no «YYYY год» link for {missing} on {OFFICIAL_RATES_AVG_PAGE}",
            "ACTION REQUIRED: inspect the page and update official_avg_year_links in scripts/fetchers/nbk.py",
        ]))
    values: dict[str, float] = {}
    for year, url in sorted(links.items()):
        r = requests.get(url, headers=HEADERS, timeout=120)
        r.raise_for_status()
        ext = "pdf" if r.content[:4] == b"%PDF" else "xlsx"
        path = raw_store.save_raw_bytes(SOURCE, f"EXCHANGE_RATE_AVG_{year}", today, ext, r.content)
        raw_store.write_download_manifest(SOURCE, f"EXCHANGE_RATE_AVG_{year}", today, {
            "downloaded_at": datetime.now().isoformat(), "source_url": url, "raw_file": path.name,
            "page_url": OFFICIAL_RATES_AVG_PAGE})
        got = parse_official_avg_file(r.content, year)
        if year < today.year and len(got) != 12:
            raise validation.StructuralChangeError("\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/EXCHANGE_RATE_AVG",
                f"WHAT CHANGED: {len(got)} months of USD read from the {year} file ({url}), a complete year has 12",
                "ACTION REQUIRED: inspect the file layout and update parse_official_avg_file in scripts/fetchers/nbk.py",
            ]))
        values.update(got)
    records = [{"date": d, "value": v} for d, v in sorted(values.items())]
    manifest = {
        "frequency": "monthly", "source_url": OFFICIAL_RATES_AVG_PAGE,
        "dataset_id": "official-rates-average/USD",
        "note": "NBK monthly average of the official USD/KZT rate, KZT per USD, as published in the NBK's yearly files "
                "«Официальные обменные курсы иностранных валют в YYYY году» (2017-2022 PDF, from 2023 xlsx). "
                "Not the weekday mean of EXCHANGE_RATE (differs by up to 0.7 % in volatile months and by 1.7 % in "
                "2023-08, when the daily report has no rate for 2023-07-28..2023-08-21).",
    }
    return records, manifest


def fetch_exchange_rate_usd() -> tuple[list[dict], dict]:
    """Official daily USD/KZT rate, weekdays, from 1993-11-18 (the NBK archive before 1999-11-17)."""
    return _fetch_official_rate("USD", "EXCHANGE_RATE")


def fetch_exchange_rate_eur() -> tuple[list[dict], dict]:
    return _fetch_official_rate("EUR", "EXCHANGE_RATE_EUR")


def fetch_exchange_rate_cny() -> tuple[list[dict], dict]:
    return _fetch_official_rate("CNY", "EXCHANGE_RATE_CNY")


def fetch_exchange_rate_rub() -> tuple[list[dict], dict]:
    return _fetch_official_rate("RUB", "EXCHANGE_RATE_RUB")


# ---------------------------------------------------------------------------
# OFFICIAL RATES 1993-1999 FROM THE NBK ARCHIVE (2026-09-28). The report above serves
# nothing usable before 1999-11-17. The NBK publishes the earlier official rates as one
# workbook, «Архив официальных курсов валют с 1993 по 1999» (OFFICIAL_RATES_ARCHIVE_URL,
# file "dlia saita s 9399rus.xls"):
#   sheet '1993-1998': one row per EFFECTIVE DATE («Дата вступления в силу»), 1993-11-18
#     (the tenge's first day) .. 1998-12-28; rates set about twice a week to 1995, weekly
#     (Mondays) from late 1995. A row of month-name/1st-of-month with no values heads each
#     month. Codes in row «ATS AUD BEF** ...»; asterisks give the quantity: ** per 10,
#     *** per 100, **** per 1000 (footnotes at the bottom). '-' = no rate in force.
#   sheet '1999': one row per date or per span of days ('4-8.01.1999', '24,25,26.11.1999'),
#     daily from the float of 1999-04-05; quantity in the Russian name ('10 бельг. франков').
#     The yuan is coded CHY. One label, '4.05.2002' between 06.05 and '8-10.05.1999', is a
#     typo for 07.05.1999 (ARCHIVE_LABEL_FIXES).
# The archive is turned into the pipeline's definition -- the rate in force on each weekday,
# weekends dropped (the report's weekend rows repeat Friday) -- and spliced in BEFORE the
# report's first day. Where both publish (1999-11-17..1999-12-31: 33 weekdays) every value
# must be equal, or the fetcher stops (StructuralChangeError): verified 2026-09-28 for USD,
# EUR, CNY and RUB, 0 differences.
#   USD from 1993-11-18. End of year: 1993 6.31, 1994 54.26, 1995 63.95, 1996 73.30,
#     1997 75.55, 1998 83.80; the float of April 1999: 87.50 (to Fri 02.04) -> 100.00
#     (05.04) -> 118.00 (07.04) -> 114.00 (mid-April) -> 138.20 at end-1999.
#   RUB from 1993-11-18, in KZT per ONE NEW (post-1998) rouble throughout. Until 1997-12-31
#     the archive quotes per 1000 roubles (footnote: «номинал 1*1000 действовал до 1 января
#     1998 года»); Russia redenominated 1000:1 on 1998-01-01, so the figure per 1000 old
#     roubles IS the price of one new rouble and is stored as printed -- 13.00 at 29.12.1997
#     and 13.00 at 05.01.1998, no break. (Restating in old roubles would put 0.013 before
#     1998 and a 1000x step into the series.)
#   CNY from 1996-02-05 ('-' before); the week from 1996-05-13 is '- -' in the source and
#     stays a hole (1996-05-13..17).
#   EUR from 1999-01-04 only. Before 1999 the archive carries the ECU and the Deutsche mark,
#     neither of which is the euro (the ECU was a basket including sterling; converting
#     DEM at 1.95583 would be a synthetic series, not an NBK rate) -- not spliced.
# Monthly means of this weekday series match the NBK's published monthly averages (yearly
# «Официальные курсы валют в среднем за период» PDFs) within 0.05 in all but three months
# (1994-01 7.99 vs 8.17, 1997-01 74.58 vs 74.70, 1998-01 76.04 vs 76.09); IMF IFS KAZ
# XDC_USD PA_RT equals 7.99 for 1994-01, and every end-of-month value equals IFS EOP_RT.
# The same workbook feeds the dims EXCHANGE_RATES_OFFICIAL_MONTHLY for the 11 of its 18 currencies
# the archive carries (fetchers/nbk_fx.py: official_rates_archive_sheets, min_printed).
# ---------------------------------------------------------------------------
OFFICIAL_RATES_ARCHIVE_URL = "https://nationalbank.kz/file/download/22756"
ARCHIVE_SHEETS = ("1993-1998", "1999")
ARCHIVE_END = date(1999, 12, 31)
ARCHIVE_CODE_ALIASES = {"RUR": "RUB", "CHY": "CNY", "SDR": "XDR"}
ARCHIVE_LABEL_FIXES = {("1999", "4.05.2002"): date(1999, 5, 7)}
ARCHIVE_ASTERISK_UNITS = {2: 10, 3: 100, 4: 1000}
ARCHIVE_REDENOMINATION = {"RUB": (date(1998, 1, 1), 1000)}  # (date of the new unit, old units per new one)
# The report is read back over this window and must equal the archive on every day both carry.
ARCHIVE_OVERLAP_BEGIN, ARCHIVE_OVERLAP_END = date(1999, 11, 1), date(1999, 12, 31)
ARCHIVE_MIN_OVERLAP_DAYS = 20
_ARCHIVE_CACHE: dict[str, object] = {}

_ARCHIVE_LABEL = re.compile(r"^\s*(\d{1,2})(?:\s*[-,]\s*\d{1,2})*\s*\.\s*(\d{1,2})\s*\.\s*(\d{4})\s*$")


def _archive_structural(what: str, action: str = "") -> validation.StructuralChangeError:
    return validation.StructuralChangeError("\n".join([
        "STRUCTURAL CHANGE DETECTED in nbk/EXCHANGE_RATE (archive 1993-1999)",
        f"WHAT CHANGED: {what}",
        f"ACTION REQUIRED: {action or f'inspect {OFFICIAL_RATES_ARCHIVE_URL} and update scripts/fetchers/nbk.py'}",
    ]))


def archive_sheet_rows(content: bytes) -> dict[str, list[list]]:
    """{sheet name: rows} of the archive workbook. Column A becomes a `date` where the cell
    is an Excel date (or a date serial); every other cell keeps xlrd's value (float or text)."""
    import xlrd
    wb = xlrd.open_workbook(file_contents=content)
    out = {}
    for sh in wb.sheets():
        rows = []
        for r in range(sh.nrows):
            row = []
            for c in range(sh.ncols):
                cell = sh.cell(r, c)
                if c == 0 and (cell.ctype == xlrd.XL_CELL_DATE
                               or (cell.ctype == xlrd.XL_CELL_NUMBER and 30000 < cell.value < 40000)):
                    row.append(xlrd.xldate_as_datetime(cell.value, wb.datemode).date())
                else:
                    row.append(cell.value)
            rows.append(row)
        out[sh.name] = rows
    return out


def _archive_label_date(sheet: str, label) -> date | None:
    """Start date of a row label: an Excel date, 'DD.MM.YYYY', or a span '4-8.01.1999' /
    '24,25,26.11.1999' (the first day). None for month headers, notes and blanks."""
    if isinstance(label, date):
        return label
    text = str(label).strip()
    if (sheet, text) in ARCHIVE_LABEL_FIXES:
        return ARCHIVE_LABEL_FIXES[(sheet, text)]
    m = _ARCHIVE_LABEL.match(text)
    if not m:
        return None
    return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))


def _archive_number(v) -> float | None:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    text = str(v).strip().replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None        # '-', '- -', '' -- no rate in force


def _archive_header(rows: list[list], sheet: str) -> int:
    for i, row in enumerate(rows[:15]):
        if any(re.sub(r"[^A-Z]", "", str(v)) == "USD" for v in row[1:]):
            return i
    raise _archive_structural(f"sheet {sheet!r}: no header row with the code USD in its first 15 rows")


def parse_official_rates_archive(sheets: dict[str, list[list]],
                                 min_printed: float | None = None) -> dict[str, list[tuple[date, float | None]]]:
    """{ISO code: [(effective date, KZT per ONE unit or None), ...]} in sheet order.

    Quantities: sheet '1993-1998' by the asterisks after the code, sheet '1999' by the number
    that opens the Russian name. Redenominated currencies (ARCHIVE_REDENOMINATION: the
    rouble) are restated in NEW units throughout. With `min_printed`, a figure printed below
    it (before division by the quantity) counts as no rate -- the precision rule of
    fetchers/nbk_fx.py (two decimals: 0.26 per 1000 Turkish lira is +-2%)."""
    for name in ARCHIVE_SHEETS:
        if name not in sheets:
            raise _archive_structural(f"no sheet {name!r} (sheets: {sorted(sheets)})")
    out: dict[str, list[tuple[date, float | None]]] = {}
    last_date: date | None = None
    for name in ARCHIVE_SHEETS:
        rows = sheets[name]
        h = _archive_header(rows, name)
        codes, units = [], []
        for c, raw_code in enumerate(rows[h]):
            code = re.sub(r"[^A-Z]", "", str(raw_code))
            codes.append(ARCHIVE_CODE_ALIASES.get(code, code))
            if name == "1993-1998":
                units.append(ARCHIVE_ASTERISK_UNITS.get(str(raw_code).count("*"), 1))
            else:
                m = re.match(r"\s*(\d+)\s", str(rows[h - 1][c]) if h > 0 and c < len(rows[h - 1]) else "")
                units.append(int(m.group(1)) if m else 1)
        if name == "1993-1998":
            notes = " ".join(str(r[0]) for r in rows[h + 1:] if r and isinstance(r[0], str))
            if "до 1 января 1998" not in notes or "за 1000" not in notes:
                raise _archive_structural(
                    "sheet '1993-1998' no longer carries the footnote on the rouble's quantity "
                    "(«за 1000 единиц ... номинал 1*1000 действовал до 1 января 1998 года»)",
                    "re-check how the archive quotes RUR before 1998 before trusting the RUB history")
        for row in rows[h + 1:]:
            if not row:
                continue
            d = _archive_label_date(name, row[0])
            if d is None:
                continue
            values = row[1:]
            if all(str(v).strip() == "" for v in values):
                continue          # month header row
            if d.year != int(name[-4:]) and not (name == "1993-1998" and 1993 <= d.year <= 1998):
                raise _archive_structural(f"sheet {name!r}: row label {row[0]!r} reads as {d}, outside the sheet's years")
            if last_date is not None and d < last_date:
                raise _archive_structural(f"sheet {name!r}: row {row[0]!r} ({d}) comes before the previous row ({last_date})")
            last_date = d
            for c in range(1, len(row)):
                code = codes[c]
                if not code:
                    continue
                v = _archive_number(row[c])
                per_unit = None
                if v is not None and min_printed is not None and v < min_printed:
                    v = None
                if v is not None:
                    quantity = units[c]
                    redenom = ARCHIVE_REDENOMINATION.get(code)
                    if redenom:
                        # before the redenomination the quote is per `quantity` OLD units, i.e. per
                        # quantity/ratio NEW ones; from that date it is per ONE new unit (the
                        # sheet's asterisk no longer applies -- footnote ****)
                        quantity = quantity / redenom[1] if d < redenom[0] else 1
                    per_unit = round(v / quantity, 6)
                out.setdefault(code, []).append((d, per_unit))
    return out


def archive_weekday_series(schedule: dict[str, list[tuple[date, float | None]]],
                           end: date = ARCHIVE_END) -> dict[str, dict[str, float]]:
    """The rate IN FORCE on each weekday -- the pipeline's EXCHANGE_RATE definition -- from the
    effective-date schedule: a rate holds from its date until the next row; None ('-') leaves a
    hole until the next quoted rate. A currency the last sheet does not quote ends with its
    last sheet's year."""
    last_year = end.year
    out: dict[str, dict[str, float]] = {}
    for code, points in schedule.items():
        steps: dict[date, float | None] = {}
        for d, v in points:
            steps[d] = v                  # a repeated date: the later row wins
        quoted = [d for d, v in steps.items() if v is not None]
        if not quoted:
            continue
        stop = end if max(quoted).year == last_year else date(max(quoted).year, 12, 31)
        keys = sorted(steps)
        day, i, cur, series = min(quoted), 0, None, {}
        while day <= stop:
            while i < len(keys) and keys[i] <= day:
                cur = steps[keys[i]]
                i += 1
            if cur is not None and day.weekday() < 5:
                series[day.isoformat()] = cur
            day += timedelta(days=1)
        out[code] = series
    return out


def check_archive_overlap(code: str, archive: dict[str, float], report: dict[str, float]) -> str:
    """First day of the report's usable series for `code`; raises unless the archive equals the
    report on every weekday of ARCHIVE_OVERLAP_* that both carry (and there are enough of them)."""
    rep = {d: v for d, v in report.items()
           if d >= OFFICIAL_RATES_FIRST_DATE and d <= ARCHIVE_OVERLAP_END.isoformat()
           and date.fromisoformat(d).weekday() < 5}
    if not rep:
        raise _archive_structural(
            f"the report returns no {code} rate for {OFFICIAL_RATES_FIRST_DATE}..{ARCHIVE_OVERLAP_END} "
            "to check the archive against")
    common = sorted(set(rep) & set(archive))
    diffs = [(d, archive[d], rep[d]) for d in common if abs(archive[d] - rep[d]) > 1e-6]
    if diffs or len(common) < ARCHIVE_MIN_OVERLAP_DAYS:
        shown = ", ".join(f"{d}: archive {a} vs report {b}" for d, a, b in diffs[:5])
        raise _archive_structural(
            f"{code}: the archive and the report disagree on {len(diffs)} of {len(common)} common weekdays "
            f"({ARCHIVE_OVERLAP_BEGIN}..{ARCHIVE_OVERLAP_END}; at least {ARCHIVE_MIN_OVERLAP_DAYS} needed, "
            f"0 differences expected){': ' + shown if shown else ''}",
            f"compare {OFFICIAL_RATES_ARCHIVE_URL} with {OFFICIAL_RATES_REPORT_URL} for late 1999 before splicing")
    return min(rep)


def official_rates_archive_sheets() -> dict[str, list[list]]:
    """Download (once per process), archive and open the NBK 1993-1999 workbook."""
    if "sheets" not in _ARCHIVE_CACHE:
        today = date.today()
        resp = requests.get(OFFICIAL_RATES_ARCHIVE_URL, headers=HEADERS, timeout=120)
        resp.raise_for_status()
        path = raw_store.save_raw_bytes(SOURCE, "EXCHANGE_RATES_ARCHIVE_1993_1999", today, "xls", resp.content)
        raw_store.write_download_manifest(SOURCE, "EXCHANGE_RATES_ARCHIVE_1993_1999", today, {
            "downloaded_at": datetime.now().isoformat(), "source_url": OFFICIAL_RATES_ARCHIVE_URL,
            "raw_file": path.name, "sha256": raw_store.sha256_of(resp.content),
            "read_by": "EXCHANGE_RATE, EXCHANGE_RATE_EUR, EXCHANGE_RATE_CNY, EXCHANGE_RATE_RUB (before 1999-11-17); "
                       "dims EXCHANGE_RATES_OFFICIAL_MONTHLY (fetchers/nbk_fx.py)"})
        try:
            _ARCHIVE_CACHE["sheets"] = archive_sheet_rows(resp.content)
        except Exception as exc:  # noqa: BLE001 -- not an xls any more
            raise _archive_structural(f"the file no longer opens as an .xls workbook ({exc})") from exc
    return _ARCHIVE_CACHE["sheets"]


def _official_rates_archive() -> dict[str, dict[str, float]]:
    """The NBK 1993-1999 workbook as weekday series (once per process)."""
    if "series" not in _ARCHIVE_CACHE:
        _ARCHIVE_CACHE["series"] = archive_weekday_series(parse_official_rates_archive(official_rates_archive_sheets()))
    return _ARCHIVE_CACHE["series"]


def _archive_splice(code: str, indicator_id: str) -> tuple[dict[str, float], str]:
    """Archive points for `code` before the report's first usable day, checked against the
    report on their overlap. A network failure is tolerated only when the processed history
    already reaches back before the report (it was spliced on an earlier run); a mismatch or
    a layout change always stops the fetcher."""
    try:
        archive = _official_rates_archive().get(code, {})
        report = _official_rates(ARCHIVE_OVERLAP_BEGIN, ARCHIVE_OVERLAP_END,
                                 raw_id="EXCHANGE_RATES_OFFICIAL_1999").get(code, {})
    except requests.RequestException as exc:
        stored = _load_processed_series(indicator_id)
        if stored and min(stored) < OFFICIAL_RATES_FIRST_DATE:
            print(f"nbk/{indicator_id}: archive 1993-1999 not reachable ({exc}); keeping the history already processed")
            return {}, "History before 1999-11-17 as processed earlier (the archive was not reachable on this run)."
        raise
    if not archive:
        raise _archive_structural(f"no {code} column in the archive")
    first = check_archive_overlap(code, archive, report)
    history = {d: v for d, v in archive.items() if d < first}
    return history, (f"Before {first}: the NBK archive of official rates 1993-1999 ({OFFICIAL_RATES_ARCHIVE_URL}), "
                     f"the rate in force on each weekday, from {min(history) if history else first}; equal to the report "
                     f"on every common weekday {first}..{ARCHIVE_OVERLAP_END} (enforced)."
                     + {"RUB": " KZT per one new rouble throughout: until 1997 the archive quotes per 1000 roubles, "
                               "which after the 1000:1 redenomination of 1998-01-01 is one new rouble.",
                        "EUR": " No euro before 1999-01-04; the archive's ECU and Deutsche mark are not spliced in.",
                        "CNY": " The archive quotes the yuan from 1996-02-05; no rate for 1996-05-13..17.",
                        }.get(code, ""))


# ---------------------------------------------------------------------------
# MONEY FROM THE NBK PAGE RECORDS (2026-09-25). The page «Денежная база и агрегаты
# широкой денежной массы» is fed by .../records?beginMount=1&beginYear=1990&endMount=12
# &endYear=YYYY -> JSON, one record per month from 1994-01: m_b_r_m (monetary base),
# m_0, m_1, m_2, m_3, million KZT, stocks at the END of the month in `reporting_date`
# (its year-month; the day is noise). Dated here "as at" the first day of the NEXT
# month, which is how open-data form 51 stamps the same stock and how these series were
# dated before. Form 51, used until now, starts in 2021-12 and carried WRONG M0-M3 for
# its first 13 report dates (2021-12-01..2022-12-01: M3 4.50 trn against 28.70 trn on
# the page); from 2023-01 the two agree on every month, and the monetary base on every
# month of the overlap. DEPOSITS_TOTAL is M3 - M0, an identity that held exactly in
# form 62's own figures.
# ---------------------------------------------------------------------------
MONEY_RECORDS_URL = ("https://nationalbank.kz/ru/monetarybase/"
                     "denezhnaya-baza-i-agregaty-shirokoy-denezhnoy-massy/records")
_MONEY_RECORDS: list[dict] = []


def _money_records() -> list[dict]:
    if not _MONEY_RECORDS:
        params = {"beginMount": 1, "beginYear": 1990, "endMount": 12, "endYear": date.today().year}
        resp = _download(MONEY_RECORDS_URL, params)
        raw_store.save_raw_bytes(SOURCE, "MONEY_RECORDS", date.today(), "json", resp.content)
        raw_store.write_download_manifest(SOURCE, "MONEY_RECORDS", date.today(), {
            "downloaded_at": datetime.now().isoformat(), "source_url": MONEY_RECORDS_URL, "params": params,
            "read_by": "MONETARY_BASE, M0, M1, M2, M3, DEPOSITS_TOTAL"})
        data = resp.json()
        if not isinstance(data, list) or not data or "m_3" not in data[0] or "reporting_date" not in data[0]:
            raise validation.StructuralChangeError("\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/MONEY_RECORDS",
                "WHAT CHANGED: the records endpoint no longer returns a list of {reporting_date, m_0..m_3, m_b_r_m}",
                f"ACTUAL: {str(data)[:300]}",
                f"ACTION REQUIRED: inspect {MONEY_RECORDS_URL} and update scripts/fetchers/nbk.py",
            ]))
        _MONEY_RECORDS.extend(data)
    return _MONEY_RECORDS


def money_as_at(reporting_date: str) -> str:
    """'2026-08-31 22:00:00' (the stock at the end of August) -> '2026-09-01'."""
    y, m = int(reporting_date[:4]), int(reporting_date[5:7])
    y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return f"{y:04d}-{m:02d}-01"


def _fetch_money(indicator_id: str, value_of, what: str) -> tuple[list[dict], dict]:
    by_date: dict[str, float] = {}
    for r in _money_records():
        v = value_of(r)
        if v is not None:
            by_date[money_as_at(r["reporting_date"])] = float(v)
    records = [{"date": d, "value": v} for d, v in sorted(by_date.items())]
    manifest = {
        "frequency": "monthly", "source_url": MONEY_RECORDS_URL, "dataset_id": f"nbk-money-records/{indicator_id}",
        "note": f"Million KZT, {what}, stock at the end of the month, dated as at the first day of the next "
                "month; from 1994 (NBK page records). Replaced open-data form 51 on 2026-09-25, whose "
                "2021-12..2022-12 values were wrong.",
    }
    return records, manifest


def fetch_monetary_base() -> tuple[list[dict], dict]:
    return _fetch_money("MONETARY_BASE", lambda r: r.get("m_b_r_m"), "monetary base (reserve money, broad)")


def fetch_m0() -> tuple[list[dict], dict]:
    return _fetch_money("M0", lambda r: r.get("m_0"), "M0 -- cash in circulation outside banks")


def fetch_m1() -> tuple[list[dict], dict]:
    return _fetch_money("M1", lambda r: r.get("m_1"), "M1")


def fetch_m2() -> tuple[list[dict], dict]:
    return _fetch_money("M2", lambda r: r.get("m_2"), "M2")


def fetch_m3() -> tuple[list[dict], dict]:
    return _fetch_money("M3", lambda r: r.get("m_3"), "M3 -- broad money")


def fetch_deposits_total() -> tuple[list[dict], dict]:
    return _fetch_money("DEPOSITS_TOTAL",
                        lambda r: (r["m_3"] - r["m_0"]) if r.get("m_3") is not None and r.get("m_0") is not None else None,
                        "resident deposits in depository organizations, total (M3 - M0)")


MONETARY_AGGREGATES_URL = "https://data.nationalbank.kz/api/v1/data"
MONETARY_AGGREGATES_FORM_ID = "51"

# Verified live 2026-08-30 by cross-checking numeric values against the human-facing
# table at https://nationalbank.kz/ru/monetarybase/denezhnaya-baza-i-agregaty-shirokoy-denezhnoy-massy
# (opened in a real browser -- the row labels aren't in any API response, only on that
# rendered page). Row numbering there matches row_code exactly ("4. M2", "5. M3
# (денежная масса)"), and the actual amounts line up 1:1 (e.g. row_code=4,
# report_date=2026-07-01 -> 48128860.58 vs the page's M2 column for the corresponding
# month -> 48 128 861). Note report_date in the API appears to be the 1st of the month
# AFTER the period the value describes (the page's own month labels are one month
# earlier than the API's report_date for the same number) -- we store report_date
# verbatim rather than guessing a shift, and record this observation in metadata.
ROW_CODE_M2 = "4"
ROW_CODE_M3 = "5"


ROW_CODE_MONETARY_BASE = "1"
ROW_CODE_M0 = "2"
ROW_CODE_M1 = "3"


RESERVES_NATFUND_FORM_ID = "34"

# formId=34 starts at 2018-01-01. NBK's site publishes the same table from 1995 (whole USD
# million); scripts/load_nbk_reserves_history.py stores it in data/reference/
# nbk_reserves_history.csv on the API's date convention. Only months before the API's first
# are prepended, and every month both carry must agree after rounding the API to whole numbers.
RESERVES_HISTORY_PATH = Path(__file__).resolve().parents[2] / "data" / "reference" / "nbk_reserves_history.csv"


def splice_reserves_history(indicator_id: str, column: str, records: list[dict],
                            path: Path = RESERVES_HISTORY_PATH) -> list[dict]:
    if not path.exists() or not records:
        return records
    with path.open(encoding="utf-8") as f:
        hist = {r["date"]: float(r[column]) for r in csv.DictReader(f) if r[column] not in ("", None)}
    api = {r["date"]: r["value"] for r in records}
    bad = [(d, hist[d], api[d]) for d in sorted(set(hist) & set(api)) if abs(round(api[d]) - hist[d]) > 0.5]
    if bad:
        raise validation.StructuralChangeError("\n".join([
            f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id} (history splice)",
            f"WHAT CHANGED: data/reference/nbk_reserves_history.csv differs from formId={RESERVES_NATFUND_FORM_ID} "
            f"on {len(bad)} month(s), first {bad[0][0]}: history {bad[0][1]}, API {bad[0][2]}",
            "EXPECTED: equal after rounding the API to whole USD million on every shared month",
            "ACTION REQUIRED: if NBK revised the series, rerun scripts/load_nbk_reserves_history.py. Do not loosen the check.",
        ]))
    first = min(api)
    head = [{"date": d, "value": v} for d, v in sorted(hist.items()) if d < first]
    return head + records


def _fetch_reserves_natfund_rows() -> list[dict]:
    all_rows: list[dict] = []
    page = 0
    while True:
        resp = requests.get(MONETARY_AGGREGATES_URL, headers=HEADERS,
                             params={"formId": RESERVES_NATFUND_FORM_ID, "page": str(page), "pageSize": "500"},
                             timeout=30)
        resp.raise_for_status()
        data = resp.json()
        all_rows.extend(data["rows"])
        if len(all_rows) >= data["totalRows"]:
            break
        page += 1
    return all_rows


def _reserves_from_site(indicator_id: str, exc: Exception) -> tuple[list[dict], dict]:
    """FX_RESERVES / NATIONAL_FUND_ASSETS while the API does not answer: the stored series plus the later
    months of NBK's site table, whole USD million (fetchers/nbk_site_fallback.py)."""
    stored = _load_processed_series(indicator_id)
    records = nbk_site_fallback.extend_reserves(indicator_id, stored, nbk_site_fallback.reserves_months(indicator_id))
    added = [r["date"] for r in records if r["date"] > max(stored)]
    return records, {
        "frequency": "monthly", "source_url": nbk_site_fallback.RESERVES_PAGE + "/records",
        "dataset_id": f"site table, fallback for formId={RESERVES_NATFUND_FORM_ID}",
        "note": f"USD million. The API did not answer ({type(exc).__name__}): the stored series is kept and "
                f"{', '.join(added) or 'no month'} added from NBK's site table «Международные резервы и активы Национального "
                "фонда РК» in whole USD million (equal to the API rounded on all 106 shared months, checked 2026-11-26); "
                "the API's unrounded figure replaces it when the API answers again.",
    }


def fetch_fx_reserves() -> tuple[list[dict], dict]:
    """Gross international reserves (FX + gold), USD million, monthly.
    Verified live 2026-08-30: class_type='gross international reserves' with no
    `subtype` key is the total row; rows WITH a subtype ('monetary gold',
    'assets in cfc') are its breakdown, confirmed to sum to the total for a
    sample date.
    """
    try:
        rows = _fetch_reserves_natfund_rows()
    except requests.RequestException as exc:
        if not _api_down(exc):
            raise
        return _reserves_from_site("FX_RESERVES", exc)
    today = date.today()
    content = json.dumps(rows, ensure_ascii=False).encode("utf-8")
    raw_store.save_raw_bytes(SOURCE, "FX_RESERVES", today, "json", content)
    raw_store.write_download_manifest(SOURCE, "FX_RESERVES", today, {
        "downloaded_at": datetime.now().isoformat(),
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={RESERVES_NATFUND_FORM_ID}",
    })

    matching = [r for r in rows if r.get("class_type") == "gross international reserves" and "subtype" not in r]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/FX_RESERVES",
                "WHAT CHANGED: no total row found (class_type='gross international reserves', no subtype)",
                f"ACTION REQUIRED: inspect formId={RESERVES_NATFUND_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )
    records = [{"date": r["report_date"], "value": float(r["amount"])} for r in matching]
    records.sort(key=lambda r: r["date"])
    records = splice_reserves_history("FX_RESERVES", "fx_reserves", records)
    manifest = {
        "frequency": "monthly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={RESERVES_NATFUND_FORM_ID}",
        "dataset_id": f"formId={RESERVES_NATFUND_FORM_ID},class_type=gross_international_reserves",
        "note": "USD million. Gross reserves (monetary gold + FX assets), no breakdown by component. "
                "1995-02 .. 2017-12 from NBK's site table (data/reference/nbk_reserves_history.csv, whole USD million), "
                "equal to the API rounded on all shared months.",
    }
    return records, manifest


def fetch_national_fund_assets() -> tuple[list[dict], dict]:
    """National Fund of Kazakhstan -- foreign currency assets, USD million, monthly.
    Same formId=34 as FX_RESERVES (see its docstring). Verified live 2026-08-30."""
    try:
        rows = _fetch_reserves_natfund_rows()
    except requests.RequestException as exc:
        if not _api_down(exc):
            raise
        return _reserves_from_site("NATIONAL_FUND_ASSETS", exc)
    today = date.today()
    content = json.dumps(rows, ensure_ascii=False).encode("utf-8")
    raw_store.save_raw_bytes(SOURCE, "NATIONAL_FUND_ASSETS", today, "json", content)
    raw_store.write_download_manifest(SOURCE, "NATIONAL_FUND_ASSETS", today, {
        "downloaded_at": datetime.now().isoformat(),
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={RESERVES_NATFUND_FORM_ID}",
    })

    matching = [r for r in rows if r.get("subtype") == "foreign currency assets of the national fund of kazakhstan"]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/NATIONAL_FUND_ASSETS",
                "WHAT CHANGED: no row found with subtype='foreign currency assets of the national fund of kazakhstan'",
                f"ACTION REQUIRED: inspect formId={RESERVES_NATFUND_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )
    records = [{"date": r["report_date"], "value": float(r["amount"])} for r in matching]
    records.sort(key=lambda r: r["date"])
    records = splice_reserves_history("NATIONAL_FUND_ASSETS", "national_fund_assets", records)
    manifest = {
        "frequency": "monthly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={RESERVES_NATFUND_FORM_ID}",
        "dataset_id": f"formId={RESERVES_NATFUND_FORM_ID},subtype=national_fund_fx_assets",
        "note": "USD million. Foreign currency assets of the National Fund of Kazakhstan (sovereign wealth fund). "
                "2001-02 .. 2017-12 from NBK's site table (data/reference/nbk_reserves_history.csv, whole USD million), "
                "equal to the API rounded on all shared months.",
    }
    return records, manifest


# formId=299, "The real effective exchange rate (REER), The real exchange rate (RER),
# The nominal effective exchange rate (NEER)". Verified live 2026-08-30: unlike the
# bilateral 'Real exchange rate' category (which needs a fx_currency_pair), the
# 'Real effective exchange rate' and 'The nominal effective exchange rate' categories
# are already basket-wide indices with no currency-pair dimension -- clean single series,
# distinguished only by `subcategory` (Including / Excluding oil trade). Using "Including
# oil trade" as the primary series since oil dominates KZ's actual trade weights.
REER_NEER_FORM_ID = "299"


def _effective_rate_from_site(indicator_id: str, exc: Exception) -> tuple[list[dict], dict]:
    """REER, NEER and the bilateral real rates while the API does not answer: the stored series merged with NBK's site
    file «Индексы эффективных обменных курсов тенге» (fetchers/nbk_site_fallback.py) -- later months added, revised
    months taken from the file, a broad disagreement stops the fetch."""
    site, url = nbk_site_fallback.effective_rates()
    stored = _load_processed_series(indicator_id)
    records = nbk_site_fallback.merge_with_revisions(indicator_id, stored, site[indicator_id])
    added = [r["date"] for r in records if r["date"] > max(stored)]
    return records, {
        "frequency": "monthly", "source_url": url, "dataset_id": f"site file, fallback for formId={REER_NEER_FORM_ID}",
        "note": f"Index, December 2016 = 100. The API did not answer ({type(exc).__name__}): the stored series is merged with "
                f"NBK's site file «Индексы эффективных обменных курсов тенге» (page {nbk_site_fallback.EFFECTIVE_PAGE}); "
                f"months added: {', '.join(added) or 'none'}; months the file revises take its figure.",
    }


def _fetch_effective_rate_rows(category: str) -> list[dict]:
    all_rows: list[dict] = []
    page = 0
    while True:
        resp = requests.get(MONETARY_AGGREGATES_URL, headers=HEADERS,
                             params={"formId": REER_NEER_FORM_ID, "page": str(page), "pageSize": "500"},
                             timeout=30)
        resp.raise_for_status()
        data = resp.json()
        all_rows.extend(data["rows"])
        if len(all_rows) >= data["totalRows"]:
            break
        page += 1
    return [r for r in all_rows if r.get("category") == category and r.get("subcategory") == "Including oil trade"]


def fetch_reer() -> tuple[list[dict], dict]:
    """Real effective exchange rate (REER) index, including oil trade in the basket weights."""
    try:
        rows = _fetch_effective_rate_rows("Real effective exchange rate")
    except requests.RequestException as exc:
        if not _api_down(exc):
            raise
        return _effective_rate_from_site("REER", exc)
    today = date.today()
    content = json.dumps(rows, ensure_ascii=False).encode("utf-8")
    raw_store.save_raw_bytes(SOURCE, "REER", today, "json", content)
    raw_store.write_download_manifest(SOURCE, "REER", today, {
        "downloaded_at": datetime.now().isoformat(), "source_url": f"{MONETARY_AGGREGATES_URL}?formId={REER_NEER_FORM_ID}",
    })
    if not rows:
        raise validation.StructuralChangeError(
            "\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/REER",
                "WHAT CHANGED: no rows found for category='Real effective exchange rate', subcategory='Including oil trade'",
                f"ACTION REQUIRED: inspect formId={REER_NEER_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )
    records = sorted([{"date": r["report_date"], "value": float(r["amount"])} for r in rows], key=lambda r: r["date"])
    manifest = {
        "frequency": "monthly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={REER_NEER_FORM_ID}",
        "dataset_id": f"formId={REER_NEER_FORM_ID},category=REER,including_oil_trade",
        "note": "Index. 'Excluding oil trade' variant also exists on the same form but is not fetched here.",
    }
    return records, manifest


# ---------------------------------------------------------------------------
# The rest of formId=299 (added 2026-09-25 for the QPM/BVAR external block): the
# BILATERAL real exchange rates of the tenge against the US dollar, the ruble, the euro
# and the yuan, and the effective rates on the basket EXCLUDING oil trade. Monthly from
# 1995-01, December 2016 = 100 in all eight series of the form (checked on the archived
# download of 2026-09-03). A RISE is a real APPRECIATION of the tenge: the August 2015
# float took the dollar RER from 149.6 (July) to 108.4 (September). Each series is
# pinned on its full signature -- category, fx_currency_pair and subcategory -- and a
# date carrying two different amounts stops the fetch rather than being guessed at.
# ---------------------------------------------------------------------------
FORM_299_SERIES = {
    "RER_USD": ("Real exchange rate", "US dollars", None),
    "RER_RUB": ("Real exchange rate", "Russian ruble", None),
    "RER_EUR": ("Real exchange rate", "Euro", None),
    "RER_CNY": ("Real exchange rate", "Chinese renminbi (yuan)", None),
    "REER_EX_OIL": ("Real effective exchange rate", None, "Excluding oil trade"),
    "NEER_EX_OIL": ("The nominal effective exchange rate", None, "Excluding oil trade"),
}


def _fetch_form_299_series(indicator_id: str) -> tuple[list[dict], dict]:
    category, pair, subcategory = FORM_299_SERIES[indicator_id]
    try:
        rows = _fetch_nbk_form_paginated(REER_NEER_FORM_ID, indicator_id)
    except requests.RequestException as exc:
        if not _api_down(exc):
            raise
        return _effective_rate_from_site(indicator_id, exc)
    by_date: dict[str, set] = {}
    for r in rows:
        if (r.get("category") == category and (r.get("fx_currency_pair") or None) == pair
                and (r.get("subcategory") or None) == subcategory):
            by_date.setdefault(r["report_date"], set()).add(float(r["amount"]))
    conflicting = sorted(d for d, v in by_date.items() if len(v) > 1)
    if not by_date or conflicting:
        raise validation.StructuralChangeError("\n".join([
            f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id}",
            f"WHAT CHANGED: formId={REER_NEER_FORM_ID} returned "
            + (f"two amounts for {conflicting[:3]}" if conflicting else "no rows")
            + f" for category={category!r}, fx_currency_pair={pair!r}, subcategory={subcategory!r}",
            "EXPECTED: one index value per month",
            f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId={REER_NEER_FORM_ID} and update scripts/fetchers/nbk.py",
        ]))
    records = [{"date": d, "value": next(iter(v))} for d, v in sorted(by_date.items())]
    what = f"real exchange rate of the tenge against {pair}" if pair else f"{category.lower()}, basket excluding oil trade"
    manifest = {
        "frequency": "monthly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={REER_NEER_FORM_ID}",
        "dataset_id": f"formId={REER_NEER_FORM_ID},category={category},pair={pair},subcategory={subcategory}",
        "note": f"Index, December 2016 = 100: the {what}. A rise is a real appreciation of the tenge.",
    }
    return records, manifest


def fetch_rer_usd() -> tuple[list[dict], dict]:
    return _fetch_form_299_series("RER_USD")


def fetch_rer_rub() -> tuple[list[dict], dict]:
    return _fetch_form_299_series("RER_RUB")


def fetch_rer_eur() -> tuple[list[dict], dict]:
    return _fetch_form_299_series("RER_EUR")


def fetch_rer_cny() -> tuple[list[dict], dict]:
    return _fetch_form_299_series("RER_CNY")


def fetch_reer_ex_oil() -> tuple[list[dict], dict]:
    return _fetch_form_299_series("REER_EX_OIL")


def fetch_neer_ex_oil() -> tuple[list[dict], dict]:
    return _fetch_form_299_series("NEER_EX_OIL")


def fetch_neer() -> tuple[list[dict], dict]:
    """Nominal effective exchange rate (NEER) index, including oil trade in the basket weights."""
    try:
        rows = _fetch_effective_rate_rows("The nominal effective exchange rate")
    except requests.RequestException as exc:
        if not _api_down(exc):
            raise
        return _effective_rate_from_site("NEER", exc)
    today = date.today()
    content = json.dumps(rows, ensure_ascii=False).encode("utf-8")
    raw_store.save_raw_bytes(SOURCE, "NEER", today, "json", content)
    raw_store.write_download_manifest(SOURCE, "NEER", today, {
        "downloaded_at": datetime.now().isoformat(), "source_url": f"{MONETARY_AGGREGATES_URL}?formId={REER_NEER_FORM_ID}",
    })
    if not rows:
        raise validation.StructuralChangeError(
            "\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/NEER",
                "WHAT CHANGED: no rows found for category='The nominal effective exchange rate', subcategory='Including oil trade'",
                f"ACTION REQUIRED: inspect formId={REER_NEER_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )
    records = sorted([{"date": r["report_date"], "value": float(r["amount"])} for r in rows], key=lambda r: r["date"])
    manifest = {
        "frequency": "monthly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={REER_NEER_FORM_ID}",
        "dataset_id": f"formId={REER_NEER_FORM_ID},category=NEER,including_oil_trade",
        "note": "Index. 'Excluding oil trade' variant also exists on the same form but is not fetched here.",
    }
    return records, manifest


# formId=62, "Депозиты в депозитных организациях". Verified live 2026-08-30: row_code='1'
# is "Всего депозитов" (total deposits) -- confirmed both structurally (first/headline row
# on the human-facing table at
# https://nationalbank.kz/ru/depositoryorganizationsdeposits/depozity-v-depozitnyh-organizaciyah-)
# and numerically (row_code=1, report_date=2025-12-01 -> 44457125.21 matches the page's
# "11.25" column exactly, same ~1-month report_date offset as formId=51).
DEPOSITS_FORM_ID = "62"
ROW_CODE_DEPOSITS_TOTAL = "1"


EXTERNAL_DEBT_FORM_ID = "353"


def fetch_external_debt() -> tuple[list[dict], dict]:
    """Total gross external debt (public + private), USD million, quarterly.
    Verified live 2026-08-30. See EXTERNAL_DEBT_FORM_ID comment for how the clean
    aggregate row was found after two prior forms (358, 293) turned out to have
    no total row at all."""
    all_rows: list[dict] = []
    page = 0
    while True:
        resp = requests.get(MONETARY_AGGREGATES_URL, headers=HEADERS,
                             params={"formId": EXTERNAL_DEBT_FORM_ID, "page": str(page), "pageSize": "500"},
                             timeout=30)
        resp.raise_for_status()
        data = resp.json()
        all_rows.extend(data["rows"])
        if len(all_rows) >= data["totalRows"]:
            break
        page += 1

    today = date.today()
    content = json.dumps(all_rows, ensure_ascii=False).encode("utf-8")
    raw_store.save_raw_bytes(SOURCE, "EXTERNAL_DEBT", today, "json", content)
    raw_store.write_download_manifest(SOURCE, "EXTERNAL_DEBT", today, {
        "downloaded_at": datetime.now().isoformat(), "source_url": f"{MONETARY_AGGREGATES_URL}?formId={EXTERNAL_DEBT_FORM_ID}",
    })

    matching = [r for r in all_rows
                if r.get("ed_code") == "Absolute indicators - External debt" and r.get("period") == "quarter"]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/EXTERNAL_DEBT",
                "WHAT CHANGED: no rows found with ed_code='Absolute indicators - External debt', period='quarter'",
                f"ACTION REQUIRED: inspect formId={EXTERNAL_DEBT_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )
    records = sorted([{"date": r["report_date"], "value": float(r["amount"])} for r in matching], key=lambda r: r["date"])
    manifest = {
        "frequency": "quarterly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={EXTERNAL_DEBT_FORM_ID}",
        "dataset_id": f"formId={EXTERNAL_DEBT_FORM_ID},ed_code=Absolute indicators - External debt,period=quarter",
        "note": "USD million. Gross external debt total (public + private), no further breakdown.",
    }
    return records, manifest


# formId=27, "Кредиты банковского сектора экономике - ставки" (loan-market category).
# Found 2026-08-30 via the same categories endpoint. Resolves LOANS_TO_ECONOMY's sibling
# gap for rates: unlike the raw loan-volume forms (4, 445, 488, 493 -- all checked this
# session, all pure microdata with zero aggregate rows), this rates form carries its own
# `agg_level` field, and agg_level='1' rows have every other dimension (maturity, purpose,
# region, subject_type, enterprise_type, funding_type, residency) null except currency --
# i.e. NBK's own pre-computed, currency-only-split weighted average. 'National currency' is
# used as the headline figure (matches how KZT-denominated rates are conventionally quoted
# in NBK's own commentary); the foreign-currency variant also exists at the same agg_level
# but is not fetched here.
LENDING_RATE_FORM_ID = "27"


def fetch_lending_rate() -> tuple[list[dict], dict]:
    """Weighted average lending rate, second-tier banks, national currency, %, monthly; from NBK's site file while the
    API does not answer."""
    def site(exc):
        values, url = nbk_site_fallback.lending_rate()
        return _series_from_site("LENDING_RATE", exc, values, url, "LENDING_RATE", 1e-6, next_period_dating=True)
    return _api_or_site("LENDING_RATE", _fetch_lending_rate_api, site)


def _fetch_lending_rate_api() -> tuple[list[dict], dict]:
    """Weighted average lending rate, second-tier banks, national currency, %, monthly.
    Verified live 2026-08-30. See LENDING_RATE_FORM_ID comment for how the aggregate
    was found via the form's own agg_level field rather than summing raw microdata."""
    all_rows: list[dict] = []
    page = 0
    while True:
        resp = requests.get(MONETARY_AGGREGATES_URL, headers=HEADERS,
                             params={"formId": LENDING_RATE_FORM_ID, "page": str(page), "pageSize": "500"},
                             timeout=30)
        resp.raise_for_status()
        data = resp.json()
        all_rows.extend(data["rows"])
        if len(all_rows) >= data["totalRows"]:
            break
        page += 1

    today = date.today()
    content = json.dumps(all_rows, ensure_ascii=False).encode("utf-8")
    raw_store.save_raw_bytes(SOURCE, "LENDING_RATE", today, "json", content)
    raw_store.write_download_manifest(SOURCE, "LENDING_RATE", today, {
        "downloaded_at": datetime.now().isoformat(), "source_url": f"{MONETARY_AGGREGATES_URL}?formId={LENDING_RATE_FORM_ID}",
    })

    matching = [r for r in all_rows if r.get("agg_level") == "1" and r.get("currency") == "National currency"]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/LENDING_RATE",
                "WHAT CHANGED: no rows found with agg_level='1', currency='National currency'",
                f"ACTION REQUIRED: inspect formId={LENDING_RATE_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )
    records = sorted([{"date": r["report_date"], "value": float(r["amount"])} for r in matching], key=lambda r: r["date"])
    manifest = {
        "frequency": "monthly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={LENDING_RATE_FORM_ID}",
        "dataset_id": f"formId={LENDING_RATE_FORM_ID},agg_level=1,currency=National currency",
        "note": "%. Weighted average lending rate, national-currency loans only, all other dimensions "
                "(maturity/purpose/region/subject/entity size/funding source) aggregated by NBK itself.",
    }
    return records, manifest


# formId=268, "Средневзвешенные ставки вознаграждения банков второго уровня по привлеченным
# депозитам" (deposit-market category). Found 2026-08-30 via the same categories endpoint.
# Unlike form 27, this one has no explicit agg_level field, but deposit_term and
# deposit_type both take a null value for some rows -- confirmed this null represents
# NBK's own "all terms"/"all types" aggregation (not missing data) by checking that,
# within a given agent+currency, exactly one row per report_date has both fields null.
# 'Individuals' + 'National currency' is used as the headline figure (retail KZT deposits,
# the rate conventionally cited in NBK commentary); the other 3 agent/currency combinations
# exist at the same aggregation level but are not fetched here.
DEPOSIT_RATE_FORM_ID = "268"


DEPOSIT_RATE_RECORDS_URL = ("https://nationalbank.kz/ru/interestratesofbanksonat/"
                            "stavki-voznagrazhdeniya-bankov-po-privlechennym-depozitampo-srokam-i-vidam-valyut/records")


def fetch_deposit_rate() -> tuple[list[dict], dict]:
    """Weighted average rate on deposits ATTRACTED from individuals in tenge, monthly from
    1996-12 (NBK page records, field d_o_i_kzt), dated by the month the deposits were
    attracted.

    Moved 2026-09-25 from open-data form 268 (2023 onward), which stamps month m at
    report_date m+1 -- the series had been one month late. The page's month m equals the
    form's report_date m+1 in 42 of the 44 shared months (the two others differ by 0.05
    and 0.13 pp, the page publishing one decimal)."""
    params = {"beginMount": 1, "beginYear": 1990, "endMount": 12, "endYear": date.today().year}
    resp = _download(DEPOSIT_RATE_RECORDS_URL, params)
    today = date.today()
    raw_store.save_raw_bytes(SOURCE, "DEPOSIT_RATE", today, "json", resp.content)
    raw_store.write_download_manifest(SOURCE, "DEPOSIT_RATE", today, {
        "downloaded_at": datetime.now().isoformat(), "source_url": DEPOSIT_RATE_RECORDS_URL, "params": params})
    data = resp.json()
    if not isinstance(data, list) or not data or "d_o_i_kzt" not in data[0]:
        raise validation.StructuralChangeError("\n".join([
            "STRUCTURAL CHANGE DETECTED in nbk/DEPOSIT_RATE",
            "WHAT CHANGED: the records endpoint no longer returns a list with d_o_i_kzt",
            f"ACTUAL: {str(data)[:300]}",
            f"ACTION REQUIRED: inspect {DEPOSIT_RATE_RECORDS_URL} and update scripts/fetchers/nbk.py",
        ]))
    by_month = {r["reporting_date"][:7] + "-01": float(r["d_o_i_kzt"]) for r in data if r.get("d_o_i_kzt") is not None}
    records = [{"date": d, "value": v} for d, v in sorted(by_month.items())]
    manifest = {
        "frequency": "monthly", "source_url": DEPOSIT_RATE_RECORDS_URL, "dataset_id": "nbk-deposit-rate-records/d_o_i_kzt",
        "note": "%. Weighted average rate on tenge deposits attracted from individuals during the month, all "
                "terms, from 1996-12 (NBK page records). Dated by the month itself.",
    }
    return records, manifest


# formId=486, «Ставки вознаграждения по кредитам, выданным БВУ» (added 2026-09-25): the rate on
# loans ISSUED during the month, by currency and borrower, from report_date 1997-02-01. The
# all-maturity rows carry agg_level='1' and an empty maturity. Every row before 2026-05 comes
# twice with different row_id and the same value; a date with two DIFFERENT values stops the
# fetch. report_date is the first day of the month AFTER the one described (date_basis in
# indicators.yaml). The API lacks 2007-11/12, 2008-09..2009-01, 2009-03..12 and
# 2014-08..2015-01 (the NBK xlsx behind the page has them, but its link id changes).
LOAN_RATE_ISSUED_FORM_ID = "486"
LOAN_RATE_ISSUED_SERIES = {
    "LOAN_RATE_ISSUED_LEGAL_KZT": ("National currency", "Legal entity"),
    "LOAN_RATE_ISSUED_INDIVIDUAL_KZT": ("National currency", "Individual"),
}


def _fetch_loan_rate_issued(indicator_id: str) -> tuple[list[dict], dict]:
    def site(exc):
        values, url = nbk_site_fallback.loan_rates_issued()
        return _series_from_site(indicator_id, exc, values[indicator_id], url, "LOAN_RATE_ISSUED", 1e-5,
                                 next_period_dating=True, ndigits=6)       # the API publishes six decimals
    return _api_or_site(indicator_id, lambda: _fetch_loan_rate_issued_api(indicator_id), site)


def _fetch_loan_rate_issued_api(indicator_id: str) -> tuple[list[dict], dict]:
    currency, subject = LOAN_RATE_ISSUED_SERIES[indicator_id]
    rows = _fetch_nbk_form_paginated(LOAN_RATE_ISSUED_FORM_ID, indicator_id)
    by_date: dict[str, set] = {}
    for r in rows:
        if (r.get("currency") == currency and r.get("subject_type_detailed") == subject
                and str(r.get("agg_level")) == "1" and not r.get("maturity_detailed")):
            by_date.setdefault(r["report_date"], set()).add(float(r["amount"]))
    conflicting = sorted(d for d, v in by_date.items() if len(v) > 1)
    if not by_date or conflicting:
        raise validation.StructuralChangeError("\n".join([
            f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id}",
            f"WHAT CHANGED: formId={LOAN_RATE_ISSUED_FORM_ID} returned "
            + (f"two different rates for {conflicting[:3]}" if conflicting else "no all-maturity rows")
            + f" for currency={currency!r}, subject={subject!r}",
            f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId={LOAN_RATE_ISSUED_FORM_ID} and update scripts/fetchers/nbk.py",
        ]))
    records = [{"date": d, "value": next(iter(v))} for d, v in sorted(by_date.items())]
    manifest = {
        "frequency": "monthly", "source_url": f"{MONETARY_AGGREGATES_URL}?formId={LOAN_RATE_ISSUED_FORM_ID}",
        "dataset_id": f"formId={LOAN_RATE_ISSUED_FORM_ID},currency={currency},subject={subject},all maturities",
        "note": f"%. Weighted average rate on tenge loans issued by second-tier banks to "
                f"{'legal entities' if subject == 'Legal entity' else 'individuals (incl. individual entrepreneurs)'} "
                "during the month, all maturities, from 1997-01. Gaps where the API has no data: 2007-10/11, "
                "2008-08..2008-12, 2009-02..2009-11, 2014-07..2014-12.",
    }
    return records, manifest


def fetch_loan_rate_issued_legal_kzt() -> tuple[list[dict], dict]:
    return _fetch_loan_rate_issued("LOAN_RATE_ISSUED_LEGAL_KZT")


def fetch_loan_rate_issued_individual_kzt() -> tuple[list[dict], dict]:
    return _fetch_loan_rate_issued("LOAN_RATE_ISSUED_INDIVIDUAL_KZT")

INDICATORS_URL = "https://data.nationalbank.kz/api/v1/data/indicators"


def fetch_tonia() -> tuple[list[dict], dict]:
    """TONIA overnight interbank rate, %, daily. Verified live 2026-08-30: 184
    rows, 2026-02-24 to 2026-08-30, no gaps in that window. Only a rolling
    ~6-month history is available from this endpoint -- do not assume deeper
    history exists."""
    resp = requests.get(INDICATORS_URL, headers=HEADERS,
                         params={"from": "2000-01-01", "to": date.today().isoformat()}, timeout=30)
    resp.raise_for_status()
    rows = resp.json()

    today = date.today()
    content = json.dumps(rows, ensure_ascii=False).encode("utf-8")
    raw_store.save_raw_bytes(SOURCE, "TONIA", today, "json", content)
    raw_store.write_download_manifest(SOURCE, "TONIA", today, {
        "downloaded_at": datetime.now().isoformat(), "source_url": INDICATORS_URL,
    })

    matching = [r for r in rows if r.get("tonia") is not None]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/TONIA",
                "WHAT CHANGED: no rows with a non-null 'tonia' field",
                f"ACTION REQUIRED: inspect {INDICATORS_URL} and update scripts/fetchers/nbk.py",
            ])
        )
    fresh = {r["date"]: float(r["tonia"]) for r in matching}
    # Accumulated: this endpoint serves only a rolling ~6-month window, so a
    # fetcher returning just the window would drop older days on every run.
    records = _merge_accumulated("TONIA", fresh)
    manifest = {
        "frequency": "daily",
        "source_url": INDICATORS_URL,
        "dataset_id": "indicators-widget,field=tonia",
        "note": "%. Only a rolling ~6-month history is available from this endpoint -- do not "
                "assume deeper history exists; a gap in earlier years is expected, not a bug.",
    }
    return records, manifest


# formId=470, "Operations of the National fund and financial instruments of kazakhstani
# issuers". Found 2026-08-30 via GET /api/v1/data/categories. data_type='Transfers from
# National fund' is a clean single-dimension monthly series (30 rows, all unique dates,
# 2024-02 to 2026-07), no further breakdown to sum across.
NATIONAL_FUND_OPS_FORM_ID = "470"
NATIONAL_FUND_TRANSFERS_DATA_TYPE = "Transfers from National fund"


def fetch_national_fund_transfers() -> tuple[list[dict], dict]:
    """Transfers from the National Fund to the republican budget, billion KZT,
    monthly. Verified live 2026-08-30: 30 rows, 2024-02 to 2026-07, values
    230-600 bln KZT/month -- plausible scale given Kazakhstan's guaranteed
    annual transfer runs in the low trillions of KZT."""
    all_rows: list[dict] = []
    page = 0
    while True:
        resp = requests.get(MONETARY_AGGREGATES_URL, headers=HEADERS,
                             params={"formId": NATIONAL_FUND_OPS_FORM_ID, "page": str(page), "pageSize": "500"},
                             timeout=30)
        resp.raise_for_status()
        data = resp.json()
        all_rows.extend(data["rows"])
        if len(all_rows) >= data["totalRows"]:
            break
        page += 1

    today = date.today()
    content = json.dumps(all_rows, ensure_ascii=False).encode("utf-8")
    raw_store.save_raw_bytes(SOURCE, "NATIONAL_FUND_TRANSFERS", today, "json", content)
    raw_store.write_download_manifest(SOURCE, "NATIONAL_FUND_TRANSFERS", today, {
        "downloaded_at": datetime.now().isoformat(), "source_url": f"{MONETARY_AGGREGATES_URL}?formId={NATIONAL_FUND_OPS_FORM_ID}",
    })

    matching = [r for r in all_rows if r.get("data_type") == NATIONAL_FUND_TRANSFERS_DATA_TYPE]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/NATIONAL_FUND_TRANSFERS",
                f"WHAT CHANGED: no rows found with data_type={NATIONAL_FUND_TRANSFERS_DATA_TYPE!r}",
                f"ACTION REQUIRED: inspect formId={NATIONAL_FUND_OPS_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )
    records = sorted([{"date": r["report_date"], "value": float(r["amount"])} for r in matching], key=lambda r: r["date"])
    manifest = {
        "frequency": "monthly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={NATIONAL_FUND_OPS_FORM_ID}",
        "dataset_id": f"formId={NATIONAL_FUND_OPS_FORM_ID},data_type={NATIONAL_FUND_TRANSFERS_DATA_TYPE}",
        "note": "Billion KZT.",
    }
    return records, manifest


# formId=35, "Results of trades on KASE". Found 2026-08-30 via the same categories endpoint.
# Multi-dimensional (type x currency), but picking a single currency ('US dollars') and a
# single type ('Volume of trade on KASE for the period (units of currency)') gives a clean,
# unambiguous single series -- no aggregation across categories needed or attempted.
KASE_FORM_ID = "35"
KASE_USD_VOLUME_TYPE = "Volume of trade on KASE for the period (units of currency)"
KASE_USD_CURRENCY = "US dollars"


def fetch_kase_usd_volume() -> tuple[list[dict], dict]:
    """USD/KZT trading volume on KASE (Kazakhstan Stock Exchange), USD,
    monthly. Verified live 2026-08-30: 20 rows, 2025-01 to 2026-08, values
    $6.7-9.7 billion/month -- plausible for Kazakhstan's FX market."""
    all_rows: list[dict] = []
    page = 0
    while True:
        resp = requests.get(MONETARY_AGGREGATES_URL, headers=HEADERS,
                             params={"formId": KASE_FORM_ID, "page": str(page), "pageSize": "500"},
                             timeout=30)
        resp.raise_for_status()
        data = resp.json()
        all_rows.extend(data["rows"])
        if len(all_rows) >= data["totalRows"]:
            break
        page += 1

    today = date.today()
    content = json.dumps(all_rows, ensure_ascii=False).encode("utf-8")
    raw_store.save_raw_bytes(SOURCE, "KASE_USD_VOLUME", today, "json", content)
    raw_store.write_download_manifest(SOURCE, "KASE_USD_VOLUME", today, {
        "downloaded_at": datetime.now().isoformat(), "source_url": f"{MONETARY_AGGREGATES_URL}?formId={KASE_FORM_ID}",
    })

    matching = [r for r in all_rows if r.get("type") == KASE_USD_VOLUME_TYPE and r.get("currency") == KASE_USD_CURRENCY]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/KASE_USD_VOLUME",
                f"WHAT CHANGED: no rows found with type={KASE_USD_VOLUME_TYPE!r}, currency={KASE_USD_CURRENCY!r}",
                f"ACTION REQUIRED: inspect formId={KASE_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )
    records = sorted([{"date": r["report_date"], "value": float(r["amount"])} for r in matching], key=lambda r: r["date"])
    manifest = {
        "frequency": "monthly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={KASE_FORM_ID}",
        "dataset_id": f"formId={KASE_FORM_ID},type={KASE_USD_VOLUME_TYPE},currency={KASE_USD_CURRENCY}",
        "note": "USD. Trading volume for the USD/KZT pair specifically, not total KASE FX turnover "
                "across all currency pairs.",
    }
    return records, manifest


# formId=408, "International remittances by IMTS (by amounts)". Found 2026-08-30 via the
# same categories endpoint. Multi-dimensional (imts=money transfer system x
# money_transfer_sign=sent/received), but imts='Total' is NBK's own clean pre-aggregated row
# across all money transfer systems -- confirmed present and usable, unlike the loan/rate
# forms that had no such row at all.
REMITTANCES_FORM_ID = "408"


def _fetch_remittances(sign: str, indicator_id: str) -> tuple[list[dict], dict]:
    all_rows: list[dict] = []
    page = 0
    while True:
        resp = requests.get(MONETARY_AGGREGATES_URL, headers=HEADERS,
                             params={"formId": REMITTANCES_FORM_ID, "page": str(page), "pageSize": "500"},
                             timeout=30)
        resp.raise_for_status()
        data = resp.json()
        all_rows.extend(data["rows"])
        if len(all_rows) >= data["totalRows"]:
            break
        page += 1

    today = date.today()
    content = json.dumps(all_rows, ensure_ascii=False).encode("utf-8")
    raw_store.save_raw_bytes(SOURCE, indicator_id, today, "json", content)
    raw_store.write_download_manifest(SOURCE, indicator_id, today, {
        "downloaded_at": datetime.now().isoformat(), "source_url": f"{MONETARY_AGGREGATES_URL}?formId={REMITTANCES_FORM_ID}",
    })

    matching = [r for r in all_rows if r.get("imts") == "Total" and r.get("money_transfer_sign") == sign]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id}",
                f"WHAT CHANGED: no rows found with imts='Total', money_transfer_sign={sign!r}",
                f"ACTION REQUIRED: inspect formId={REMITTANCES_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )
    records = sorted([{"date": r["report_date"], "value": float(r["amount"])} for r in matching], key=lambda r: r["date"])
    manifest = {
        "frequency": "monthly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={REMITTANCES_FORM_ID}",
        "dataset_id": f"formId={REMITTANCES_FORM_ID},imts=Total,money_transfer_sign={sign}",
        "note": "Million KZT. Total across all international money transfer systems (MoneyGram, "
                "Unistream, Contact, Golden Crown, UPT, and others), via IMTS operators only -- "
                "does not capture remittances through other channels (e.g. bank wire transfers).",
    }
    return records, manifest


def fetch_remittances_sent() -> tuple[list[dict], dict]:
    """Outbound international money transfers via IMTS operators, million
    KZT, monthly. Verified live 2026-08-30: 58 rows, all unique dates,
    ~54-65 bln KZT/month recently."""
    return _fetch_remittances("money transfers sent", "REMITTANCES_SENT")


def fetch_remittances_received() -> tuple[list[dict], dict]:
    """Inbound international money transfers via IMTS operators, million
    KZT, monthly. Verified live 2026-08-30: 58 rows, all unique dates,
    ~15-18 bln KZT/month recently (consistently below REMITTANCES_SENT)."""
    return _fetch_remittances("money transfers received", "REMITTANCES_RECEIVED")


# formId=305, "Inflation expectations". Found 2026-08-30 via the same categories endpoint.
# Single-dimension already (only one category value present: 'Inflation expectations') --
# no aggregation needed or attempted.
INFLATION_EXPECTATIONS_FORM_ID = "305"


def fetch_inflation_expectations() -> tuple[list[dict], dict]:
    """Consumer inflation expectations, %, monthly; from NBK's survey file while the API does not answer."""
    def site(exc):
        values, url = nbk_site_fallback.inflation_expectations()
        return _series_from_site("INFLATION_EXPECTATIONS", exc, values, url, "INFLATION_EXPECTATIONS", 1e-9, ndigits=1)
    return _api_or_site("INFLATION_EXPECTATIONS", _fetch_inflation_expectations_api, site)


def _fetch_inflation_expectations_api() -> tuple[list[dict], dict]:
    """Consumer inflation expectations (survey-based), %, monthly. Verified
    live 2026-08-30: 126 rows, 2016-01 to 2026-07, all unique dates, recent
    values ~12-15% -- plausible given current actual annual inflation
    (~10.2%, per NBK's own homepage figure)."""
    resp = requests.get(MONETARY_AGGREGATES_URL, headers=HEADERS,
                         params={"formId": INFLATION_EXPECTATIONS_FORM_ID, "page": "0", "pageSize": "500"}, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    rows = data["rows"]

    today = date.today()
    content = json.dumps(rows, ensure_ascii=False).encode("utf-8")
    raw_store.save_raw_bytes(SOURCE, "INFLATION_EXPECTATIONS", today, "json", content)
    raw_store.write_download_manifest(SOURCE, "INFLATION_EXPECTATIONS", today, {
        "downloaded_at": datetime.now().isoformat(), "source_url": f"{MONETARY_AGGREGATES_URL}?formId={INFLATION_EXPECTATIONS_FORM_ID}",
    })

    if not rows:
        raise validation.StructuralChangeError(
            "\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/INFLATION_EXPECTATIONS",
                "WHAT CHANGED: zero rows returned",
                f"ACTION REQUIRED: inspect formId={INFLATION_EXPECTATIONS_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )
    records = sorted([{"date": r["report_date"], "value": float(r["amount"])} for r in rows], key=lambda r: r["date"])
    manifest = {
        "frequency": "monthly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={INFLATION_EXPECTATIONS_FORM_ID}",
        "dataset_id": f"formId={INFLATION_EXPECTATIONS_FORM_ID}",
        "note": "%. Survey-based expected inflation over the next 12 months.",
    }
    return records, manifest


# formId=339, "The Business Activity Index" -- NBK's own PMI-style survey indicator.
# Multi-dimensional by sector (Trade, Mining, Construction, Service, Production), but
# index_type='Business activity index by economy' is NBK's own clean pre-aggregated
# headline row across all sectors.
BUSINESS_ACTIVITY_FORM_ID = "339"
BUSINESS_ACTIVITY_TOTAL_TYPE = "Business activity index by economy"


def fetch_business_activity_index() -> tuple[list[dict], dict]:
    """Business Activity Index (economy-wide, survey-based, ~50 = neutral),
    monthly. Verified live 2026-08-30: 79 rows, all unique dates, recent
    values ~49.5-51.6 -- hovering near the neutral 50 mark, plausible."""
    all_rows: list[dict] = []
    page = 0
    while True:
        resp = requests.get(MONETARY_AGGREGATES_URL, headers=HEADERS,
                             params={"formId": BUSINESS_ACTIVITY_FORM_ID, "page": str(page), "pageSize": "500"},
                             timeout=30)
        resp.raise_for_status()
        data = resp.json()
        all_rows.extend(data["rows"])
        if len(all_rows) >= data["totalRows"]:
            break
        page += 1

    today = date.today()
    content = json.dumps(all_rows, ensure_ascii=False).encode("utf-8")
    raw_store.save_raw_bytes(SOURCE, "BUSINESS_ACTIVITY_INDEX", today, "json", content)
    raw_store.write_download_manifest(SOURCE, "BUSINESS_ACTIVITY_INDEX", today, {
        "downloaded_at": datetime.now().isoformat(), "source_url": f"{MONETARY_AGGREGATES_URL}?formId={BUSINESS_ACTIVITY_FORM_ID}",
    })

    matching = [r for r in all_rows if r.get("index_type") == BUSINESS_ACTIVITY_TOTAL_TYPE]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/BUSINESS_ACTIVITY_INDEX",
                f"WHAT CHANGED: no rows found with index_type={BUSINESS_ACTIVITY_TOTAL_TYPE!r}",
                f"ACTION REQUIRED: inspect formId={BUSINESS_ACTIVITY_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )
    records = sorted([{"date": r["report_date"], "value": float(r["amount"])} for r in matching], key=lambda r: r["date"])
    manifest = {
        "frequency": "monthly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={BUSINESS_ACTIVITY_FORM_ID}",
        "dataset_id": f"formId={BUSINESS_ACTIVITY_FORM_ID},index_type={BUSINESS_ACTIVITY_TOTAL_TYPE}",
        "note": "Index, ~50 = neutral (no change in business activity vs. prior period).",
    }
    return records, manifest


# formId=303, "Non-cash payments". Found 2026-08-30 via the categories endpoint. Already
# single-dimension (only one class_1 value present: 'Non-cash payments of the population')
# -- no aggregation needed or attempted. Short series (5 annual rows) but real and clean.
NON_CASH_PAYMENTS_FORM_ID = "303"


def fetch_non_cash_payments_share() -> tuple[list[dict], dict]:
    """Share of non-cash payments in total household payments, %, annual.
    Verified live 2026-08-30: 5 rows (2022-2026), all unique dates, rising
    from 73.6% (2022) to 89.0% (2025) before dipping to 82.9% (2026,
    presumably a partial-year figure) -- plausible trend for a rapidly
    digitalizing payments market."""
    resp = requests.get(MONETARY_AGGREGATES_URL, headers=HEADERS,
                         params={"formId": NON_CASH_PAYMENTS_FORM_ID, "page": "0", "pageSize": "500"}, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    rows = data["rows"]

    today = date.today()
    content = json.dumps(rows, ensure_ascii=False).encode("utf-8")
    raw_store.save_raw_bytes(SOURCE, "NON_CASH_PAYMENTS_SHARE", today, "json", content)
    raw_store.write_download_manifest(SOURCE, "NON_CASH_PAYMENTS_SHARE", today, {
        "downloaded_at": datetime.now().isoformat(), "source_url": f"{MONETARY_AGGREGATES_URL}?formId={NON_CASH_PAYMENTS_FORM_ID}",
    })

    if not rows:
        raise validation.StructuralChangeError(
            "\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/NON_CASH_PAYMENTS_SHARE",
                "WHAT CHANGED: zero rows returned",
                f"ACTION REQUIRED: inspect formId={NON_CASH_PAYMENTS_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )
    records = sorted([{"date": r["report_date"], "value": float(r["amount"])} for r in rows], key=lambda r: r["date"])
    manifest = {
        "frequency": "annual",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={NON_CASH_PAYMENTS_FORM_ID}",
        "dataset_id": f"formId={NON_CASH_PAYMENTS_FORM_ID}",
        "note": "%. From-the-beginning-of-the-year figure as of each report_date.",
    }
    return records, manifest


# formId=314, "Financial Soundness Indicators" -- IMF-standard FSI series. Found 2026-08-30
# via the categories endpoint. Multi-dimensional (subject x indicator x sub_subject), but
# subject='Core FSIs for Deposit takers' + a specific `indicator` value gives a clean,
# already-computed ratio -- no aggregation needed, NBK computes these ratios itself.
FSI_FORM_ID = "314"
FSI_SUBJECT = "Core FSIs for Deposit takers"


def _fetch_fsi(indicator_name: str, indicator_id: str) -> tuple[list[dict], dict]:
    all_rows: list[dict] = []
    page = 0
    while True:
        resp = requests.get(MONETARY_AGGREGATES_URL, headers=HEADERS,
                             params={"formId": FSI_FORM_ID, "page": str(page), "pageSize": "500"},
                             timeout=30)
        resp.raise_for_status()
        data = resp.json()
        all_rows.extend(data["rows"])
        if len(all_rows) >= data["totalRows"]:
            break
        page += 1

    today = date.today()
    content = json.dumps(all_rows, ensure_ascii=False).encode("utf-8")
    raw_store.save_raw_bytes(SOURCE, indicator_id, today, "json", content)
    raw_store.write_download_manifest(SOURCE, indicator_id, today, {
        "downloaded_at": datetime.now().isoformat(), "source_url": f"{MONETARY_AGGREGATES_URL}?formId={FSI_FORM_ID}",
    })

    matching = [r for r in all_rows if r.get("indicator") == indicator_name and r.get("subject") == FSI_SUBJECT]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id}",
                f"WHAT CHANGED: no rows found with indicator={indicator_name!r}, subject={FSI_SUBJECT!r}",
                f"ACTION REQUIRED: inspect formId={FSI_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )
    records = sorted([{"date": r["report_date"], "value": float(r["amount"])} for r in matching], key=lambda r: r["date"])
    manifest = {
        "frequency": "quarterly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={FSI_FORM_ID}",
        "dataset_id": f"formId={FSI_FORM_ID},subject={FSI_SUBJECT},indicator={indicator_name}",
        "note": "%. Banking-sector Financial Soundness Indicator, second-tier banks (deposit takers).",
    }
    return records, manifest


def fetch_capital_adequacy_ratio() -> tuple[list[dict], dict]:
    """Bank capital adequacy ratio (regulatory capital to risk-weighted
    assets), %, quarterly. Verified live 2026-08-30: 18 rows, all unique
    dates, ~21.4-21.5% recently -- well above the Basel minimum (~8%),
    indicating a well-capitalized banking sector."""
    return _fetch_fsi("Regulatory capital to risk-weighted assets", "CAPITAL_ADEQUACY_RATIO")


def fetch_npl_ratio() -> tuple[list[dict], dict]:
    """Non-performing loans ratio (NPLs to total gross loans), %, quarterly.
    Verified live 2026-08-30: 18 rows, all unique dates, ~2.9-3.3% recently
    -- a healthy level for a banking system."""
    return _fetch_fsi("Nonperforming loans to total gross loans", "NPL_RATIO")


def fetch_bank_roa() -> tuple[list[dict], dict]:
    """Bank return on assets (ROA), %, quarterly. Found 2026-08-31 in the
    same formId=314 Financial Soundness Indicators form already connected
    for CAPITAL_ADEQUACY_RATIO/NPL_RATIO/LOANS_TO_ECONOMY -- checked its
    other `indicator` values under the same subject and found this is one
    of many additional clean, single-valued (per-quarter) ratio indicators
    present. Verified live: 18 rows, all unique dates, ~4.95-5.21% recently
    -- consistent with the same 2024-Q2 data-currency cutoff as every other
    indicator sourced from this specific NBK form/subject (not a new
    staleness issue introduced here)."""
    return _fetch_fsi("Return on assets", "BANK_ROA")


def fetch_bank_roe() -> tuple[list[dict], dict]:
    """Bank return on equity (ROE), %, quarterly. Same form/subject as
    BANK_ROA. Verified live 2026-08-31: 18 rows, all unique dates,
    ~31.7-36.8% recently -- high but plausible for Kazakhstan's banking
    sector, known for wide margins."""
    return _fetch_fsi("Return on equity", "BANK_ROE")


def fetch_loans_to_economy() -> tuple[list[dict], dict]:
    """Total gross loans, second-tier banks (deposit takers), million KZT,
    quarterly. Resolves the LOANS_TO_ECONOMY gap logged as not_connected in
    an earlier batch (formIds 4/445/488/493 -- raw loan microdata with zero
    aggregate rows in any of them). Found this batch by going back to the
    SAME Financial Soundness Indicators form (314) already connected for
    CAPITAL_ADEQUACY_RATIO/NPL_RATIO and checking its other `indicator`
    values -- 'Total gross loans' is NBK's own already-aggregated headline
    figure, no summation needed. Verified live 2026-08-30: 18 rows, all
    unique dates, ~25.9-30.3 trillion KZT (2023-2024) -- a plausible scale
    for Kazakhstan's total bank credit stock. Note the source unit is
    thousand KZT; converted to million KZT here for consistency with other
    KZT-denominated indicators in this project."""
    records, manifest = _fetch_fsi("Total gross loans", "LOANS_TO_ECONOMY")
    for r in records:
        r["value"] = r["value"] / 1000.0
    manifest["note"] = (
        "Million KZT (converted from the source's thousand-KZT unit). Banking-sector "
        "Financial Soundness Indicator, second-tier banks (deposit takers)."
    )
    return records, manifest


# ---------------------------------------------------------------------------
# FDI_NET_INFLOW: found 2026-08-31 via GET /api/v1/data/categories, category
# "external sector" -> "balance of payments" -> formId=337 "Direct
# investments according to the directional principle: flows for the
# period" -- the standard IMF BPM6-style "directional principle" net FDI
# flow series (as opposed to the many gross/asset-liability/by-country/by-
# sector variants also present in this category, e.g. formIds 286-335,
# 400-403 -- those give geographic/sectoral breakdowns of the same
# underlying flows, not picked here). Row matched by the exact code
# 'Direct investment in reporting economy (net inflow)' combined with
# direction_code='Direct investment in Kazakhstan' (this exact code string
# also appears once with direction_code=None, labeled 'Net direct
# investment' -- a different, netted-against-outflow headline figure, not
# used here to keep this indicator as the standard BPM6 "net inflow"
# concept specifically). Verified live 2026-08-31 with full pagination: 85
# quarterly points, 2005-Q1 through 2026-Q1, ranging from USD -2,495.6
# million (2025-Q4, a net-disinvestment quarter) to several USD 4,000+
# million quarters around 2008-2009 -- genuinely volatile, including
# negative quarters, a real and expected pattern for BPM6 net FDI flows
# (loan repayments/divestments can exceed new investment in a given
# quarter), not a data error.
# ---------------------------------------------------------------------------
FDI_FORM_ID = "337"
FDI_CODE = "Direct investment in reporting economy (net inflow)"
FDI_DIRECTION = "Direct investment in Kazakhstan"


# Fields of an NBK open-data row that are NOT classification dimensions and must never
# disqualify a row in the "no other classification field set" checks: the value and its
# date, and `row_id`, a technical row number the API added on 2026-09-15 (every row of
# every form; the pages were otherwise byte-identical to 2026-09-09) -- it stopped 65
# series in one run until it was listed here.
NON_CLASSIFICATION_FIELDS = ("report_date", "amount", "row_id")
# Per-form attributes that vary from row to row but do not classify a series either, both
# added by the API on 2026-09-15: formId=35 (KASE) gained `period`, a month label that only
# repeats report_date ("apr", "30 jun"); formId=476 (gold bullion sales) gained `weight`, the
# total weight of the pieces sold in the quarter -- a second measure, not a dimension.
FORM_IGNORE_FIELDS = {"35": ("period",), "476": ("weight",)}


_FORM_PAGES_CACHE: dict[str, tuple[list[dict], list[dict]]] = {}


def _fetch_nbk_form_paginated(form_id: str, indicator_id: str) -> list[dict]:
    """Shared full-pagination fetcher for any data.nationalbank.kz open-data
    form. Loops page=0,1,2,... until all totalRows are collected (verified
    live this session that page=0 and page=1 are NOT full duplicates at
    production pageSize=500 -- adjacent pages just share one harmless
    overlapping boundary row -- see the FDI_NET_INFLOW/GOV_SECURITIES_MEUKAM
    module comments for the investigation that ruled out a data-loss bug
    here). Archives every row of every page and returns the flat row list
    (in the API's order); callers filter for their own target row(s) and
    raise StructuralChangeError themselves if nothing matches, since what
    "matching" means is form-specific.

    The archive is the CANONICAL form of the pages (lib/nbk_pages), not the
    bytes as returned: the API labels columns differently from page to page
    at random and does not promise a row order, so the same data came back as
    different bytes on every call and the 13.7 MB insurance form (formId=132)
    and the balance-of-payments form (324) were archived again on nearly every
    run, 2026-08-31..09-26. Canonical = all rows unchanged and none dropped,
    sorted by report_date then full row content; envelope fields once;
    distinct column entries sorted; sorted keys. The manifest records this in
    `raw_format` / `raw_normalisation`.
    """
    # One form serves up to seven series; the pages are fetched once per process and the
    # 21-page balance-of-payments form no longer costs 0.8 minutes per series (24 minutes
    # of the 63-minute CI run of 2026-09-15 were NBK, most of it repeated form downloads).
    if form_id not in _FORM_PAGES_CACHE:
        pages: list[dict] = []
        rows: list[dict] = []
        page = 0
        while True:
            resp = requests.get(MONETARY_AGGREGATES_URL, headers=HEADERS,
                                 params={"formId": form_id, "page": str(page), "pageSize": "500"},
                                 timeout=30)
            resp.raise_for_status()
            data = resp.json()
            pages.append(data)
            rows.extend(data["rows"])
            if len(rows) >= data["totalRows"]:
                break
            page += 1
        _FORM_PAGES_CACHE[form_id] = (pages, rows)
    raw_pages, all_rows = _FORM_PAGES_CACHE[form_id]
    all_rows = list(all_rows)

    raw_content = nbk_pages.canonical_form_bytes(raw_pages)
    today = date.today()
    path = raw_store.save_raw_bytes(SOURCE, indicator_id, today, "json", raw_content)
    raw_store.write_download_manifest(SOURCE, indicator_id, today, {
        "downloaded_at": datetime.now().isoformat(),
        "source_url": MONETARY_AGGREGATES_URL, "form_id": form_id,
        "n_pages": len(raw_pages), "total_rows": raw_pages[0]["totalRows"], "rows_archived": len(all_rows),
        "raw_file": path.name if path is not None else None,
        "raw_format": nbk_pages.CANONICAL_FORMAT, "raw_normalisation": nbk_pages.NORMALISATION,
    })
    return all_rows


def fetch_fdi_net_inflow() -> tuple[list[dict], dict]:
    """Net foreign direct investment inflow to Kazakhstan, BPM6 directional
    principle, USD million, quarterly. See FDI_FORM_ID module comment above
    for how the row was disambiguated from several related FDI series in
    the same form."""
    all_rows = _fetch_nbk_form_paginated(FDI_FORM_ID, "FDI_NET_INFLOW")

    matching = [r for r in all_rows if r.get("code") == FDI_CODE and r.get("direction_code") == FDI_DIRECTION]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/FDI_NET_INFLOW",
                f"WHAT CHANGED: no rows found with code={FDI_CODE!r}, direction_code={FDI_DIRECTION!r} in formId={FDI_FORM_ID}",
                "EXPECTED: the standard BPM6 net-inflow row",
                "ACTUAL: zero matching rows",
                f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId={FDI_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )

    records = [{"date": r["report_date"], "value": float(r["amount"])} for r in matching]
    records.sort(key=lambda r: r["date"])
    manifest = {
        "frequency": "quarterly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={FDI_FORM_ID}",
        "dataset_id": f"formId={FDI_FORM_ID},code={FDI_CODE},direction={FDI_DIRECTION}",
        "note": "USD million. Net foreign direct investment inflow to Kazakhstan (BPM6 "
                "directional principle) -- from the balance of payments financial account, "
                "not the same concept as domestic fixed-capital investment (INVESTMENT).",
    }
    return records, manifest


# ---------------------------------------------------------------------------
# GOV_SECURITIES_MEUKAM: found 2026-08-31 via the same categories browse,
# category "securities" -> formId=430 "Structure of national currency
# denominated Government Securities in Circulation" -- the closest thing to
# a "domestic government securities market" aggregate available (a
# previously-noted gap: earlier research into formIds 16/17/430 concluded
# "no aggregate found"). Re-checked live this session: formId=430 gives an
# END-OF-PERIOD OUTSTANDING STOCK (not a flow, unlike formIds 16/17 which
# are auction/secondary-market transaction VOLUMES) broken down by
# instrument type (14 distinct sec_type values: МЕККАМ, МЕUКАМ, МЕОКАМ,
# METIKAM, Municipal Government Securities, Notes of NBK, etc.) -- but,
# confirmed by listing every sec_type value across the full series, there
# is genuinely NO "Total" row provided by the source. Rather than fabricate
# a total by summing components ourselves (inconsistent with this
# project's practice of not computing aggregates the source agency doesn't
# itself publish -- see POVERTY_HEADCOUNT's notes for the same principle
# applied to a ratio), this connects only the single largest, most
# economically meaningful component -- 'МЕUКАМ' (medium/long-term treasury
# bonds), which alone is ~22.4 trillion KZT as of 2026-08, an order of
# magnitude larger than every other instrument type combined. Labeled
# precisely as this one instrument, not as "total government securities
# market", to avoid overstating what this actually measures. Verified live
# 2026-08-31 with full pagination: 199 monthly points, 2010-02 through
# 2026-08, all unique dates, million KZT.
# ---------------------------------------------------------------------------
GOV_SECURITIES_FORM_ID = "430"
GOV_SECURITIES_MEUKAM_TYPE = "МЕUКАМ"


def fetch_gov_securities_meukam() -> tuple[list[dict], dict]:
    """MEUKAM (medium/long-term treasury bonds) outstanding, million KZT,
    end of month. See GOV_SECURITIES_FORM_ID module comment above for why
    this single instrument was picked over a fabricated cross-instrument
    total."""
    all_rows = _fetch_nbk_form_paginated(GOV_SECURITIES_FORM_ID, "GOV_SECURITIES_MEUKAM")

    matching = [r for r in all_rows if r.get("sec_type") == GOV_SECURITIES_MEUKAM_TYPE]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/GOV_SECURITIES_MEUKAM",
                f"WHAT CHANGED: no rows found with sec_type={GOV_SECURITIES_MEUKAM_TYPE!r} in formId={GOV_SECURITIES_FORM_ID}",
                "EXPECTED: the МЕUКАМ instrument-type row",
                "ACTUAL: zero matching rows",
                f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId={GOV_SECURITIES_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )

    records = [{"date": r["report_date"], "value": float(r["amount"])} for r in matching]
    records.sort(key=lambda r: r["date"])
    manifest = {
        "frequency": "monthly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={GOV_SECURITIES_FORM_ID}",
        "dataset_id": f"formId={GOV_SECURITIES_FORM_ID},sec_type={GOV_SECURITIES_MEUKAM_TYPE}",
        "note": "Million KZT, end of month. МЕUКАМ (medium/long-term treasury bonds) outstanding "
                "-- the single largest domestic government securities instrument type, NOT a "
                "total across all instrument types (the source publishes no such total; other "
                "types include МЕККАМ, МЕОКАМ, METIKAM, Municipal Government Securities, Notes "
                "of NBK -- the latter is a central-bank sterilization instrument, not strictly "
                "a government security).",
    }
    return records, manifest


# ---------------------------------------------------------------------------
# IIP_NET / IIP_ASSETS / IIP_LIABILITIES: found 2026-08-31 via GET
# /api/v1/data/categories -> "external sector" -> "international investment
# position" -> formId=309 "International Investment Position of Kazakhstan:
# standard presentation". This form has 16 classification dimensions
# (sector, instrument class x4 sub-levels, term type, etc.) for its detailed
# breakdown rows, but three completely UNCLASSIFIED headline rows also exist
# per period: attribute_code='Net International Investment Position' (no
# class_type_code at all), and attribute_code='Assets'/'Liabilities' each
# paired with a matching class_type_code of the same name and nothing else
# set -- found by filtering the full row set for entries with every
# classification field empty except these two, which left exactly 3 unique
# combinations. Verified live: Assets - Liabilities = Net to the cent for a
# sample quarter (160,536.11 - 232,516.43 = -71,980.32, 2021-Q1) -- confirms
# these are genuinely the top-level aggregates, not a coincidence. 22
# quarterly points each, 2021-Q1 through 2026-Q1 (a shorter history than
# most other NBK indicators -- this presentation format doesn't appear to
# extend further back on this endpoint), USD million.
# ---------------------------------------------------------------------------
IIP_FORM_ID = "309"
IIP_NET_ATTRIBUTE = "Net International Investment Position"
IIP_ASSETS_ATTRIBUTE = "Assets"
IIP_LIABILITIES_ATTRIBUTE = "Liabilities"


def _fetch_iip_row(attribute: str, indicator_id: str, note: str) -> tuple[list[dict], dict]:
    all_rows = _fetch_nbk_form_paginated(IIP_FORM_ID, indicator_id)

    matching = [r for r in all_rows if r.get("attribute_code") == attribute
                and r.get("class_type_code") in (None, attribute)
                and not r.get("sector_code") and not r.get("instrument_class_code")
                and not r.get("functional_category_code")]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id}",
                f"WHAT CHANGED: no unclassified rows found with attribute_code={attribute!r} in formId={IIP_FORM_ID}",
                "EXPECTED: the top-level unclassified aggregate row",
                "ACTUAL: zero matching rows",
                f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId={IIP_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )

    records = [{"date": r["report_date"], "value": float(r["amount"])} for r in matching]
    records.sort(key=lambda r: r["date"])
    manifest = {
        "frequency": "quarterly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={IIP_FORM_ID}",
        "dataset_id": f"formId={IIP_FORM_ID},attribute_code={attribute}",
        "note": note,
    }
    return records, manifest


def fetch_iip_net() -> tuple[list[dict], dict]:
    """Net International Investment Position of Kazakhstan, USD million,
    quarterly (foreign assets minus foreign liabilities). Negative = net
    external liability position (typical for an FDI-heavy emerging
    market)."""
    records, manifest = _fetch_iip_row(
        IIP_NET_ATTRIBUTE, "IIP_NET",
        "USD million. Net International Investment Position (total foreign assets held by "
        "Kazakhstan residents minus total foreign liabilities owed by Kazakhstan residents). "
        "Negative values indicate a net external liability position.",
    )
    rows, url = _nbk_xlsx_rows("IIP")
    records = splice_xlsx_history("IIP_NET", records, nbk_stock_by_line(rows, 1), url)
    manifest["note"] += f" Before the API's first quarter: line 1 of the NBK IIP file ({url}), equal to the API on all shared quarters."
    return records, manifest


def fetch_iip_assets() -> tuple[list[dict], dict]:
    """Total foreign assets held by Kazakhstan residents, USD million,
    quarterly (IIP asset side)."""
    return _fetch_iip_row(
        IIP_ASSETS_ATTRIBUTE, "IIP_ASSETS",
        "USD million. Total foreign assets held by Kazakhstan residents (International "
        "Investment Position, asset side).",
    )


def fetch_iip_liabilities() -> tuple[list[dict], dict]:
    """Total foreign liabilities owed by Kazakhstan residents, USD million,
    quarterly (IIP liability side)."""
    return _fetch_iip_row(
        IIP_LIABILITIES_ATTRIBUTE, "IIP_LIABILITIES",
        "USD million. Total foreign liabilities owed by Kazakhstan residents (International "
        "Investment Position, liability side).",
    )


# ---------------------------------------------------------------------------
# CURRENT_ACCOUNT_BALANCE: found 2026-08-31 via GET /api/v1/data/categories
# -> "external sector" -> "balance of payments" -> formId=324 "Current
# account of the balance of payments". Same shape as the IIP forms above:
# many classified breakdown rows (by sector, instrument, transaction type),
# plus one completely unclassified headline row per quarter -- code='Current
# account', account_type_code='Current account', every other classification
# field empty -- was the very first row returned by the API, no search
# needed. Verified live: 24 quarterly points, 2020-Q1 through 2026-Q1, USD
# million, recently negative (e.g. -5,180.4 in 2025-Q4) -- a current account
# deficit, a plausible and well-known pattern for Kazakhstan given large
# FDI-related income outflows even alongside a goods trade surplus.
# ---------------------------------------------------------------------------
CURRENT_ACCOUNT_FORM_ID = "324"
CURRENT_ACCOUNT_CODE = "Current account"


def fetch_current_account_balance() -> tuple[list[dict], dict]:
    """Current account balance of the balance of payments, USD million,
    quarterly. Negative = deficit."""
    all_rows = _fetch_nbk_form_paginated(CURRENT_ACCOUNT_FORM_ID, "CURRENT_ACCOUNT_BALANCE")

    matching = [r for r in all_rows if r.get("code") == CURRENT_ACCOUNT_CODE
                and r.get("account_type_code") == CURRENT_ACCOUNT_CODE
                and not r.get("instrument_type_code") and not r.get("sector_economy_type_code")]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/CURRENT_ACCOUNT_BALANCE",
                f"WHAT CHANGED: no unclassified rows found with code={CURRENT_ACCOUNT_CODE!r} in formId={CURRENT_ACCOUNT_FORM_ID}",
                "EXPECTED: the top-level unclassified current-account-balance row",
                "ACTUAL: zero matching rows",
                f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId={CURRENT_ACCOUNT_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )

    recent = {r["report_date"]: float(r["amount"]) for r in matching}
    merged, merge_note = _bop_merge("CURRENT_ACCOUNT", "CURRENT_ACCOUNT_BALANCE", recent)
    records = [{"date": d, "value": v} for d, v in sorted(merged.items())]
    manifest = {
        "frequency": "quarterly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={BOP_HISTORY_FORM_ID}",
        "dataset_id": f"formId={BOP_HISTORY_FORM_ID}+{CURRENT_ACCOUNT_FORM_ID},code={CURRENT_ACCOUNT_CODE}",
        "note": "USD million. Current account balance of the balance of payments. Negative "
                f"values indicate a deficit. Quarters: {merge_note}.",
    }
    return records, manifest


# ---------------------------------------------------------------------------
# PENSION_FUND_ASSETS: found 2026-08-31 in formId=25 "Information on the
# volume of pension savings and the number of individual pension accounts
# of contributors" (category "financial sector" -> pension funds). Most
# rows in this form are receipts/disposals FLOWS (contributions, payouts,
# fees) broken down by class_subtype1/2/3, plus a "Cost of one conventional
# unit of pension assets" NAV-per-unit series and an account-count series --
# but under class_type='Pension savings' specifically, one row per month has
# every class_subtype field empty: the total STOCK of pension savings held
# by Kazakhstan's Unified Accumulative Pension Fund (UAPF/ЕНПФ), roughly
# consistent with (though not exactly equal to, likely a small residual
# component not broken out) the sum of its own compulsory/voluntary/
# compulsory-professional sub-rows for the same date. Verified live: 43
# unique monthly dates, 2023-01 through 2026-08, thousand KZT -- 27.07
# trillion KZT as of 2026-08, a plausible scale for Kazakhstan's national
# pension fund (one of the country's largest institutional investors).
# ---------------------------------------------------------------------------
PENSION_FUND_FORM_ID = "25"
PENSION_FUND_CLASS_TYPE = "Pension savings"


def fetch_pension_fund_assets() -> tuple[list[dict], dict]:
    """Total pension savings held by Kazakhstan's Unified Accumulative
    Pension Fund (UAPF/ЕНПФ), million KZT, end of month."""
    all_rows = _fetch_nbk_form_paginated(PENSION_FUND_FORM_ID, "PENSION_FUND_ASSETS")

    matching = [r for r in all_rows if r.get("class_type") == PENSION_FUND_CLASS_TYPE
                and not r.get("class_subtype1") and not r.get("class_subtype2") and not r.get("class_subtype3")]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/PENSION_FUND_ASSETS",
                f"WHAT CHANGED: no unclassified rows found with class_type={PENSION_FUND_CLASS_TYPE!r} in formId={PENSION_FUND_FORM_ID}",
                "EXPECTED: the top-level unclassified pension-savings total row",
                "ACTUAL: zero matching rows",
                f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId={PENSION_FUND_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )

    records = [{"date": r["report_date"], "value": float(r["amount"]) / 1000.0} for r in matching]
    records.sort(key=lambda r: r["date"])
    manifest = {
        "frequency": "monthly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={PENSION_FUND_FORM_ID}",
        "dataset_id": f"formId={PENSION_FUND_FORM_ID},class_type={PENSION_FUND_CLASS_TYPE}",
        "note": "Million KZT (converted from the source's thousand-KZT unit). Total pension "
                "savings held by Kazakhstan's Unified Accumulative Pension Fund (UAPF/ЕНПФ), "
                "end of month.",
    }
    return records, manifest


# ---------------------------------------------------------------------------
# INSURANCE_PREMIUMS_GENERAL / INSURANCE_PREMIUMS_LIFE: found 2026-08-31 in
# formId=132 "Total statement on insurance premiums of insurance
# (reinsurance) organizations" (category "financial sector" -> insurance).
# Row matched: pnl_subtype='Insurance premiums accepted under insurance
# contracts' AND insurance_type='Total' (this dimension also has
# 'Compulsory insurance'/'Voluntary personal insurance'/'Voluntary property
# insurance' sub-values, correctly excluded) AND no residency filter set
# (the residency dimension separately breaks the same total into
# Residents/Non-residents sub-rows). insurance_org_type has only two
# values, 'General' and 'Life' (general/non-life insurers vs life
# insurers) -- NO combined-total value exists across this dimension, so
# rather than fabricate a General+Life sum ourselves, this connects both
# as separate, honestly-labeled indicators. Verified live with full
# pagination: 31 unique monthly dates each, 2023-02 through 2026-07,
# thousand KZT.
# ---------------------------------------------------------------------------
INSURANCE_PREMIUMS_FORM_ID = "132"
INSURANCE_PREMIUMS_PNL_SUBTYPE = "Insurance premiums accepted under insurance contracts"


def _fetch_insurance_premiums(org_type: str, indicator_id: str, note: str) -> tuple[list[dict], dict]:
    all_rows = _fetch_nbk_form_paginated(INSURANCE_PREMIUMS_FORM_ID, indicator_id)

    matching = [r for r in all_rows if r.get("pnl_subtype") == INSURANCE_PREMIUMS_PNL_SUBTYPE
                and r.get("insurance_type") == "Total" and r.get("insurance_org_type") == org_type
                and not r.get("residency")]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id}",
                f"WHAT CHANGED: no unclassified-residency rows found with pnl_subtype={INSURANCE_PREMIUMS_PNL_SUBTYPE!r}, "
                f"insurance_type='Total', insurance_org_type={org_type!r} in formId={INSURANCE_PREMIUMS_FORM_ID}",
                "EXPECTED: the top-level total-premiums row for this organization type",
                "ACTUAL: zero matching rows",
                f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId={INSURANCE_PREMIUMS_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )

    records = [{"date": r["report_date"], "value": float(r["amount"]) / 1000.0} for r in matching]
    records.sort(key=lambda r: r["date"])
    manifest = {
        "frequency": "monthly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={INSURANCE_PREMIUMS_FORM_ID}",
        "dataset_id": f"formId={INSURANCE_PREMIUMS_FORM_ID},insurance_org_type={org_type},insurance_type=Total",
        "note": note,
    }
    return records, manifest


def fetch_insurance_premiums_general() -> tuple[list[dict], dict]:
    """Total insurance premiums accepted, general (non-life) insurance
    organizations, million KZT, monthly (year-to-date cumulative within
    each calendar year, per the source's own reporting convention)."""
    return _fetch_insurance_premiums(
        "General", "INSURANCE_PREMIUMS_GENERAL",
        "Million KZT (converted from the source's thousand-KZT unit). Total insurance "
        "premiums accepted under insurance and reinsurance contracts, GENERAL (non-life) "
        "insurance organizations. Not the same total as INSURANCE_PREMIUMS_LIFE -- the "
        "source provides no combined General+Life aggregate.",
    )


def fetch_insurance_premiums_life() -> tuple[list[dict], dict]:
    """Total insurance premiums accepted, life insurance organizations,
    million KZT, monthly."""
    return _fetch_insurance_premiums(
        "Life", "INSURANCE_PREMIUMS_LIFE",
        "Million KZT (converted from the source's thousand-KZT unit). Total insurance "
        "premiums accepted under insurance and reinsurance contracts, LIFE insurance "
        "organizations. Not the same total as INSURANCE_PREMIUMS_GENERAL -- the source "
        "provides no combined General+Life aggregate.",
    )


# ---------------------------------------------------------------------------
# PENSION_PAYMENTS: found 2026-08-31 in formId=29 "Information on the volume
# of pension savings and the number of individual pension accounts of
# contributors" (category "financial sector" -> accumulative pension
# system). Row matched: class_type='Pension savings payments',
# row_code='Pension savings payments' (the unclassified top-level total --
# excludes per-country and per-reason sub-rows) AND type='thsd. tenge'
# (this form ALSO reports the identical row_code/class_type combination
# twice more per date with type='Units' for headcount/transaction-count
# series -- excluding on `type` was required to get exactly one row per
# date, verified live). Year-to-date cumulative within each calendar year,
# same convention as PENSION_FUND_ASSETS/INSURANCE_PREMIUMS_*. Verified
# live with full pagination: 44 unique monthly dates, 2023-01 through
# 2026-08, thousand KZT (1.16 trillion KZT YTD as of Jan 2023 alone,
# consistent with Kazakhstan's well-publicized 2023 one-time pension
# withdrawal program for housing/medical/education use).
# ---------------------------------------------------------------------------
PENSION_PAYMENTS_FORM_ID = "29"
PENSION_PAYMENTS_CLASS_TYPE = "Pension savings payments"


def fetch_pension_payments() -> tuple[list[dict], dict]:
    """Total pension savings payments made from Kazakhstan's Unified
    Accumulative Pension Fund (UAPF/ЕНПФ), million KZT, monthly
    (year-to-date cumulative within each calendar year)."""
    all_rows = _fetch_nbk_form_paginated(PENSION_PAYMENTS_FORM_ID, "PENSION_PAYMENTS")

    matching = [r for r in all_rows if r.get("class_type") == PENSION_PAYMENTS_CLASS_TYPE
                and r.get("row_code") == PENSION_PAYMENTS_CLASS_TYPE and r.get("type") == "thsd. tenge"]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/PENSION_PAYMENTS",
                f"WHAT CHANGED: no unclassified rows found with class_type={PENSION_PAYMENTS_CLASS_TYPE!r}, "
                "type='thsd. tenge' in formId=" + PENSION_PAYMENTS_FORM_ID,
                "EXPECTED: the top-level unclassified pension-payments total row",
                "ACTUAL: zero matching rows",
                f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId={PENSION_PAYMENTS_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )

    records = [{"date": r["report_date"], "value": float(r["amount"]) / 1000.0} for r in matching]
    records.sort(key=lambda r: r["date"])
    manifest = {
        "frequency": "monthly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={PENSION_PAYMENTS_FORM_ID}",
        "dataset_id": f"formId={PENSION_PAYMENTS_FORM_ID},class_type={PENSION_PAYMENTS_CLASS_TYPE}",
        "note": "Million KZT (converted from the source's thousand-KZT unit). Total pension "
                "savings payments made from Kazakhstan's Unified Accumulative Pension Fund "
                "(UAPF/ЕНПФ) -- year-to-date cumulative within each calendar year, resets each "
                "January.",
    }
    return records, manifest


# ---------------------------------------------------------------------------
# RESERVES_IMPORT_COVER: found 2026-08-31 in formId=469 "The indicators of
# the adequacy of the international reserves of the Republic of Kazakhstan"
# (category "external sector"). A small form with 5 named `indicator`
# values per report_date. Verified live with full pagination: 50 unique
# quarterly dates, 2014-Q1 through 2026-Q2, smooth/continuous throughout.
#
# The form's OTHER 3 percent-denominated indicators (Guidotti rule,
# financing-potential-outflow, financing-liabilities-in-broad-money) were
# investigated and explicitly DECLINED: starting exactly 2026-01-01 their
# values drop ~100x in magnitude (e.g. Guidotti: 135.9 -> 1.495 between
# 2025-10-01 and 2026-01-01) while still labeled value_type1='percent', and
# the broad-money indicator's `indicator` label field is missing entirely
# from those same two dates onward. This is a confirmed, current source-side
# structural break (verified by inspecting the raw rows directly, not
# guessed), not a real economic collapse -- reconciling it would mean
# guessing whether to rescale old or new values, which the MASTER TASK rules
# forbid. Only the unaffected "number of months" import-cover indicator is
# connected.
# ---------------------------------------------------------------------------
RESERVE_ADEQUACY_FORM_ID = "469"


def _fetch_reserve_adequacy(indicator_label: str, indicator_id: str, note: str) -> tuple[list[dict], dict]:
    all_rows = _fetch_nbk_form_paginated(RESERVE_ADEQUACY_FORM_ID, indicator_id)

    matching = [r for r in all_rows if r.get("indicator") == indicator_label]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id}",
                f"WHAT CHANGED: no rows found with indicator={indicator_label!r} in formId={RESERVE_ADEQUACY_FORM_ID}",
                "EXPECTED: this named reserve-adequacy indicator series",
                "ACTUAL: zero matching rows",
                f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId={RESERVE_ADEQUACY_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )

    records = [{"date": r["report_date"], "value": float(r["amount"])} for r in matching]
    records.sort(key=lambda r: r["date"])
    manifest = {
        "frequency": "quarterly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={RESERVE_ADEQUACY_FORM_ID}",
        "dataset_id": f"formId={RESERVE_ADEQUACY_FORM_ID},indicator={indicator_label}",
        "note": note,
    }
    return records, manifest


def fetch_reserves_import_cover() -> tuple[list[dict], dict]:
    """International reserves adequacy for financing imports, number of
    months of import cover, quarterly. NBK's own benchmark: adequate level
    is at least 3 months."""
    return _fetch_reserve_adequacy(
        "The value of the international reserves adequate for financing imports",
        "RESERVES_IMPORT_COVER",
        "Number of months of import cover provided by Kazakhstan's international reserves. "
        "NBK's own stated adequate level: at least 3 months.",
    )


# ---------------------------------------------------------------------------
# PRODUCTION_VOLUME_DIFFUSION_INDEX / PRODUCTION_EXPECTATIONS_DIFFUSION_INDEX
# / DEMAND_DIFFUSION_INDEX / DEMAND_EXPECTATIONS_DIFFUSION_INDEX: found
# 2026-08-31 in NBK's "Survey Results" -> "Enterprise Monitoring" category
# (quarterly business-tendency survey of Kazakhstani enterprises, similar
# methodology to BUSINESS_ACTIVITY_INDEX/formId=339 but form-specific).
# formId=365 "Production volume" and formId=366 "Demand for goods/service"
# each break their diffusion index down by `industry` (Professional
# services, Real estate, IT, etc.) AND publish a genuine economy-wide
# `industry`='All sectors' aggregate row -- no fabrication needed, this
# aggregate is the source's own. A diffusion index >50 signals expansion,
# <50 contraction, =50 neutral (standard PMI-style convention, confirmed by
# the "expectations" vs "actual" pairing and the values oscillating around
# 50). Verified live with full pagination and zero duplicate dates: formId=365
# series have 42 quarterly points each (2016-Q2 to 2026-Q3), formId=366
# series have 86 quarterly points each (2005-Q2 to 2026-Q3, the longest
# history found in any NBK survey form so far).
# ---------------------------------------------------------------------------
def _fetch_enterprise_survey_index(form_id: str, indicator_code: str, indicator_id: str, note: str) -> tuple[list[dict], dict]:
    all_rows = _fetch_nbk_form_paginated(form_id, indicator_id)

    matching = [r for r in all_rows if r.get("industry") == "All sectors" and r.get("indicator_code") == indicator_code]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id}",
                f"WHAT CHANGED: no rows found with industry='All sectors', indicator_code={indicator_code!r} in formId={form_id}",
                "EXPECTED: the economy-wide aggregate diffusion-index row",
                "ACTUAL: zero matching rows",
                f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId={form_id} and update scripts/fetchers/nbk.py",
            ])
        )

    records = [{"date": r["report_date"], "value": float(r["amount"])} for r in matching]
    records.sort(key=lambda r: r["date"])
    manifest = {
        "frequency": "quarterly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={form_id}",
        "dataset_id": f"formId={form_id},industry=All sectors,indicator_code={indicator_code}",
        "note": note,
    }
    return records, manifest


def fetch_production_volume_diffusion_index() -> tuple[list[dict], dict]:
    """NBK enterprise monitoring survey: economy-wide diffusion index of
    reported production volume change, quarterly. >50 expansion, <50
    contraction, =50 neutral."""
    return _fetch_enterprise_survey_index(
        "365", "Production volume - Diffusion index", "PRODUCTION_VOLUME_DIFFUSION_INDEX",
        "Diffusion index (0-100, 50=neutral). NBK enterprise monitoring survey, economy-wide "
        "('All sectors') aggregate of enterprises' reported change in production volume over "
        "the quarter.",
    )


def fetch_production_expectations_diffusion_index() -> tuple[list[dict], dict]:
    """NBK enterprise monitoring survey: economy-wide diffusion index of
    expected production volume change next quarter."""
    return _fetch_enterprise_survey_index(
        "365", "Production volume expectations - Diffusion index", "PRODUCTION_EXPECTATIONS_DIFFUSION_INDEX",
        "Diffusion index (0-100, 50=neutral). NBK enterprise monitoring survey, economy-wide "
        "('All sectors') aggregate of enterprises' EXPECTED production volume change next "
        "quarter.",
    )


def fetch_demand_diffusion_index() -> tuple[list[dict], dict]:
    """NBK enterprise monitoring survey: economy-wide diffusion index of
    reported demand for goods/services, quarterly."""
    return _fetch_enterprise_survey_index(
        "366", "Demand - Diffusion index", "DEMAND_DIFFUSION_INDEX",
        "Diffusion index (0-100, 50=neutral). NBK enterprise monitoring survey, economy-wide "
        "('All sectors') aggregate of enterprises' reported change in demand for their "
        "goods/services over the quarter.",
    )


def fetch_demand_expectations_diffusion_index() -> tuple[list[dict], dict]:
    """NBK enterprise monitoring survey: economy-wide diffusion index of
    expected demand for goods/services next quarter."""
    return _fetch_enterprise_survey_index(
        "366", "Demand expectations - Diffusion index", "DEMAND_EXPECTATIONS_DIFFUSION_INDEX",
        "Diffusion index (0-100, 50=neutral). NBK enterprise monitoring survey, economy-wide "
        "('All sectors') aggregate of enterprises' EXPECTED demand for their goods/services "
        "next quarter.",
    )


# ---------------------------------------------------------------------------
# Remaining NBK "Enterprise Monitoring" survey indicators, all found 2026-08-31
# by probing the category's forms and reusing the same
# `industry`='All sectors' + `indicator_code` match as the production/demand
# indices above. Every series below was verified live with full pagination and
# zero duplicate dates, and its point count was checked to EXACTLY equal the
# number of calendar quarters in its own date range (42 for 2016-Q2..2026-Q3,
# 86 for 2005-Q2..2026-Q3, 26 for 2020-Q2..2026-Q3) -- i.e. genuinely regular
# quarterly series with no gaps, not merely "no duplicates".
#
# Note these are not all diffusion indices: formId=347 reports averages in
# percent/months, 369 a weighted-average percent, 378/368 shares of
# respondents in percent, and 392 a weighted-average percent. Units are stated
# per indicator in config/indicators.yaml and in each note below.
#
# formId=360 "Change in average wage" was investigated and DECLINED: despite
# every row being labeled `period`='quarter', the actual reporting dates are
# SEMI-ANNUAL (2016-04, 2016-10, 2017-04, 2017-10, ... for the actual series;
# Jan/Jul for the expectations series), switching to consecutive quarters only
# in 2026. Publishing a mid-series frequency change as "quarterly" would be
# wrong, so it is left unconnected rather than mislabeled.
# ---------------------------------------------------------------------------
def fetch_loan_rate_acceptable_kzt() -> tuple[list[dict], dict]:
    """Interest rate on tenge loans that surveyed enterprises consider
    acceptable, percent per annum, quarterly."""
    return _fetch_enterprise_survey_index(
        "347", "Acceptable interest rate of loans in tenge", "LOAN_RATE_ACCEPTABLE_KZT",
        "Percent per annum, average across respondents. NBK enterprise monitoring survey, "
        "economy-wide ('All sectors'): the interest rate on TENGE loans that surveyed "
        "enterprises report as acceptable for borrowing. A survey-reported willingness "
        "measure, not a market rate -- compare against LENDING_RATE for the actual rate.",
    )


def fetch_loan_rate_acceptable_fx() -> tuple[list[dict], dict]:
    """Interest rate on foreign-currency loans that surveyed enterprises
    consider acceptable, percent per annum, quarterly."""
    return _fetch_enterprise_survey_index(
        "347", "Acceptable interest rate of loans in foreign currency", "LOAN_RATE_ACCEPTABLE_FX",
        "Percent per annum, average across respondents. NBK enterprise monitoring survey, "
        "economy-wide ('All sectors'): the interest rate on FOREIGN-CURRENCY loans that "
        "surveyed enterprises report as acceptable for borrowing. A survey-reported "
        "willingness measure, not a market rate.",
    )


def fetch_loan_term_acceptable_kzt() -> tuple[list[dict], dict]:
    """Loan term on tenge loans that surveyed enterprises consider
    acceptable, months, quarterly."""
    return _fetch_enterprise_survey_index(
        "347", "Acceptable term of loans in tenge", "LOAN_TERM_ACCEPTABLE_KZT",
        "Months, average across respondents. NBK enterprise monitoring survey, economy-wide "
        "('All sectors'): the loan maturity on TENGE loans that surveyed enterprises report "
        "as acceptable for borrowing.",
    )


def fetch_loan_term_acceptable_fx() -> tuple[list[dict], dict]:
    """Loan term on foreign-currency loans that surveyed enterprises consider
    acceptable, months, quarterly."""
    return _fetch_enterprise_survey_index(
        "347", "Acceptable term of loans in foreign currency", "LOAN_TERM_ACCEPTABLE_FX",
        "Months, average across respondents. NBK enterprise monitoring survey, economy-wide "
        "('All sectors'): the loan maturity on FOREIGN-CURRENCY loans that surveyed "
        "enterprises report as acceptable for borrowing.",
    )


def fetch_inventories_diffusion_index() -> tuple[list[dict], dict]:
    """NBK enterprise survey: economy-wide diffusion index of reported
    inventory change, quarterly."""
    return _fetch_enterprise_survey_index(
        "362", "Inventories - Diffusion index", "INVENTORIES_DIFFUSION_INDEX",
        "Diffusion index (0-100, 50=neutral). NBK enterprise monitoring survey, economy-wide "
        "('All sectors') aggregate of enterprises' reported change in inventories over the "
        "quarter.",
    )


def fetch_inventories_expectations_diffusion_index() -> tuple[list[dict], dict]:
    """NBK enterprise survey: economy-wide diffusion index of expected
    inventory change next quarter."""
    return _fetch_enterprise_survey_index(
        "362", "Inventories expectations - Diffusion index", "INVENTORIES_EXPECTATIONS_DIFFUSION_INDEX",
        "Diffusion index (0-100, 50=neutral). NBK enterprise monitoring survey, economy-wide "
        "('All sectors') aggregate of enterprises' EXPECTED change in inventories next "
        "quarter.",
    )


def fetch_import_price_diffusion_index() -> tuple[list[dict], dict]:
    """NBK enterprise survey: economy-wide diffusion index of reported
    imported-goods price change, quarterly."""
    return _fetch_enterprise_survey_index(
        "363", "Price of imported goods - Diffusion index", "IMPORT_PRICE_DIFFUSION_INDEX",
        "Diffusion index (0-100, 50=neutral). NBK enterprise monitoring survey, economy-wide "
        "('All sectors') aggregate of enterprises' reported change in the price of IMPORTED "
        "goods over the quarter -- an imported-inflation pressure gauge.",
    )


def fetch_import_price_expectations_diffusion_index() -> tuple[list[dict], dict]:
    """NBK enterprise survey: economy-wide diffusion index of expected
    imported-goods price change next quarter."""
    return _fetch_enterprise_survey_index(
        "363", "Price expectations for imported goods - Diffusion index",
        "IMPORT_PRICE_EXPECTATIONS_DIFFUSION_INDEX",
        "Diffusion index (0-100, 50=neutral). NBK enterprise monitoring survey, economy-wide "
        "('All sectors') aggregate of enterprises' EXPECTED change in the price of IMPORTED "
        "goods next quarter.",
    )


def fetch_raw_materials_price_diffusion_index() -> tuple[list[dict], dict]:
    """NBK enterprise survey: economy-wide diffusion index of reported raw
    materials price change, quarterly."""
    return _fetch_enterprise_survey_index(
        "364", "Price for raw materials - Diffusion index", "RAW_MATERIALS_PRICE_DIFFUSION_INDEX",
        "Diffusion index (0-100, 50=neutral). NBK enterprise monitoring survey, economy-wide "
        "('All sectors') aggregate of enterprises' reported change in raw materials prices "
        "over the quarter -- a cost-push inflation gauge. History back to 2005-Q2.",
    )


def fetch_raw_materials_price_expectations_diffusion_index() -> tuple[list[dict], dict]:
    """NBK enterprise survey: economy-wide diffusion index of expected raw
    materials price change next quarter."""
    return _fetch_enterprise_survey_index(
        "364", "Price for raw materials expectations - Diffusion index",
        "RAW_MATERIALS_PRICE_EXPECTATIONS_DIFFUSION_INDEX",
        "Diffusion index (0-100, 50=neutral). NBK enterprise monitoring survey, economy-wide "
        "('All sectors') aggregate of enterprises' EXPECTED change in raw materials prices "
        "next quarter. History back to 2005-Q2.",
    )


def fetch_capacity_utilization() -> tuple[list[dict], dict]:
    """NBK enterprise survey: economy-wide capacity utilization level,
    percent, quarterly."""
    return _fetch_enterprise_survey_index(
        "369", "Capacity utilization - Weighted Average", "CAPACITY_UTILIZATION",
        "Percent, weighted average across respondents. NBK enterprise monitoring survey, "
        "economy-wide ('All sectors') level of production capacity actually in use -- a "
        "standard output-gap/slack indicator.",
    )


def fetch_finished_goods_price_diffusion_index() -> tuple[list[dict], dict]:
    """NBK enterprise survey: economy-wide diffusion index of reported
    finished-goods price change, quarterly."""
    return _fetch_enterprise_survey_index(
        "387", "Price for finished goods - Diffusion index", "FINISHED_GOODS_PRICE_DIFFUSION_INDEX",
        "Diffusion index (0-100, 50=neutral). NBK enterprise monitoring survey, economy-wide "
        "('All sectors') aggregate of enterprises' reported change in their own FINISHED "
        "GOODS prices over the quarter -- an output-price/pass-through inflation gauge. "
        "History back to 2005-Q2.",
    )


def fetch_finished_goods_price_expectations_diffusion_index() -> tuple[list[dict], dict]:
    """NBK enterprise survey: economy-wide diffusion index of expected
    finished-goods price change next quarter."""
    return _fetch_enterprise_survey_index(
        "387", "Price for finished goods expectations - Diffusion index",
        "FINISHED_GOODS_PRICE_EXPECTATIONS_DIFFUSION_INDEX",
        "Diffusion index (0-100, 50=neutral). NBK enterprise monitoring survey, economy-wide "
        "('All sectors') aggregate of enterprises' EXPECTED change in their own FINISHED "
        "GOODS prices next quarter -- a firm-side inflation-expectations gauge, complementing "
        "the household-side INFLATION_EXPECTATIONS. History back to 2005-Q2.",
    )


def fetch_overdue_accounts_payable_share() -> tuple[list[dict], dict]:
    """NBK enterprise survey: share of enterprises reporting overdue accounts
    payable, percent, quarterly."""
    return _fetch_enterprise_survey_index(
        "378", "Overdue accounts payable", "OVERDUE_ACCOUNTS_PAYABLE_SHARE",
        "Percent, share of surveyed respondents. NBK enterprise monitoring survey, economy-wide "
        "('All sectors'): share of enterprises reporting OVERDUE ACCOUNTS PAYABLE -- a "
        "corporate-distress indicator.",
    )


def fetch_overdue_accounts_receivable_share() -> tuple[list[dict], dict]:
    """NBK enterprise survey: share of enterprises reporting overdue accounts
    receivable, percent, quarterly."""
    return _fetch_enterprise_survey_index(
        "378", "Overdue accounts receivable", "OVERDUE_ACCOUNTS_RECEIVABLE_SHARE",
        "Percent, share of surveyed respondents. NBK enterprise monitoring survey, economy-wide "
        "('All sectors'): share of enterprises reporting OVERDUE ACCOUNTS RECEIVABLE -- a "
        "payment-chain stress indicator.",
    )


def fetch_overdue_bank_loans_share() -> tuple[list[dict], dict]:
    """NBK enterprise survey: share of enterprises reporting overdue bank
    loan debt, percent, quarterly."""
    return _fetch_enterprise_survey_index(
        "378", "Overdue debt on bank loans", "OVERDUE_BANK_LOANS_SHARE",
        "Percent, share of surveyed respondents. NBK enterprise monitoring survey, economy-wide "
        "('All sectors'): share of enterprises reporting OVERDUE DEBT ON BANK LOANS -- the "
        "survey-side counterpart to the banking sector's NPL_RATIO.",
    )


def fetch_enterprise_debt_burden() -> tuple[list[dict], dict]:
    """NBK enterprise survey: average share of revenue going to loan
    payments, percent, quarterly."""
    return _fetch_enterprise_survey_index(
        "392", "Average debt burden", "ENTERPRISE_DEBT_BURDEN",
        "Percent, weighted average across respondents. NBK enterprise monitoring survey, "
        "economy-wide ('All sectors'): share of enterprise revenue going to loan payments.",
    )


def fetch_exporters_share() -> tuple[list[dict], dict]:
    """NBK enterprise survey: share of enterprises engaged in export
    activity, percent, quarterly."""
    return _fetch_enterprise_survey_index(
        "368", "Foreign Economic Activity - export", "EXPORTERS_SHARE",
        "Percent, share of surveyed respondents. NBK enterprise monitoring survey, economy-wide "
        "('All sectors'): share of enterprises engaged in EXPORT activity only (the survey "
        "reports export-only, import-only, both, and neither as four separate shares).",
    )


def _fetch_nbk_exact_row(form_id: str, match: dict, indicator_id: str, note: str,
                          frequency: str) -> tuple[list[dict], dict]:
    """Fetch one fully-pinned series out of an NBK form.

    `match` names every classification field that must be set, and to what.
    A row qualifies only if it matches all of them AND has NO other
    classification field set -- so a row carrying an extra breakdown
    dimension (by region, by counterparty, etc.) can never be silently
    picked up as if it were the headline figure.

    Requiring exactly one qualifying row per report_date is itself the
    structural-change guard: if the source adds a new breakdown dimension to
    this series, the count per date changes and this raises rather than
    silently returning one arbitrary row of several.

    Values are compared case-insensitively and whitespace-stripped. This is
    NOT sloppiness: the NBK API was observed on 2026-08-31 returning the same
    field with different casing between otherwise identical requests (formId=445
    `period` came back as both 'month' and 'Month'), and some forms pad their
    labels (formId=340 reports `type` as ' mln USD' with a leading space).
    Only presentation differs -- the classification itself is the same -- so
    exact-string pinning would break intermittently for no real reason.
    """
    all_rows = _fetch_nbk_form_paginated(form_id, indicator_id)

    def norm(value) -> str:
        return str(value).strip().casefold()

    normalized_match = {k: norm(v) for k, v in match.items()}
    # A field that carries one and the same value on every row of the form cannot tell
    # series apart and is no classification for the "no other field set" rule -- formId=41
    # gained `periodicity` = "monthly" on every row on 2026-09-15. FORM_IGNORE_FIELDS covers
    # the varying-but-not-classifying attributes.
    uniform = {k for k in {k for r in all_rows for k in r} if len({norm(r.get(k)) for r in all_rows}) == 1}
    skip = set(NON_CLASSIFICATION_FIELDS) | uniform | set(FORM_IGNORE_FIELDS.get(str(form_id), ()))

    def qualifies(row: dict) -> bool:
        for key, want in normalized_match.items():
            if key not in row or norm(row[key]) != want:
                return False
        for key, value in row.items():
            if key in skip or key in match:
                continue
            if value not in (None, ""):
                return False
        return True

    matching = [r for r in all_rows if qualifies(r)]
    if not matching:
        raise validation.StructuralChangeError(
            "\n".join([
                f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id}",
                f"WHAT CHANGED: no rows in formId={form_id} match {match!r} with no other "
                "classification field set",
                "EXPECTED: one row per period for exactly this series",
                "ACTUAL: zero matching rows",
                f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId={form_id} and update scripts/fetchers/nbk.py",
            ])
        )

    dates = [r["report_date"] for r in matching]
    duplicates = sorted({d for d in dates if dates.count(d) > 1})
    if duplicates:
        raise validation.StructuralChangeError(
            "\n".join([
                f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id}",
                f"WHAT CHANGED: formId={form_id} now returns more than one row per date for "
                f"{match!r} -- the source appears to have added a breakdown dimension",
                f"EXPECTED: exactly one row per report_date",
                f"ACTUAL: {len(duplicates)} duplicated date(s), e.g. {duplicates[:3]}",
                f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId={form_id}, identify the new "
                "dimension, and pin it in the match dict in scripts/fetchers/nbk.py",
            ])
        )

    records = [{"date": r["report_date"], "value": float(r["amount"])} for r in matching]
    records.sort(key=lambda r: r["date"])
    pinned = ",".join(f"{k}={v}" for k, v in sorted(match.items()))
    manifest = {
        "frequency": frequency,
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={form_id}",
        "dataset_id": f"formId={form_id},{pinned}",
        "note": note,
    }
    return records, manifest


def fetch_importers_share() -> tuple[list[dict], dict]:
    """NBK enterprise survey: share of enterprises engaged in import
    activity, percent, quarterly."""
    return _fetch_enterprise_survey_index(
        "368", "Foreign Economic Activity - import", "IMPORTERS_SHARE",
        "Percent, share of surveyed respondents. NBK enterprise monitoring survey, economy-wide "
        "('All sectors'): share of enterprises engaged in IMPORT activity only (the survey "
        "reports export-only, import-only, both, and neither as four separate shares).",
    )


def fetch_payments_total_value() -> tuple[list[dict], dict]:
    """Total Payments Value (All Instruments) (billion KZT, monthly)."""
    return _fetch_nbk_exact_row(
        "419", {'period': 'Month', 'type': 'billions KZT', 'payment_instrument': 'Total'},
        "PAYMENTS_TOTAL_VALUE",
        "Billion KZT. Total value of all payments made through Kazakhstan payment instruments in the month (gross payment turnover, all instruments combined).",
        "monthly",
    )


def fetch_cashless_payments_value() -> tuple[list[dict], dict]:
    """Cashless Payments Value (billion KZT, monthly)."""
    return _fetch_nbk_exact_row(
        "419", {'period': 'Month', 'type': 'billions KZT', 'payment_instrument': 'cashless payments'},
        "CASHLESS_PAYMENTS_VALUE",
        "Billion KZT. Value of cashless (non-cash) payments in the month. Read together with CASH_WITHDRAWALS_VALUE as a cash-vs-cashless split, and with NON_CASH_PAYMENTS_SHARE.",
        "monthly",
    )


def fetch_cash_withdrawals_value() -> tuple[list[dict], dict]:
    """Cash Withdrawals Value (billion KZT, monthly)."""
    return _fetch_nbk_exact_row(
        "419", {'period': 'Month', 'type': 'billions KZT', 'payment_instrument': 'cash withdrawals'},
        "CASH_WITHDRAWALS_VALUE",
        "Billion KZT. Value of cash withdrawals in the month -- the cash side of the payment mix.",
        "monthly",
    )


def fetch_payment_cards_value() -> tuple[list[dict], dict]:
    """Payment Card Transactions Value (billion KZT, monthly)."""
    return _fetch_nbk_exact_row(
        "419", {'period': 'Month', 'type': 'billions KZT', 'payment_instrument': 'Payment cards, including:'},
        "PAYMENT_CARDS_VALUE",
        "Billion KZT. Value of payment-card transactions in the month (the source own 'Payment cards, including:' aggregate row, covering both cashless card payments and card cash withdrawals).",
        "monthly",
    )


def fetch_household_deposits_fixed_term_kzt() -> tuple[list[dict], dict]:
    """Household Fixed-Term Deposits, Tenge (million KZT, monthly)."""
    return _api_or_site("HOUSEHOLD_DEPOSITS_FIXED_TERM_KZT", lambda: _fetch_nbk_exact_row(
        "261", {'type': 'Balance (mln. tenge)', 'currency': 'National currency', 'deposit_type': 'Fixed term'},
        "HOUSEHOLD_DEPOSITS_FIXED_TERM_KZT",
        "Million KZT, end of month. Fixed-term deposits of INDIVIDUALS in second-tier banks, denominated in TENGE. Together with the _FX series this is the standard household deposit dollarization pair.",
        "monthly",
    ), lambda exc: _household_deposits_from_site("HOUSEHOLD_DEPOSITS_FIXED_TERM_KZT", exc))


def fetch_household_deposits_fixed_term_fx() -> tuple[list[dict], dict]:
    """Household Fixed-Term Deposits, Foreign Currency (million KZT, monthly)."""
    return _api_or_site("HOUSEHOLD_DEPOSITS_FIXED_TERM_FX", lambda: _fetch_nbk_exact_row(
        "261", {'type': 'Balance (mln. tenge)', 'currency': 'Foreign currency', 'deposit_type': 'Fixed term'},
        "HOUSEHOLD_DEPOSITS_FIXED_TERM_FX",
        "Million KZT equivalent, end of month. Fixed-term deposits of INDIVIDUALS in second-tier banks, denominated in FOREIGN CURRENCY.",
        "monthly",
    ), lambda exc: _household_deposits_from_site("HOUSEHOLD_DEPOSITS_FIXED_TERM_FX", exc))


def fetch_household_deposits_demand_kzt() -> tuple[list[dict], dict]:
    """Household Current/Demand Deposits, Tenge (million KZT, monthly)."""
    return _api_or_site("HOUSEHOLD_DEPOSITS_DEMAND_KZT", lambda: _fetch_nbk_exact_row(
        "261", {'type': 'Balance (mln. tenge)', 'currency': 'National currency', 'deposit_type': 'Current account and demand'},
        "HOUSEHOLD_DEPOSITS_DEMAND_KZT",
        "Million KZT, end of month. Current-account and demand deposits of INDIVIDUALS in second-tier banks, in TENGE.",
        "monthly",
    ), lambda exc: _household_deposits_from_site("HOUSEHOLD_DEPOSITS_DEMAND_KZT", exc))


def fetch_household_deposits_demand_fx() -> tuple[list[dict], dict]:
    """Household Current/Demand Deposits, Foreign Currency (million KZT, monthly)."""
    return _api_or_site("HOUSEHOLD_DEPOSITS_DEMAND_FX", lambda: _fetch_nbk_exact_row(
        "261", {'type': 'Balance (mln. tenge)', 'currency': 'Foreign currency', 'deposit_type': 'Current account and demand'},
        "HOUSEHOLD_DEPOSITS_DEMAND_FX",
        "Million KZT equivalent, end of month. Current-account and demand deposits of INDIVIDUALS in second-tier banks, in FOREIGN CURRENCY.",
        "monthly",
    ), lambda exc: _household_deposits_from_site("HOUSEHOLD_DEPOSITS_DEMAND_FX", exc))


def fetch_household_deposits_saving_kzt() -> tuple[list[dict], dict]:
    """Household Savings Deposits, Tenge (million KZT, monthly)."""
    return _api_or_site("HOUSEHOLD_DEPOSITS_SAVING_KZT", lambda: _fetch_nbk_exact_row(
        "261", {'type': 'Balance (mln. tenge)', 'currency': 'National currency', 'deposit_type': 'Saving'},
        "HOUSEHOLD_DEPOSITS_SAVING_KZT",
        "Million KZT, end of month. Savings deposits of INDIVIDUALS in second-tier banks, in TENGE.",
        "monthly",
    ), lambda exc: _household_deposits_from_site("HOUSEHOLD_DEPOSITS_SAVING_KZT", exc))


def fetch_household_deposits_saving_fx() -> tuple[list[dict], dict]:
    """Household Savings Deposits, Foreign Currency (million KZT, monthly)."""
    return _api_or_site("HOUSEHOLD_DEPOSITS_SAVING_FX", lambda: _fetch_nbk_exact_row(
        "261", {'type': 'Balance (mln. tenge)', 'currency': 'Foreign currency', 'deposit_type': 'Saving'},
        "HOUSEHOLD_DEPOSITS_SAVING_FX",
        "Million KZT equivalent, end of month. Savings deposits of INDIVIDUALS in second-tier banks, in FOREIGN CURRENCY.",
        "monthly",
    ), lambda exc: _household_deposits_from_site("HOUSEHOLD_DEPOSITS_SAVING_FX", exc))


def fetch_loans_business_kzt() -> tuple[list[dict], dict]:
    """Bank Loans to Business, Tenge (million KZT, monthly)."""
    return _fill_loan_months("LOANS_BUSINESS_KZT", _api_or_site("LOANS_BUSINESS_KZT", lambda: _fetch_nbk_exact_row(
        "445", {'period': 'Month', 'type': 'mln. of KZT, end of period', 'creditors': 'Banking sector', 'currency': 'National currency', 'subject_type': 'Business'},
        "LOANS_BUSINESS_KZT",
        "Million KZT, end of month. Outstanding banking-sector loans to BUSINESS borrowers, in TENGE.",
        "monthly",
    ), lambda exc: _loans_from_site("LOANS_BUSINESS_KZT", exc)))


def fetch_loans_business_fx() -> tuple[list[dict], dict]:
    """Bank Loans to Business, Foreign Currency (million KZT, monthly)."""
    return _fill_loan_months("LOANS_BUSINESS_FX", _api_or_site("LOANS_BUSINESS_FX", lambda: _fetch_nbk_exact_row(
        "445", {'period': 'Month', 'type': 'mln. of KZT, end of period', 'creditors': 'Banking sector', 'currency': 'Foreign currency', 'subject_type': 'Business'},
        "LOANS_BUSINESS_FX",
        "Million KZT equivalent, end of month. Outstanding banking-sector loans to BUSINESS borrowers, in FOREIGN CURRENCY -- the corporate side of credit dollarization.",
        "monthly",
    ), lambda exc: _loans_from_site("LOANS_BUSINESS_FX", exc)))


def fetch_loans_individuals_kzt() -> tuple[list[dict], dict]:
    """Bank Loans to Individuals, Tenge (million KZT, monthly)."""
    return _fill_loan_months("LOANS_INDIVIDUALS_KZT", _api_or_site("LOANS_INDIVIDUALS_KZT", lambda: _fetch_nbk_exact_row(
        "445", {'period': 'Month', 'type': 'mln. of KZT, end of period', 'creditors': 'Banking sector', 'currency': 'National currency', 'subject_type': 'Individuals'},
        "LOANS_INDIVIDUALS_KZT",
        "Million KZT, end of month. Outstanding banking-sector loans to INDIVIDUALS, in TENGE -- Kazakhstan household credit stock.",
        "monthly",
    ), lambda exc: _loans_from_site("LOANS_INDIVIDUALS_KZT", exc)))


def fetch_loans_individuals_fx() -> tuple[list[dict], dict]:
    """Bank Loans to Individuals, Foreign Currency (million KZT, monthly)."""
    return _fill_loan_months("LOANS_INDIVIDUALS_FX", _api_or_site("LOANS_INDIVIDUALS_FX", lambda: _fetch_nbk_exact_row(
        "445", {'period': 'Month', 'type': 'mln. of KZT, end of period', 'creditors': 'Banking sector', 'currency': 'Foreign currency', 'subject_type': 'Individuals'},
        "LOANS_INDIVIDUALS_FX",
        "Million KZT equivalent, end of month. Outstanding banking-sector loans to INDIVIDUALS, in FOREIGN CURRENCY (a very small residual stock since FX retail lending was restricted).",
        "monthly",
    ), lambda exc: _loans_from_site("LOANS_INDIVIDUALS_FX", exc)))


def fetch_loans_microfinance_individuals() -> tuple[list[dict], dict]:
    """Microfinance Loans to Individuals, Tenge (million KZT, monthly)."""
    return _fetch_nbk_exact_row(
        "445", {'period': 'Month', 'type': 'mln. of KZT, end of period', 'creditors': 'Microfinance activities', 'currency': 'National currency', 'subject_type': 'Individuals'},
        "LOANS_MICROFINANCE_INDIVIDUALS",
        "Million KZT, end of month. Outstanding MICROFINANCE-sector loans to INDIVIDUALS, in TENGE -- non-bank consumer credit, outside the banking-sector aggregates.",
        "monthly",
    )


def fetch_loans_microfinance_business() -> tuple[list[dict], dict]:
    """Microfinance Loans to Business, Tenge (million KZT, monthly)."""
    return _fetch_nbk_exact_row(
        "445", {'period': 'Month', 'type': 'mln. of KZT, end of period', 'creditors': 'Microfinance activities', 'currency': 'National currency', 'subject_type': 'Business'},
        "LOANS_MICROFINANCE_BUSINESS",
        "Million KZT, end of month. Outstanding MICROFINANCE-sector loans to BUSINESS borrowers, in TENGE.",
        "monthly",
    )


def fetch_external_debt_long_term() -> tuple[list[dict], dict]:
    """External Debt, Long-Term (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "340", {'period': 'Quarter', 'type': ' mln USD', 'class_type': 'Total External debt of Kazakhstan', 'matiruty': 'Long-term'},
        "EXTERNAL_DEBT_LONG_TERM",
        "USD million, end of quarter. LONG-TERM portion of Kazakhstan total gross external debt. Together with EXTERNAL_DEBT_SHORT_TERM this is the maturity split behind EXTERNAL_DEBT.",
        "quarterly",
    )


def fetch_external_debt_short_term() -> tuple[list[dict], dict]:
    """External Debt, Short-Term (USD million, quarterly), from 2001 (NBK file before the API's 2014-10)."""
    records, manifest = _fetch_external_debt_short_term_api()
    rows, url = _nbk_xlsx_rows("ED")
    records = splice_xlsx_history("EXTERNAL_DEBT_SHORT_TERM", records, nbk_stock_by_line(rows, 2), url)
    manifest["note"] += f" Before the API's first quarter: line 2 of the NBK external debt file ({url}), equal to the API on all shared quarters."
    return records, manifest


def _fetch_external_debt_short_term_api() -> tuple[list[dict], dict]:
    return _fetch_nbk_exact_row(
        "340", {'period': 'Quarter', 'type': ' mln USD', 'class_type': 'Total External debt of Kazakhstan', 'matiruty': 'Short-term'},
        "EXTERNAL_DEBT_SHORT_TERM",
        "USD million, end of quarter. SHORT-TERM portion of Kazakhstan total gross external debt -- the rollover-risk component, and the numerator concept behind reserve-adequacy rules such as RESERVES_IMPORT_COVER.",
        "quarterly",
    )


def fetch_private_external_debt_intercompany() -> tuple[list[dict], dict]:
    """Private External Debt: Intercompany Lending (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "340", {'period': 'Quarter', 'type': ' mln USD', 'class_type': 'Private Sector External Debt', 'matiruty': 'Long-term', 'name_eng': 'Direct investment: Intercompany lending'},
        "PRIVATE_EXTERNAL_DEBT_INTERCOMPANY",
        "USD million, end of quarter. Long-term private-sector external debt in the form of DIRECT INVESTMENT INTERCOMPANY LENDING -- the dominant component of Kazakhstan external debt, largely oil-sector parent-to-subsidiary financing rather than market borrowing.",
        "quarterly",
    )


def fetch_private_external_debt_banks_other_lt() -> tuple[list[dict], dict]:
    """Private External Debt: Banks and Other Sectors, Long-Term (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "340", {'period': 'Quarter', 'type': ' mln USD', 'class_type': 'Private Sector External Debt', 'matiruty': 'Long-term', 'name_eng': 'Banks and Other Sectors'},
        "PRIVATE_EXTERNAL_DEBT_BANKS_OTHER_LT",
        "USD million, end of quarter. Long-term private-sector external debt of BANKS AND OTHER SECTORS, excluding intercompany lending -- the market-borrowing part of private external debt.",
        "quarterly",
    )


def fetch_gold_bullion_sales() -> tuple[list[dict], dict]:
    """Refined Gold Bullion Bars Sold to the Public (pieces, quarterly)."""
    return _fetch_nbk_exact_row(
        "476", {'period': 'quarter', 'type': 'pieces'},
        "GOLD_BULLION_SALES",
        "Number of bars. Refined gold bullion bars sold to the public by second-tier banks and non-bank exchange offices -- a retail gold-demand / household savings-behavior indicator.",
        "quarterly",
    )


def fetch_remittances_sent_usd() -> tuple[list[dict], dict]:
    """Remittances Sent, US Dollars (million KZT, monthly)."""
    return _fetch_nbk_exact_row(
        "411", {'period': 'Month', 'type': 'mln. KZT', 'currency_code': 'US Dollar', 'money_transfer_sign': 'money transfers sent'},
        "REMITTANCES_SENT_USD",
        "Million KZT equivalent. Cross-border money transfers SENT from Kazakhstan denominated in US DOLLARS. Currency composition behind the REMITTANCES_SENT total.",
        "monthly",
    )


def fetch_remittances_sent_kzt() -> tuple[list[dict], dict]:
    """Remittances Sent, Tenge (million KZT, monthly)."""
    return _fetch_nbk_exact_row(
        "411", {'period': 'Month', 'type': 'mln. KZT', 'currency_code': 'Tenge', 'money_transfer_sign': 'money transfers sent'},
        "REMITTANCES_SENT_KZT",
        "Million KZT. Cross-border money transfers SENT from Kazakhstan denominated in TENGE.",
        "monthly",
    )


def fetch_remittances_sent_rub() -> tuple[list[dict], dict]:
    """Remittances Sent, Russian Rubles (million KZT, monthly)."""
    return _fetch_nbk_exact_row(
        "411", {'period': 'Month', 'type': 'mln. KZT', 'currency_code': 'Rubles', 'money_transfer_sign': 'money transfers sent'},
        "REMITTANCES_SENT_RUB",
        "Million KZT equivalent. Cross-border money transfers SENT from Kazakhstan denominated in RUSSIAN RUBLES.",
        "monthly",
    )


def fetch_remittances_received_usd() -> tuple[list[dict], dict]:
    """Remittances Received, US Dollars (million KZT, monthly)."""
    return _fetch_nbk_exact_row(
        "411", {'period': 'Month', 'type': 'mln. KZT', 'currency_code': 'US Dollar', 'money_transfer_sign': 'money transfers received'},
        "REMITTANCES_RECEIVED_USD",
        "Million KZT equivalent. Cross-border money transfers RECEIVED in Kazakhstan denominated in US DOLLARS.",
        "monthly",
    )


def fetch_remittances_received_kzt() -> tuple[list[dict], dict]:
    """Remittances Received, Tenge (million KZT, monthly)."""
    return _fetch_nbk_exact_row(
        "411", {'period': 'Month', 'type': 'mln. KZT', 'currency_code': 'Tenge', 'money_transfer_sign': 'money transfers received'},
        "REMITTANCES_RECEIVED_KZT",
        "Million KZT. Cross-border money transfers RECEIVED in Kazakhstan denominated in TENGE.",
        "monthly",
    )


def fetch_remittances_received_rub() -> tuple[list[dict], dict]:
    """Remittances Received, Russian Rubles (million KZT, monthly)."""
    return _fetch_nbk_exact_row(
        "411", {'period': 'Month', 'type': 'mln. KZT', 'currency_code': 'Rubles', 'money_transfer_sign': 'money transfers received'},
        "REMITTANCES_RECEIVED_RUB",
        "Million KZT equivalent. Cross-border money transfers RECEIVED in Kazakhstan denominated in RUSSIAN RUBLES.",
        "monthly",
    )


def fetch_external_debt_gov_loans_lt() -> tuple[list[dict], dict]:
    """External Debt: General Government Loans, Long-Term (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "293", {'maturity': 'Long-term', 'period': 'quarter', 'type': 'USD mln', 'investment_type': 'Loans ', 'sector_economy_type': 'General Government'},
        "EXTERNAL_DEBT_GOV_LOANS_LT",
        "USD million, end of quarter. Long-term external debt of the GENERAL GOVERNMENT in the form of LOANS -- the sovereign borrowing component of external debt.",
        "quarterly",
    )


def fetch_external_debt_banks_loans_lt() -> tuple[list[dict], dict]:
    """External Debt: Bank Loans, Long-Term (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "293", {'maturity': 'Long-term', 'period': 'quarter', 'type': 'USD mln', 'investment_type': 'Loans ', 'sector_economy_type': 'Banks'},
        "EXTERNAL_DEBT_BANKS_LOANS_LT",
        "USD million, end of quarter. Long-term external debt of BANKS in the form of LOANS.",
        "quarterly",
    )


def fetch_external_debt_banks_securities_lt() -> tuple[list[dict], dict]:
    """External Debt: Bank Debt Securities, Long-Term (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "293", {'maturity': 'Long-term', 'period': 'quarter', 'type': 'USD mln', 'investment_type': 'Debt securities ', 'sector_economy_type': 'Banks'},
        "EXTERNAL_DEBT_BANKS_SECURITIES_LT",
        "USD million, end of quarter. Long-term external debt of BANKS in the form of DEBT SECURITIES (eurobond-style market borrowing).",
        "quarterly",
    )


def fetch_external_debt_other_securities_lt() -> tuple[list[dict], dict]:
    """External Debt: Other Sectors Debt Securities, Long-Term (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "293", {'maturity': 'Long-term', 'period': 'quarter', 'type': 'USD mln', 'investment_type': 'Debt securities ', 'sector_economy_type': 'Other Sectors'},
        "EXTERNAL_DEBT_OTHER_SECURITIES_LT",
        "USD million, end of quarter. Long-term external debt of OTHER SECTORS (non-bank corporates) in the form of DEBT SECURITIES.",
        "quarterly",
    )


def fetch_gov_securities_secondary_nbk_notes() -> tuple[list[dict], dict]:
    """Government Securities Secondary Market: NBK Notes Volume (million KZT, monthly)."""
    return _fetch_nbk_exact_row(
        "16", {'code': 'NBK Notes', 'type': 'Transactions volume (mln. tenge)'},
        "GOV_SECURITIES_SECONDARY_NBK_NOTES",
        "Million KZT. Secondary-market transaction volume in NBK Notes -- a liquidity/turnover measure for the National Bank short-term sterilization instrument, distinct from the outstanding stock in GOV_SECURITIES_MEUKAM.",
        "monthly",
    )


def fetch_exchange_rate_eur_otc() -> tuple[list[dict], dict]:
    """EUR/KZT OTC Average Bid Rate (KZT per 1 EUR, monthly)."""
    return _fetch_nbk_exact_row(
        "41", {'currency': 'Euro', 'type': 'Average rate - bid'},
        "EXCHANGE_RATE_EUR_OTC",
        "KZT per 1 EUR. Average BID rate on Kazakhstan's over-the-counter FX market. Distinct from the official NBK rate (EXCHANGE_RATE, USD only) -- this is a market average, and the form also publishes a near-identical 'Average rate - offer' series.",
        "monthly",
    )


def fetch_exchange_rate_rub_otc() -> tuple[list[dict], dict]:
    """RUB/KZT OTC Average Bid Rate (KZT per 1 RUB, monthly)."""
    return _fetch_nbk_exact_row(
        "41", {'currency': 'Russian ruble', 'type': 'Average rate - bid'},
        "EXCHANGE_RATE_RUB_OTC",
        "KZT per 1 RUB. Average BID rate on Kazakhstan's over-the-counter FX market -- relevant given Russia's weight in Kazakhstan's trade and remittance flows.",
        "monthly",
    )


def fetch_exchange_rate_usd_otc() -> tuple[list[dict], dict]:
    """USD/KZT OTC Average Bid Rate (KZT per 1 USD, monthly)."""
    return _fetch_nbk_exact_row(
        "41", {'currency': 'US dollars', 'type': 'Average rate - bid'},
        "EXCHANGE_RATE_USD_OTC",
        "KZT per 1 USD. Average BID rate on Kazakhstan's over-the-counter FX market. Compare against EXCHANGE_RATE, which is the official NBK rate -- the two are different concepts and will not match exactly.",
        "monthly",
    )


def fetch_fx_otc_volume_usd() -> tuple[list[dict], dict]:
    """FX OTC Market Volume, US Dollars (Bid) (USD million, monthly)."""
    return _fetch_nbk_exact_row(
        "41", {'currency': 'US dollars', 'type': 'Volume - bid (mln. units of currency)'},
        "FX_OTC_VOLUME_USD",
        "Million USD. Purchase (bid) turnover in US dollars on Kazakhstan's over-the-counter FX market.",
        "monthly",
    )


def fetch_fx_otc_volume_eur() -> tuple[list[dict], dict]:
    """FX OTC Market Volume, Euro (Bid) (EUR million, monthly)."""
    return _fetch_nbk_exact_row(
        "41", {'currency': 'Euro', 'type': 'Volume - bid (mln. units of currency)'},
        "FX_OTC_VOLUME_EUR",
        "Million EUR. Purchase (bid) turnover in euro on Kazakhstan's over-the-counter FX market.",
        "monthly",
    )


def fetch_fx_otc_volume_rub() -> tuple[list[dict], dict]:
    """FX OTC Market Volume, Russian Rubles (Bid) (RUB million, monthly)."""
    return _fetch_nbk_exact_row(
        "41", {'currency': 'Russian ruble', 'type': 'Volume - bid (mln. units of currency)'},
        "FX_OTC_VOLUME_RUB",
        "Million RUB. Purchase (bid) turnover in Russian rubles on Kazakhstan's over-the-counter FX market.",
        "monthly",
    )


def fetch_ofc_net_foreign_assets() -> tuple[list[dict], dict]:
    """Other Financial Corporations: Net Foreign Assets (million KZT, quarterly)."""
    return _fetch_nbk_exact_row(
        "26", {'class_type': 'Net foreign assets', 'type': 'Stocks (mln. tenge)', 'code': 'Net foreign assets', 'row_code': 'Net foreign assets'},
        "OFC_NET_FOREIGN_ASSETS",
        "Million KZT. NET FOREIGN ASSETS of other financial corporations (non-bank financial sector: pension fund, insurers, brokers, etc.), from NBK's analytical survey. Equals claims on nonresidents less liabilities to nonresidents.",
        "quarterly",
    )


def fetch_ofc_claims_on_nonresidents() -> tuple[list[dict], dict]:
    """Other Financial Corporations: Claims on Nonresidents (million KZT, quarterly)."""
    return _fetch_nbk_exact_row(
        "26", {'class_type': 'Net foreign assets', 'type': 'Stocks (mln. tenge)', 'code': 'Claims on nonresidents', 'row_code': 'Claims on nonresidents', 'subtype1': 'Claims on nonresidents'},
        "OFC_CLAIMS_ON_NONRESIDENTS",
        "Million KZT. Gross CLAIMS ON NONRESIDENTS held by other financial corporations -- the asset side of OFC_NET_FOREIGN_ASSETS.",
        "quarterly",
    )


def fetch_ofc_liabilities_to_nonresidents() -> tuple[list[dict], dict]:
    """Other Financial Corporations: Liabilities to Nonresidents (million KZT, quarterly)."""
    return _fetch_nbk_exact_row(
        "26", {'class_type': 'Net foreign assets', 'type': 'Stocks (mln. tenge)', 'code': 'Less: liabilities to nonresidents', 'row_code': 'Liabilities to nonresidents', 'subtype1': 'Liabilities to nonresidents'},
        "OFC_LIABILITIES_TO_NONRESIDENTS",
        "Million KZT. Gross LIABILITIES TO NONRESIDENTS of other financial corporations -- the liability side of OFC_NET_FOREIGN_ASSETS.",
        "quarterly",
    )


def fetch_ofc_claims_on_banking_system() -> tuple[list[dict], dict]:
    """Other Financial Corporations: Claims on Banking System (million KZT, quarterly)."""
    return _fetch_nbk_exact_row(
        "26", {'class_type': 'Claims on banking system', 'code': 'Claims on banking system', 'row_code': 'Claims on banking system', 'type': 'Stocks (mln. tenge)'},
        "OFC_CLAIMS_ON_BANKING_SYSTEM",
        "Million KZT. Claims of other financial corporations on Kazakhstan's banking system -- the non-bank financial sector's exposure to banks.",
        "quarterly",
    )


def fetch_external_debt_general_government() -> tuple[list[dict], dict]:
    """External Debt: General Government (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "349", {'class_type': 'Debt', 'ed_code': 'External Debt - General Government', 'period': 'quarter', 'type': 'USD mln'},
        "EXTERNAL_DEBT_GENERAL_GOVERNMENT",
        "USD million, end of quarter. Gross external debt of the GENERAL GOVERNMENT. Part of the sector split that sums exactly to EXTERNAL_DEBT_EX_INTERCOMPANY.",
        "quarterly",
    )


def fetch_external_debt_central_bank() -> tuple[list[dict], dict]:
    """External Debt: Central Bank (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "349", {'class_type': 'Debt', 'ed_code': 'External Debt - Central Bank', 'period': 'quarter', 'type': 'USD mln'},
        "EXTERNAL_DEBT_CENTRAL_BANK",
        "USD million, end of quarter. Gross external debt of the CENTRAL BANK (National Bank of Kazakhstan).",
        "quarterly",
    )


def fetch_external_debt_banks() -> tuple[list[dict], dict]:
    """External Debt: Banks (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "349", {'class_type': 'Debt', 'ed_code': 'External Debt - Banks', 'period': 'quarter', 'type': 'USD mln'},
        "EXTERNAL_DEBT_BANKS",
        "USD million, end of quarter. Gross external debt of BANKS (second-tier banking sector).",
        "quarterly",
    )


def fetch_external_debt_other_sectors() -> tuple[list[dict], dict]:
    """External Debt: Other Sectors (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "349", {'class_type': 'Debt', 'ed_code': 'External Debt - Other Sectors', 'period': 'quarter', 'type': 'USD mln'},
        "EXTERNAL_DEBT_OTHER_SECTORS",
        "USD million, end of quarter. Gross external debt of OTHER SECTORS (non-bank corporates and households), excluding intercompany lending.",
        "quarterly",
    )


def fetch_external_debt_ex_intercompany() -> tuple[list[dict], dict]:
    """External Debt Excluding Intercompany Lending (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "349", {'class_type': 'Debt', 'ed_code': 'External Debt - Reference: ED not included intercompany lending', 'period': 'quarter', 'type': 'USD mln'},
        "EXTERNAL_DEBT_EX_INTERCOMPANY",
        "USD million, end of quarter. Gross external debt EXCLUDING direct-investment intercompany lending -- the market-borrowing measure. Intercompany lending dominates Kazakhstan's headline external debt (largely oil-sector parent-to-subsidiary financing), so this is the more comparable figure.",
        "quarterly",
    )


def fetch_external_debt_public_sector() -> tuple[list[dict], dict]:
    """External Debt: Public Sector (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "350", {'class_type': 'Debt', 'ed_code': 'External Debt - Reference: Public sector ED', 'period': 'quarter', 'type': 'USD mln'},
        "EXTERNAL_DEBT_PUBLIC_SECTOR",
        "USD million, end of quarter. PUBLIC SECTOR external debt (government, central bank, and entities controlled by government). With EXTERNAL_DEBT_PRIVATE_SECTOR this sums exactly to total EXTERNAL_DEBT.",
        "quarterly",
    )


def fetch_external_debt_state_controlled() -> tuple[list[dict], dict]:
    """External debt of banks and organisations controlled by the government (USD million, quarterly). Added 2026-11-10."""
    return _fetch_nbk_exact_row(
        "350", {'class_type': 'Debt', 'ed_code': 'External Debt - ED of banks and organizations controlled by government', 'period': 'quarter', 'type': 'USD mln'},
        "EXTERNAL_DEBT_STATE_CONTROLLED",
        "USD million, end of quarter. External debt of banks and organisations CONTROLLED BY THE GOVERNMENT (over 50 % state "
        "ownership: Samruk-Kazyna, Baiterek, KMG, KTZ and their subsidiaries) -- the external part of quasi-state debt, the only "
        "machine-readable measure of it (Minfin publishes no quasi-state debt table; total quasi-state debt, external and "
        "internal, appears only in the Supreme Audit Chamber's annual report: 29.19 trn KZT at end-2025). Public ED (government "
        "and NBK) plus this = EXTERNAL_DEBT_PUBLIC_SECTOR. From 2014-04-01.",
        "quarterly",
    )


def fetch_external_debt_state_controlled_guaranteed() -> tuple[list[dict], dict]:
    """Government-guaranteed part of the external debt of state-controlled entities (USD million, quarterly). Added 2026-11-10."""
    return _fetch_nbk_exact_row(
        "350", {'class_type': 'Debt', 'ed_code': 'External Debt - ED of banks and organizations controlled by government - inc. government guaranteed ED', 'period': 'quarter', 'type': 'USD mln'},
        "EXTERNAL_DEBT_STATE_CONTROLLED_GUARANTEED",
        "USD million, end of quarter. Of EXTERNAL_DEBT_STATE_CONTROLLED, the debt guaranteed by the government.",
        "quarterly",
    )


def fetch_external_debt_private_sector() -> tuple[list[dict], dict]:
    """External Debt: Private Sector (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "350", {'class_type': 'Debt', 'ed_code': 'External Debt - Private sector ED', 'period': 'quarter', 'type': 'USD mln'},
        "EXTERNAL_DEBT_PRIVATE_SECTOR",
        "USD million, end of quarter. PRIVATE SECTOR external debt. With EXTERNAL_DEBT_PUBLIC_SECTOR this sums exactly to total EXTERNAL_DEBT.",
        "quarterly",
    )


def fetch_external_debt_gov_guaranteed() -> tuple[list[dict], dict]:
    """External Debt: Government and Government-Guaranteed (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "350", {'class_type': 'Debt', 'ed_code': 'External Debt - Reference: Government and government guaranteed ED', 'period': 'quarter', 'type': 'USD mln'},
        "EXTERNAL_DEBT_GOV_GUARANTEED",
        "USD million, end of quarter. Government and GOVERNMENT-GUARANTEED external debt -- the sovereign's direct plus contingent external obligations.",
        "quarterly",
    )


def fetch_external_debt_loans() -> tuple[list[dict], dict]:
    """External Debt: Loans (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "351", {'class_type': 'Debt', 'ed_code': 'External Debt - Loans', 'period': 'quarter', 'type': 'USD mln'},
        "EXTERNAL_DEBT_LOANS",
        "USD million, end of quarter. External debt in the form of LOANS -- the largest instrument category. Part of the instrument split that sums exactly to total EXTERNAL_DEBT.",
        "quarterly",
    )


def fetch_external_debt_debt_securities() -> tuple[list[dict], dict]:
    """External Debt: Debt Securities (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "351", {'class_type': 'Debt', 'ed_code': 'External Debt - Debt securities', 'period': 'quarter', 'type': 'USD mln'},
        "EXTERNAL_DEBT_DEBT_SECURITIES",
        "USD million, end of quarter. External debt in the form of DEBT SECURITIES (eurobonds and similar market instruments).",
        "quarterly",
    )


def fetch_external_debt_trade_credits() -> tuple[list[dict], dict]:
    """External Debt: Trade Credits and Advances (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "351", {'class_type': 'Debt', 'ed_code': 'External Debt - Trade credits and advances', 'period': 'quarter', 'type': 'USD mln'},
        "EXTERNAL_DEBT_TRADE_CREDITS",
        "USD million, end of quarter. External debt in the form of TRADE CREDITS AND ADVANCES.",
        "quarterly",
    )


def fetch_external_debt_currency_deposits() -> tuple[list[dict], dict]:
    """External Debt: Currency and Deposits (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "351", {'class_type': 'Debt', 'ed_code': 'External Debt - Currency and deposits', 'period': 'quarter', 'type': 'USD mln'},
        "EXTERNAL_DEBT_CURRENCY_DEPOSITS",
        "USD million, end of quarter. External debt in the form of CURRENCY AND DEPOSITS (mainly non-resident deposits held with Kazakhstani banks).",
        "quarterly",
    )


def fetch_external_debt_sdr() -> tuple[list[dict], dict]:
    """External Debt: Special Drawing Rights (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "351", {'class_type': 'Debt', 'ed_code': 'External Debt - Special drawing rights', 'period': 'quarter', 'type': 'USD mln'},
        "EXTERNAL_DEBT_SDR",
        "USD million, end of quarter. External debt in the form of SPECIAL DRAWING RIGHTS (the IMF SDR allocation, carried as a liability).",
        "quarterly",
    )


def fetch_external_debt_other_liabilities() -> tuple[list[dict], dict]:
    """External Debt: Other Debt Liabilities (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "351", {'class_type': 'Debt', 'ed_code': 'External Debt - Other debt liabilities', 'period': 'quarter', 'type': 'USD mln'},
        "EXTERNAL_DEBT_OTHER_LIABILITIES",
        "USD million, end of quarter. OTHER debt liabilities -- the residual instrument category completing the split.",
        "quarterly",
    )


def fetch_external_debt_due_within_year() -> tuple[list[dict], dict]:
    """External Debt Due Within One Year (Remaining Maturity) (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "348", {'class_type': 'Debt', 'ed_code': 'External Debt- Reference: ED due for payment within one year', 'period': 'quarter', 'type': 'USD mln'},
        "EXTERNAL_DEBT_DUE_WITHIN_YEAR",
        "USD million, end of quarter. External debt DUE FOR PAYMENT WITHIN ONE YEAR on a remaining-maturity basis -- short-term debt plus the current portion of long-term debt. This is the rollover-risk measure, and is larger than EXTERNAL_DEBT_SHORT_TERM, which is on an original-maturity basis.",
        "quarterly",
    )


def fetch_reserves_and_national_fund() -> tuple[list[dict], dict]:
    """International Reserves plus National Fund Assets (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "485", {'account_type_code': 'financial', 'code': 'Reserve assets + Foreign assets of the National Fund,  end of period ', 'investment_type_code': 'Reserve assets and National Fund', 'period': 'quarter', 'type': 'USD mln'},
        "RESERVES_AND_NATIONAL_FUND",
        "USD million, end of quarter. NBK reserve assets PLUS the foreign assets of the National Fund -- Kazakhstan's total external buffer. Held separately from FX_RESERVES (NBK reserves only, monthly) and NATIONAL_FUND_ASSETS (fund only, monthly); this is the combined figure on a balance-of-payments basis, with history back to 2005.",
        "quarterly",
    )


def fetch_reserves_and_nf_import_cover() -> tuple[list[dict], dict]:
    """Reserves plus National Fund, Import Cover (number of months, quarterly)."""
    return _fetch_nbk_exact_row(
        "485", {'account_type_code': 'financial', 'code': 'Reserve assets and National Fund  in months of import of goods and services', 'investment_type_code': 'Reserve assets and National Fund', 'period': 'quarter', 'type': 'USD mln'},
        "RESERVES_AND_NF_IMPORT_COVER",
        "Months of goods-and-services imports covered by reserve assets PLUS National Fund foreign assets. Broader than RESERVES_IMPORT_COVER, which counts NBK reserve assets only.",
        "quarterly",
    )


def fetch_reserves_and_nf_gdp_share() -> tuple[list[dict], dict]:
    """Reserves plus National Fund, % of GDP (% of GDP, quarterly)."""
    return _fetch_nbk_exact_row(
        "485", {'account_type_code': 'financial', 'code': 'in % of GDP2', 'investment_type_code': 'Reserve assets and National Fund', 'period': 'quarter', 'type': 'USD mln'},
        "RESERVES_AND_NF_GDP_SHARE",
        "Percent of GDP. Reserve assets plus National Fund foreign assets as a share of GDP.",
        "quarterly",
    )


def fetch_national_fund_gdp_share() -> tuple[list[dict], dict]:
    """National Fund Foreign Assets, % of GDP (% of GDP, quarterly)."""
    return _fetch_nbk_exact_row(
        "485", {'account_type_code': 'financial', 'code': 'in % of GDP2', 'investment_type_code': 'National Fund', 'period': 'quarter', 'type': 'USD mln'},
        "NATIONAL_FUND_GDP_SHARE",
        "Percent of GDP. Foreign assets of the National Fund of Kazakhstan as a share of GDP.",
        "quarterly",
    )


def fetch_reserve_assets_gdp_share() -> tuple[list[dict], dict]:
    """NBK Reserve Assets, % of GDP (% of GDP, quarterly)."""
    return _fetch_nbk_exact_row(
        "485", {'account_type_code': 'financial', 'code': 'in % of GDP2', 'investment_type_code': 'Reserve assets NBK', 'period': 'quarter', 'type': 'USD mln'},
        "RESERVE_ASSETS_GDP_SHARE",
        "Percent of GDP. NBK reserve assets as a share of GDP.",
        "quarterly",
    )


def fetch_financial_account_balance() -> tuple[list[dict], dict]:
    """Financial Account Balance (excluding reserve assets) (USD million, quarterly)."""
    return _fetch_nbk_exact_row(
        "485", {'account_type_code': 'financial', 'code': 'Financial account (excluding reserve assets)', 'investment_type_code': 'financial', 'period': 'quarter', 'type': 'USD mln'},
        "FINANCIAL_ACCOUNT_BALANCE",
        "USD million. Balance of the FINANCIAL ACCOUNT of the balance of payments, excluding reserve assets -- the direct counterpart to CURRENT_ACCOUNT_BALANCE.",
        "quarterly",
    )


def fetch_bop_overall_balance_gdp_share() -> tuple[list[dict], dict]:
    """Balance of Payments Overall Balance, % of GDP (% of GDP, quarterly)."""
    return _fetch_nbk_exact_row(
        "485", {'account_type_code': 'Overall balance', 'code': 'in % of GDP1', 'investment_type_code': 'Overall balance', 'period': 'quarter', 'type': 'USD mln'},
        "BOP_OVERALL_BALANCE_GDP_SHARE",
        "Percent of GDP. OVERALL BALANCE of the balance of payments.",
        "quarterly",
    )


# ---------------------------------------------------------------------------
# Rolling-window sources: accumulate instead of re-pulling.
#
# Three NBK endpoints serve only a recent window and silently drop older data:
#   - get_rates.cfm (official FX rate)      -- window opens early May 2021
#   - /api/v1/data/base-rate                -- a fixed 15 most recent decisions
#   - /api/v1/data/indicators               -- a rolling ~6 months
# Verified on the last two, 2026-09-01: base-rate ignores every paging and date
# parameter tried (limit/size/count/pageSize/page/fromDate/startDate/dateFrom/
# all/years) and always returns exactly 15 rows; indicators accepts `from`/`to`
# (but NOT `fromDate`/`toDate`, which are ignored) yet still answers only from
# 2026-02-24 -- asking for 2010-2015, 2020-2022 or 2024-2025 returns zero rows.
#
# Because these windows roll forward, a fetcher that returns only what the
# endpoint currently serves loses history permanently on every run. These
# helpers merge each fetch with what has already been processed, so the series
# grows instead of sliding.
# ---------------------------------------------------------------------------
def _load_processed_series(indicator_id: str) -> dict[str, float]:
    """Points already written for this indicator, keyed by date."""
    path = (Path(__file__).resolve().parents[2] / "data" / "processed" / SOURCE
            / f"{indicator_id.lower()}.csv")
    if not path.exists():
        return {}
    out: dict[str, float] = {}
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                out[row["date"]] = float(row["value"])
            except (KeyError, TypeError, ValueError):
                continue
    return out


def _merge_accumulated(indicator_id: str, fresh: dict[str, float],
                       collapse_repeats: bool = False) -> list[dict]:
    """Merge freshly-fetched points with everything already processed.

    `collapse_repeats` is for EVENT-DATED series -- a policy rate or a published
    inflation figure that is carried unchanged between announcements. Keeping one
    row per calendar day would bury a handful of real decisions under hundreds of
    repetitions, so only the points where the value actually changes are kept.
    """
    merged = {**_load_processed_series(indicator_id), **fresh}
    records = [{"date": k, "value": v} for k, v in sorted(merged.items())]
    if collapse_repeats:
        kept = []
        for r in records:
            if not kept or r["value"] != kept[-1]["value"]:
                kept.append(r)
        records = kept
    return records


def _fetch_indicators_widget() -> list[dict]:
    """Full current window of the indicators widget (base rate, TONIA, annual
    inflation, inflation target). `from`/`to` are the parameter names that work."""
    resp = requests.get(INDICATORS_URL, headers=HEADERS,
                        params={"from": "2000-01-01", "to": date.today().isoformat()}, timeout=30)
    resp.raise_for_status()
    return resp.json()


def _fetch_indicators_field(field: str, indicator_id: str, note: str,
                            frequency: str, collapse_repeats: bool) -> tuple[list[dict], dict]:
    rows = _fetch_indicators_widget()
    today = date.today()
    raw_store.save_raw_bytes(SOURCE, indicator_id, today, "json",
                             json.dumps(rows, ensure_ascii=False).encode("utf-8"))

    matching = {r["date"]: float(r[field]) for r in rows
                if r.get(field) is not None and r.get("date")}
    existing = _load_processed_series(indicator_id)
    if not matching and not existing:
        raise validation.StructuralChangeError(
            "\n".join([
                f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id}",
                f"WHAT CHANGED: no rows with a non-null {field!r} field, and no previously "
                "processed history to fall back on",
                f"ACTUAL: {len(rows)} rows returned, none carrying {field!r}",
                f"ACTION REQUIRED: inspect {INDICATORS_URL} and update scripts/fetchers/nbk.py",
            ])
        )

    records = _merge_accumulated(indicator_id, matching, collapse_repeats=collapse_repeats)
    raw_store.write_download_manifest(SOURCE, indicator_id, today, {
        "downloaded_at": datetime.now().isoformat(), "source_url": INDICATORS_URL,
        "field": field, "already_had": len(existing), "in_window": len(matching),
        "total_after_merge": len(records),
    })
    manifest = {
        "frequency": frequency,
        "source_url": INDICATORS_URL,
        "dataset_id": f"indicators-widget,field={field}",
        "note": note,
    }
    return records, manifest


def fetch_inflation_target() -> tuple[list[dict], dict]:
    """NBK's official inflation target, percent. Event-dated -- one point per
    change. Constant at 5.0 across the whole window observed on 2026-09-01, so
    this series exists to record WHEN the target moves, and will stay short by
    design."""
    return _fetch_indicators_field(
        "inflationTarget", "INFLATION_TARGET",
        "Percent. NBK's official inflation target. Event-dated: one point per change, so a "
        "flat target produces a single row. Accumulated across runs because the source "
        "window rolls (~6 months).",
        "irregular", True)


# ---------------------------------------------------------------------------
# Balance of payments sub-balances, from formId=324 "Current account of the
# balance of payments" -- the form already supplying CURRENT_ACCOUNT_BALANCE.
#
# Closes the audit's BoP gap. The dataset held CURRENT_ACCOUNT_BALANCE as a
# single number, so the deficit could not be decomposed -- and for Kazakhstan
# the decomposition is the whole story. In Q1 2026 goods ran a SURPLUS of
# 4,068.9 mln USD while primary income ran a DEFICIT of 5,956.5 mln, which is
# profit repatriation by foreign investors in the oil sector. The current
# account deficit is an INCOME deficit, not a trade deficit, and the headline
# number alone hides that completely.
#
# WHY NOT formId=481 FOR RECENT QUARTERS (superseded 2026-10-16: 481 is now the
# primary form and 324 fills in -- see _bop_merge below). 481 ("standard
# presentation") carries the same five lines back to 2000-04-01 against 324's
# 2020-04-01, and its headline matches the stored series to six decimals. It
# was built out first and then REJECTED, because on ten quarters in 2023-2024
# it returns TWO DIFFERENT AMOUNTS under an identical classification signature
# -- e.g. 2023-04-01 goods as both 5,169.046879 and 5,232.056879, a 1.2% gap.
# Nothing in the row distinguishes them; they look like two vintages of a
# revised figure with no vintage field. Choosing the larger, the smaller or the
# last-returned would each be a guess, so the form is not used. Forms 479
# (analytic presentation) and 483 (by resident sector) have the same defect on
# two quarters each. 324 has none: every line resolves to exactly one value per
# quarter.
#
# 481 also serves exact duplicates at scale -- 28,704 rows returned, matching
# its own totalRows, of which only 14,975 are distinct, with some rows repeated
# four times inside a single page. That part is harmless (byte-identical rows
# collapse losslessly); the differing amounts above are what disqualified it.
#
# THE 'Goods' TRAP. On 324 the code 'Goods' appears TWICE with different
# meanings: the goods balance, and a sub-item under Travel -> Personal for
# goods bought by travellers, which is 0.0 throughout. They are told apart only
# by instrument_type_code / instrument_subtype1_code, so every line here is
# pinned on its FULL signature and _fetch_nbk_exact_row's "no other
# classification field may be set" rule does the rest.
#
# THE ACCOUNTING IDENTITY IS CHECKED ON EVERY FETCH, NOT ASSUMED: goods +
# services + primary income + secondary income must equal the current account.
# The form publishes all five independently, so this tests the row lookups
# rather than restating one number.
#
# Note for anyone extending this: the form has FOURTEEN classification fields,
# not the four that the first row happens to carry. Reading the field list off
# row zero -- as a first pass here did -- understates the structure badly.
# ---------------------------------------------------------------------------
BOP_FORM_ID = "324"
BOP_BASE_MATCH = {"account_type_code": "Current account", "type": "mln USD", "period": "quarter"}
# NOTE: formId=324 writes the unit as "mln USD" while formId=481 writes "USD mln" -- the
# same field, the words in the opposite order, in two forms of the same publication. It
# also pads instrument_type_code as " Goods and services" and capitalises period as
# "Quarter". All comparisons here strip and case-fold, which absorbs the padding and the
# casing, but NOT the word order -- that had to be read off a live row.
BOP_LINES = {
    "GOODS": {"code": "Goods", "instrument_type_code": "Goods and services",
              "instrument_subtype1_code": "Goods"},
    "SERVICES": {"code": "Services", "instrument_type_code": "Goods and services",
                 "instrument_subtype1_code": "Services"},
    "PRIMARY_INCOME": {"code": "Primary income", "instrument_type_code": "Primary income"},
    "SECONDARY_INCOME": {"code": "Secondary income", "instrument_type_code": "Secondary income"},
    "CURRENT_ACCOUNT": {"code": "Current account"},
}
BOP_IDENTITY_PARTS = ("GOODS", "SERVICES", "PRIMARY_INCOME", "SECONDARY_INCOME")
BOP_IDENTITY_TOLERANCE = 0.01


def _bop_norm(value) -> str:
    return str(value).strip().casefold()


def _bop_select(all_rows: list[dict], line: str, indicator_id: str) -> dict[str, float]:
    """Return {report_date: amount} for one BoP line.

    A row qualifies only if it matches the line's full signature AND carries no
    other classification field, the same rule _fetch_nbk_exact_row applies.
    Byte-identical repeats are collapsed; two DIFFERENT amounts for one date
    raise, which is exactly what disqualified formId=481.
    """
    match = {**BOP_BASE_MATCH, **BOP_LINES[line]}
    wanted = {k: _bop_norm(v) for k, v in match.items()}

    def qualifies(row: dict) -> bool:
        for key, want in wanted.items():
            if key not in row or _bop_norm(row[key]) != want:
                return False
        for key, value in row.items():
            if key in NON_CLASSIFICATION_FIELDS or key in match:
                continue
            if value not in (None, ""):
                return False
        return True

    by_date: dict[str, set] = {}
    for row in all_rows:
        if qualifies(row):
            by_date.setdefault(row["report_date"], set()).add(float(row["amount"]))

    if not by_date:
        raise validation.StructuralChangeError(
            "\n".join([
                f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id}",
                f"WHAT CHANGED: no rows in formId={BOP_FORM_ID} match {match!r} with no other "
                "classification field set",
                "EXPECTED: one value per quarter for exactly this balance-of-payments line",
                "ACTUAL: zero matching rows",
                f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId={BOP_FORM_ID} and "
                "update scripts/fetchers/nbk.py",
            ])
        )

    conflicting = sorted(d for d, vals in by_date.items() if len(vals) > 1)
    if conflicting:
        example = conflicting[0]
        raise validation.StructuralChangeError(
            "\n".join([
                f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id}",
                f"WHAT CHANGED: formId={BOP_FORM_ID} returns rows with the SAME classification "
                f"but DIFFERENT amounts for {match!r}",
                "EXPECTED: one value per quarter; differing values under one signature cannot be "
                "told apart and must not be guessed between (this is what disqualified formId=481)",
                f"ACTUAL: {len(conflicting)} such date(s), e.g. {example} -> "
                f"{sorted(by_date[example])}",
                f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId={BOP_FORM_ID} and "
                "update scripts/fetchers/nbk.py",
            ])
        )
    return {d: next(iter(vals)) for d, vals in by_date.items()}


def _verify_bop_identity(all_rows: list[dict], indicator_id: str) -> int:
    """goods + services + primary + secondary == current account, per quarter."""
    parts = {line: _bop_select(all_rows, line, indicator_id)
             for line in BOP_IDENTITY_PARTS + ("CURRENT_ACCOUNT",)}
    dates = set(parts["CURRENT_ACCOUNT"])
    for line in BOP_IDENTITY_PARTS:
        dates &= set(parts[line])

    if not dates:
        raise validation.StructuralChangeError(
            "\n".join([
                f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id}",
                f"WHAT CHANGED: formId={BOP_FORM_ID} carries no single quarter with all of "
                f"{BOP_IDENTITY_PARTS} plus the current account",
                "EXPECTED: at least one quarter where the identity can be checked",
                f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId={BOP_FORM_ID} and "
                "update scripts/fetchers/nbk.py",
            ])
        )

    for report_date in sorted(dates):
        total = sum(parts[line][report_date] for line in BOP_IDENTITY_PARTS)
        stated = parts["CURRENT_ACCOUNT"][report_date]
        if abs(total - stated) > BOP_IDENTITY_TOLERANCE:
            detail = ", ".join(f"{line}={parts[line][report_date]:.3f}"
                               for line in BOP_IDENTITY_PARTS)
            raise validation.StructuralChangeError(
                "\n".join([
                    f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id}",
                    f"WHAT CHANGED: on {report_date} the current account components do not add "
                    f"up -- {detail}, summing to {total:.3f}, against a stated current account "
                    f"of {stated:.3f}",
                    "EXPECTED: the form publishes all five lines independently and they must "
                    "reconcile; a mismatch means a component has been renamed or respecified",
                    f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId={BOP_FORM_ID} and "
                    "update scripts/fetchers/nbk.py",
                ])
            )
    return len(dates)


# ---------------------------------------------------------------------------
# formId=481 IS THE PRIMARY FORM SINCE 2026-10-16; 324 FILLS IN. Until then 481 was read
# only for the quarters before 324's first (2020-Q1), and only while it equalled 324 on
# every shared quarter. Three things turned that round:
#   - 481 was always the more complete form: 2025-Q3 was in it on 2026-09-26 and never
#     in 324 until 2026-10-16; 2026-Q2 reached 481 on 2026-10-14, 324 two days later;
#   - the NBK's revision of 2023-2026 (its workbook «Платежный баланс Республики
#     Казахстан за период с 2000 года по 1 полугодие 2026 года», 30.09.2026) reached 481
#     in full, but 324 took it from 2024 only and still carries the old 2023;
#   - the two-amounts defect above is gone from the 2026-10-16 download: all five lines,
#     106 quarters 2000-Q1..2026-Q2, one amount each, every one equal to that workbook.
# The old rule then dropped 2000-2019 altogether (the 2023 quarters differed), and the
# daily runs of 2026-10-15 and 10-16 stopped on the cut series. Now each quarter takes
# 481's amount when it has exactly one, else 324's; a quarter with two amounts in 481 and
# none in 324 stops the fetch (where the two agree, 324's seventh decimal is kept). 481
# must equal 324 on the first four quarters both carry (2020: settled, so a mismatch
# there means a wrong row, not a revision), and goods + services + primary + secondary
# must equal the current account in 481 wherever all five are unambiguous. Where 324 and 481 differ the manifest note names the quarters. Any
# failure raises: the stored series is kept rather than cut to 324's 2020 start.
# ---------------------------------------------------------------------------
BOP_HISTORY_FORM_ID = "481"
BOP_HISTORY_TYPE = "USD mln"   # 481's word order; 324 says "mln USD"
BOP_SAME_LINE_QUARTERS = 4


def _bop_merge(line: str, indicator_id: str, recent: dict[str, float]) -> tuple[dict[str, float], str]:
    """({report_date: amount} over 481's range plus any quarter only 324 has, a note).

    `recent` is 324's series for the line. 481 is archived under `<indicator_id>_HISTORY`:
    under the series' own id its download overwrote the dated manifest of the 324 download
    made moments before (both forms, one manifest; 2026-09-25..26 the manifest named only
    481) and its raw file took a time-suffixed name as if 324 had been revised."""
    rows = [{**r, "type": "mln USD"} if _bop_norm(r.get("type")) == _bop_norm(BOP_HISTORY_TYPE) else r
            for r in _fetch_nbk_form_paginated(BOP_HISTORY_FORM_ID, f"{indicator_id}_HISTORY")]

    def select(target: str) -> dict[str, set]:
        match = {**BOP_BASE_MATCH, **BOP_LINES[target]}
        wanted = {k: _bop_norm(v) for k, v in match.items()}
        out: dict[str, set] = {}
        for row in rows:
            if all(k in row and _bop_norm(row[k]) == v for k, v in wanted.items()) and all(
                    k in NON_CLASSIFICATION_FIELDS or k in match or row[k] in (None, "") for k in row):
                out.setdefault(row["report_date"], set()).add(round(float(row["amount"]), 6))
        return out

    def fail(what: str) -> None:
        raise validation.StructuralChangeError("\n".join([
            f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id}",
            f"WHAT CHANGED: formId={BOP_HISTORY_FORM_ID} {what}",
            f"EXPECTED: the {line} line from 2000 on, one amount per quarter (or formId={BOP_FORM_ID}'s "
            "where 481 has two), reconciling to the current account",
            f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId={BOP_HISTORY_FORM_ID} and "
            "update scripts/fetchers/nbk.py",
        ]))

    lines = {name: select(name) for name in BOP_IDENTITY_PARTS + ("CURRENT_ACCOUNT",)}
    own = lines[line]
    if not own:
        fail("returns no row for this line")
    single = {d: next(iter(v)) for d, v in own.items() if len(v) == 1}
    first_shared = sorted(d for d in single if d in recent)[:BOP_SAME_LINE_QUARTERS]
    if len(first_shared) < BOP_SAME_LINE_QUARTERS or any(abs(single[d] - recent[d]) > 1e-6 for d in first_shared):
        fail(f"does not equal formId={BOP_FORM_ID} on the first quarters both carry ({first_shared}): "
             "not the same line")
    merged, from_324 = {}, []
    for d in sorted(set(own) | set(recent)):
        if d in single and d in recent and abs(single[d] - recent[d]) <= 1e-6:
            merged[d] = recent[d]   # the same number; 324 prints a seventh decimal, 481 six
        elif d in single:
            merged[d] = single[d]
        elif d in recent:
            merged[d] = recent[d]
            from_324.append(d)
        else:
            fail(f"gives {sorted(own[d])} for {d} and formId={BOP_FORM_ID} has no amount to decide")
    checked = 0
    for d in single:
        parts = [lines[p].get(d, set()) for p in BOP_IDENTITY_PARTS]
        ca = lines["CURRENT_ACCOUNT"].get(d, set())
        if all(len(p) == 1 for p in parts) and len(ca) == 1:
            if abs(sum(next(iter(p)) for p in parts) - next(iter(ca))) > BOP_IDENTITY_TOLERANCE:
                fail(f"breaks goods + services + primary + secondary = current account on {d}")
            checked += 1
    revised = sorted(d for d in recent if d in single and abs(single[d] - recent[d]) > 1e-6)
    note = (f"formId={BOP_HISTORY_FORM_ID} for {len(single)} quarters, report dates {min(single)}..{max(single)} "
            f"(identity checked on {checked}); formId={BOP_FORM_ID} for {len(from_324)} where 481 has no single amount")
    if revised:
        note += (f"; {BOP_FORM_ID} differs on {len(revised)} report dates ({revised[0]}..{revised[-1]}), "
                 f"{BOP_HISTORY_FORM_ID} taken")
    return merged, note


def _fetch_bop_line(line: str, indicator_id: str, note: str) -> tuple[list[dict], dict]:
    all_rows = _fetch_nbk_form_paginated(BOP_FORM_ID, indicator_id)
    series = _bop_select(all_rows, line, indicator_id)
    checked = _verify_bop_identity(all_rows, indicator_id)
    merged, merge_note = _bop_merge(line, indicator_id, series)
    records = [{"date": d, "value": v} for d, v in sorted(merged.items())]
    manifest = {
        "frequency": "quarterly",
        "source_url": f"{MONETARY_AGGREGATES_URL}?formId={BOP_HISTORY_FORM_ID}",
        "dataset_id": f"nbk-form-{BOP_HISTORY_FORM_ID}+{BOP_FORM_ID}/{line}",
        "note": f"{note} Quarters: {merge_note}.",
        "identity_quarters_checked": checked,
    }
    return records, manifest


def fetch_bop_goods_balance() -> tuple[list[dict], dict]:
    """Balance on goods, million USD, quarterly."""
    return _fetch_bop_line(
        "GOODS", "BOP_GOODS_BALANCE",
        "Million USD, quarterly. Exports minus imports of goods. Kazakhstan runs a goods SURPLUS "
        "(4,068.9 mln in Q1 2026) alongside a current account DEFICIT -- the deficit comes from "
        "primary income, not trade. Beware: this form uses the code 'Goods' twice, the second "
        "time for goods bought by travellers under Travel, which is 0.0 throughout; the two are "
        "told apart only by the instrument fields. Every fetch re-checks that goods + services + "
        "primary income + secondary income equals the current account.")


def fetch_bop_services_balance() -> tuple[list[dict], dict]:
    """Balance on services, million USD, quarterly."""
    return _fetch_bop_line(
        "SERVICES", "BOP_SERVICES_BALANCE",
        "Million USD, quarterly. Services exports minus imports -- transport, travel, "
        "construction, business services. Persistently negative but small next to the income "
        "account (-219.1 mln in Q1 2026).")


def fetch_bop_primary_income() -> tuple[list[dict], dict]:
    """Primary income balance, million USD, quarterly."""
    return _fetch_bop_line(
        "PRIMARY_INCOME", "BOP_PRIMARY_INCOME",
        "Million USD, quarterly. Investment income and compensation of employees, net. THIS IS "
        "THE DRIVER OF KAZAKHSTAN'S CURRENT ACCOUNT DEFICIT: -5,956.5 mln in Q1 2026 against a "
        "goods surplus of +4,068.9 mln. It is dominated by profit repatriation by foreign "
        "investors in the oil sector, so it tracks oil earnings rather than domestic demand.")


def fetch_bop_secondary_income() -> tuple[list[dict], dict]:
    """Secondary income balance, million USD, quarterly."""
    return _fetch_bop_line(
        "SECONDARY_INCOME", "BOP_SECONDARY_INCOME",
        "Million USD, quarterly. Current transfers, net -- personal transfers, government "
        "transfers and other current transfers. The smallest of the four components (+98.7 mln "
        "in Q1 2026).")


# ---------------------------------------------------------------------------
# Completing formId=35 "Results of trades on KASE".
#
# The form was connected for one cell of a 2x4 grid: USD trading volume. Its
# `type` dimension has two values (volume, and average end-of-period rate) and
# its `currency` dimension four (US dollars, Euro, Russian ruble, Chinese
# renminbi). Seven of the eight combinations were unread.
#
# THE CHINESE RENMINBI WAS ABSENT FROM THE DATASET ENTIRELY -- no KASE rate, no
# OTC rate, no volume, at any frequency. China is one of Kazakhstan's largest
# trade partners, so a tenge/yuan rate is not an exotic addition; it was simply
# never taken from a form already being downloaded. That is the fourth time
# this session a gap turned out to be inside an already-connected source, after
# oil exports, the CPI comparison dimension, and the state budget's
# year-to-date column.
#
# What is added here is the yuan rate and the three missing KASE volumes. The
# KASE rates for USD, EUR and RUB are deliberately NOT added: EXCHANGE_RATE
# (the NBK official rate) and EXCHANGE_RATE_*_OTC (the over-the-counter market)
# already cover those currencies, and a third near-identical rate series per
# currency would invite silent substitution in analysis. The yuan is different
# because nothing covers it at all.
#
# Note this form is a DIFFERENT MARKET from the OTC series: KASE is the
# exchange, FX_OTC_VOLUME_* is over-the-counter. They are not alternatives to
# each other and should not be summed -- neither is a share of the other's
# total as published here.
#
# Unlike fetch_kase_usd_volume above, which predates it, these go through
# _fetch_nbk_exact_row: it compares stripped and case-folded, requires every
# other classification field to be empty, and asserts exactly one row per date.
# fetch_kase_usd_volume is left as it is rather than refactored -- it is a
# shipped indicator and the duplication is cheaper than the risk.
# ---------------------------------------------------------------------------
KASE_VOLUME_TYPE = "Volume of trade on KASE for the period (units of currency)"
KASE_RATE_TYPE = "Average exchange rate on KASE end of period (tenge)"


def fetch_exchange_rate_cny_kase() -> tuple[list[dict], dict]:
    """KZT per Chinese yuan, average KASE rate at end of period, monthly."""
    return _fetch_nbk_exact_row(
        KASE_FORM_ID, {"type": KASE_RATE_TYPE, "currency": "Chinese renminbi (yuan)"},
        "EXCHANGE_RATE_CNY_KASE",
        "Tenge per Chinese yuan, average rate on KASE at end of period. THE YUAN WAS ABSENT FROM "
        "THIS DATASET ENTIRELY -- no rate and no volume at any frequency -- although China is one "
        "of Kazakhstan's largest trade partners and the form carrying it was already being "
        "downloaded for USD volume. This is the KASE exchange rate, a different market from the "
        "EXCHANGE_RATE_*_OTC series and from the NBK official EXCHANGE_RATE.",
        "monthly")


def fetch_kase_cny_volume() -> tuple[list[dict], dict]:
    """CNY/KZT trading volume on KASE, yuan, monthly."""
    return _fetch_nbk_exact_row(
        KASE_FORM_ID, {"type": KASE_VOLUME_TYPE, "currency": "Chinese renminbi (yuan)"},
        "KASE_CNY_VOLUME",
        "Yuan. Turnover of the CNY/KZT pair on KASE. Denominated in units of the foreign currency, "
        "like KASE_USD_VOLUME, so the four volume series are NOT comparable to each other without "
        "converting them first.",
        "monthly")


def fetch_kase_eur_volume() -> tuple[list[dict], dict]:
    """EUR/KZT trading volume on KASE, euro, monthly."""
    return _fetch_nbk_exact_row(
        KASE_FORM_ID, {"type": KASE_VOLUME_TYPE, "currency": "Euro"},
        "KASE_EUR_VOLUME",
        "Euro. Turnover of the EUR/KZT pair on KASE -- the exchange, which is a different market "
        "from the over-the-counter FX_OTC_VOLUME_EUR. The two are not alternatives and must not "
        "be summed.",
        "monthly")


def fetch_kase_rub_volume() -> tuple[list[dict], dict]:
    """RUB/KZT trading volume on KASE, roubles, monthly."""
    return _fetch_nbk_exact_row(
        KASE_FORM_ID, {"type": KASE_VOLUME_TYPE, "currency": "Russian ruble"},
        "KASE_RUB_VOLUME",
        "Roubles. Turnover of the RUB/KZT pair on KASE, on the same basis as KASE_USD_VOLUME and "
        "KASE_EUR_VOLUME.",
        "monthly")


# ---------------------------------------------------------------------------
# TRANSACTION COUNTS to sit beside the payment and remittance VALUES already
# held. formId=418 "Statistics of payment instruments (by transactions)" and
# formId=412 "International remittances by currencies (by transactions)".
#
# Found by re-sweeping the 176 unconnected NBK forms after the formId=1 finding
# showed the earlier blanket verdict ("the unconnected forms are granular
# breakdowns") was too coarse. Of 176, 84 are genuinely geographic or
# per-entity, 60 are multi-dimensional breakdowns, 16 carry no classification
# field but several unlabelled rows per date, 4 carry only unlabelled row
# codes, and 11 have few enough series to be headline candidates. These two are
# what survived checking that shortlist.
#
# WHY COUNTS MATTER HERE: the dataset already holds PAYMENTS_TOTAL_VALUE,
# CASHLESS_PAYMENTS_VALUE, CASH_WITHDRAWALS_VALUE, PAYMENT_CARDS_VALUE and the
# REMITTANCES_* values. Value alone cannot separate "people are spending more"
# from "people are transacting more often". Together the two give average
# transaction size, which is the number that actually moves with behaviour.
#
# CROSS-CHECK against the existing value series, on all 71 shared dates: a
# cashless payment averages 12,600-13,600 KZT and a cash withdrawal
# 113,000-123,000 KZT -- withdrawals about nine times larger per transaction,
# which is the expected shape (people withdraw in lumps and pay in small
# amounts) and confirms the two forms share a date convention.
#
# THE SOURCE'S OWN TOTAL DOES NOT ALWAYS ADD UP, and that is reported rather
# than enforced. Summing the ten instruments equals the published 'Total'
# exactly on 66 of 71 months. On five -- 2020-06, 2022-07, 2024-10, 2024-11,
# 2024-12 -- the parts EXCEED the stated total, by 1,515 to 14,962 thousand
# transactions, with all ten instruments present. A hard identity guard would
# fail on real published data, so this follows the OIL_EXPORTS_VOLUME
# precedent: check, report the failures on stderr, and raise only if more than
# a tenth of months fail. The separate card identity (cashless + withdrawals =
# payment cards) holds everywhere within rounding.
# ---------------------------------------------------------------------------
PAYMENT_COUNT_FORM_ID = "418"
PAYMENT_COUNT_MATCH = {"period": "Month", "type": "thsd. transactions"}
PAYMENT_COUNT_TOTAL = "Total"
PAYMENT_COUNT_CARDS = "Payment cards, including:"
PAYMENT_COUNT_SUBITEMS = ("cashless payments", "cash withdrawals")
PAYMENT_COUNT_ROUNDING = 0.05        # thousand transactions
PAYMENT_COUNT_MAX_FAIL_SHARE = 0.10

REMITTANCE_COUNT_FORM_ID = "412"
REMITTANCE_COUNT_MATCH = {"period": "Month", "type": "thsd. transactions",
                          "currency_code": "Total"}   # 2026-09-15: the all-currency rows, empty before, now say "Total" (values unchanged, checked)


def _check_payment_total_identity() -> tuple[int, list[str]]:
    """Sum of instruments vs the published Total. Returns (months, failures)."""
    rows = _fetch_nbk_form_paginated(PAYMENT_COUNT_FORM_ID, "PAYMENTS_TOTAL_COUNT")
    by_date: dict[str, dict[str, float]] = {}
    for row in rows:
        instrument = str(row.get("payment_instrument", "")).strip()
        if instrument:
            by_date.setdefault(row["report_date"], {})[instrument] = float(row["amount"])

    failures = []
    checked = 0
    for report_date, values in sorted(by_date.items()):
        if PAYMENT_COUNT_TOTAL not in values:
            continue
        parts = [k for k in values
                 if k != PAYMENT_COUNT_TOTAL and k not in PAYMENT_COUNT_SUBITEMS]
        if not parts:
            continue
        checked += 1
        gap = sum(values[k] for k in parts) - values[PAYMENT_COUNT_TOTAL]
        if abs(gap) > PAYMENT_COUNT_ROUNDING:
            failures.append(f"{report_date} (parts exceed total by {gap:,.3f})")

        cards = values.get(PAYMENT_COUNT_CARDS)
        if cards is not None and all(k in values for k in PAYMENT_COUNT_SUBITEMS):
            sub = sum(values[k] for k in PAYMENT_COUNT_SUBITEMS)
            if abs(sub - cards) > PAYMENT_COUNT_ROUNDING:
                raise validation.StructuralChangeError(
                    "\n".join([
                        "STRUCTURAL CHANGE DETECTED in nbk/PAYMENTS_TOTAL_COUNT",
                        f"WHAT CHANGED: on {report_date} cashless payments plus cash withdrawals "
                        f"({sub:,.3f}) no longer equal payment cards ({cards:,.3f})",
                        "EXPECTED: the two are the published components of the card row and have "
                        "agreed on every month to date, within rounding",
                        f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId="
                        f"{PAYMENT_COUNT_FORM_ID} and update scripts/fetchers/nbk.py",
                    ])
                )

    if checked and len(failures) > PAYMENT_COUNT_MAX_FAIL_SHARE * checked:
        raise validation.StructuralChangeError(
            "\n".join([
                "STRUCTURAL CHANGE DETECTED in nbk/PAYMENTS_TOTAL_COUNT",
                f"WHAT CHANGED: the instrument rows fail to sum to the published Total on "
                f"{len(failures)} of {checked} months, above the {PAYMENT_COUNT_MAX_FAIL_SHARE:.0%} "
                "that the source's own historical inconsistency accounts for",
                f"ACTUAL: {failures[:6]}",
                f"ACTION REQUIRED: inspect {MONETARY_AGGREGATES_URL}?formId="
                f"{PAYMENT_COUNT_FORM_ID} and update scripts/fetchers/nbk.py",
            ])
        )
    return checked, failures


def _fetch_payment_count(instrument: str, indicator_id: str, note: str,
                         check_total: bool = False) -> tuple[list[dict], dict]:
    records, manifest = _fetch_nbk_exact_row(
        PAYMENT_COUNT_FORM_ID, {**PAYMENT_COUNT_MATCH, "payment_instrument": instrument},
        indicator_id, note, "monthly")
    if check_total:
        checked, failures = _check_payment_total_identity()
        manifest["identity_months_checked"] = checked
        manifest["identity_months_failed"] = len(failures)
        if failures:
            print(f"nbk/{indicator_id}: the source's instrument rows exceed its own published "
                  f"Total on {len(failures)} of {checked} months: {failures}", file=sys.stderr)
    return records, manifest


def fetch_payments_total_count() -> tuple[list[dict], dict]:
    """All payment transactions, thousand transactions, monthly."""
    return _fetch_payment_count(
        PAYMENT_COUNT_TOTAL, "PAYMENTS_TOTAL_COUNT",
        "Thousand transactions. The count companion to PAYMENTS_TOTAL_VALUE -- value alone cannot "
        "separate people spending more from people transacting more often. 1.33 billion "
        "transactions in June 2026. NOTE the source's own Total is exceeded by the sum of its ten "
        "instrument rows on five of 71 months (2020-06, 2022-07, 2024-10, 2024-11, 2024-12); this "
        "is reported on stderr each run rather than silently reconciled, and the published Total "
        "is what is stored.",
        check_total=True)


def fetch_payment_cards_count() -> tuple[list[dict], dict]:
    """Payment card transactions, thousand transactions, monthly."""
    return _fetch_payment_count(
        PAYMENT_COUNT_CARDS, "PAYMENT_CARDS_COUNT",
        "Thousand transactions on payment cards -- 97% of all payment transactions in Kazakhstan "
        "by June 2026 (1.295 of 1.329 billion). The count companion to PAYMENT_CARDS_VALUE. Splits "
        "into CASHLESS_PAYMENTS_COUNT and CASH_WITHDRAWALS_COUNT, which sum to it exactly.")


def fetch_cashless_payments_count() -> tuple[list[dict], dict]:
    """Cashless card payments, thousand transactions, monthly."""
    return _fetch_payment_count(
        "cashless payments", "CASHLESS_PAYMENTS_COUNT",
        "Thousand transactions. Card payments for goods and services, as opposed to withdrawals. "
        "Against CASHLESS_PAYMENTS_VALUE this gives an average ticket of 12,600-13,600 KZT through "
        "the first half of 2026 -- about 27 US dollars, a normal retail purchase.")


def fetch_cash_withdrawals_count() -> tuple[list[dict], dict]:
    """Cash withdrawals, thousand transactions, monthly."""
    return _fetch_payment_count(
        "cash withdrawals", "CASH_WITHDRAWALS_COUNT",
        "Thousand transactions. Against CASH_WITHDRAWALS_VALUE this averages 113,000-123,000 KZT "
        "per withdrawal -- roughly NINE TIMES the size of a cashless payment, which is the "
        "expected shape: cash is taken out in lumps and spent in small amounts. Read the two "
        "counts together for the cash-to-card transition rather than reading either alone.")


def fetch_remittances_sent_count() -> tuple[list[dict], dict]:
    """Remittance transactions sent abroad, thousand transactions, monthly."""
    return _fetch_nbk_exact_row(
        REMITTANCE_COUNT_FORM_ID, {**REMITTANCE_COUNT_MATCH, "money_transfer_sign": "money transfers sent"},
        "REMITTANCES_SENT_COUNT",
        "Thousand transactions, monthly, 2021-09 onward. The count companion to REMITTANCES_SENT. "
        "This is the form's own all-currency total: the per-currency rows carry a currency_code "
        "field and are excluded by requiring every other classification field to be empty, so no "
        "summing across currencies is done here.",
        "monthly")


def fetch_remittances_received_count() -> tuple[list[dict], dict]:
    """Remittance transactions received, thousand transactions, monthly."""
    return _fetch_nbk_exact_row(
        REMITTANCE_COUNT_FORM_ID, {**REMITTANCE_COUNT_MATCH, "money_transfer_sign": "money transfers received"},
        "REMITTANCES_RECEIVED_COUNT",
        "Thousand transactions, monthly. The count companion to REMITTANCES_RECEIVED. Kazakhstan "
        "sends far more transfers than it receives -- 160,313 against 44,854 thousand transactions "
        "in June 2026 -- so the two are not symmetric and should not be netted casually.",
        "monthly")


# ---------------------------------------------------------------------------
# BANK LOANS TO THE ECONOMY, 1996 ONWARD (added 2026-09-27). NBK «Кредиты экономике от банков
# второго уровня (исторические данные)», an xlsx on the page below: outstanding loans of
# second-tier banks at the end of each month from January 1996 (business and households from
# January 2003), million KZT, by currency, by maturity, legal entities / individuals (incl.
# individual entrepreneurs) and business (incl. entrepreneurs' business loans) / households.
# The open-data forms (445, 4, 488) start in 2022-2023. The file's link id changes with every
# update, so it is found by its anchor text on the page. Columns are found by their header
# text, periods by the «MM.YY» cell of column B. Dated like the money stock (money_as_at): the
# end-of-December 2021 figure is 2022-01-01 — checked: households at end-2021, 10 037 548 mln,
# equal form 445's individuals (tenge + foreign currency) at report_date 2022-01-01 to the
# million. Business differs from form 445's: 445 is the banking sector in the expanded definition.
# ---------------------------------------------------------------------------
BANK_LOANS_HISTORY_PAGE = "https://nationalbank.kz/ru/news/loans-to-economy-from-second-tier-banks"
BANK_LOANS_HISTORY_ANCHOR = "Кредиты экономике от банков второго уровня"
BANK_LOANS_COLUMNS = {           # indicator id -> regex on the lowest header cell of its column
    "BANK_LOANS_STB_TOTAL": r"^всего$",
    "BANK_LOANS_STB_KZT": r"в национальной валюте",
    "BANK_LOANS_STB_FX": r"в иностранной валюте",
    "BANK_LOANS_STB_SHORT_TERM": r"^краткосрочные",
    "BANK_LOANS_STB_LONG_TERM": r"^долгосрочные",
    "BANK_LOANS_STB_LEGAL_ENTITIES": r"юридическим лицам",
    "BANK_LOANS_STB_INDIVIDUALS": r"физическим лицам",
    "BANK_LOANS_STB_BUSINESS": r"^бизнесу",
    "BANK_LOANS_STB_HOUSEHOLDS": r"^населению",
}
_BANK_LOANS_TABLE: dict = {}


def _bank_loans_history() -> dict[str, dict[str, float]]:
    """{indicator id: {as-at date: million KZT}} from the latest file, once per process."""
    if _BANK_LOANS_TABLE:
        return _BANK_LOANS_TABLE
    import html as html_lib
    import io
    import openpyxl
    page = _download(BANK_LOANS_HISTORY_PAGE).text
    links = [(h, html_lib.unescape(re.sub(r"<[^>]+>", "", t)).strip())
             for h, t in re.findall(r'<a[^>]+href="(/file/download/\d+)"[^>]*>(.*?)</a>', page, re.S)]
    href = next((h for h, t in links if t.startswith(BANK_LOANS_HISTORY_ANCHOR)), None)
    if href is None:
        raise validation.StructuralChangeError("\n".join([
            "STRUCTURAL CHANGE DETECTED in nbk/BANK_LOANS_STB_*",
            f"WHAT CHANGED: no link titled {BANK_LOANS_HISTORY_ANCHOR!r} on the page",
            f"ACTION REQUIRED: inspect {BANK_LOANS_HISTORY_PAGE} and update scripts/fetchers/nbk.py"]))
    url = "https://nationalbank.kz" + href
    content = _download(url).content
    today = date.today()
    raw_store.save_raw_bytes(SOURCE, "BANK_LOANS_STB_HISTORY", today, "xlsx", content)
    raw_store.write_download_manifest(SOURCE, "BANK_LOANS_STB_HISTORY", today, {
        "downloaded_at": datetime.now().isoformat(), "source_url": url, "page": BANK_LOANS_HISTORY_PAGE})
    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    rows = [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)]
    wb.close()
    period_re = re.compile(r"^\s*(\d{2})\.(\d{2})\s*$")
    first = next((i for i, r in enumerate(rows) if len(r) > 1 and isinstance(r[1], str) and period_re.match(r[1])), None)
    if first is None:
        raise validation.StructuralChangeError(f"STRUCTURAL CHANGE DETECTED in nbk/BANK_LOANS_STB_*\n"
                                               f"WHAT CHANGED: no «MM.YY» period in column B\nACTION REQUIRED: inspect {url}")
    width = max(len(r) for r in rows)
    headers = {}
    for j in range(2, width):
        cells = [re.sub(r"\s+", " ", str(r[j])).strip().lower() for r in rows[:first] if j < len(r) and r[j] not in (None, "")]
        if cells:
            headers[j] = cells[-1]
    cols = {}
    for ind, rx in BANK_LOANS_COLUMNS.items():
        hits = [j for j, h in headers.items() if re.search(rx, h)]
        if len(hits) != 1:
            raise validation.StructuralChangeError("\n".join([
                f"STRUCTURAL CHANGE DETECTED in nbk/{ind}",
                f"WHAT CHANGED: header /{rx}/ matches {len(hits)} columns: {[headers[j] for j in hits]}",
                f"ACTION REQUIRED: inspect {url} and update BANK_LOANS_COLUMNS"]))
        cols[ind] = hits[0]
    out: dict[str, dict[str, float]] = {ind: {} for ind in cols}
    for r in rows[first:]:
        m = period_re.match(str(r[1] or "")) if len(r) > 1 else None
        if not m:
            continue
        month, yy = int(m.group(1)), int(m.group(2))
        year = 1900 + yy if yy >= 90 else 2000 + yy
        as_at = money_as_at(f"{year:04d}-{month:02d}-01")
        for ind, j in cols.items():
            v = r[j] if j < len(r) else None
            if isinstance(v, (int, float)):
                out[ind][as_at] = float(v)
    if len(out["BANK_LOANS_STB_TOTAL"]) < 300:
        raise validation.StructuralChangeError(f"STRUCTURAL CHANGE DETECTED in nbk/BANK_LOANS_STB_TOTAL\n"
                                               f"WHAT CHANGED: only {len(out['BANK_LOANS_STB_TOTAL'])} months\nACTION REQUIRED: inspect {url}")
    _BANK_LOANS_TABLE.update(out)
    _BANK_LOANS_TABLE["_url"] = url
    return _BANK_LOANS_TABLE


def _fetch_bank_loans_stb(indicator_id: str, note: str) -> tuple[list[dict], dict]:
    table = _bank_loans_history()
    records = [{"date": d, "value": v} for d, v in sorted(table[indicator_id].items())]
    return records, {"frequency": "monthly", "source_url": table["_url"], "dataset_id": "nbk-loans-stb-history",
                     "note": "Million KZT, outstanding at the end of the month, dated the first day of the next "
                             "month (as the money stock). Second-tier banks, NBK historical series. " + note}


def fetch_bank_loans_stb_total():
    return _fetch_bank_loans_stb("BANK_LOANS_STB_TOTAL", "All loans to the economy, from 1996.")


def fetch_bank_loans_stb_kzt():
    return _fetch_bank_loans_stb("BANK_LOANS_STB_KZT", "In tenge.")


def fetch_bank_loans_stb_fx():
    return _fetch_bank_loans_stb("BANK_LOANS_STB_FX", "In foreign currency, at the month-end rate.")


def fetch_bank_loans_stb_short_term():
    return _fetch_bank_loans_stb("BANK_LOANS_STB_SHORT_TERM", "Short-term (up to one year).")


def fetch_bank_loans_stb_long_term():
    return _fetch_bank_loans_stb("BANK_LOANS_STB_LONG_TERM", "Long-term (over one year).")


def fetch_bank_loans_stb_legal_entities():
    return _fetch_bank_loans_stb("BANK_LOANS_STB_LEGAL_ENTITIES", "To legal entities.")


def fetch_bank_loans_stb_individuals():
    return _fetch_bank_loans_stb("BANK_LOANS_STB_INDIVIDUALS", "To individuals, including individual entrepreneurs.")


def fetch_bank_loans_stb_business():
    return _fetch_bank_loans_stb("BANK_LOANS_STB_BUSINESS", "To business, including entrepreneurs' business loans; from 2003.")


def fetch_bank_loans_stb_households():
    return _fetch_bank_loans_stb("BANK_LOANS_STB_HOUSEHOLDS", "To households for purposes other than business; from 2003.")


# ---------------------------------------------------------------------------
# NBK statistical xlsx files (added 2026-11-26): the balance of payments from 2000, the IIP
# and the external debt from 2001-01-01. The open-data API forms start later (IIP formId=309
# at 2021-01-01, external debt formId=340 at 2014-10-01) and carry no gross BoP flows. The
# files are found on their section pages by link text (their download ids change with every
# release), archived in the raw store, and read by the row code NBK prints in column B:
# the IMF code (BXG_BP6_USD ...) in the BoP, the line number («1=2-141» -> 1) in the IIP and
# the external debt. Stocks are dated as the files date them (01.04.2001 = end of 2001 Q1),
# which is the API's convention: on every shared quarter the files equal the API (IIP_NET
# 23 quarters, max 5e-7; EXTERNAL_DEBT_SHORT_TERM 48 quarters, max 6e-4 USD million; checked
# 2026-11-26). BoP flows are dated on the quarter's first day, as CURRENT_ACCOUNT_BALANCE.
# ---------------------------------------------------------------------------
NBK_XLSX_FILES = {  # key: (section page, regex on the link text, sheet)
    "BOP": ("https://nationalbank.kz/ru/news/platezhnyy-balans-vn-sektora",
            r"^Платежный баланс Республики Казахстан за период с 2000", "2. Аналитический ПБ"),
    "IIP": ("https://nationalbank.kz/ru/news/mezhdunarodnaya-investicionnaya-poziciya",
            r"стандартное представление", "1.МИП стандартное представление"),
    "ED": ("https://nationalbank.kz/ru/news/vneshniy-dolg",
           r"^Внешний долг Республики Казахстан на", "1. стандартное представление"),
    # read by the site fallbacks (fetchers/nbk_scalar_fallback.py, added 2026-12-11)
    "ED_ANALYTIC": ("https://nationalbank.kz/ru/news/vneshniy-dolg",
                    r"^Внешний долг Республики Казахстан на", "2. аналитическое представление"),
    "BOP_PARAMS": ("https://nationalbank.kz/ru/news/platezhnyy-balans-vn-sektora",
                   r"^Платежный баланс Республики Казахстан за период с 2000", "4. Параметры ПБ"),
    "PSDS": ("https://nationalbank.kz/ru/news/vneshniy-dolg-gosudarstvennogo-sektora-v-rasshirennom-opredelenii",
             r"^Внешний долг государственного сектора в расширенном определении на", "динамика с 3кв2014"),
    "FDI_FLOWS": ("https://nationalbank.kz/ru/news/pryamye-investicii-po-napravleniyu-vlozheniya",
                  r"^Прямые инвестиции по направлению вложения \(позиция на конец периода", "2.ПИ потоки за период"),
}
_NBK_XLSX_CACHE: dict[str, tuple[list[list], str]] = {}
_NBK_XLSX_FILE_CACHE: dict[tuple[str, str], tuple[bytes, str]] = {}   # one download per file, whatever the sheets read
XLSX_SPLICE_TOLERANCE = 0.01   # USD million


def _nbk_xlsx_rows(key: str) -> tuple[list[list], str]:
    """(rows of the file's sheet, file URL), downloaded once per process."""
    if key in _NBK_XLSX_CACHE:
        return _NBK_XLSX_CACHE[key]
    import html as _html
    import io
    import openpyxl
    page, pattern, sheet = NBK_XLSX_FILES[key]
    if (page, pattern) in _NBK_XLSX_FILE_CACHE:
        content, url = _NBK_XLSX_FILE_CACHE[(page, pattern)]
        return _nbk_xlsx_sheet(key, content, url, sheet)
    resp = requests.get(page, headers=HEADERS, timeout=120)
    resp.raise_for_status()
    url = None
    for href, text in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', resp.content.decode("utf-8", "replace"), re.S):
        t = _html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", text))).strip()
        if re.search(pattern, t):
            url = href if href.startswith("http") else "https://nationalbank.kz" + href
            break
    if url is None:
        raise validation.StructuralChangeError("\n".join([
            f"STRUCTURAL CHANGE DETECTED in nbk/NBK_XLSX_{key}",
            f"WHAT CHANGED: no link matching {pattern!r} on {page}",
            "ACTION REQUIRED: inspect the page and update NBK_XLSX_FILES in scripts/fetchers/nbk.py",
        ]))
    r = requests.get(url, headers=HEADERS, timeout=180)
    r.raise_for_status()
    today = date.today()
    path = raw_store.save_raw_bytes(SOURCE, f"NBK_XLSX_{key}", today, "xlsx", r.content)
    raw_store.write_download_manifest(SOURCE, f"NBK_XLSX_{key}", today, {
        "downloaded_at": datetime.now().isoformat(), "source_url": url, "page_url": page, "raw_file": path.name})
    _NBK_XLSX_FILE_CACHE[(page, pattern)] = (r.content, url)
    return _nbk_xlsx_sheet(key, r.content, url, sheet)


def _nbk_xlsx_sheet(key: str, content: bytes, url: str, sheet: str) -> tuple[list[list], str]:
    import io
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    if sheet not in wb.sheetnames:
        raise validation.StructuralChangeError("\n".join([
            f"STRUCTURAL CHANGE DETECTED in nbk/NBK_XLSX_{key}",
            f"WHAT CHANGED: no sheet {sheet!r} in {url} (sheets: {wb.sheetnames})",
            "ACTION REQUIRED: update NBK_XLSX_FILES in scripts/fetchers/nbk.py",
        ]))
    rows = [list(x) for x in wb[sheet].iter_rows(values_only=True)]
    _NBK_XLSX_CACHE[key] = (rows, url)
    return rows, url


def nbk_stock_by_line(rows: list[list], line: int) -> dict[str, float]:
    """{YYYY-MM-DD: value} of the row whose code (column B) starts with `line`; the header row
    is the one whose cells read «Состояние на 01.01.2001 г.» or «01.01.2001»."""
    hdr = next((r for r in rows if sum(bool(re.search(r"\d\d\.\d\d\.\d{4}", str(c))) for c in r if c is not None) >= 4), None)
    row = next((r for r in rows if len(r) > 1 and r[1] is not None and str(r[1]).split("=")[0].strip() == str(line)), None)
    if hdr is None or row is None:
        return {}
    out = {}
    for h, v in zip(hdr, row):
        m = re.search(r"(\d\d)\.(\d\d)\.(\d{4})", str(h)) if h is not None else None
        if m and isinstance(v, (int, float)):
            out[f"{m.group(3)}-{m.group(2)}-{m.group(1)}"] = float(v)
    return out


def nbk_bop_by_code(rows: list[list], code: str) -> dict[str, float]:
    """{quarter's first day: value} of the BoP row with IMF code `code` (column B). The header has
    the year on one row (filled forward over its quarters) and I..IV on the next; annual and
    half-year columns (no Roman numeral) are skipped."""
    years_i = next(i for i, r in enumerate(rows) if sum(bool(re.fullmatch(r"\s*(19|20)\d\d(\.0)?\s*", str(c))) for c in r if c is not None) >= 4)
    years, quarters = rows[years_i], rows[years_i + 1]
    row = next((r for r in rows if len(r) > 1 and isinstance(r[1], str) and re.sub(r"\s+", "", r[1]) == code), None)
    if row is None:
        return {}
    out, year = {}, None
    roman = {"I": 1, "II": 4, "III": 7, "IV": 10}
    for i, v in enumerate(row):
        y = years[i] if i < len(years) else None
        m = re.fullmatch(r"\s*(\d{4})(?:\.0)?\s*", str(y)) if y is not None else None
        if m:   # an int, or a string such as '2024\n' (the 2024 header in the 2026 H1 release)
            year = int(m.group(1))
        q = str(quarters[i]).strip() if i < len(quarters) and quarters[i] is not None else ""
        if year and q in roman and isinstance(v, (int, float)):
            out[f"{year}-{roman[q]:02d}-01"] = float(v)
    return out


def splice_xlsx_history(indicator_id: str, records: list[dict], hist: dict[str, float], source: str) -> list[dict]:
    """The API records preceded by the file's values for dates before the API's first; every
    shared date must agree within XLSX_SPLICE_TOLERANCE."""
    if not records or not hist:
        return records
    api = {r["date"]: r["value"] for r in records}
    bad = [(d, hist[d], api[d]) for d in sorted(set(hist) & set(api)) if abs(hist[d] - api[d]) > XLSX_SPLICE_TOLERANCE]
    if bad or not set(hist) & set(api):
        raise validation.StructuralChangeError("\n".join([
            f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id} (history from {source})",
            f"WHAT CHANGED: {len(bad)} shared date(s) differ, first {bad[0] if bad else None}; shared dates: {len(set(hist) & set(api))}",
            f"EXPECTED: the file equal to the API within {XLSX_SPLICE_TOLERANCE} on every shared date",
            "ACTION REQUIRED: inspect the NBK file and the API form; do not loosen the check.",
        ]))
    first = min(api)
    return [{"date": d, "value": v} for d, v in sorted(hist.items()) if d < first] + records


def _xlsx_series(key: str, indicator_id: str, values: dict[str, float], url: str, frequency: str, note: str) -> tuple[list[dict], dict]:
    if len(values) < 40:
        raise validation.StructuralChangeError("\n".join([
            f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id}",
            f"WHAT CHANGED: only {len(values)} values read from {url}",
            "ACTION REQUIRED: inspect the file layout and update scripts/fetchers/nbk.py",
        ]))
    return [{"date": d, "value": v} for d, v in sorted(values.items())], {
        "frequency": frequency, "source_url": url, "dataset_id": f"nbk-xlsx/{key}", "note": note}


def fetch_bop_goods_exports() -> tuple[list[dict], dict]:
    rows, url = _nbk_xlsx_rows("BOP")
    return _xlsx_series("BOP:BXG_BP6_USD", "BOP_GOODS_EXPORTS", nbk_bop_by_code(rows, "BXG_BP6_USD"), url, "quarterly",
                        "USD million. Exports of goods (credit), balance of payments BPM6, analytic presentation, "
                        "NBK file «Платежный баланс Республики Казахстан за период с 2000 года ...», code BXG_BP6_USD.")


def fetch_bop_services_exports() -> tuple[list[dict], dict]:
    rows, url = _nbk_xlsx_rows("BOP")
    return _xlsx_series("BOP:BXS_BP6_USD", "BOP_SERVICES_EXPORTS", nbk_bop_by_code(rows, "BXS_BP6_USD"), url, "quarterly",
                        "USD million. Exports of services (credit), balance of payments BPM6, analytic presentation, "
                        "NBK file «Платежный баланс Республики Казахстан за период с 2000 года ...», code BXS_BP6_USD.")


def fetch_iip_portfolio_liabilities() -> tuple[list[dict], dict]:
    rows, url = _nbk_xlsx_rows("IIP")
    return _xlsx_series("IIP:151", "IIP_PORTFOLIO_LIABILITIES", nbk_stock_by_line(rows, 151), url, "quarterly",
                        "USD million, end of quarter (dated as the file: 01.04 = end of Q1). Portfolio investment "
                        "liabilities, IIP standard presentation, line 151=152+159 of the NBK file.")


# ---------------------------------------------------------------------------
# Foreign-currency «other deposits» in M3 by holder (added 2026-11-26), from the /records JSON
# of the NBK page «Денежная база и агрегаты широкой денежной массы», 1995 on, million KZT. The
# page dates a month by an irregular reporting day inside the month; the stock is the one the
# API dates on the first day of the NEXT month: with that shift the page's m_3 equals M3 on all
# 382 months 1995-01..2026-10 (checked 2026-11-26), and the two series below take the same dates.
# ---------------------------------------------------------------------------
MONETARY_PAGE = "https://nationalbank.kz/ru/monetarybase/denezhnaya-baza-i-agregaty-shirokoy-denezhnoy-massy"
_MONETARY_PAGE_CACHE: list[dict] = []


def _monetary_page_records() -> list[dict]:
    if not _MONETARY_PAGE_CACHE:
        today = date.today()
        params = {"beginMount": 1, "beginYear": 1995, "endMount": 12, "endYear": today.year}
        resp = requests.get(f"{MONETARY_PAGE}/records", headers=HEADERS, params=params, timeout=180)
        resp.raise_for_status()
        path = raw_store.save_raw_bytes(SOURCE, "NBK_MONETARY_PAGE", today, "json", resp.content)
        raw_store.write_download_manifest(SOURCE, "NBK_MONETARY_PAGE", today, {
            "downloaded_at": datetime.now().isoformat(), "source_url": f"{MONETARY_PAGE}/records", "params": params,
            "raw_file": path.name})
        _MONETARY_PAGE_CACHE.extend(resp.json())
    return _MONETARY_PAGE_CACHE


def _next_month_start(reporting_date: str) -> str:
    y, m = int(reporting_date[:4]), int(reporting_date[5:7])
    y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return f"{y:04d}-{m:02d}-01"


def monetary_page_series(records: list[dict], field: str) -> dict[str, float]:
    out = {}
    for r in records:
        v = r.get(field)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and r.get("reporting_date"):
            d = _next_month_start(str(r["reporting_date"]))
            if d in out:
                raise validation.StructuralChangeError(f"STRUCTURAL CHANGE DETECTED in nbk/{field}: two page records fall on {d}")
            out[d] = float(v)
    return out


def _fetch_monetary_page_field(field: str, indicator_id: str, note: str) -> tuple[list[dict], dict]:
    values = monetary_page_series(_monetary_page_records(), field)
    if len(values) < 100:
        raise validation.StructuralChangeError("\n".join([
            f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id}",
            f"WHAT CHANGED: only {len(values)} months of {field!r} on {MONETARY_PAGE}/records",
            "ACTION REQUIRED: inspect the page's JSON fields and update scripts/fetchers/nbk.py",
        ]))
    return [{"date": d, "value": v} for d, v in sorted(values.items())], {
        "frequency": "monthly", "source_url": f"{MONETARY_PAGE}/records", "dataset_id": f"nbk-page/monetarybase/{field}",
        "note": note + " Page month + 1 = the API's date (as M3)."}


def fetch_m3_other_fx_deposits_households() -> tuple[list[dict], dict]:
    return _fetch_monetary_page_field(
        "m_3_other_foreign_currency_population", "M3_OTHER_FX_DEPOSITS_HOUSEHOLDS",
        "Million KZT. Other deposits in foreign currency of the population (households) in M3, end of month.")


def fetch_m3_other_fx_deposits_nonbank() -> tuple[list[dict], dict]:
    return _fetch_monetary_page_field(
        "m_3_other_foreign_currency_not_banking", "M3_OTHER_FX_DEPOSITS_NONBANK",
        "Million KZT. Other deposits in foreign currency of non-bank legal entities in M3, end of month.")

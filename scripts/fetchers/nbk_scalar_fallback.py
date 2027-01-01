"""Site fallbacks for NBK scalar series read from NBK's statistical xlsx files while the open-data API does not answer
(added 2026-12-11; the API has not answered since 2026-11-30).

update_nbk calls `fallback(indicator_id, exc, meta)` when an indicator's fetcher fails because data.nationalbank.kz did
not answer (nbk._api_down) and the indicator has an entry in SOURCES. The site's series is read in the STORED dating (the
covered period for flows, as at for stocks), merged with the stored series (`merge_release`), and returned in the API's
dating (one period later for a `date_basis: next_period_start` indicator), because update_nbk applies the date basis to
every fetched record.

Sources (scripts/fetchers/nbk.py NBK_XLSX_FILES; each equal to the stored API series on every shared date, checked
2026-12-11, to 0.01 USD million or 1e-4 for ratios; the API keeps float32, hence differences up to 0.008):
  ED          «Внешний долг Республики Казахстан на …», sheet «1. стандартное представление», by line code: EXTERNAL_DEBT (1),
              _SHORT_TERM (2), _LONG_TERM (3), _GOV_LOANS_LT (15), _BANKS_SECURITIES_LT (41), _BANKS_LOANS_LT (42),
              _OTHER_SECURITIES_LT (55); 86-103 shared quarters.
              The release «на 1 октября 2026 года» (2026-12-30) dropped the sheet «2. аналитическое представление» the forms
              348-351 were read from. Nine of its rows are sums of lines of the standard presentation (ED_SUMS): equal on
              all 50 quarters 2014-04..2026-07 of the last file that had both sheets (downloaded 2026-11-26).
              EXTERNAL_DEBT_DEBT_SECURITIES, _LOANS, _TRADE_CREDITS and _OTHER_LIABILITIES have no source any more: they
              hold the intercompany debt by instrument, and the site prints intercompany debt (line 65) undivided.
  ED_MATURITY «Внешний долг по срокам, оставшимся до погашения …», sheet «2. КВД»: EXTERNAL_DEBT_DUE_WITHIN_YEAR, one date
              (the latest quarter; published some weeks after the main file), equal to the stored 2026-07-01.
  PSDS        «Внешний долг государственного сектора в расширенном определении на …», sheet «динамика с 3кв2014»:
              PRIVATE_EXTERNAL_DEBT_BANKS_OTHER_LT (28), _INTERCOMPANY (29); 48 shared quarters. Since 2026-12-30 also
              EXTERNAL_DEBT_PUBLIC_SECTOR (1), _STATE_CONTROLLED (10), _PRIVATE_SECTOR (23): equal on 46 of 48 quarters,
              the two others (2026-04, 2026-07) revised by the release of 1 October.
  IIP         «Международная инвестиционная позиция … (стандартное представление …)»: IIP_NET (1), IIP_ASSETS (2),
              IIP_LIABILITIES (141).
  BOP         «Платежный баланс Республики Казахстан за период с 2000 …», sheet «2. Аналитический ПБ», IMF codes: current
              account, goods, services, primary and secondary income, financial account; 86-106 shared quarters.
  BOP_PARAMS  same file, sheet «4. Параметры ПБ» (forms 485, 469): reserves and the National Fund, import cover, shares of
              GDP. Stocks and import cover are dated as at the first day of the NEXT quarter, shares of GDP (stocks over
              the GDP of four quarters, as the API stores them) on the quarter itself.
  FDI_FLOWS   «Прямые инвестиции по направлению вложения (позиция на конец периода, потоки за период …)», sheet «2.ПИ потоки
              за период», line 20 «Прямые инвестиции в Казахстан (чистый приток)»: FDI_NET_INFLOW; 86 shared quarters.
NBK's preliminary estimates (BoP for 9 months, external debt at the next quarter) are not read: the API never carried them.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date, datetime

from fetchers import nbk, nbk_site_fallback as site
from lib import periods, raw_store, validation

REVISABLE = 12          # a release may revise this many latest stored dates; earlier ones must be equal


def _next_quarter(d: str) -> str:
    return periods.shift_forward_one_period(d, "quarterly")


def _line(key: str, line: int):
    def read():
        rows, url = nbk._nbk_xlsx_rows(key)
        return nbk.nbk_stock_by_line(rows, line), url
    return read


def sum_lines(rows: list[list], lines: tuple[int, ...]) -> dict[str, float]:
    """Sum of lines of the sheet on the dates all of them have; a negative number subtracts the line."""
    series = [(nbk.nbk_stock_by_line(rows, abs(n)), 1 if n > 0 else -1) for n in lines]
    if any(not values for values, _ in series):         # a renumbered sheet must not read as a smaller debt
        return {}
    dates = set.intersection(*(set(values) for values, _ in series))
    return {d: sum(sign * values[d] for values, sign in series) for d in dates}


def _lines(key: str, lines: tuple[int, ...]):
    def read():
        rows, url = nbk._nbk_xlsx_rows(key)
        return sum_lines(rows, lines), url
    return read


def parse_due_within_year(rows: list[list]) -> dict[str, float]:
    """{as-at date: external debt due within a year} of the sheet «2. КВД», which carries one date. It shares no point with
    the store when it is new, so the sheet has to prove itself: the total is the sum of short-term debt and long-term debt
    due within a year, and of the five sectors."""
    as_at = next((c for r in rows[:6] for c in r if isinstance(c, datetime)), None)
    found: dict[str, float] = {}
    for r in rows:
        label = site._clean(r[0] if r else "").lower()
        value = next((float(c) for c in r[1:] if isinstance(c, (int, float))), None)
        if value is None:
            continue
        for prefix, key in (("всего краткосрочный внешний долг", "TOTAL"), ("краткосрочный долг по первоначальному", "SHORT"),
                            ("долгосрочный долг, подлежащий", "LONG"), ("органы государственного управления", "GG"),
                            ("центральный банк", "CB"), ("банки", "BANKS"), ("другие сектора", "OTHER"),
                            ("прямые инвестиции", "FDI")):
            if label.startswith(prefix):
                found.setdefault(key, value)            # the first SHORT and LONG rows are the ones under the total
    parts = [("SHORT", "LONG"), ("GG", "CB", "BANKS", "OTHER", "FDI")]
    if as_at is None or "TOTAL" not in found or any(
            not set(p) <= set(found) or abs(sum(found[k] for k in p) - found["TOTAL"]) > 0.5 for p in parts):
        site._structural(f"date {as_at}, rows {found}: no date, or the parts do not add up to the total", "EXTERNAL_DEBT_DUE_WITHIN_YEAR")
    return {as_at.date().isoformat(): found["TOTAL"]}


def _due_within_year():
    rows, url = nbk._nbk_xlsx_rows("ED_MATURITY")
    return parse_due_within_year(rows), url


def _bop(key: str, code: str, as_at_next_quarter: bool = False):
    def read():
        rows, url = nbk._nbk_xlsx_rows(key)
        values = nbk.nbk_bop_by_code(rows, code)
        return ({_next_quarter(d): v for d, v in values.items()} if as_at_next_quarter else values), url
    return read


ROMAN = {"I": 1, "II": 4, "III": 7, "IV": 10}


def fdi_flows_by_line(rows: list[list], line: int) -> dict[str, float]:
    """{quarter's first day: USD million} of the row whose code (column B) starts with `line`, from a sheet whose header
    holds «I-05» … «II-26» (yearly columns, plain integers, are skipped)."""
    hdr = next((r for r in rows if sum(bool(re.fullmatch(r"\s*(I|II|III|IV)-\d\d\s*", str(c))) for c in r if c is not None) >= 4), None)
    row = next((r for r in rows if len(r) > 1 and r[1] is not None and str(r[1]).split("=")[0].strip() == str(line)), None)
    if hdr is None or row is None:
        return {}
    out = {}
    for h, v in zip(hdr, row):
        m = re.fullmatch(r"\s*(I|II|III|IV)-(\d\d)\s*", str(h)) if h is not None else None
        if m and isinstance(v, (int, float)):
            out[f"20{m.group(2)}-{ROMAN[m.group(1)]:02d}-01"] = float(v)
    return out


def _fdi(line: int):
    def read():
        rows, url = nbk._nbk_xlsx_rows("FDI_FLOWS")
        return fdi_flows_by_line(rows, line), url
    return read


# Statistics pages whose table comes from a «records» JSON (one dict per month, short field keys; only the year and month
# of reporting_date mean anything). Checked 2026-12-11 against the stored API series:
#   KASE_{USD,EUR,RUB,CNY}_VOLUME (form 35) -- «Итоги торгов на Казахстанской фондовой бирже (KASE)», v_e_t_p_<cur>, USD and
#       RUB in whole millions, EUR and CNY in whole thousands of the currency; 23 shared months equal to rounding.
#   GOV_SECURITIES_MEUKAM (form 309) -- «Структура валюты ГЦБ в обращении», meykam_volume, million KZT, stock at the end of
#       the month (stored as at the next month's first day); 202 shared months equal.
#   GOV_SECURITIES_SECONDARY_NBK_NOTES (form 16) -- «Вторичный рынок ценных бумаг», nsc_sheet_music, million KZT; 47 equal.
RECORDS_PAGES = {
    "KASE": "https://nationalbank.kz/ru/tradingresultskase/itogi-torgov-na-kazahstanskoy-fondovoy-birzhe-KASE-",
    "GS_STOCK": "https://nationalbank.kz/ru/structuresecurities/struktura-valyuty-gcb-v-obrashchenii",
    "GS_SECONDARY": "https://nationalbank.kz/ru/secondarygovernment/vtorichnyy-rynok-cennyh-bumag",
    "GS_PRIMARY": "https://nationalbank.kz/ru/primarygovernmentmarket/pervichnyy-rynok-cennyh-bumag",
}
_RECORDS: dict[str, list[dict]] = {}


def page_records(key: str) -> list[dict]:
    """The records of a statistics page, all years, downloaded and archived once per process."""
    if key not in _RECORDS:
        today = date.today()
        params = {"beginMount": 1, "beginYear": 1990, "endMount": 12, "endYear": today.year}
        resp = site._get(RECORDS_PAGES[key] + "/records", params)
        raw_store.save_raw_bytes("nbk", f"SITE_RECORDS_{key}", today, "json", resp.content)
        raw_store.write_download_manifest("nbk", f"SITE_RECORDS_{key}", today, {
            "downloaded_at": datetime.now().isoformat(), "source_url": RECORDS_PAGES[key] + "/records", "params": params,
            "read_by": "site fallback while data.nationalbank.kz does not answer"})
        data = json.loads(resp.text)
        if not isinstance(data, list) or not data or "reporting_date" not in data[0]:
            site._structural("the records are not a list of dicts with reporting_date", RECORDS_PAGES[key])
        _RECORDS[key] = data
    return _RECORDS[key]


def records_series(records: list[dict], field: str, scale: float = 1.0, as_at_next_month: bool = False) -> dict[str, float]:
    """{stored date: value} of one field: the month of reporting_date, or the next month's first day for a stock."""
    if records and field not in records[0]:
        site._structural(f"no field {field!r} in the records", field)
    out: dict[str, float] = {}
    for r in records:
        if r.get(field) in (None, ""):
            continue
        d = str(r["reporting_date"])[:7] + "-01"
        d = site.next_month_start(d) if as_at_next_month else d
        if d in out:
            site._structural(f"two records fall on {d}", field)
        out[d] = float(r[field]) * scale
    return out


def _rec(key: str, field: str, scale: float = 1.0, as_at_next_month: bool = False):
    def read():
        return records_series(page_records(key), field, scale, as_at_next_month), RECORDS_PAGES[key]
    return read


# OTC FX market (form 41) -- the current year's file «Внебиржевые операции, январь - <месяц> <год>» (xls) on NBK's page
# «Внебиржевые операции»: one sheet per month titled «Ежемесячные сведения по внебиржевым операциям за <месяц> <год>»,
# a block per currency («1. USD/KZT», in 2022 «1. USD») whose row «N.1. Межбанковские операции,всего» gives the volume
# bought (column B, million units of the currency) and the weighted rate of purchases (column D). Equal to the stored API
# series on 46 of 47 months 2022-12..2026-10 to 1e-6; February 2023 is rounded on the site (0.05 / 0.005).
OTC_PAGE = "https://nationalbank.kz/ru/news/vnebirzhevye-operacii-"
OTC_TITLE = "Внебиржевые операции, январь"
RU_MONTH_STEMS = (("январ", 1), ("феврал", 2), ("март", 3), ("апрел", 4), ("ма", 5), ("июн", 6), ("июл", 7), ("август", 8),
                  ("сентябр", 9), ("октябр", 10), ("ноябр", 11), ("декабр", 12))


def parse_otc_sheet(grid: list[list]) -> dict[tuple[str, str], float]:
    """{(VOL|RATE, currency): value} of one monthly sheet, keyed with the month: {(month, 'VOL.USD'): ...}."""
    title = site._clean(grid[0][0] if grid and grid[0] else "").lower()
    m = re.search(r"за\s+([а-я]+)\s+(\d{4})", title)
    if not m:
        return {}
    month = next((n for stem, n in sorted(RU_MONTH_STEMS, key=lambda x: -len(x[0])) if m.group(1).startswith(stem)), None)
    if month is None:
        return {}
    d = f"{m.group(2)}-{month:02d}-01"
    out, cur = {}, None
    for row in grid[1:]:
        label = site._clean(row[0] if row else "")
        head = re.fullmatch(r"\d\.\s*([A-Z]{3})(?:/KZT)?", label)
        if head:
            cur = head.group(1)
            continue
        if cur and re.match(r"\d\.1\.\s*Межбанковские операции,\s*всего", label):
            vol, rate = (row[1] if len(row) > 1 else None), (row[3] if len(row) > 3 else None)
            if isinstance(vol, (int, float)) and isinstance(rate, (int, float)):
                out[(d, f"VOL.{cur}")], out[(d, f"RATE.{cur}")] = float(vol), float(rate)
            cur = None
    return out


def otc_values() -> tuple[dict[tuple[str, str], float], str]:
    content, url = site._site_file(OTC_PAGE, OTC_TITLE, "OTC_SITE_FILE", exact=False)
    out: dict[tuple[str, str], float] = {}
    for grid in site._grids(content).values():
        out.update(parse_otc_sheet(grid))
    if not out:
        site._structural("no monthly sheet with the interbank rows", url)
    return out, url


def _otc(item: str):
    def read():
        values, url = otc_values()
        return {d: v for (d, k), v in values.items() if k == item}, url
    return read


# National Fund operations (form 470) -- the HTML tables of NBK's page «Операции Национального фонда и финансовые
# инструменты казахстанских эмитентов» (the current year): table 1 «Период | Трансферт из Национального фонда | Другие
# операции | Объем продажи (млн долл. США | млрд тенге)», table 2 «Остаток на тенговом счете | Долговые инструменты (по
# номинальной | по справедливой) | Долевые инструменты (по цене покупки | по справедливой)», billion tenge; a blank cell is
# a zero, footnote stars are dropped. From January 2026 the API dated each month by itself (before, by the next month's
# first day), and the current year's page is dated the same way: equal on all 10 months 2026-01..2026-10.
NF_PAGE = "https://nationalbank.kz/ru/news/operations-NF"
NF_TABLE_KEYS = (("TRANSFERS", "OTHER_OPS", "FX_SALES_USD", "FX_SALES_KZT"),
                 ("KZT_ACCOUNT", "DEBT_FACE", "DEBT_FAIR", "EQUITY_COST", "EQUITY_FAIR"))
RU_MONTHS_NOMINATIVE = {"январь": 1, "февраль": 2, "март": 3, "апрель": 4, "май": 5, "июнь": 6, "июль": 7, "август": 8,
                        "сентябрь": 9, "октябрь": 10, "ноябрь": 11, "декабрь": 12}


def parse_nf_page(page_html: str) -> dict[tuple[str, str], float]:
    import html as html_lib
    tables = re.findall(r"<table.*?</table>", page_html, flags=re.S)
    if len(tables) < 2:
        site._structural(f"{len(tables)} tables on the page, two expected", NF_PAGE)
    out: dict[tuple[str, str], float] = {}
    for keys, table in zip(NF_TABLE_KEYS, tables[:2]):
        for row in re.findall(r"<tr.*?</tr>", table, flags=re.S):
            cells = [" ".join(html_lib.unescape(re.sub(r"<[^>]+>", " ", c)).split())
                     for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, flags=re.S)]
            m = re.fullmatch(r"([А-Яа-я]+)\s+(\d{4})", cells[0]) if cells else None
            if not m or m.group(1).lower() not in RU_MONTHS_NOMINATIVE:
                continue
            d = f"{m.group(2)}-{RU_MONTHS_NOMINATIVE[m.group(1).lower()]:02d}-01"
            for key, cell in zip(keys, cells[1:]):
                text = cell.rstrip("*").replace(" ", "").replace("\xa0", "").replace(",", ".")
                out[(d, key)] = 0.0 if text in ("", "-", "–") else float(text)
    if not any(k == "TRANSFERS" for _, k in out):
        site._structural("no month rows with the transfer", NF_PAGE)
    return out


def nf_values() -> tuple[dict[tuple[str, str], float], str]:
    key = "NF_PAGE"
    if key not in _RECORDS:
        today = date.today()
        resp = site._get(NF_PAGE)
        raw_store.save_raw_bytes("nbk", "SITE_NF_OPERATIONS", today, "html", resp.content)
        raw_store.write_download_manifest("nbk", "SITE_NF_OPERATIONS", today, {
            "downloaded_at": datetime.now().isoformat(), "source_url": NF_PAGE,
            "read_by": "site fallback while data.nationalbank.kz does not answer"})
        _RECORDS[key] = parse_nf_page(resp.text)
    return _RECORDS[key], NF_PAGE


def _nf_transfers():
    values, url = nf_values()
    return {d: v for (d, k), v in values.items() if k == "TRANSFERS"}, url


# Pension system -- NBK's page «Финансовые показатели» of the pension system (current year), two workbooks:
#   «Сведения по пенсионным накоплениям и количеству пенсионных счетов вкладчиков_<год>», first sheet: rows «на 01.MM.YYYY г.»,
#       columns numbered 1..31 on one row; 6..19 the year-to-date flows (PENSION_FUND_FLOWS_YTD), 20 the savings at the end
#       of the period (PENSION_FUND_ASSETS); thousand KZT. Dated as the row, as stored: 46 shared dates, all 15 equal.
#   «Сведения о пенсионных выплатах_<год>», one sheet per date «по состоянию на 01.MM.YYYY»: row code 100 «Выплаты пенсионных
#       накоплений», column «сумма» of the current year to date (thousand KZT); stored under the month before (33 equal).
PENSION_PAGE = "https://nationalbank.kz/ru/news/pension-system-performance"
PENSION_SAVINGS_TITLE = "Сведения по пенсионным накоплениям и количеству пенсионных счетов вкладчиков"
PENSION_PAYMENTS_TITLE = "Сведения о пенсионных выплатах"
PENSION_COLUMNS = {6: "IN.CONTRIB.OPV", 7: "IN.CONTRIB.DPV", 8: "IN.CONTRIB.OPPV", 9: "IN.PENALTIES.LATE_OPV",
                   10: "IN.PENALTIES.LATE_OPPV", 11: "IN.PENALTIES.LATE_SAVINGS", 12: "IN.PENALTIES.MGMT", 13: "IN.INV_INCOME.ALL",
                   14: "IN.OTHER.ALL", 15: "OUT.PAYMENTS.ALL", 16: "OUT.PAYMENTS.TO_INSURERS", 17: "OUT.FEE.FROM_ASSETS",
                   18: "OUT.FEE.FROM_INCOME", 19: "OUT.OTHER_EXP.ALL", 20: "ASSETS"}


def _number(v) -> float | None:
    if isinstance(v, (int, float)):
        return float(v)
    text = str(v or "").replace(" ", "").replace("\xa0", "").replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def parse_pension_savings(grid: list[list]) -> dict[tuple[str, str], float]:
    """{(date, item): million KZT} of the first sheet of the savings workbook; item ASSETS or a flow code."""
    numbered = next((i for i, r in enumerate(grid) if len(r) > 1 and _number(r[0]) == 1 and _number(r[1]) == 2), None)
    if numbered is None:
        site._structural("no row of column numbers 1, 2, …", PENSION_SAVINGS_TITLE)
    columns = {int(_number(c)): j for j, c in enumerate(grid[numbered]) if _number(c) is not None}
    if not set(PENSION_COLUMNS) <= set(columns):
        site._structural(f"columns {sorted(set(PENSION_COLUMNS) - set(columns))} not numbered", PENSION_SAVINGS_TITLE)
    out: dict[tuple[str, str], float] = {}
    for row in grid[numbered + 1:]:
        m = re.match(r"на\s*(\d\d)\.(\d\d)\.(\d{4})", site._clean(row[0] if row else ""))
        if not m:
            continue
        d = f"{m.group(3)}-{m.group(2)}-01"
        for n, item in PENSION_COLUMNS.items():
            v = _number(row[columns[n]]) if columns[n] < len(row) else None
            if v is not None:
                out[(d, item)] = v / 1000
    return out


def parse_pension_payments(grids: dict[str, list[list]]) -> dict[str, float]:
    """{covered month: million KZT} -- the sheet dated 01.MM.YYYY holds the year to date through the month before."""
    out: dict[str, float] = {}
    for name, grid in grids.items():
        m = re.fullmatch(r"\s*(\d\d)\.(\d\d)\.(\d{4})\s*", name)
        row = next((r for r in grid if r and site._clean(r[0]) == "100"), None)
        if not m or row is None or len(row) < 5 or _number(row[4]) is None:
            continue
        covered = periods.shift_back_one_period(f"{m.group(3)}-{m.group(2)}-01", "monthly")
        out[covered] = _number(row[4]) / 1000
    if not out:
        site._structural("no dated sheet with row 100", PENSION_PAYMENTS_TITLE)
    return out


def pension_savings() -> tuple[dict[tuple[str, str], float], str]:
    content, url = site._site_file(PENSION_PAGE, PENSION_SAVINGS_TITLE, "PENSION_SAVINGS_SITE_FILE", exact=False)
    grids = site._grids(content)
    return parse_pension_savings(next(iter(grids.values()))), url


def _pension_assets():
    values, url = pension_savings()
    return {d: v for (d, k), v in values.items() if k == "ASSETS"}, url


def _pension_payments():
    content, url = site._site_file(PENSION_PAGE, PENSION_PAYMENTS_TITLE, "PENSION_PAYMENTS_SITE_FILE", exact=False)
    return parse_pension_payments(site._grids(content)), url


# Payments and remittances -- sheet «4.1» «Основные показатели платежной системы» of the tables of NBK's Statistical
# Bulletin («№10, 2026 (Таблицы)», the newest issue with a «(Таблицы)» workbook), monthly columns «MM.YY». Counts in thousand
# transactions, values in million KZT (payments stored in billion). Equal to the stored API series on 33 shared months
# 2024-01..2026-09 to 0.05 for the remittances; the payment rows differ on 2024-10..12, 2025-01 and 2026-05 (the site
# shows a revision; a revision of the latest 12 stored dates is taken from the site, an older one stops the series).
# Added 2026-12-29 (the API down again since 2026-12-26), each compared with the stored API series on every shared month
# 2024-01 / 2024-08 … 2026-09: cashless payments and cash withdrawals by card, from the block «Платежные карточки***»
# (count: 26 shared months, cash withdrawals equal on all, cashless differ on the revised 2024-10..12 only; value, million
# in the sheet and billion in the series: equal but for 2024-10..12 and the API's rounding of 2026-05 to 0.1);
# REMITTANCES_RECEIVED «Объем полученных переводов» (33 shared months, one differs: 2026-08, 12 152.07 in the API and
# 12 150.30 on the site -- left as the API has it). For the latest month the card block and the instruments block of the
# same sheet can disagree (2026-10: 1 318.7 mln card payments in the block read here, 1 326.1 mln on the line «Платежные
# карточки» that PAYMENT_CARDS_COUNT reads), so cashless + cash need not add up to PAYMENT_CARDS_* until the API answers.
BULLETIN_PAGE = "https://nationalbank.kz/ru/news/statisticheskiy-byulleten"
BULLETIN_ROWS = {   # indicator -> (label prefix of the block's head or None, label prefix of the row, nth match after it, divisor)
    "PAYMENTS_TOTAL_COUNT": ("платежные инструменты на территории казахстана", "количество платежей - всего", 1, 1.0),
    "PAYMENT_CARDS_COUNT": ("количество платежей - всего", "платежные карточки", 1, 1.0),
    "PAYMENTS_TOTAL_VALUE": ("платежные инструменты на территории казахстана", "объем платежей, всего", 1, 1000.0),
    "PAYMENT_CARDS_VALUE": ("объем платежей, всего", "платежные карточки", 1, 1000.0),
    "REMITTANCES_SENT_COUNT": (None, "количество отправленных переводов", 1, 1.0),
    "REMITTANCES_RECEIVED_COUNT": (None, "количество полученных переводов", 1, 1.0),
    "REMITTANCES_SENT": (None, "объем отправленных переводов", 1, 1.0),
    "REMITTANCES_RECEIVED": (None, "объем полученных переводов", 1, 1.0),
    # the block «Платежные карточки***»: its first «безналичные платежи …» / «по выдаче наличности:» rows are the counts,
    # the ones after «Объем платежей, всего, млн.теңге» the values
    "CASHLESS_PAYMENTS_COUNT": ("платежные карточки***", "безналичные платежи и переводы денег", 1, 1.0),
    "CASH_WITHDRAWALS_COUNT": ("платежные карточки***", "по выдаче наличности:", 1, 1.0),
    "CASHLESS_PAYMENTS_VALUE": ("платежные карточки***", "безналичные платежи и переводы денег", 3, 1000.0),
    "CASH_WITHDRAWALS_VALUE": ("платежные карточки***", "по выдаче наличности:", 2, 1000.0),
}


def bulletin_link(page_html: str) -> str:
    links = []
    for href, text in re.findall(r'<a[^>]+href="(/file/download/\d+)"[^>]*>(.*?)</a>', page_html, flags=re.S):
        m = re.fullmatch(r"№\s*(\d+),\s*(\d{4})\s*\(Таблицы\)", site._clean(text))
        if m:
            links.append(((int(m.group(2)), int(m.group(1))), "https://nationalbank.kz" + href))
    if not links:
        site._structural("no «№N, YYYY (Таблицы)» workbook on the page", BULLETIN_PAGE)
    return max(links)[1]


def parse_bulletin_payments(grid: list[list]) -> dict[str, dict[str, float]]:
    header = next((r for r in grid[:12] if sum(bool(re.fullmatch(r"\d\d\.\d\d", site._clean(c))) for c in r) >= 6), None)
    if header is None:
        site._structural("no header row of «MM.YY» months", "sheet 4.1")
    cols = {j: f"20{site._clean(c)[3:5]}-{site._clean(c)[:2]}-01" for j, c in enumerate(header)
            if re.fullmatch(r"\d\d\.\d\d", site._clean(c))}
    labels = [site._clean(r[0] if r else "").lower() for r in grid]
    out: dict[str, dict[str, float]] = {}
    for ind, (after, prefix, nth, divisor) in BULLETIN_ROWS.items():
        start = 0
        if after:
            start = next((i for i, lab in enumerate(labels) if lab.startswith(after)), None)
            if start is None:
                site._structural(f"no row «{after}»", "sheet 4.1")
            start += 0 if after == "платежные инструменты на территории казахстана" else 1
        hits = [i for i in range(start, len(labels)) if labels[i].startswith(prefix)]
        if len(hits) < nth:
            site._structural(f"no row «{prefix}» for {ind}", "sheet 4.1")
        row = grid[hits[nth - 1]]
        out[ind] = {d: float(row[j]) / divisor for j, d in cols.items() if j < len(row) and isinstance(row[j], (int, float))}
    return out


def bulletin_payments() -> tuple[dict[str, dict[str, float]], str]:
    key = "BULLETIN_PAYMENTS"
    if key not in _RECORDS:
        url = bulletin_link(site._get(BULLETIN_PAGE).text)
        content = site._get(url).content
        today = date.today()
        raw_store.save_raw_bytes("nbk", "SITE_STATISTICAL_BULLETIN_TABLES", today, "xlsx", content)
        raw_store.write_download_manifest("nbk", "SITE_STATISTICAL_BULLETIN_TABLES", today, {
            "downloaded_at": datetime.now().isoformat(), "source_url": url, "page": BULLETIN_PAGE,
            "read_by": "site fallback while data.nationalbank.kz does not answer"})
        grids = site._grids(content)
        if "4.1" not in grids:
            site._structural(f"no sheet «4.1»; sheets {list(grids)[:20]}", url)
        _RECORDS[key] = (parse_bulletin_payments(grids["4.1"]), url)
    return _RECORDS[key]


def _bulletin(ind: str):
    def read():
        values, url = bulletin_payments()
        return values[ind], url
    return read


# Other financial organisations' survey (form 26) -- the quarterly records behind NBK's page «Обзор других финансовых
# организаций», already read by fetchers/nbk_records.py (dataset OFC_SURVEY_HISTORY): stocks as at the first day after the
# quarter, million KZT. Equal on all 16 shared quarters 2023-01..2026-10 within 1 mln.
OFC_KEYS = {"OFC_NET_FOREIGN_ASSETS": "n_e_a", "OFC_CLAIMS_ON_NONRESIDENTS": "n_e_a_r_nr",
            "OFC_LIABILITIES_TO_NONRESIDENTS": "o_tr", "OFC_CLAIMS_ON_BANKING_SYSTEM": "r_b_s"}


def survey_series(code: str, key: str) -> tuple[dict[str, float], str]:
    from fetchers import nbk_records
    frame = nbk_records.survey_frame(code, nbk_records.download_records(code))
    return {d: row[key] for d, row in frame.items() if key in row}, nbk_records.SURVEYS[code].records_url


def _ofc(key: str):
    return lambda: survey_series("OFC", key)


# Enterprise monitoring survey -- NBK's PDFs (fetchers/nbk_survey_pdf.py). Tolerance: half the printed decimal, a little more
# for the export / import shares (three editions of 26 are truncated, not rounded).
SURVEY_TOLERANCE = {"DEMAND_DIFFUSION_INDEX": 0.051, "DEMAND_EXPECTATIONS_DIFFUSION_INDEX": 0.051, "ENTERPRISE_DEBT_BURDEN": 0.051,
                    "EXPORTERS_SHARE": 0.1, "IMPORTERS_SHARE": 0.1, "LOAN_RATE_ACCEPTABLE_FX": 0.051}


def _survey(ind: str):
    def read():
        from fetchers import nbk_survey_pdf
        values, url = nbk_survey_pdf.quarterly_values()
        return values.get(ind, {}), url
    return read


def _bai():
    from fetchers import nbk_survey_pdf
    return nbk_survey_pdf.monthly_values()


# indicator id -> lines of the sheet «1. стандартное представление» that add up to it
ED_SUMS = {"EXTERNAL_DEBT_GENERAL_GOVERNMENT": (4,), "EXTERNAL_DEBT_CENTRAL_BANK": (18,), "EXTERNAL_DEBT_BANKS": (32,),
           "EXTERNAL_DEBT_OTHER_SECTORS": (45,), "EXTERNAL_DEBT_EX_INTERCOMPANY": (1, -65),
           "EXTERNAL_DEBT_STATE_CONTROLLED_GUARANTEED": (69,), "EXTERNAL_DEBT_GOV_GUARANTEED": (4, 18, 69),
           "EXTERNAL_DEBT_SDR": (12, 26), "EXTERNAL_DEBT_CURRENCY_DEPOSITS": (6, 13, 20, 27, 34, 40, 48, 54)}
PSDS_LINES = {"EXTERNAL_DEBT_PUBLIC_SECTOR": 1, "EXTERNAL_DEBT_STATE_CONTROLLED": 10, "EXTERNAL_DEBT_PRIVATE_SECTOR": 23}
# Sources that carry one date and check themselves: a new date may be added with no date shared with the store.
SELF_CHECKED = {"EXTERNAL_DEBT_DUE_WITHIN_YEAR"}
USD = 0.01
RATIO = 1e-4

# indicator id -> (reader returning ({stored date: value}, url), tolerance, what)
SOURCES: dict[str, tuple] = {
    "EXTERNAL_DEBT": (_line("ED", 1), USD, "NBK's file «Внешний долг Республики Казахстан на …», line 1"),
    "EXTERNAL_DEBT_SHORT_TERM": (_line("ED", 2), USD, "NBK's file «Внешний долг Республики Казахстан на …», line 2"),
    "EXTERNAL_DEBT_LONG_TERM": (_line("ED", 3), USD, "NBK's file «Внешний долг Республики Казахстан на …», line 3"),
    "EXTERNAL_DEBT_GOV_LOANS_LT": (_line("ED", 15), USD, "NBK's file «Внешний долг Республики Казахстан на …», line 15"),
    "EXTERNAL_DEBT_BANKS_SECURITIES_LT": (_line("ED", 41), USD, "NBK's file «Внешний долг Республики Казахстан на …», line 41"),
    "EXTERNAL_DEBT_BANKS_LOANS_LT": (_line("ED", 42), USD, "NBK's file «Внешний долг Республики Казахстан на …», line 42"),
    "EXTERNAL_DEBT_OTHER_SECURITIES_LT": (_line("ED", 55), USD, "NBK's file «Внешний долг Республики Казахстан на …», line 55"),
    **{ind: (_lines("ED", lines), USD,
             "NBK's file «Внешний долг Республики Казахстан на …», sheet «1. стандартное представление», "
             + ("line " if len(lines) == 1 else "sum of lines ") + ", ".join(map(str, lines)))
       for ind, lines in ED_SUMS.items()},
    **{ind: (_line("PSDS", line), USD,
             f"NBK's file «Внешний долг государственного сектора в расширенном определении», code {line}")
       for ind, line in PSDS_LINES.items()},
    "EXTERNAL_DEBT_DUE_WITHIN_YEAR": (_due_within_year, USD,
                                      "NBK's file «Внешний долг по срокам, оставшимся до погашения», sheet «2. КВД» (one date)"),
    "PRIVATE_EXTERNAL_DEBT_BANKS_OTHER_LT": (_line("PSDS", 28), USD,
                                             "NBK's file «Внешний долг государственного сектора в расширенном определении», code 28"),
    "PRIVATE_EXTERNAL_DEBT_INTERCOMPANY": (_line("PSDS", 29), USD,
                                           "NBK's file «Внешний долг государственного сектора в расширенном определении», code 29"),
    "IIP_NET": (_line("IIP", 1), USD, "NBK's file «Международная инвестиционная позиция …», line 1"),
    "IIP_ASSETS": (_line("IIP", 2), USD, "NBK's file «Международная инвестиционная позиция …», line 2"),
    "IIP_LIABILITIES": (_line("IIP", 141), USD, "NBK's file «Международная инвестиционная позиция …», line 141"),
    "CURRENT_ACCOUNT_BALANCE": (_bop("BOP", "BCA_BP6_USD"), USD, "NBK's balance-of-payments file, code BCA_BP6_USD"),
    "BOP_GOODS_BALANCE": (_bop("BOP", "BG_BP6_USD"), USD, "NBK's balance-of-payments file, code BG_BP6_USD"),
    "BOP_SERVICES_BALANCE": (_bop("BOP", "BS_BP6_USD"), USD, "NBK's balance-of-payments file, code BS_BP6_USD"),
    "BOP_PRIMARY_INCOME": (_bop("BOP", "BIP_BP6_USD"), USD, "NBK's balance-of-payments file, code BIP_BP6_USD"),
    "BOP_SECONDARY_INCOME": (_bop("BOP", "BIS_BP6_USD"), USD, "NBK's balance-of-payments file, code BIS_BP6_USD"),
    "FINANCIAL_ACCOUNT_BALANCE": (_bop("BOP", "BFA2_BP6_USD"), USD, "NBK's balance-of-payments file, code BFA2_BP6_USD"),
    "RESERVES_AND_NATIONAL_FUND": (_bop("BOP_PARAMS", "BFRAE_BFNFE_BP6_USD", True), USD,
                                   "NBK's balance-of-payments file, sheet «4. Параметры ПБ», code BFRAE_BFNFE_BP6_USD"),
    "RESERVES_AND_NF_IMPORT_COVER": (_bop("BOP_PARAMS", "BFRAE_BFNFE_BMG_BMS_M_BP6_USD", True), RATIO,
                                     "NBK's balance-of-payments file, sheet «4. Параметры ПБ», code BFRAE_BFNFE_BMG_BMS_M_BP6_USD"),
    "RESERVES_IMPORT_COVER": (_bop("BOP_PARAMS", "BFRAE_BMG_BMS_M_BP6_USD", True), RATIO,
                              "NBK's balance-of-payments file, sheet «4. Параметры ПБ», code BFRAE_BMG_BMS_M_BP6_USD"),
    "RESERVES_AND_NF_GDP_SHARE": (_bop("BOP_PARAMS", "BFRAE_BFNFE_BP6_GDP_USD"), RATIO,
                                  "NBK's balance-of-payments file, sheet «4. Параметры ПБ», code BFRAE_BFNFE_BP6_GDP_USD"),
    "NATIONAL_FUND_GDP_SHARE": (_bop("BOP_PARAMS", "BFNFE_BP6_GDP_USD"), RATIO,
                                "NBK's balance-of-payments file, sheet «4. Параметры ПБ», code BFNFE_BP6_GDP_USD"),
    "RESERVE_ASSETS_GDP_SHARE": (_bop("BOP_PARAMS", "BFRAE_BP6_GDP_USD"), RATIO,
                                 "NBK's balance-of-payments file, sheet «4. Параметры ПБ», code BFRAE_BP6_GDP_USD"),
    "BOP_OVERALL_BALANCE_GDP_SHARE": (_bop("BOP_PARAMS", "BFRAOB_BP6_GDP_USD"), RATIO,
                                      "NBK's balance-of-payments file, sheet «4. Параметры ПБ», code BFRAOB_BP6_GDP_USD"),
    "FDI_NET_INFLOW": (_fdi(20), USD, "NBK's file «Прямые инвестиции по направлению вложения …», sheet «2.ПИ потоки за период», line 20"),
    "KASE_USD_VOLUME": (_rec("KASE", "v_e_t_p_usd", 1e6), 0.5e6, "the records of NBK's page «Итоги торгов на KASE» (whole millions)"),
    "KASE_RUB_VOLUME": (_rec("KASE", "v_e_t_p_rub", 1e6), 0.5e6, "the records of NBK's page «Итоги торгов на KASE» (whole millions)"),
    "KASE_EUR_VOLUME": (_rec("KASE", "v_e_t_p_eur", 1e3), 500.0, "the records of NBK's page «Итоги торгов на KASE» (whole thousands)"),
    "KASE_CNY_VOLUME": (_rec("KASE", "v_e_t_p_cny", 1e3), 500.0, "the records of NBK's page «Итоги торгов на KASE» (whole thousands)"),
    "GOV_SECURITIES_MEUKAM": (_rec("GS_STOCK", "meykam_volume", 1.0, True), 0.5,
                              "the records of NBK's page «Структура валюты ГЦБ в обращении» (whole millions)"),
    "GOV_SECURITIES_SECONDARY_NBK_NOTES": (_rec("GS_SECONDARY", "nsc_sheet_music"), 0.5,
                                           "the records of NBK's page «Вторичный рынок ценных бумаг» (whole millions)"),
    **{f"FX_OTC_VOLUME_{c}": (_otc(f"VOL.{c}"), 0.05, "NBK's file «Внебиржевые операции, январь - …», interbank purchases")
       for c in ("USD", "EUR", "RUB")},
    **{f"EXCHANGE_RATE_{c}_OTC": (_otc(f"RATE.{c}"), 0.005, "NBK's file «Внебиржевые операции, январь - …», interbank purchases")
       for c in ("USD", "EUR", "RUB")},
    "NATIONAL_FUND_TRANSFERS": (_nf_transfers, 0.5, "the table of NBK's page «Операции Национального фонда …» (current year)"),
    "PENSION_FUND_ASSETS": (_pension_assets, 0.001, f"NBK's file «{PENSION_SAVINGS_TITLE}_<год>», column 20"),
    "PENSION_PAYMENTS": (_pension_payments, 0.001, f"NBK's file «{PENSION_PAYMENTS_TITLE}_<год>», row 100"),
    **{ind: (_bulletin(ind), 0.06, "sheet «4.1» of the tables of NBK's Statistical Bulletin") for ind in BULLETIN_ROWS},
    **{ind: (_ofc(key), 1.0, "the records of NBK's page «Обзор других финансовых организаций»") for ind, key in OFC_KEYS.items()},
    **{ind: (_survey(ind), tol, "NBK's PDF «Конъюнктурный обзор. Результаты опросов предприятий по экономике» (latest editions, "
             "one decimal)") for ind, tol in SURVEY_TOLERANCE.items()},
    "BUSINESS_ACTIVITY_INDEX": (_bai, 0.051, "NBK's monthly PDF «Индекс деловой активности» (latest editions, one decimal)"),
}


# Dates on which a site source was found to differ from the stored API series when the fallback was built (2026-12-11):
# left out of the check and never overwritten. Payments: the Statistical Bulletin shows revised figures for these months.
KNOWN_DIFFERENCES = {
    "PAYMENTS_TOTAL_COUNT": {"2025-01-01", "2026-05-01"}, "PAYMENTS_TOTAL_VALUE": {"2025-01-01", "2026-05-01"},
    "PAYMENT_CARDS_COUNT": {"2024-10-01", "2024-11-01", "2024-12-01"},
    "PAYMENT_CARDS_VALUE": {"2024-10-01", "2024-11-01", "2024-12-01"},
    "CASHLESS_PAYMENTS_COUNT": {"2024-10-01", "2024-11-01", "2024-12-01"},
    "CASHLESS_PAYMENTS_VALUE": {"2024-10-01", "2024-11-01", "2024-12-01"},
    "REMITTANCES_RECEIVED": {"2026-08-01"},
}


# Sources that are first releases, rounded to one decimal (the survey PDFs): they never revise a stored API figure, and two
# shared dates are enough (an edition gives one date of most series).
FIRST_RELEASE = {"DEMAND_DIFFUSION_INDEX", "DEMAND_EXPECTATIONS_DIFFUSION_INDEX", "ENTERPRISE_DEBT_BURDEN", "EXPORTERS_SHARE",
                 "IMPORTERS_SHARE", "LOAN_RATE_ACCEPTABLE_FX", "BUSINESS_ACTIVITY_INDEX"}


# Months NBK's open-data API never returned inside its payment-instrument form (formId=419): 2025-09 … 2026-03, absent from
# every archived answer of 2026-08-31 … 2026-11-06 while the months on both sides are there. NBK did publish them, on sheet
# «4.1» of the Statistical Bulletin (found 2027-01-02). These series take the months they lack between their first and
# last date from the bulletin, whether the run reads the API (fill_api_gaps) or the site (merge_release).
GAP_SERIES = {f"{name}_{kind}" for name in ("PAYMENTS_TOTAL", "PAYMENT_CARDS", "CASHLESS_PAYMENTS", "CASH_WITHDRAWALS")
              for kind in ("COUNT", "VALUE")}


def _inner_gaps(indicator_id: str, stored: dict[str, float], other: dict[str, float]) -> list[str]:
    """Dates of `other` that `stored` lacks between its first and last date; GAP_SERIES only."""
    return sorted(d for d in other if d not in stored and min(stored) < d < max(stored)) if indicator_id in GAP_SERIES else []


def fill_api_gaps(indicator_id: str, records: list[dict], manifest: dict) -> tuple[list[dict], dict]:
    """The API's answer with the months it lacks inside GAP_SERIES: from the bulletin while it agrees with the API
    (merge_release's check), otherwise as already stored. The API's own figures are never replaced."""
    if indicator_id not in GAP_SERIES:
        return records, manifest
    own = {r["date"]: float(r["value"]) for r in records}
    months = (int(max(own)[:4]) - int(min(own)[:4])) * 12 + int(max(own)[5:7]) - int(min(own)[5:7]) + 1
    if len(own) == months:
        return records, manifest
    kept = nbk._load_processed_series(indicator_id)
    fill = {d: kept[d] for d in _inner_gaps(indicator_id, own, kept)}
    source, tolerance, what = SOURCES[indicator_id]
    url = "the stored series"
    try:
        values, url = source()
        merge_release(indicator_id, own, values, tolerance)
        fill.update({d: values[d] for d in _inner_gaps(indicator_id, own, values)})
    except Exception as exc:  # noqa: BLE001 -- a supplement: the API's answer stands, with the months already stored
        print(f"::warning title=Payment months not re-read::{indicator_id}: {type(exc).__name__}: {exc}", file=sys.stderr)
    if not fill:
        return records, manifest
    note = (f"{manifest.get('note', '')} Months the API does not return ({', '.join(d[:7] for d in sorted(fill))}) are from {what} "
            f"({url}).").strip()
    return [{"date": d, "value": v} for d, v in sorted({**own, **fill}.items())], {**manifest, "note": note}


def merge_release(indicator_id: str, stored: dict[str, float], site: dict[str, float], tolerance: float) -> tuple[dict[str, float], list[str], list[str]]:
    """(merged series, dates added, dates revised). A new release may revise the latest REVISABLE stored dates (NBK's
    regular revisions of the last quarters); every earlier shared date must be equal within `tolerance`, or the series
    stops: a disagreement deep in the history means a wrong row, not a revision. A FIRST_RELEASE source revises nothing:
    every shared date must agree. A SELF_CHECKED source carries one date and may share none."""
    if not stored or not site:
        raise validation.StructuralChangeError(f"nbk/{indicator_id} (site fallback): {'no stored series' if not stored else 'nothing read from the site'}")
    first_release = indicator_id in FIRST_RELEASE
    recent = set() if first_release else set(sorted(stored)[-REVISABLE:])
    known = KNOWN_DIFFERENCES.get(indicator_id, set())
    shared = sorted((set(stored) & set(site)) - known)
    old_differ = [(d, stored[d], site[d]) for d in shared if d not in recent and abs(stored[d] - site[d]) > tolerance]
    if len(shared) < (0 if indicator_id in SELF_CHECKED else 2 if first_release else 4) or old_differ:
        raise validation.StructuralChangeError("\n".join([
            f"STRUCTURAL CHANGE DETECTED in nbk/{indicator_id} (site fallback)",
            f"WHAT CHANGED: {len(shared)} shared dates; {len(old_differ)} of those before the latest {REVISABLE} differ"
            + (f", first {old_differ[0]}" if old_differ else ""),
            "EXPECTED: the site equal to the stored API series on every date but the latest revisable ones",
            "ACTION REQUIRED: check the row read from the NBK file before trusting it"]))
    revised = [d for d in shared if d in recent and abs(stored[d] - site[d]) > tolerance]
    added = _inner_gaps(indicator_id, stored, site) + sorted(d for d in site if d > max(stored))
    merged = {**stored, **{d: site[d] for d in revised + added}}
    return merged, added, revised


def ended(meta: dict) -> bool:
    """A series NBK stopped publishing (lifecycle superseded…): the API has nothing new for it."""
    return str(meta.get("lifecycle") or "").startswith("superseded")


def kept(indicator_id: str, exc: Exception, meta: dict) -> tuple[list[dict], dict]:
    """The stored series of an ENDED indicator while the API does not answer. CAPITAL_ADEQUACY_RATIO, NPL_RATIO, BANK_ROA,
    BANK_ROE and LOANS_TO_ECONOMY stopped in 2024 (their successors are named in config/indicators.yaml); with the API
    down each was listed as a failed update in every run, five lines of noise for series that cannot change."""
    stored = nbk._load_processed_series(indicator_id)
    if not stored:
        raise exc
    frequency = meta.get("frequency", "quarterly")
    if meta.get("date_basis") == periods.NEXT_PERIOD_START:        # back to the API's dating; update_nbk shifts it again
        stored = {periods.shift_forward_one_period(d, frequency): v for d, v in stored.items()}
    return [{"date": d, "value": v} for d, v in sorted(stored.items())], {
        "frequency": frequency, "source_url": "https://data.nationalbank.kz", "dataset_id": "stored series (ended at the source)",
        "note": f"The API did not answer ({type(exc).__name__}); the series ended at the source ({meta.get('lifecycle')}"
                + (f", see {meta['superseded_by']}" if meta.get("superseded_by") else "") + "), the stored series is kept as it is."}


def has_fallback(indicator_id: str) -> bool:
    return indicator_id in SOURCES


def fallback(indicator_id: str, exc: Exception, meta: dict) -> tuple[list[dict], dict]:
    reader, tolerance, what = SOURCES[indicator_id]
    site, url = reader()
    stored = nbk._load_processed_series(indicator_id)
    merged, added, revised = merge_release(indicator_id, stored, site, tolerance)
    frequency = meta.get("frequency", "quarterly")
    if meta.get("date_basis") == periods.NEXT_PERIOD_START:        # back to the API's dating; update_nbk shifts it again
        merged = {periods.shift_forward_one_period(d, frequency): v for d, v in merged.items()}
    note = (f"The API did not answer ({type(exc).__name__}): the stored API series is kept; "
            f"added {', '.join(added) or 'no date'}"
            + (f", revised {', '.join(revised)}" if revised else "")
            + f" from {what} (equal to the API on every earlier shared date, checked in this run); "
              "the API's figures replace them when it answers again.")
    return [{"date": d, "value": v} for d, v in sorted(merged.items())], {
        "frequency": frequency, "source_url": url, "dataset_id": "site fallback (nbk xlsx)", "note": note}

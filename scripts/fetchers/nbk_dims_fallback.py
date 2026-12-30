"""Site fallbacks for NBK item-level datasets (config/dims.yaml) while the open-data API does not answer (added 2026-12-11).

update_dims calls `fallback(ds, exc)` when an nbk dataset's fetcher fails because data.nationalbank.kz did not answer
(nbk._api_down). A dataset with an entry in SOURCES is then read from NBK's main site: the stored series is kept, the
site's figures are checked against it on every shared (date, region, item) and only the dates after the last stored one
are added, with the item names already stored. A dataset without an entry fails as before.

Sources (checked against the stored API datasets on 2026-12-11):
  LOAN_RATES_BY_MATURITY (form 486) -- file «Ставки вознаграждения по кредитам, выданным БВУ», sheet «Ставки
      вознаграждения* по кредитам, выданным БВУ»: legal entities / individuals, all maturities and each bucket, tenge and
      foreign currency, 1997 on. Dated by the month of issue, as stored.
  LOAN_RATES_BY_PURPOSE (form 27) -- sheet «Ставки» of the current year's file «Кредиты банковского сектора экономике,
      январь-…» (page «Кредиты банковского сектора экономике (аналитическое представление)»): all loans, business by size and
      short/long term, households by purpose and term, tenge and foreign currency. Equal on all 337 shared points
      2026-01..2026-10; the sheet has no term split of households' «прочие цели» (HH.OTHER.ST/.LT), which are absent from
      the months it adds.
  LOANS_ISSUED_BY_INDUSTRY (form 493), LOANS_STOCK_BY_INDUSTRY (form 488) -- file «Кредиты банковского сектора субъектам
      предпринимательства по видам экономической деятельности (по расширенной классификации), январь-…» on the same page
      (sheets «Выдано», «Остатки», «Просрочка»; industry, its three sub-groups, agriculture, construction, transport,
      communication, trade, other, and their overdue debt), households and totals from the analytics file and from
      «Кредиты банковского сектора экономике». Equal on all 120 and 254 shared points 2026-01..2026-11 (to 1 mln KZT).
      The stock's split by bank / non-bank (STB, NON_BANK) is not on the site and is absent from the months added.
  GOV_SECURITIES_OUTSTANDING_BY_TYPE, GOV_SECURITIES_PRIMARY_AUCTIONS, NATIONAL_FUND_DOMESTIC_OPERATIONS, PENSION_FUND_FLOWS_YTD --
      from the records, tables and workbooks described in fetchers/nbk_scalar_fallback.py (3 030, 643, 90 and 154 shared
      points equal).
Not covered, no site source with the same breakdown: LOANS_ISSUED_BY_PURPOSE and LOANS_STOCK_BY_PURPOSE (the site's
purposes are grouped differently: «приобретение автотранспорта» apart, housing with new construction), LOANS_BY_CREDITOR_TYPE
and LOANS_MICROFINANCE_* (the site's «Кредиты экономике в расширенном определении» has no borrower split by creditor),
LOAN_PORTFOLIO_QUALITY (form 47).
  EXTERNAL_DEBT_SERVICE_SCHEDULE (added 2026-12-29) -- NBK's file «Внешний долг по срокам, оставшимся до погашения …»,
      sheet «1. график ВД»: the latest quarter only; all 121 items of 2026-07-01 equal the stored form 346.
"""
from __future__ import annotations

import re
from datetime import date

from fetchers import nbk_site_fallback as site
from lib import dims, validation

# ------------------------------------------------------------------------------------------------------------- parsers
MATURITY_ROWS = {"до 1 месяца": "M0_1", "от 1 до 3 месяцев": "M1_3", "от 3 месяцев до 1 года": "M3_12",
                 "от 1 года до 3 лет": "Y1_3_OLD", "от 1 года до 5 лет": "Y1_5", "свыше 3 лет": "Y3_OLD", "свыше 5 лет": "Y5"}
SUBJECT_ROWS = {"юридическим лицам": "LEGAL", "физическим лицам": "HH"}
FX_LABELS = ("скв", "в ин.валюте", "в иностранной валюте")


def parse_rates_by_maturity(grid: list[list]) -> dict[tuple[str, str], float]:
    """{(month of issue, item code): %} from the sheet «Ставки вознаграждения* по кредитам, выданным БВУ»; item codes
    <KZT|FX>.<LEGAL|HH>.<ALL|maturity> as in LOAN_RATES_BY_MATURITY."""
    header = next((i for i, r in enumerate(grid[:10]) if sum(site._month(c) is not None for c in r[1:]) >= 12), None)
    if header is None:
        site._structural("no header row of months", "LOAN_RATES_BY_MATURITY")
    currency = next((r for r in grid[header + 1:header + 4] if any(site._clean(c).lower() in site.TENGE_LABELS for c in r)), None)
    if currency is None:
        site._structural("no row of currencies under the months", "LOAN_RATES_BY_MATURITY")
    cols, current = {}, None
    for j, cell in enumerate(grid[header]):
        current = site._month(cell) or current
        lab = site._clean(currency[j]).lower() if j < len(currency) else ""
        if current and (lab in site.TENGE_LABELS or lab in FX_LABELS):
            cols[j] = (site._iso(current), "KZT" if lab in site.TENGE_LABELS else "FX")
    out: dict[tuple[str, str], float] = {}
    subject = None
    for row in grid[header + 2:]:
        label = site._clean(row[0] if row else "").lower().rstrip("*").strip()
        if label in SUBJECT_ROWS:
            subject, bucket = SUBJECT_ROWS[label], "ALL"
        elif subject and label in MATURITY_ROWS:
            bucket = MATURITY_ROWS[label]
        else:
            continue
        for j, (month, cur) in cols.items():
            v = row[j] if j < len(row) else None
            if isinstance(v, (int, float)):
                out[(month, f"{cur}.{subject}.{bucket}")] = float(v)
    if not {k[1] for k in out} >= {"KZT.LEGAL.ALL", "KZT.HH.ALL", "FX.LEGAL.ALL", "FX.HH.ALL"}:
        site._structural("the all-maturity rows of legal entities and individuals were not found", "LOAN_RATES_BY_MATURITY")
    return out


PURPOSE_PARENTS = (("по всем кредитам", "ALL"), ("по кредитам, выданным субъектам предпринимательства", "BUS"),
                   ("субъектам малого предпринимательства", "BUS.SMALL"), ("субъектам среднего предпринимательства", "BUS.MEDIUM"),
                   ("субъектам крупного предпринимательства", "BUS.LARGE"), ("по кредитам, выданным населению", "HH"),
                   ("по ипотечным займам", "HH.MORTGAGE"), ("по займам на потребительские цели", "HH.CONSUMER"),
                   ("по займам на прочие цели", "HH.OTHER"))
TERM_ROWS = {"краткосрочные": "ST", "долгосрочные": "LT"}


def parse_rates_by_purpose(grid: list[list]) -> dict[tuple[str, str], float]:
    """{(month, item code): %} from the sheet «Ставки» of the analytics file; item codes <KZT|FX>.<code>[.ST|.LT] as in
    LOAN_RATES_BY_PURPOSE. The maturity-bucket rows (до 1 месяца ...) are not in that dataset and are skipped."""
    header = next((i for i, r in enumerate(grid[:10]) if any(site._clean(c).lower().startswith("за ") for c in r)), None)
    if header is None:
        site._structural("no row of months «за <месяц> <год>»", "LOAN_RATES_BY_PURPOSE")
    cols, current = {}, None
    for j, cell in enumerate(grid[header]):
        current = site._month(cell) or current
        lab = site._clean(grid[header + 1][j]).lower() if j < len(grid[header + 1]) else ""
        if current and lab in ("в национальной валюте", "в иностранной валюте"):
            cols[j] = (site._iso(current), "KZT" if "национальной" in lab else "FX")
    out: dict[tuple[str, str], float] = {}
    parent = None
    for row in grid[header + 2:]:
        label = site._clean(row[0] if row else "").lower().rstrip(":").strip()
        code = next((c for p, c in PURPOSE_PARENTS if label.startswith(p)), None)
        if code:
            parent = code
        elif label in TERM_ROWS and parent not in (None, "ALL", "BUS", "HH"):
            code = f"{parent}.{TERM_ROWS[label]}"
        else:
            continue
        for j, (month, cur) in cols.items():
            v = row[j] if j < len(row) else None
            if isinstance(v, (int, float)):
                out[(month, f"{cur}.{code}")] = float(v)
    if not {k[1] for k in out} >= {"KZT.ALL", "KZT.BUS", "KZT.HH", "KZT.HH.MORTGAGE"}:
        site._structural("rows «По всем кредитам», business, households or mortgages not found", "LOAN_RATES_BY_PURPOSE")
    return out


# Loans by industry (forms 493 and 488). The file «Кредиты банковского сектора субъектам предпринимательства по видам
# экономической деятельности (по расширенной классификации), январь-…» has sheets «Выдано» (issued in the month, columns
# «MM.YY» with «Сумма» / «%» under each), «Остатки» and «Просрочка» (stock and overdue, columns «DD.MM.YY», as at); each
# sheet repeats the industry rows in blocks (all, then short- and long-term), and only the first block is read. Households
# and the totals come from the analytics file (sheets «Выдано», «Просрочка») and from «Кредиты банковского сектора экономике».
INDUSTRY_ROWS = ((r"^промышленность$", "INDUSTRY"), (r"^1\. горнодобывающая", "INDUSTRY.MINING"),
                 (r"^2\. обрабатывающая", "INDUSTRY.MANUFACTURING"), (r"^3\. прочие отрасли промышленности", "INDUSTRY.OTHER_INDUSTRY"),
                 (r"^сельское, лесное и рыбное", "AGRICULTURE"), (r"^строительство$", "CONSTRUCTION"),
                 (r"^транспорт и складирование", "TRANSPORT"), (r"^информация и связь", "COMMUNICATION"),
                 (r"^оптовая и розничная торговля; ремонт", "TRADE"), (r"^другие", "OTHER"))
RU_GENITIVE = {"января": 1, "февраля": 2, "марта": 3, "апреля": 4, "мая": 5, "июня": 6, "июля": 7, "августа": 8,
               "сентября": 9, "октября": 10, "ноября": 11, "декабря": 12}


def _short_date(cell) -> str | None:
    """«01.11.26» / «01.01.26*» (as at) or «10.26» (month) -> ISO first of month; «на 1 ноября 2026 года» too."""
    text = site._clean(cell).lower()
    m = re.fullmatch(r"(\d{2})\.(\d{2})\.(\d{2})\*?", text)
    if m:
        return f"20{m.group(3)}-{m.group(2)}-01"
    m = re.fullmatch(r"(\d{2})\.(\d{2})", text)
    if m:
        return f"20{m.group(2)}-{m.group(1)}-01"
    m = re.fullmatch(r"на 1 ([а-я]+) (\d{4}) года\*?", text)
    if m and m.group(1) in RU_GENITIVE:
        return f"{m.group(2)}-{RU_GENITIVE[m.group(1)]:02d}-01"
    return None


def parse_industry_sheet(grid: list[list], suffix: str = "") -> dict[tuple[str, str], float]:
    """{(date, item code + suffix): million KZT} from the first block of one sheet of the industry file."""
    header = next((i for i, r in enumerate(grid[:10]) if sum(_short_date(c) is not None for c in r) >= 3), None)
    if header is None:
        site._structural("no header row of dates", "loans by industry")
    below = grid[header + 1] if header + 1 < len(grid) else []
    cols = {}
    for j, cell in enumerate(grid[header]):
        d = _short_date(cell)
        under = below[j] if j < len(below) else None
        if d and (isinstance(under, (int, float)) or site._clean(under).lower() in ("сумма", "")):
            cols[j] = d
    out: dict[tuple[str, str], float] = {}
    started, seen = False, set()
    for row in grid[header + 1:]:
        label = site._clean(row[0] if row else "").lower()
        if label.startswith("всего"):
            if started:
                break
            started = True
            continue
        if label.startswith(("краткосрочные", "долгосрочные")):
            break
        code = next((c for p, c in INDUSTRY_ROWS if re.search(p, label)), None)
        if not started or code is None:
            continue
        if code in seen:
            break
        seen.add(code)
        for j, d in cols.items():
            v = row[j] if j < len(row) else None
            if isinstance(v, (int, float)):
                out[(d, code + suffix)] = float(v)
    missing = {c for _, c in INDUSTRY_ROWS} - seen
    if missing:
        site._structural(f"industry rows not found: {sorted(missing)}", "loans by industry")
    return out


def _analytics_rows(grid: list[list], rows: dict[str, str], total_column: str) -> dict[tuple[str, str], float]:
    """{(date, item): value} of the rows whose label starts with a key of `rows`, in the columns headed by a period and
    `total_column` under it (the all-currency column), from a sheet of the analytics file."""
    header = next((i for i, r in enumerate(grid[:10]) if any(_short_date(c) or site._month(c) for c in r[1:])), None)
    if header is None:
        site._structural("no header row of periods", "analytics file")
    cols, current = {}, None
    for j, cell in enumerate(grid[header]):
        found = _short_date(cell) or (site._iso(site._month(cell)) if site._month(cell) else None)
        current = found or current
        under = site._clean(grid[header + 1][j]).lower() if j < len(grid[header + 1]) else ""
        if found and under.startswith(total_column):
            cols[j] = found
    out: dict[tuple[str, str], float] = {}
    for row in grid[header + 2:]:
        label = site._clean(row[0] if row else "").lower()
        code = next((c for p, c in rows.items() if label.startswith(p)), None)
        if code:
            for j, d in cols.items():
                v = row[j] if j < len(row) else None
                if isinstance(v, (int, float)):
                    out.setdefault((d, code), float(v))
    if {c for _, c in out} != set(rows.values()):
        site._structural(f"rows not found: {sorted(set(rows.values()) - {c for _, c in out})}", "analytics file")
    return out


# ------------------------------------------------------------------------------------------------------------ sources
def _rates_by_maturity() -> tuple[dict, str]:
    content, url = site._site_file(site.LOANS_PAGE, site.LOAN_RATES_FILE_TITLE, "LOAN_RATES_ISSUED_SITE_FILE")
    sheet = next((g for g in site._grids(content).values() if g and site._clean(g[0][0]) == site.LOAN_RATES_SHEET_TITLE), None)
    if sheet is None:
        site._structural(f"no sheet titled «{site.LOAN_RATES_SHEET_TITLE}»", url)
    return parse_rates_by_maturity(sheet), url


def _rates_by_purpose() -> tuple[dict, str]:
    content, url = site._site_file(site.LOANS_ANALYTICS_PAGE, site.LOANS_ANALYTICS_TITLE, "LOANS_ANALYTICS_SITE_FILE", exact=False)
    grids = site._grids(content)
    if "Ставки" not in grids:
        site._structural(f"no sheet «Ставки»; sheets {list(grids)}", url)
    return parse_rates_by_purpose(grids["Ставки"]), url


LOANS_INDUSTRY_TITLE = "Кредиты банковского сектора субъектам предпринимательства по видам экономической деятельности"


def _industry_file() -> tuple[dict[str, list[list]], str]:
    content, url = site._site_file(site.LOANS_ANALYTICS_PAGE, LOANS_INDUSTRY_TITLE, "LOANS_INDUSTRY_SITE_FILE", exact=False)
    grids = site._grids(content)
    if not {"Выдано", "Остатки", "Просрочка"} <= set(grids):
        site._structural(f"sheets «Выдано», «Остатки», «Просрочка» expected; found {list(grids)}", url)
    return grids, url


def _analytics_file() -> tuple[dict[str, list[list]], str]:
    content, url = site._site_file(site.LOANS_ANALYTICS_PAGE, site.LOANS_ANALYTICS_TITLE, "LOANS_ANALYTICS_SITE_FILE", exact=False)
    return site._grids(content), url


def _loans_issued_by_industry() -> tuple[dict, str]:
    grids, url = _industry_file()
    analytics, _ = _analytics_file()
    values = parse_industry_sheet(grids["Выдано"])
    values.update(_analytics_rows(analytics["Выдано"], {"всего кредиты выданные": "TOTAL", "кредиты, выданные населению": "HOUSEHOLDS"},
                                  "всего за месяц"))
    return values, url


def _loans_stock_by_industry() -> tuple[dict, str]:
    grids, url = _industry_file()
    analytics, _ = _analytics_file()
    values = parse_industry_sheet(grids["Остатки"])
    overdue = parse_industry_sheet(grids["Просрочка"], ".OVERDUE")
    values.update({k: v for k, v in overdue.items() if not k[1].startswith("INDUSTRY.") or k[1] == "INDUSTRY.OVERDUE"})
    values.update(_analytics_rows(analytics["Просрочка"], {"просроченная задолженность по кредитам": "OVERDUE",
                                                           "по кредитам населению": "HOUSEHOLDS.OVERDUE"}, "всего"))
    stock, _ = site.loans_stock()
    for d, v in stock["LOANS_INDIVIDUALS_KZT"].items():
        if d in stock["LOANS_INDIVIDUALS_FX"]:
            values[(d, "HOUSEHOLDS")] = v + stock["LOANS_INDIVIDUALS_FX"][d]
    return values, url


# Government securities (forms 430 and 17), from the records of NBK's statistics pages (fetchers/nbk_scalar_fallback.py):
#   GOV_SECURITIES_OUTSTANDING_BY_TYPE -- «Структура валюты ГЦБ в обращении», million KZT at the end of the month (stored as
#       at the next month's first day); TOTAL is the sum of the instruments, as stored (the page's own total_gs is rounded
#       separately and once off by 29 999). Equal on all 202 shared dates 2010-02..2026-11; a null on the page is a stored 0.
#   GOV_SECURITIES_PRIMARY_AUCTIONS -- «Первичный рынок ценных бумаг», fields <instrument>_<months>; an instrument's total and
#       TOTAL are sums of the terms, NBK notes (nsc_sheet_music) and other (icb_120). 459 leaf cells equal to rounding.
GS_STOCK_FIELDS = {"st_notes_nbk_volume": "NBK_NOTES", "mekkam_volume": "MEKKAM", "meokam_volume": "MEOKAM",
                   "meykam_volume": "MEUKAM", "meyjkam_volume": "MEUZKAM", "meakam_volume": "MEAKAM", "meikam_volume": "MEIKAM",
                   "metikam": "METIKAM", "metickam": "METICKAM", "myikam_volume": "MUIKAM", "maokam_volume": "MAOKAM",
                   "maoko_volume": "MAOKO", "nso_volume": "SAVINGS_BONDS", "m_c_b_t_m_t": "MUNICIPAL"}


def gs_stock_values(records: list[dict]) -> dict[tuple[str, str], float]:
    missing = [f for f in GS_STOCK_FIELDS if records and f not in records[0]]
    if missing:
        site._structural(f"fields not in the records: {missing}", "GOV_SECURITIES_OUTSTANDING_BY_TYPE")
    out: dict[tuple[str, str], float] = {}
    for r in records:
        d = site.next_month_start(str(r["reporting_date"])[:7] + "-01")
        values = {item: float(r[f]) if r.get(f) not in (None, "") else 0.0 for f, item in GS_STOCK_FIELDS.items()}
        if not any(values.values()):
            continue
        out.update({(d, item): v for item, v in values.items()})
        out[(d, "TOTAL")] = sum(values.values())
    return out


def gs_primary_values(records: list[dict]) -> dict[tuple[str, str], float]:
    out: dict[tuple[str, str], float] = {}
    for r in records:
        d = str(r["reporting_date"])[:7] + "-01"
        total = 0.0
        for field, v in r.items():
            if v in (None, "") or not isinstance(v, (int, float)):
                continue
            if field == "nsc_sheet_music":
                out[(d, "NBK_NOTES")] = float(v)
            elif field == "icb_120":
                out[(d, "OTHER")] = float(v)
            else:
                m = re.fullmatch(r"([a-z]+)_(\d+)", field)
                if not m:
                    continue
                instrument = m.group(1).upper()
                out[(d, f"{instrument}.T{m.group(2)}M")] = float(v)
                out[(d, instrument)] = out.get((d, instrument), 0.0) + float(v)
            total += float(v)
        if total:
            out[(d, "TOTAL")] = total
    return out


def _nf_operations() -> tuple[dict, str]:
    from fetchers import nbk_scalar_fallback as scalar
    return scalar.nf_values()


def _pension_flows() -> tuple[dict, str]:
    from fetchers import nbk_scalar_fallback as scalar
    values, url = scalar.pension_savings()
    return {k: v for k, v in values.items() if k[1] != "ASSETS"}, url


def _gs_stock() -> tuple[dict, str]:
    from fetchers import nbk_scalar_fallback as scalar
    return gs_stock_values(scalar.page_records("GS_STOCK")), scalar.RECORDS_PAGES["GS_STOCK"]


def _gs_primary() -> tuple[dict, str]:
    from fetchers import nbk_scalar_fallback as scalar
    return gs_primary_values(scalar.page_records("GS_PRIMARY")), scalar.RECORDS_PAGES["GS_PRIMARY"]


# NBK monetary survey (form 50) -- the monthly records behind «Монетарный обзор Национального Банка» (fetchers/nbk_records.py,
# survey CB), stocks as at the next month's first day, whole million KZT. Lines 1.1.2, 2.1.2 and 2.2 are subtracted in the
# survey and published there as positive «Минус» items; the form stores them negative. All 26 lines equal on all 46 shared
# dates 2023-01..2026-10 within 1.5 mln (line 2 rounds the sum of its parts).
FORM50_FROM_CB = {"n_e_a": ("1", 1), "n_i_r": ("1.1", 1), "n_i_r_scv": ("1.1.1", 1), "n_i_r_scv_minus": ("1.1.2", -1),
                  "n_i_r_national_fund": ("1.2", 1), "n_i_r_other_asset": ("1.3", 1), "n_d_a": ("2", 1),
                  "n_d_a_central_goverment": ("2.1", 1), "n_d_a_requirement": ("2.1.1", 1),
                  "n_d_a_minus_obligation": ("2.1.2", -1), "n_d_a_fund_national_fund": ("2.2", -1),
                  "n_d_a_b_r_not_nbk": ("2.3", 1), "n_d_a_r_non_banking": ("2.4", 1), "n_d_a_r_rest_economy": ("2.5", 1),
                  "n_d_a_r_other_domestic": ("2.6", 1), "l": ("3", 1), "l_monetary_base_narrow": ("3.0.a", 1),
                  "r_m": ("3.1", 1), "r_m_cash_outside_nbk": ("3.1.1", 1), "r_m_bank_deposit": ("3.1.2", 1),
                  "r_m_t_d_n_b_f_i": ("3.1.3", 1), "r_m_c_a_s_n_s_o": ("3.1.4", 1), "o_d": ("3.2", 1), "s_e_s": ("3.3", 1),
                  "c": ("3.4", 1), "f_d": ("3.5", 1)}


def _monetary_survey() -> tuple[dict, str]:
    from fetchers import nbk_records
    frame = nbk_records.survey_frame("CB", nbk_records.download_records("CB"))
    out = {(d, line): sign * row[key] for d, row in frame.items() for key, (line, sign) in FORM50_FROM_CB.items() if key in row}
    return out, nbk_records.SURVEYS["CB"].records_url


# FDI gross inflow (forms 286, 287) -- NBK's file «Валовый приток прямых инвестиций в Казахстан от иностранных прямых
# инвесторов (по видам экономической деятельности резидентов, по странам, в разрезе регионов Казахстана)» on the page «Прямые
# инвестиции по направлению вложения», quarter columns «N кв YYYY» (annual columns skipped), USD million.
#   «Лист 1. отрасли»: ОКЭД code in column B (sections as stored; sub-codes per FDI_SUBCODES; «Всего» = TOTAL; G.OTHER = G - GB1).
#   «Лист 2. страны »: Russian country names in upper case, matched to the stored item names, FDI_COUNTRY_ALIASES otherwise.
# Equal on all 4 717 and 6 910 stored cells (2005..2026-Q2). The site prints zeros the store leaves out; zeros are not added.
FDI_PAGE = "https://nationalbank.kz/ru/news/pryamye-investicii-po-napravleniyu-vlozheniya"
FDI_GROSS_TITLE = "Валовый приток прямых инвестиций в Казахстан от иностранных прямых инвесторов"
FDI_SUBCODES = {"BA": "B.COAL", "BB": "B.OIL_GAS", "BC": "B.METAL_ORES", "BD": "B.OTHER_MINING", "BE": "B.MINING_SUPPORT",
                "CA": "C.FOOD", "CB": "C.TEXTILES", "CC": "C.WOOD_PAPER", "CD": "C.REFINING", "CE": "C.CHEMICALS", "CF": "C.PHARMA",
                "CG": "C.RUBBER_MINERALS", "CH": "C.METALS", "CI": "C.ELECTRONICS", "CJ": "C.ELECTRICAL", "CK": "C.MACHINERY",
                "CL": "C.TRANSPORT_EQUIPMENT", "CM": "C.OTHER_MANUFACTURING", "HA": "H.LAND_PIPELINE", "HB": "H.WATER_TRANSPORT",
                "HC": "H.AIR", "HD": "H.WAREHOUSING", "HE": "H.POSTAL", "JA": "J.PUBLISHING", "JB": "J.TELECOM", "JC": "J.IT",
                "KA": "K.FINANCIAL_SERVICES", "KB": "K.INSURANCE", "KC": "K.AUXILIARY", "MA": "M.LEGAL", "MB": "M.HEAD_OFFICES",
                "MC": "M.ENGINEERING", "MD": "M.RESEARCH", "ME": "M.OTHER_PROFESSIONAL", "P": "PQR", "Z": "NEC"}
FDI_COUNTRY_ALIASES = {"АНТИЛЬСКИЕ ОСТРОВА (НИДЕРЛАНДЫ)*": "ANT", "АРУБА ОСТРОВ (НИДЕРЛАНДЫ)": "ABW", "БАГАМСКИЕ ОСТРОВА": "BHS", "БЕРМУДСКИЕ ОСТРОВА (БРИТАНСКИЕ)": "BMU", "БРУНЕЙ": "BRN", "ВЕЛИКОБРИТАНИЯ": "GBR", "ВИРГИНСКИЕ ОСТРОВА (БРИТАНСКИЕ)": "VGB", "ВИРГИНСКИЕ ОСТРОВА (США)": "VIR", "ВОСТОЧНОЕ САМОА (США)": "ASM", "ГОНКОНГ (СЯНГАН)": "HKG", "ГЕРНСИ ОСТРОВ": "GGY", "ДЖЕРСИ ОСТРОВ": "JEY", "ЗАПАДНОЕ САМОА": "WSM", "ИРАК": "IRQ", "ИРАН": "IRN", "КАЙМАНОВЫ ОСТРОВА (БРИТАНСКИЕ)": "CYM", "ЛАТВИЯ": "LVA", "МАРШАЛЛОВЫ ОСТРОВА (США)": "MHL", "МЕН ОСТРОВ": "IMN", "НОВАЯ КАЛЕДОНИЯ (ФРАНЦИЯ)": "NCL", "РЕСПУБЛИКА КОНГО": "COG", "РЕСПУБЛИКА КОРЕЯ (ЮЖНАЯ)": "KOR", "РЕСПУБЛИКА МОЛДОВА": "MDA", "РОССИЙСКАЯ ФЕДЕРАЦИЯ": "RUS", "СЕЙШЕЛЬСКИЕ ОСТРОВА": "SYC", "СИРИЯ": "SYR", "США": "USA", "ТЕРКС И КАЙКОС, ОСТРОВА (БРИТАНСКИЕ)": "TCA", "ЧЕХИЯ": "CZE", "ЮАР": "ZAF", "Не распределено по странам": "UNALLOCATED", "Всего": "TOTAL"}


def _quarter_columns(header: list) -> dict[int, str]:
    out = {}
    for j, cell in enumerate(header):
        m = re.fullmatch(r"([1-4])\s*кв\.?\s*(\d{4})", site._clean(cell))
        if m:
            out[j] = f"{m.group(2)}-{3 * int(m.group(1)) - 2:02d}-01"
    return out


def _fdi_header(grid: list[list]) -> int:
    i = next((i for i, r in enumerate(grid[:10]) if len(_quarter_columns(r)) >= 8), None)
    if i is None:
        site._structural("no header row of «N кв YYYY» quarters", FDI_GROSS_TITLE)
    return i


def parse_fdi_industry(grid: list[list]) -> dict[tuple[str, str], float]:
    h = _fdi_header(grid)
    cols = _quarter_columns(grid[h])
    out: dict[tuple[str, str], float] = {}
    rows: dict[str, dict[str, float]] = {}
    for r in grid[h + 1:]:
        label, code = site._clean(r[0] if r else ""), site._clean(r[1] if len(r) > 1 else "")
        key = "TOTAL" if label == "Всего" else (FDI_SUBCODES.get(code, code) if code else None)
        if key:
            rows[key] = {d: float(r[j]) for j, d in cols.items() if j < len(r) and isinstance(r[j], (int, float))}
    if "G" in rows:
        rows["G.OTHER"] = {d: v - rows.get("GB1", {}).get(d, 0.0) for d, v in rows["G"].items()}
    for key, values in rows.items():
        out.update({(d, key): v for d, v in values.items()})
    return out


def parse_fdi_country(grid: list[list], names: dict[str, str]) -> dict[tuple[str, str], float]:
    """`names`: {stored item name, lower case: item code}."""
    h = _fdi_header(grid)
    cols = _quarter_columns(grid[h])
    out: dict[tuple[str, str], float] = {}
    for r in grid[h + 1:]:
        label = site._clean(r[0] if r else "")
        code = FDI_COUNTRY_ALIASES.get(label) or names.get(label.rstrip("*").strip().lower())
        if code:
            out.update({(d, code): float(r[j]) for j, d in cols.items() if j < len(r) and isinstance(r[j], (int, float))})
    return out


def _fdi_file() -> dict[str, list[list]]:
    content, _ = site._site_file(FDI_PAGE, FDI_GROSS_TITLE, "FDI_GROSS_INFLOW_SITE_FILE", exact=False)
    return site._grids(content)


def _sheet(grids: dict[str, list[list]], prefix: str) -> list[list]:
    name = next((n for n in grids if n.strip().startswith(prefix)), None)
    if name is None:
        site._structural(f"no sheet «{prefix}…»; sheets {list(grids)}", FDI_GROSS_TITLE)
    return grids[name]


def _nonzero(values: dict, ds_id: str) -> dict:
    """The API omits zeros; a zero is kept where the store has the point, so a figure revised to zero is not missed."""
    stored = {(r["date"], r["item_code"]) for r in dims.load_processed(ds_id)}
    return {k: v for k, v in values.items() if v != 0 or k in stored}


def _fdi_industry() -> tuple[dict, str]:
    return _nonzero(parse_fdi_industry(_sheet(_fdi_file(), "Лист 1")), "FDI_GROSS_INFLOW_BY_INDUSTRY"), FDI_PAGE


def _fdi_country() -> tuple[dict, str]:
    names = {r["item_name"].strip().lower(): r["item_code"] for r in dims.load_processed("FDI_GROSS_INFLOW_BY_COUNTRY")}
    return _nonzero(parse_fdi_country(_sheet(_fdi_file(), "Лист 2"), names), "FDI_GROSS_INFLOW_BY_COUNTRY"), FDI_PAGE


# dataset id -> (reader returning ({(date, item): value}, url), tolerance, decimals the API publishes or None, description)
# --------------------------------------------------------------------------------------- external debt service schedule
# «Внешний долг по срокам, оставшимся до погашения (График платежей по обслуживанию внешнего долга, …)» on NBK's page
# «Внешний долг», sheet «1. график ВД»: one date (the latest quarter, «Внешний долг на 01.07.2026 г.»), per sector the
# principal and the interest by horizon. Equal to the stored form 346 on all 121 items of 2026-07-01 (to 0.01 mln USD,
# checked 2026-12-29); cells the sheet leaves empty (interest on demand, after two years, no information) are the zeros
# the API stores. The file is replaced each quarter, so only its own date can be added.
DEBT_PAGE = "https://nationalbank.kz/ru/news/vneshniy-dolg"
DEBT_SCHEDULE_TITLE = "Внешний долг по срокам, оставшимся до погашения"
DEBT_SECTORS = (("органы государственного управления", "GG"), ("центральный банк", "CB"), ("банки", "BANKS"),
                ("другие сектора", "OTHER"), ("прямые инвестиции", "FDI_LOANS"), ("справочно", "MEMO_GOODS"))
DEBT_KINDS = {"основная сумма": "PRINCIPAL", "проценты": "INTEREST"}
DEBT_MONTHS = {"1-3": "M01_03", "4-6": "M04_06", "7-9": "M07_09", "10-12": "M10_12", "13-15": "M13_15", "16-18": "M16_18",
               "19-21": "M19_21", "22-24": "M22_24"}


def parse_debt_schedule(grid: list[list]) -> dict[tuple[str, str], float]:
    """{(as-at date, SECTOR_KIND_HORIZON | MEMO_GOODS_HORIZON): million USD} of the sheet «1. график ВД»."""
    head = " ".join(site._clean(c) for row in grid[:8] for c in row if c is not None)
    m = re.search(r"внешний долг на (\d\d)\.(\d\d)\.(\d{4})", head.lower())
    if not m:
        site._structural("no «Внешний долг на ДД.ММ.ГГГГ» in the head of the sheet", DEBT_SCHEDULE_TITLE)
    d = f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    cols: dict[int, str] = {}
    for row in grid[:8]:
        for j, c in enumerate(row):
            t = site._clean(c).lower().replace(" ", "")
            if t in DEBT_MONTHS:
                cols[j] = DEBT_MONTHS[t]
            elif t.startswith("довостре"):
                cols[j] = "ON_DEMAND"
            elif t.startswith("после"):
                cols[j] = "AFTER_2Y"
            elif t.startswith("нетинфор"):
                cols[j] = "NO_INFO"
    if len(cols) != 11:
        site._structural(f"{len(cols)} horizon columns found, 11 expected: {sorted(cols.values())}", DEBT_SCHEDULE_TITLE)
    out: dict[tuple[str, str], float] = {}
    sector = None
    for row in grid:
        label = site._clean(row[0] if row else "").lower()
        if not label:
            continue
        hit = next((code for prefix, code in DEBT_SECTORS if label.startswith(prefix)), None)
        if hit:
            sector = hit
        kind = DEBT_KINDS.get(label)
        if sector == "MEMO_GOODS" and hit:
            prefix = "MEMO_GOODS"
        elif sector and sector != "MEMO_GOODS" and kind:
            prefix = f"{sector}_{kind}"
        else:
            continue
        for j, horizon in cols.items():
            cell = row[j] if j < len(row) else None
            out[(d, f"{prefix}_{horizon}")] = float(cell) if isinstance(cell, (int, float)) else 0.0
    if len(out) != 121:
        site._structural(f"{len(out)} items read, 121 expected (5 sectors x principal, interest x 11 horizons + the memo row)", DEBT_SCHEDULE_TITLE)
    # The file carries one date, so a new quarter shares no point with the store (SELF_CHECKED): the sheet has to prove
    # itself. The principal of the five sectors adds up to «ВСЕГО ВД» -- the identity form 346 is stored under.
    total = next((float(row[1]) for row in grid if site._clean(row[0] if row else "").lower().startswith("всего вд")
                  and len(row) > 1 and isinstance(row[1], (int, float))), None)
    principal = sum(v for (_, item), v in out.items() if "_PRINCIPAL_" in item)
    if total is None or abs(principal - total) > 0.5:
        site._structural(f"the principal of the sectors adds up to {principal:.2f}, «ВСЕГО ВД» is {total}", DEBT_SCHEDULE_TITLE)
    return out


def _debt_schedule() -> tuple[dict, str]:
    content, url = site._site_file(DEBT_PAGE, DEBT_SCHEDULE_TITLE, "EXTERNAL_DEBT_SCHEDULE_SITE_FILE", exact=False)
    return parse_debt_schedule(_sheet(site._grids(content), "1.")), url


SOURCES = {
    "EXTERNAL_DEBT_SERVICE_SCHEDULE": (_debt_schedule, 0.01, None, f"NBK's file «{DEBT_SCHEDULE_TITLE} …», sheet «1. график ВД»"),
    "LOAN_RATES_BY_MATURITY": (_rates_by_maturity, 1e-5, 6, "NBK's file «Ставки вознаграждения по кредитам, выданным БВУ»"),
    "LOAN_RATES_BY_PURPOSE": (_rates_by_purpose, 1e-6, None,
                              "sheet «Ставки» of NBK's file «Кредиты банковского сектора экономике, январь-…»"),
    "LOANS_ISSUED_BY_INDUSTRY": (_loans_issued_by_industry, 1.0, None,
                                 f"NBK's file «{LOANS_INDUSTRY_TITLE} …» (sheet «Выдано») and the analytics file (households, total)"),
    "LOANS_STOCK_BY_INDUSTRY": (_loans_stock_by_industry, 1.0, None,
                                f"NBK's file «{LOANS_INDUSTRY_TITLE} …» (sheets «Остатки», «Просрочка»), the analytics file "
                                "(overdue of households and in all) and «Кредиты банковского сектора экономике» (households)"),
    "NATIONAL_FUND_DOMESTIC_OPERATIONS": (_nf_operations, 0.5, None,
                                          "the tables of NBK's page «Операции Национального фонда …» (current year)"),
    "PENSION_FUND_FLOWS_YTD": (_pension_flows, 0.001, None, "NBK's file «Сведения по пенсионным накоплениям …_<год>»"),
    "FDI_GROSS_INFLOW_BY_INDUSTRY": (_fdi_industry, 0.01, None, f"NBK's file «{FDI_GROSS_TITLE} …», sheet «Лист 1. отрасли»"),
    "FDI_GROSS_INFLOW_BY_COUNTRY": (_fdi_country, 0.01, None, f"NBK's file «{FDI_GROSS_TITLE} …», sheet «Лист 2. страны»"),
    "NBK_MONETARY_SURVEY": (_monetary_survey, 1.5, None, "the records of NBK's page «Монетарный обзор Национального Банка»"),
    "GOV_SECURITIES_OUTSTANDING_BY_TYPE": (_gs_stock, 0.5, None, "the records of NBK's page «Структура валюты ГЦБ в обращении»"),
    "GOV_SECURITIES_PRIMARY_AUCTIONS": (_gs_primary, 3.0, None, "the records of NBK's page «Первичный рынок ценных бумаг» "
                                        "(whole millions; instrument totals and TOTAL summed from the terms)"),
}


# ------------------------------------------------------------------------------------------------------------- merge
# Sources that carry one date and check themselves: a new date may be added with no point shared with the store.
SELF_CHECKED = {"EXTERNAL_DEBT_SERVICE_SCHEDULE"}
# Datasets NBK revises with each release: dataset id -> how many of the latest stored dates the site's file may revise.
# The release of 2026-12-30 (Q3 2026) changed 29 industry and 24 country points, all of 2026 Q1-Q2; the balance of
# payments of the same day was revised back to 2025 Q1. Every earlier point must still be equal.
REVISABLE = {"FDI_GROSS_INFLOW_BY_INDUSTRY": 8, "FDI_GROSS_INFLOW_BY_COUNTRY": 8}


def extend_dims(ds_id: str, stored: list[dict], site_values: dict[tuple[str, str], float], tolerance: float,
                ndigits: int | None = None) -> tuple[list[dict], list[str], list[str]]:
    """(records, dates added, dates revised): stored national records plus the site's dates after the last stored date.
    Every shared (date, item) must agree within `tolerance`, except on the latest dates of a REVISABLE dataset, where the
    site's figure replaces the stored one; an item the store has never had is not added (no name, and possibly a
    different concept)."""
    if not stored:
        raise validation.StructuralChangeError(f"nbk/{ds_id}: no stored dataset to extend")
    if ndigits is not None:
        site_values = {k: round(v, ndigits) for k, v in site_values.items()}
    own = {(r["date"], r["item_code"]): float(r["value"]) for r in stored if (r.get("region") or dims.NATIONAL) == dims.NATIONAL}
    shared = sorted(set(own) & set(site_values))
    recent = set(sorted({d for d, _ in own})[-REVISABLE[ds_id]:]) if ds_id in REVISABLE else set()
    changed = [k for k in shared if abs(own[k] - site_values[k]) > tolerance]
    differ = [(k, own[k], site_values[k]) for k in changed if k[0] not in recent]
    if (not shared and ds_id not in SELF_CHECKED) or differ:
        raise validation.StructuralChangeError("\n".join([
            f"STRUCTURAL CHANGE DETECTED in nbk/{ds_id} (site fallback)",
            f"WHAT CHANGED: {len(differ)} of {len(shared)} shared points differ" + (f", first {differ[0]}" if differ else ""),
            "EXPECTED: the site equal to the stored API dataset on every shared point"
            + (f" before the latest {REVISABLE[ds_id]} dates" if ds_id in REVISABLE else ""),
            "ACTION REQUIRED: compare the site with the API before extending the dataset"]))
    names = {}
    for r in sorted(stored, key=lambda r: r["date"]):
        names[r["item_code"]] = r["item_name"]
    last = max(r["date"] for r in stored)
    added = sorted((d, item) for d, item in site_values if d > last and item in names)
    appeared = sorted((d, item) for d, item in site_values if d in recent and item in names and (d, item) not in own)
    records = [{k: (float(v) if k == "value" else v) for k, v in r.items() if k != "transformation"} for r in stored]
    revised = {k: site_values[k] for k in changed}
    for r in records:
        if (r.get("region") or dims.NATIONAL) == dims.NATIONAL and (r["date"], r["item_code"]) in revised:
            r["value"] = revised[(r["date"], r["item_code"])]
    records += [{"date": d, "region": dims.NATIONAL, "item_code": item, "item_name": names[item], "value": site_values[(d, item)]}
                for d, item in appeared + added]
    return records, sorted({d for d, _ in added}), sorted({d for d, _ in [*revised, *appeared]})


def has_fallback(ds_id: str) -> bool:
    return ds_id in SOURCES


def fallback(ds: dict, exc: Exception) -> tuple[list[dict], dict]:
    reader, tolerance, ndigits, what = SOURCES[ds["id"]]
    values, url = reader()
    records, added, revised = extend_dims(ds["id"], dims.load_processed(ds["id"]), values, tolerance, ndigits)
    return records, {
        "frequency": ds["frequency"], "source_url": url, "dataset_id": f"site fallback for formId={ds.get('form_id', '')}",
        "note": (f"{ds.get('note', '')} The API did not answer ({type(exc).__name__}) on {date.today().isoformat()}: the stored "
                f"dataset is kept and {', '.join(added) or 'no date'} added"
                + (f", {', '.join(revised)} revised" if revised else "")
                + f" from {what} (equal to the API on every {'earlier ' if revised else ''}shared point, "
                "checked in this run); the API's figures replace them when it answers again.").strip(),
    }

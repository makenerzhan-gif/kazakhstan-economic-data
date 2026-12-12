"""NBK's enterprise monitoring survey from its PDF publications, for the site fallbacks (fetchers/nbk_scalar_fallback.py) while
the open-data API does not answer (added 2026-12-12; the API has not answered since 2026-11-30).

The survey has no table or records on nationalbank.kz: the quarterly review and the monthly business-activity index are PDFs,
one per edition, figures to one decimal. Text is read with pypdf (pdftotext is not installed in the CI image).

Quarterly review «Конъюнктурный обзор. Результаты опросов предприятий по экономике» -- page QUARTERLY_PAGE, one PDF per edition
titled «III квартал 2026г.» (Roman numerals mix Latin I with Cyrillic І; ids are not in date order, so editions are sorted by
the quarter in the title). An edition for quarter Q is the API's report_date of the first day after Q. Read from the text:
  DEMAND_DIFFUSION_INDEX, DEMAND_EXPECTATIONS_DIFFUSION_INDEX -- the row «Диффузионный Индекс, ДИ=стр1+0,5*(стр2+стр4)» of the
      table «Ответы предприятий, %» in the section «ДИНАМИКА СПРОСА НА ГОТОВУЮ ПРОДУКЦИЮ»: one column per quarter ending with
      the edition's quarter, then the expectation for the next quarter (stored at the edition's report date). The row is
      checked against its definition from the rows «Увеличение», «Практически без изменения», «Не знаю» (to 0.15). Not the
      seasonally adjusted row below it, nor the figure quoted in the text. 35 shared quarters 2014..2026 equal to 0.05 but one.
  ENTERPRISE_DEBT_BURDEN -- «значение долговой нагрузки составляет 16,1%» (27 of 27 shared editions equal).
  EXPORTERS_SHARE, IMPORTERS_SHARE -- «26,2% респондентов импортировали …, 6,4% экспортировали» (26 editions, 3 off by < 0.07).
  LOAN_RATE_ACCEPTABLE_FX -- «приемлемая … ставка по кредитам в тенге составляет 7,9%, а по кредитам в инвалюте – 3,0%»
      (21 editions equal). The tenge rate in the same sentence is the first release, which NBK revised twice in 2026 and the API
      carries the revision, so LOAN_RATE_ACCEPTABLE_KZT is not read.
Monthly «Индекс деловой активности» -- page MONTHLY_PAGE, one PDF per month titled «Ноябрь 2026г.»: «Индекс деловой активности
  составил 51,8» (the first «составил / составив / до отметки N,N» of the text) = BUSINESS_ACTIVITY_INDEX of that month. It equals the API to one decimal for 2026-03..2026-10; earlier
  months the API carries a later vintage, so only the latest editions are read.
Not read, the PDF figures being a different series: capacity utilisation, production, price and inventory indices (seasonally
adjusted or not published), the overdue-debt shares (wording changes every edition), the by-sector datasets.
"""
from __future__ import annotations

import html
import io
import re
from datetime import date, datetime

from fetchers import nbk_site_fallback as site
from lib import raw_store

QUARTERLY_PAGE = "https://nationalbank.kz/ru/page/konyunkturnyy-obzor-rezultaty"
MONTHLY_PAGE = "https://nationalbank.kz/ru/page/indeks-delovoy-aktivnosti-po-kazahstanu-ida"
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4}
MONTHS = {"январь": 1, "февраль": 2, "март": 3, "апрель": 4, "май": 5, "июнь": 6, "июль": 7, "август": 8, "сентябрь": 9,
          "октябрь": 10, "ноябрь": 11, "декабрь": 12}
EDITIONS = 4            # quarterly editions read per run (enough shared dates to check each series)
MONTHLY_EDITIONS = 3
_CACHE: dict[str, object] = {}


def page_links(page_html: str) -> list[tuple[str, str]]:
    """[(download URL, anchor text)] of the page's files, in page order."""
    out = []
    for href, text in re.findall(r'<a[^>]+href="(/file/download/\d+)"[^>]*>(.*?)</a>', page_html, flags=re.S):
        text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())
        if text:
            out.append(("https://nationalbank.kz" + href, text))
    return out


def quarter_of(title: str) -> tuple[int, int] | None:
    """(year, quarter) of «IІI квартал 2026г.» (Cyrillic І read as I)."""
    m = re.match(r"\s*([IVХІ]+)\s*квартал\s*(\d{4})", title.replace("І", "I").replace("Х", "X"))
    return (int(m.group(2)), ROMAN[m.group(1)]) if m and m.group(1) in ROMAN else None


def month_of(title: str) -> tuple[int, int] | None:
    m = re.match(r"\s*([А-Яа-я]+)\s*(\d{4})", title)
    return (int(m.group(2)), MONTHS[m.group(1).lower()]) if m and m.group(1).lower() in MONTHS else None


def quarter_start(year: int, quarter: int) -> str:
    return f"{year}-{3 * quarter - 2:02d}-01"


def next_quarter_start(year: int, quarter: int) -> str:
    return quarter_start(year + (quarter == 4), quarter % 4 + 1)


def pdf_text(content: bytes) -> str:
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(content))
    return " ".join(" ".join((p.extract_text() or "") for p in reader.pages).split())


def _number(text: str) -> float:
    return float(text.replace(",", "."))


# ------------------------------------------------------------------------------------------------------- quarterly
NUM = r"(\d+,\d)"


def demand_table(text: str, year: int, quarter: int) -> dict[str, dict[str, float]]:
    """{'DEMAND_DIFFUSION_INDEX': {date: DI}, 'DEMAND_EXPECTATIONS_DIFFUSION_INDEX': {date: DI}} from one edition."""
    start = text.find("ДИНАМИКА СПРОСА НА ГОТОВУЮ ПРОДУКЦИЮ")
    if start < 0:
        return {}
    section = text[start:start + 4000]

    def row(label: str) -> list[float]:
        m = re.search(label + r"[^0-9]*((?:\d+,\d\s*)+)", section)
        return [_number(x) for x in re.findall(r"\d+,\d", m.group(1))] if m else []

    up, same, unknown = row(r"Увеличение"), row(r"Практически без изменения"), row(r"Не знаю")
    m = re.search(r"Индекс,\s*ДИ\s*=.{0,40}?с\s*т\s*р\s*4\s*\)\s*((?:\d+,\d\s*)+)", section)
    di = [_number(x) for x in re.findall(r"\d+,\d", m.group(1))] if m else []
    if len(di) < 3 or not (len(up) == len(same) == len(unknown) == len(di)):
        return {}
    if any(abs(d - (u + 0.5 * (s + k))) > 0.15 for d, u, s, k in zip(di, up, same, unknown)):
        site._structural("the demand DI row does not equal стр1 + 0,5*(стр2+стр4)", f"survey {year} Q{quarter}")
    actual: dict[str, float] = {}
    y, q = year, quarter
    for value in reversed(di[:-1]):
        actual[next_quarter_start(y, q)] = value
        y, q = (y - 1, 4) if q == 1 else (y, q - 1)
    return {"DEMAND_DIFFUSION_INDEX": actual,
            "DEMAND_EXPECTATIONS_DIFFUSION_INDEX": {next_quarter_start(year, quarter): di[-1]}}


TEXT_PATTERNS = {
    "ENTERPRISE_DEBT_BURDEN": r"значение долговой нагрузки составляет\s*" + NUM,
    "IMPORTERS_SHARE": NUM + r"%\s*респондентов импортировали",
    "EXPORTERS_SHARE": r"респондентов импортировали[^%]*?,\s*" + NUM + r"%\s*экспортировали",
    "LOAN_RATE_ACCEPTABLE_FX": r"приемлем\w+ (?:для них )?процентн\w+ ставк\w+ по кредитам в те[нң]ге составляет\s*\d+,\d%,?\s*"
                               r"а по кредитам в инвалюте\s*[–-]\s*" + NUM,
}


def edition_values(text: str, year: int, quarter: int) -> dict[str, dict[str, float]]:
    out = demand_table(text, year, quarter)
    for ind, pattern in TEXT_PATTERNS.items():
        m = re.search(pattern, text)
        if m:
            out[ind] = {next_quarter_start(year, quarter): _number(m.group(1))}
    return out


def quarterly_values() -> tuple[dict[str, dict[str, float]], str]:
    """{indicator: {date: value}} from the latest EDITIONS editions; a newer edition's figure wins."""
    if "quarterly" not in _CACHE:
        editions = sorted(((quarter_of(t), url) for url, t in page_links(site._get(QUARTERLY_PAGE).text) if quarter_of(t)),
                          reverse=True)[:EDITIONS]
        if not editions:
            site._structural("no edition «N квартал YYYY» on the page", QUARTERLY_PAGE)
        out: dict[str, dict[str, float]] = {}
        today = date.today()
        for (year, quarter), url in sorted(editions):
            content = site._get(url).content
            raw_store.save_raw_bytes("nbk", f"SURVEY_PDF_{year}Q{quarter}", today, "pdf", content)
            raw_store.write_download_manifest("nbk", f"SURVEY_PDF_{year}Q{quarter}", today, {
                "downloaded_at": datetime.now().isoformat(), "source_url": url, "page": QUARTERLY_PAGE,
                "read_by": "site fallback while data.nationalbank.kz does not answer"})
            for ind, values in edition_values(pdf_text(content), year, quarter).items():
                out.setdefault(ind, {}).update(values)
        _CACHE["quarterly"] = (out, QUARTERLY_PAGE)
    return _CACHE["quarterly"]


# --------------------------------------------------------------------------------------------------------- monthly
# the first figure the text gives for the index: «Индекс деловой активности составил 51,8», «Индекс составил 51,1»,
# «…(ИДА) сохранился в положительной зоне, составив 50,4», «показатель поднялся до отметки 51,6» (wording changes monthly)
BAI_PATTERN = r"(?:составил|составив|до отметки)\s*" + NUM


def monthly_values() -> tuple[dict[str, float], str]:
    if "monthly" not in _CACHE:
        editions = sorted(((month_of(t), url) for url, t in page_links(site._get(MONTHLY_PAGE).text) if month_of(t)),
                          reverse=True)[:MONTHLY_EDITIONS]
        if not editions:
            site._structural("no edition «<Месяц> YYYY» on the page", MONTHLY_PAGE)
        out: dict[str, float] = {}
        today = date.today()
        for (year, month), url in editions:
            content = site._get(url).content
            raw_store.save_raw_bytes("nbk", f"BAI_PDF_{year}{month:02d}", today, "pdf", content)
            raw_store.write_download_manifest("nbk", f"BAI_PDF_{year}{month:02d}", today, {
                "downloaded_at": datetime.now().isoformat(), "source_url": url, "page": MONTHLY_PAGE,
                "read_by": "site fallback while data.nationalbank.kz does not answer"})
            m = re.search(BAI_PATTERN, pdf_text(content))
            if m:
                out[f"{year}-{month:02d}-01"] = _number(m.group(1))
        _CACHE["monthly"] = (out, MONTHLY_PAGE)
    return _CACHE["monthly"]

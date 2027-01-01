"""Announcement dates of NBK's base-rate decisions: BASE_RATE_ANNOUNCED and data/reference/nbk_base_rate_decisions.csv
(added 2027-01-02).

BASE_RATE is dated by the day a rate takes effect (the API's effectiveDate, the column «Дата установления базовой ставки»
of NBK's schedule page). The public learns the rate earlier: of the 93 decisions 2015-09-02 .. 2026-12-07 the press release
is dated before the effective day in 89 (1-5 days), in five of them in the month before; on the same day in four (the first
two, 2020-03-10 and 2022-02-24). Any real-time use -- what was known on a date -- needs the announcement day.

Source: every row of the schedule page (one page per year, fetchers/nbk_site_fallback.py) links the decision's press release
(«Пресс-релиз …», PDF; one DOCX, 2020-07-20). The announcement day is the date in the heading of the release, the first
«<day> <month> <year>» of the text. It is read, never inferred from the effective day or from NBK's calendar of meetings.
Checked on each release: the day is 0..MAX_LEAD days before the effective day and the text states the decision's rate.

The table is kept across runs; a run opens only the releases of decisions it does not hold yet. The history was loaded
once by update_table(range(2015, 2027), archive=False): the 93 files are 45 MB, so their URL and sha256 are in the table
instead of copies in data/raw; releases of later decisions are archived as usual.
"""
from __future__ import annotations

import csv
import hashlib
import html
import io
import re
import zipfile
from datetime import date, datetime
from pathlib import Path

from fetchers import nbk_site_fallback as site
from lib import raw_store, validation

SOURCE = "nbk"
TABLE = Path(__file__).resolve().parents[2] / "data" / "reference" / "nbk_base_rate_decisions.csv"
FIELDS = ["announced", "effective", "rate", "corridor_lower", "corridor_upper", "press_release_url", "press_release_sha256"]
MAX_LEAD = 7            # days from the release to the effective day; 5 is the longest so far (2023-07-05 -> 2023-07-10)
MONTHS = {m: i for i, m in enumerate(("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября",
                                      "октября", "ноября", "декабря"), 1)}
DATE_RE = re.compile(r"(\d{1,2})\s*(" + "|".join(MONTHS) + r")\s*(20\d\d)")


def _structural(what: str, url: str) -> None:
    raise validation.StructuralChangeError("\n".join([
        "STRUCTURAL CHANGE DETECTED in nbk/BASE_RATE_ANNOUNCED", f"WHAT CHANGED: {what}",
        f"ACTION REQUIRED: inspect {url} and update scripts/fetchers/nbk_decisions.py"]))


def release_links(page_html: str) -> dict[str, str]:
    """{effective date ISO: URL of the press release} from one year's schedule page."""
    start = page_html.find("<table")
    out = {}
    for row in re.findall(r"<tr.*?</tr>", page_html[start:page_html.find("</table>", start)], flags=re.S):
        day = re.search(r"(\d{2})\.(\d{2})\s*\.(\d{4})", html.unescape(re.sub(r"<[^>]+>", " ", row)))
        for href, text in re.findall(r'<a[^>]+href="([^"]*/file/download/\d+)"[^>]*>(.*?)</a>', row, flags=re.S):
            label = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())
            if day and re.match(r"пресс-\s*релиз", label, flags=re.I):
                url = href if href.startswith("http") else "https://nationalbank.kz" + href
                out.setdefault(f"{day[3]}-{day[2]}-{day[1]}", url)
    return out


def release_text(content: bytes) -> str:
    if content[:4] == b"PK\x03\x04":
        xml = zipfile.ZipFile(io.BytesIO(content)).read("word/document.xml").decode("utf-8")
        return " ".join(html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"</w:p>", " ", xml))).split())
    from fetchers.nbk_survey_pdf import pdf_text
    return pdf_text(content)


def announced_on(text: str, effective: str, rate: float, url: str) -> str:
    """The date in the release's heading, checked against the decision it is linked to."""
    m = DATE_RE.search(text)
    if not m:
        _structural(f"no date in the press release of the decision effective {effective}", url)
    day = date(int(m[3]), MONTHS[m[2]], int(m[1]))
    lead = (date.fromisoformat(effective) - day).days
    if not 0 <= lead <= MAX_LEAD:
        _structural(f"the release is dated {day}, {lead} days before the effective date {effective}", url)
    if rate not in {float(x.replace(",", ".")) for x in re.findall(r"(\d{1,2}(?:[.,]\d+)?)\s*%", text)}:
        _structural(f"the release does not state the rate {rate} % effective {effective}", url)
    return day.isoformat()


def load_table() -> dict[str, dict]:
    """{effective date: row}"""
    if not TABLE.exists():
        return {}
    with TABLE.open(encoding="utf-8", newline="") as f:
        return {r["effective"]: r for r in csv.DictReader(f)}


def _write_table(rows: dict[str, dict]) -> None:
    with TABLE.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows[d] for d in sorted(rows))


def update_table(years, archive: bool = True) -> tuple[dict[str, dict], list[str]]:
    """(the table, effective dates added): the decisions of these years' schedule pages that the table lacks."""
    rows, today, added = load_table(), date.today(), []
    rubrics = site.schedule_rubrics(site._schedule_page(site.SCHEDULE_ANCHOR_RUBRIC))
    for year in years:
        if year not in rubrics:
            continue
        page, page_url = site._schedule_page(rubrics[year]), site.SCHEDULE_BASE + rubrics[year]
        links = release_links(page)
        for effective, decision in sorted(site.parse_schedule(page).items()):
            if effective in rows:
                if float(rows[effective]["rate"]) != decision["rate"]:
                    _structural(f"the rate effective {effective} is {decision['rate']} on the page, {rows[effective]['rate']} stored", page_url)
                continue
            if effective not in links:
                _structural(f"the decision effective {effective} has no press-release link", page_url)
            content = site._get(links[effective]).content
            day = announced_on(release_text(content), effective, decision["rate"], links[effective])
            if archive:
                name = f"BASE_RATE_PRESS_RELEASE_{day}"
                raw_store.save_raw_bytes(SOURCE, name, today, "docx" if content[:2] == b"PK" else "pdf", content)
                raw_store.write_download_manifest(SOURCE, name, today, {
                    "downloaded_at": datetime.now().isoformat(), "source_url": links[effective], "effective_date": effective})
            rows[effective] = {"announced": day, "effective": effective, "rate": decision["rate"],
                               "corridor_lower": decision["lower"], "corridor_upper": decision["upper"],
                               "press_release_url": links[effective], "press_release_sha256": hashlib.sha256(content).hexdigest()}
            added.append(effective)
    if added:
        _write_table(rows)
    return rows, added


def fetch_base_rate_announced() -> tuple[list[dict], dict]:
    """The rate of every decision, dated by the day it was announced."""
    year = date.today().year
    rows, added = update_table((year - 1, year))
    records = sorted(({"date": r["announced"], "value": float(r["rate"])} for r in rows.values()), key=lambda r: r["date"])
    return records, {
        "frequency": "irregular", "source_url": site.SCHEDULE_BASE + site.SCHEDULE_ANCHOR_RUBRIC,
        "dataset_id": "base-rate press releases",
        "note": "event-dated by the ANNOUNCEMENT of the decision: the date in the heading of NBK's press release, linked from the "
                "schedule page. Same decisions and rates as BASE_RATE, which is dated by the day the rate takes effect (0-5 days "
                "later). Both dates, the corridor and the link of each release: data/reference/nbk_base_rate_decisions.csv. "
                f"Decisions added in this run: {', '.join(added) or 'none'}.",
    }

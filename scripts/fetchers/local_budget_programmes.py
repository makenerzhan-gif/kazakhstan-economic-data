"""Subsidies to agriculture in the local budgets, by region and year: plan and payment of three budget programmes
(added 2027-01-02).

There is no single table «region x programme»: each region's finance department posts its own report on the
execution of its budget on gov.kz («Отчет об исполнении бюджета области на 1 января Y+1 года»), in its own file
format, and not for every year. The programmes (Unified Budget Classification, order of Minfin No. 403 of 2014-09-18):
  FERTILISER  047 (in the cities of republican significance 044): «Субсидирование стоимости удобрений»
  INVESTMENT  050: «Возмещение части расходов, понесенных субъектом АПК, при инвестиционных вложениях»
  INTEREST    056: «Субсидирование ставок вознаграждения при кредитовании, а также лизинге ...»
A row is taken only if BOTH its code and its name fit: in the cities 047 is another programme, and the same names
stand under other codes among the targeted transfers and development projects.

Four stages, thousand tenge as printed: approved (утверждённый), specified (уточнённый) and adjusted
(скорректированный) budget, and executed (paid obligations). A stage that a report does not print stays missing.

The year is read from the report itself, never from the document's title: Pavlodar's document 115003, titled «на 1
января 2021 года», holds the report as of 1 January 2022.

Stored: data/reference/local_budget_programmes.csv (the values with the document of each) and
data/reference/local_budget_reports.csv (every file examined, so a run does not download it again). On Wednesdays
a run looks for last year's reports of the regions the table lacks; one request a second.

Two kinds of report: of the region's whole budget («бюджет области», `budget` = region: the oblast with its districts) and
of the oblast budget alone (oblast). The three programmes are run by the oblast's department of agriculture, and wherever
both reports of a year exist the values are equal. In a report of the whole budget the total spending must equal the
Statistical Bulletin's (REGIONAL_BUDGETS_YTD); `total_spending` keeps it for that check.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree

import openpyxl
import requests
import xlrd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fetchers import minfin  # noqa: E402
from lib import dims, raw_store, validation  # noqa: E402

DATASET_ID = "LOCAL_BUDGET_AGRI_SUBSIDIES"
REFERENCE = Path(__file__).resolve().parents[2] / "data" / "reference"
TABLE = REFERENCE / "local_budget_programmes.csv"
REPORTS = REFERENCE / "local_budget_reports.csv"
STAGES = ("approved", "specified", "adjusted", "executed")
STAGE_NAMES = {"approved": "утверждённый бюджет", "specified": "уточнённый бюджет",
               "adjusted": "скорректированный бюджет", "executed": "исполнение"}
FIELDS = ["region", "year", "programme", "code", *STAGES, "budget", "total_spending", "doc_id", "file_url", "member", "sha256"]
REPORT_FIELDS = ["region", "year", "doc_id", "file_url", "result"]
CITIES = {"AST", "ALA", "SHM"}
PROGRAMMES = {  # item: (code in a region, code in a city, name)
    "FERTILISER": ("047", "044", re.compile(r"субсидировани\w* (?:стоимости )?удобрени|тыңайтқыш.*құнын субсидиялау")),
    "INVESTMENT": ("050", "050", re.compile(r"(?:возмещени|субсидировани)\w* части расходов.*инвестиционных вложени|инвестициялар салынған жағдайда агро")),
    "INTEREST": ("056", "056", re.compile(r"субсидировани\w* (?:процентной )?став\w* вознаграждени\w* при кредитовани"
                                         r"|ауыл шаруашылығы малын.*сыйақы мөлшерлемесін субсидиялау")),
}
PROGRAMME_NAMES = {"FERTILISER": "Субсидирование стоимости удобрений", "INVESTMENT": "Возмещение части расходов при инвестиционных вложениях",
                   "INTEREST": "Субсидирование ставок вознаграждения по кредитам и лизингу"}
# the gov.kz pages where each region's finance department (or akimat) posts the reports
PROJECTS = {
    "ABY": ("abay-finance", "abay"), "AKM": ("aqmola-karzhy", "aqmola"), "AKT": ("aktobe-karzhy", "aktobe", "maslihat-aktobe-district"),
    "ALM": ("almobl-karzhy", "almobl"), "ATY": ("atyrau-karzhy", "atyrau", "atyrau-economy"), "ZKO": ("bko-karzhy", "bko", "maslihat-zko"),
    "ZHM": ("zhambyl-karzhy", "zhambyl"), "ZHT": ("zhetysu-finance", "zhetysu-oblysy"),
    "KRG": ("karaganda-finance", "karaganda", "karaganda-goszakup"), "KST": ("kostanai-karzhy", "kostanay", "kostanai-oblys-apparaty"),
    "KZL": ("kyzylorda-economy", "kyzylorda"), "MNG": ("mangystau-fin", "mangystau"),
    "PVL": ("pavlodar-karzhy", "pavlodar"), "SKO": ("sko-karzhy", "sko"), "TRK": ("turkestan-karzhy", "ontustik"),
    "ULT": ("ulytau-finance", "ulytau"), "VKO": ("vko-karzhy", "akimvko"), "AST": ("astana-karzhy", "astana"),
    "ALA": ("almaty-finance-econom", "almaty"), "SHM": ("shymkent-karzhy", "shymkent", "shymkent-maslihat"),
}
SEARCH_WEEKDAY = 2  # Wednesday: update.yml runs on Wednesdays and Saturdays only
PAUSE = 1.0  # seconds between requests to gov.kz
_AS_OF = re.compile(r"(?:на|за)\s+0?1\s*(?:-?о?е)?\s*январ[ья]\s+(20\d\d)|0?1\.0?1\.(20\d\d)")
_FOR_YEAR = re.compile(r"(?:за|на)\s+(20\d\d)\s*(?:год|г\b)")
_OTHER_PERIOD = re.compile(r"(?:на|за)\s+(?:0?1\s*)?(?:феврал|март|апрел|ма[яй]|июн|июл|август|сентябр|октябр|ноябр|декабр)|квартал|полугод|месяц")
_KAZAKH_JANUARY = re.compile(r"(20\d\d) жылғы 0?1 қаңтар")
_HOMOGLYPHS = str.maketrans({"a": "а", "c": "с", "e": "е", "o": "о", "p": "р", "x": "х", "y": "у", "i": "і"})


def _norm(text) -> str:
    return " ".join(str(text if text is not None else "").replace("ё", "е").split()).lower().translate(_HOMOGLYPHS)


def _number(cell) -> float | None:
    if isinstance(cell, bool) or cell is None:
        return None
    if isinstance(cell, (int, float)):
        return float(cell)
    text = re.sub(r"[\s\xa0]", "", str(cell)).replace(",", ".")
    return float(text) if re.fullmatch(r"-?\d+(?:\.\d+)?", text) else None


def report_year(text: str) -> int | None:
    """The full year a heading speaks of: «на 1 января 2023 года» -> 2022, «за 2022 год» -> 2022; None for a part of a year."""
    text = _norm(text)
    if m := _AS_OF.search(text):
        return int(m[1] or m[2]) - 1
    if m := _KAZAKH_JANUARY.search(text):
        return int(m[1]) - 1
    if m := re.search(r"31\.12\.(20\d\d)", text):
        return int(m[1])
    if (m := re.search(r"(20\d\d) жылғы арналған", text)) and "жылдық" in text:  # the annual report has no day in its heading
        return int(m[1])
    if _OTHER_PERIOD.search(text):
        return None
    m = _FOR_YEAR.search(text)
    return int(m[1]) if m else None


def _stage_of(header: str) -> str | None:
    if "%" in header or "процент" in header or header.startswith("исп-е"):
        return None
    if header.startswith("утвержденн") or "бекітілген бюджет" in header:
        return "approved"
    if header.startswith("уточненн") or "нақтыланған бюджет" in header:
        return "specified"
    if header.startswith(("скорректированн", "сводный план финансирования на год")) or "түзетілген бюджет" in header:
        return "adjusted"
    if header.startswith(("исполнение", "кассовое исполнение", "кассалық атқару", "оплаченные обязательства", "факт", "бюджет түсімдерінің атқарылуы")):
        return "executed"
    return None


def stage_columns(rows: list[list]) -> tuple[int, dict[str, int]] | None:
    """(header row, {stage: column}): the first row that names the executed column and at least one plan."""
    for i, row in enumerate(rows[:40]):
        found: dict[str, int] = {}
        for col, cell in enumerate(row):
            if isinstance(cell, str) and (stage := _stage_of(_norm(cell))):
                found.setdefault(stage, col)
        if "executed" in found and len(found) > 1:
            return i, found
    return None


def parse_sheet(rows: list[list], city: bool = False) -> dict | None:
    """{"year", "values": {programme: {"code", stage: value}}, "spending"} of one sheet, None if it is no programme report.
    `spending` is the row «II. Затраты» (thousand tenge), for the check against the Statistical Bulletin."""
    header = stage_columns(rows)
    if header is None:
        return None
    top, columns = header
    first_value = min(columns.values())
    values: dict[str, dict] = {}
    spending = None
    for row in rows[top + 1:]:
        cells = row[:first_value]
        name = next((_norm(c) for c in reversed(cells) if isinstance(c, str) and len(c.strip()) > 3 and _number(c) is None), "")
        if spending is None and re.match(r"(?:іі\. ?)?(?:затраты|расходы|шығындар)$", name):
            spending = _number(row[columns["executed"]])
        for item, (region_code, city_code, pattern) in PROGRAMMES.items():
            if not pattern.match(name.strip(' "«')):
                continue
            codes = [_number(c) for c in cells if _number(c) is not None]
            code = city_code if city else region_code
            if not codes or codes[-1] != float(code):
                continue
            found = {"code": code, **{s: _number(row[c]) if c < len(row) else None for s, c in columns.items()}}
            if item in values and values[item] != found:
                validation_error(f"programme {code} stands twice in one report with different values: {values[item]} and {found}")
            values[item] = found
    if not values:
        return None
    heading = " ".join(str(c) for r in rows[:top + 1] for c in r if isinstance(c, str))
    return {"year": report_year(heading), "values": values, "spending": spending,
            "budget": "oblast" if re.search(r"областно(?:го|й) бюджет|облыстық бюджет", _norm(heading)) else "region"}


def validation_error(message: str):
    raise validation.StructuralChangeError(f"{DATASET_ID}: {message}")


def _sheets(content: bytes) -> list[list[list]]:
    if content[:2] == b"PK":
        book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        out = []
        for ws in book.worksheets:
            ws.reset_dimensions()
            out.append([list(r) for r in ws.iter_rows(values_only=True)])
        return out
    if content.lstrip()[:5] == b"<?xml":
        return _xml_sheets(content)
    book = xlrd.open_workbook(file_contents=content, logfile=io.StringIO())
    return [[ws.row_values(i) for i in range(ws.nrows)] for ws in book.sheets()]


def _xml_sheets(content: bytes) -> list[list[list]]:
    """«XML Spreadsheet 2003», which Turkestan saves with the extension .xls."""
    ss = "{urn:schemas-microsoft-com:office:spreadsheet}"
    out = []
    for table in ElementTree.fromstring(content.lstrip()).iter(f"{ss}Table"):
        rows: list[list] = []
        for row in table.iter(f"{ss}Row"):
            cells: list = []
            for cell in row.iter(f"{ss}Cell"):
                cells += [None] * (int(cell.get(f"{ss}Index", len(cells) + 1)) - 1 - len(cells))
                data = cell.find(f"{ss}Data")
                cells.append(None if data is None else "".join(data.itertext()))
                cells += [None] * int(cell.get(f"{ss}MergeAcross", 0))
            rows.append(cells)
        out.append(rows)
    return out


def _zip_name(info: zipfile.ZipInfo) -> str:
    """Russian names in a zip without the UTF-8 flag are cp866, which zipfile reads as cp437."""
    if info.flag_bits & 0x800:
        return info.filename
    try:
        return info.filename.encode("cp437").decode("cp866")
    except UnicodeError:
        return info.filename


def _unpack_with_program(content: bytes, ext: str) -> list[tuple[str, bytes]]:
    """The files of a rar, 7z or tar archive, from the first program that opens it. 7z without its rar codec writes empty files."""
    system_tar = Path("C:/Windows/System32/tar.exe")  # libarchive; GNU tar reads neither format
    programs = [("bsdtar", shutil.which("bsdtar") or (str(system_tar) if system_tar.exists() else None)),
                *((name, shutil.which(name)) for name in ("7z", "unar", "unrar"))]
    tried = []
    for name, tool in programs:
        if tool is None:
            continue
        with tempfile.TemporaryDirectory() as tmp:
            packed, out = Path(tmp) / f"a.{ext}", Path(tmp) / "out"
            packed.write_bytes(content)
            out.mkdir()
            command = {"bsdtar": [tool, "-xf", str(packed), "-C", str(out)], "7z": [tool, "x", "-y", f"-o{out}", str(packed)],
                       "unar": [tool, "-q", "-f", "-D", "-o", str(out), str(packed)], "unrar": [tool, "x", "-y", str(packed), f"{out}/"]}[name]
            try:
                subprocess.run(command, check=True, capture_output=True, timeout=120)
            except (subprocess.SubprocessError, OSError):
                tried.append(name)
                continue
            files = [(p.relative_to(out).as_posix(), p.read_bytes()) for p in sorted(out.rglob("*")) if p.is_file()]
        if files and all(body for _, body in files):
            return files
        tried.append(name)
    raise RuntimeError(f"no program opened the .{ext} archive (tried: {', '.join(tried) or 'none installed'})")


def unpack(content: bytes, ext: str) -> list[tuple[str, bytes]]:
    """(name, content) of the workbooks in a document's file: itself, or the members of an archive."""
    if ext in ("xls", "xlsx"):
        return [("", content)]
    wanted = re.compile(r"(?:^|/)(?!~)[^/]*\.xlsx?$", re.I)
    if ext == "zip":
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            return [(n, z.read(i)) for i in z.infolist() if wanted.search(n := _zip_name(i))]
    if ext in ("rar", "7z", "tar"):
        return [(n, body) for n, body in _unpack_with_program(content, ext) if wanted.search(n)]
    return []


def read_file(content: bytes, ext: str, region: str, year: int) -> tuple[dict, str] | tuple[None, str]:
    """(best report of the file, its name in the archive), or (None, the reason). The best one prints most stages."""
    best, reason = None, "no programme rows"
    for member, body in unpack(content, ext):
        for rows in _sheets(body):
            report = parse_sheet(rows, city=region in CITIES)
            if report is None:
                continue
            if report["year"] not in (None, year):  # None: the heading names no year, and the document's title does
                reason = f"the file is for {report['year']}"
                continue
            size = sum(v is not None for p in report["values"].values() for v in p.values()) + (report["spending"] is not None) / 2
            if best is None or size > best[0]:
                best = (size, report, member)
    return (best[1], best[2]) if best else (None, reason)


def problems(report: dict) -> list[str]:
    """Values that cannot be right: a payment above the adjusted budget, a negative sum."""
    out = []
    for item, v in report["values"].items():
        for stage in STAGES:
            if v.get(stage) is not None and v[stage] < 0:
                out.append(f"{item}: {stage} is negative ({v[stage]})")
        if v.get("executed") is not None and v.get("adjusted") is not None and v["executed"] > v["adjusted"] * 1.001 + 1:
            out.append(f"{item}: executed {v['executed']} exceeds the adjusted budget {v['adjusted']}")
    return out


def is_annual_report(title: str, year: int) -> bool:
    t = _norm(title)
    return "исполнен" in t and report_year(t) == year and not re.search(
        r"гражданск|сельск|поселк|закуп|доход|налог|район|план|управлени|мониторинг|аудит|рекомендаци", t)


def _load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _write(path: Path, fields: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def _text(value: float) -> str:
    text = f"{value:.5f}".rstrip("0").rstrip(".")
    return text or "0"


def kind_of_budget(report: dict, region: str, title: str) -> str:
    """"region" or "oblast": some files carry no heading, and then the document's title says which budget it is."""
    if region in CITIES:
        return "region"
    return "oblast" if "областного бюджет" in _norm(title) else report["budget"]


@lru_cache(maxsize=1)
def _bulletin() -> dict[tuple[str, str], float]:
    return {(r["region"], r["date"]): float(r["value"]) * 1000 for r in dims.load_processed("REGIONAL_BUDGETS_YTD") if r["item_code"] == "EXP"}


def bulletin_spending(region: str, year: int) -> float | None:
    """The region's total spending of the year in the Statistical Bulletin (REGIONAL_BUDGETS_YTD), thousand tenge."""
    return _bulletin().get((region, f"{year}-12-01"))


def table_rows(report: dict, region: str, year: int, doc_id, url: str, member: str, content: bytes) -> list[dict]:
    return [{"region": region, "year": year, "programme": item, "code": v["code"],
             **{s: "" if v.get(s) is None else _text(v[s]) for s in STAGES},
             "budget": report["budget"], "total_spending": "" if report["spending"] is None else _text(report["spending"]),
             "doc_id": doc_id, "file_url": url, "member": member, "sha256": hashlib.sha256(content).hexdigest()}
            for item, v in sorted(report["values"].items())]


def _documents(region: str) -> list[dict]:
    docs = {}
    for project in PROJECTS[region]:
        for doc in minfin._list_documents(projects=f"eq:{project}", title="исполнени"):
            docs[doc["id"]] = doc
        time.sleep(PAUSE)
    return sorted(docs.values(), key=lambda d: d.get("created_date") or "", reverse=True)


def update_table(year: int) -> tuple[list[dict], list[str], list[str]]:
    """(table, regions added, warnings): the reports for `year` of the regions the table lacks."""
    rows, seen, added, warnings = _load(TABLE), _load(REPORTS), [], []
    have = {r["region"] for r in rows if int(r["year"]) == year}
    examined = {r["file_url"] for r in seen}
    today = date.today()
    for region in sorted(set(PROJECTS) - have):
        try:
            documents = _documents(region)
        except (requests.RequestException, ValueError) as exc:
            warnings.append(f"{region}: the list of documents was not read ({exc})")
            continue
        for doc in documents:
            if region in have or not is_annual_report(doc.get("title") or "", year):
                continue
            for file in (doc.get("full_text") or []) + (doc.get("other_files") or []):
                path = file.get("document") or ""
                ext, url = path.rsplit(".", 1)[-1].lower(), minfin.GOV_KZ_BASE + path
                if url in examined or ext not in ("xls", "xlsx", "zip", "rar", "7z", "tar") or region in have:
                    continue
                try:
                    content = minfin._download(path)
                    time.sleep(PAUSE)
                    report, member = read_file(content, ext, region, year)
                except validation.StructuralChangeError:
                    raise
                except Exception as exc:  # noqa: BLE001 -- one region's odd file must not stop the others; it is tried again
                    warnings.append(f"{region}: document {doc['id']} was not read ({exc})")
                    continue
                result = member if report is None else "; ".join(problems(report)) or "ok"
                seen.append({"region": region, "year": year, "doc_id": doc["id"], "file_url": url, "result": result})
                examined.add(url)
                if result != "ok":
                    continue
                report["budget"] = kind_of_budget(report, region, doc.get("title") or "")
                printed, bulletin = report["spending"], bulletin_spending(region, year)
                if report["budget"] == "region" and printed and bulletin and abs(printed / bulletin - 1) > 0.001:
                    warnings.append(f"{region} {year}: total spending is {printed:.0f} thousand tenge in the report, {bulletin:.0f} in the bulletin")
                name = f"{DATASET_ID}_{region}_{year}"
                raw_store.save_raw_bytes("minfin", name, today, ext, content)
                raw_store.write_download_manifest("minfin", name, today, {
                    "downloaded_at": datetime.now().isoformat(), "source_url": url, "doc_id": doc["id"]})
                rows += table_rows(report, region, year, doc["id"], url, member, content)
                have.add(region)
                added.append(region)
    rows.sort(key=lambda r: (r["region"], int(r["year"]), r["programme"]))
    seen.sort(key=lambda r: (r["region"], int(r["year"]), str(r["doc_id"]), r["file_url"]))
    _write(TABLE, FIELDS, rows)
    _write(REPORTS, REPORT_FIELDS, seen)
    return rows, added, warnings


def to_records(rows: list[dict]) -> list[dict]:
    """Million tenge, dated 31 December; a stage the report does not print gives no record."""
    return [{"date": f"{r['year']}-12-31", "region": r["region"], "item_code": f"{r['programme']}.{s.upper()}",
             "item_name": f"{PROGRAMME_NAMES[r['programme']]}: {STAGE_NAMES[s]}", "value": round(float(r[s]) / 1000, 6)}
            for r in rows for s in STAGES if r[s] != ""]


def fetch(ds: dict) -> tuple[list[dict], dict]:
    year = date.today().year - 1
    # the search is some 45 requests to a slow site for a yearly figure: once a week
    rows, added, warnings = update_table(year) if date.today().weekday() == SEARCH_WEEKDAY else (_load(TABLE), [], [])
    return to_records(rows), {
        "source_url": "https://www.gov.kz", "dataset_id": "reports of the regions on the execution of their budgets",
        "warnings": warnings,
        "note": f"{ds['note']} Regions with a {year} report: {', '.join(sorted({r['region'] for r in rows if int(r['year']) == year})) or 'none yet'}"
                f"; added in this run: {', '.join(added) or 'none'}.",
    }

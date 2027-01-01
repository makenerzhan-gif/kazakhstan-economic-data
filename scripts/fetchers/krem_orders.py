"""Tariff levels read in the attached orders of КРЕМ and its departments (KREM_TARIFF_LEVELS, added 2027-01-01).

The listing read by fetchers/krem_tariffs.py gives a decision its date, region, company and service from the title; the level is
only in the attached order, a SCAN (PDF, or a .docx holding page images). This module reads the scan:
  text    page images at 300 dpi, the ruling lines of the tables removed (with them tesseract loses most figures), tesseract
          with the Russian model; files with a text layer are read as they are.
  level   the tariff estimate (тарифная смета) closes with three rows: income, volume of services, tariff. A level is taken only
          where income / volume gives the tariff printed below (ESTIMATE) -- a misread digit breaks the identity. Where the order
          has no estimate, the tariff named in its text is taken if it is named at least twice (the Kazakh and the Russian half,
          or the text and the annex) or the file has a text layer (TEXT).
  zero    an order that changes the estimate «без повышения тарифа» / «без изменения действующих тарифов» leaves the level as it
          is: a decision with a change of 0 % (NO_CHANGE).
          A level printed by two rows of the order (two annexes, or its two languages) is taken as well (PRINTED_TWICE).
Everything else stays unread, with the reason counted.

metadata/krem/orders_read.csv keeps what was read of every order: the files of 2017-2026 (2 857) were read on 2027-01-01; each run reads the new
ones (refresh(), at most BATCH files and BUDGET seconds) where tesseract is installed, as in the update workflow.

The CHANGE of a decision (change_of()) is the level against the last one read for the same region, company, service and OBJECT --
a company may hold several tariffs of one service (drinking and technical water, two villages), told apart by the words of the
title. An estimate of several years is read in the column of the year the decision takes effect in; where the columns cannot be
put to years the level is stored and no change is computed.
"""
from __future__ import annotations

import csv
import gzip
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
import zipfile
from datetime import date
from pathlib import Path

import requests

from fetchers import krem_tariffs as krem

NUMBER = re.compile(r"(?<![\d.,])\d{1,3}(?: \d{3})+(?:[.,]\d{1,4})?(?![\d])|(?<![\d.,])\d+(?:[.,]\d{1,4})?(?![\d])")
# what tesseract makes of the words: «Веего», «Тарнф», «Объём», «0бъем»; the row number in front is noise
INCOME = re.compile(r"в[се]его доход|доход\w*,? (?:всего|с уч[её]том)|доход\w* за минусом|итого доход|всего доход|\bдоход\b", re.I)
VOLUME = re.compile(r"[о0]б[ъьтв]?[её]м\w* (?:оказ|предост|гредост|услуг|реализ|регулир|отпу|перед|транспорт|полез|воды|сточн|тепл|товар|газа|электр|подач)|"
                    r"полезн\w* отпуск|[о0]б[ъьтв]?[её]м\w*,? (?:всего|тыс|т\.)|натуральн\w* (?:показател|выражени)|всего отпу|"
                    r"объ[её]м\w*\W*(?:тыс\.? ?)?(?:гкал|м3|куб|кв)", re.I)
TARIFF = re.compile(r"тари[фо]\w*|тарнф\w*|тарвф\w*", re.I)
NOT_A_LEVEL = re.compile(r"№|приказ|правил|формировани|утвержден|пункт|статьи|смет[аыу]|естественн|жылғы|жылгы|бекит|кагид|монополи", re.I)
UNIT_TEXT = (r"(?:тенге|теңге|теңгені|тг)\.?\s*(?:/|за|\\|\|)?\s*(?:1|один|одну|l|\|)?\s*"
             r"(м ?[3?]|м³|мз|куб\w*\.?\s*м\w*|гкал|кал|кв[тг]\W{0,2}ч\w*|квт\W{0,3}(?:час|сағ|саг)\w*|тыс\.?\s*(?:м ?[3?]|м³|мз|куб\w*\.?\s*м\w*)|1000\s*(?:м ?[3?]|м³|мз|куб\w*\.?\s*м\w*))")
STATED = re.compile(r"(\d{1,3}(?:[  ]\d{3})+(?:[.,]\d{1,4})?|\d+(?:[.,]\d{1,4})?)\s*(?:\([^)]{0,80}\)\s*)?" + UNIT_TEXT, re.I)
# the Kazakh half names the unit first: «ККС-сыз 1 кВт-сағ үшін 3,68 теңге»
STATED_KAZAKH = re.compile(r"(?:1|бір|бр|\||l)\s*(текше метр|м ?[3?]|гкал|кв[тг]\W{0,2}са\w+|кв[тг]\W{0,2}ч\w*|1000\s*(?:м ?3|текше метр)|мың\s*(?:м ?3|текше метр))"
                           r"[^\d]{0,30}(\d{1,3}(?: \d{3})+(?:[.,]\d{1,4})?|\d+[.,]\d{1,4})\s*(?:тенге|теңге)", re.I)
NO_CHANGE = re.compile(r"без (?:повышени|увеличени|изменени|пересмотр)\w*\s+(?:\w+\s+){0,3}?(?:тариф|цен)|"
                       r"без (?:повышени|увеличени)\w* (?:уровн\w+ )?(?:утвержд[её]нн\w+ |действующ\w+ )?тариф|"
                       r"не привод\w+ к (?:повышени|увеличени)\w* тариф", re.I)
# plausible levels by service, KZT per unit without VAT: guards against a wrong row, not against a wrong digit
UNITS = {"HEAT": ("тенге/Гкал", 100, 150_000), "WATER": ("тенге/м3", 0.5, 6_000), "WATER_BULK": ("тенге/м3", 0.005, 3_000),
         "SEWER": ("тенге/м3", 0.5, 6_000), "ELEC_TRANS": ("тенге/кВт·ч", 0.05, 100), "ELEC_SUPPLY": ("тенге/кВт·ч", 0.05, 150),
         "GAS_DISTR": ("тенге/1000 м3", 50, 60_000), "GAS_TRANS": ("тенге/1000 м3", 50, 60_000), "GAS_STORAGE": ("тенге/1000 м3", 50, 60_000),
         "GAS_RETAIL": ("тенге/1000 м3", 500, 150_000), "HOT_WATER": ("тенге/м3", 5, 6_000)}
WINDOW = 14             # lines between the income row and the tariff row: a few consumer groups at most
TOLERANCE = 0.0015      # of income / volume against the printed tariff, widened by the rounding of small volumes and tariffs


def _value(s: str) -> float:
    return float(s.replace(" ", "").replace(" ", "").replace(",", "."))


def numbers(line: str) -> list[float]:
    """Every reading of the figures of a line, in order. «2 21 518,44» gives 21 518.44; a run of groups that could be one number
    or two («1 549 302 1 549 034») is read as thousands."""
    return [_value(m) for m in NUMBER.findall(line.replace(" ", " ").replace("|", "  "))]


def readings(line: str) -> list[list[float]]:
    """The figures of a line, each with the values it may stand for when stray marks stuck to it: 21 518.44 may be 1 518.44
    («2 1 518,44»), a figure without its comma is 100 times less."""
    out = []
    for m in NUMBER.findall(line.replace(" ", " ").replace("|", "  ")):
        v = [_value(m)]
        groups = m.split(" ")
        shorter = [" ".join(groups[1:])] if len(groups) > 1 else []
        if len(groups[0]) > 1:
            shorter.append(" ".join([groups[0][1:], *groups[1:]]))
        v += [_value(x) for x in shorter if len(re.sub(r"\D", "", x)) >= 4 and x[0].isdigit()]
        if "," not in m and "." not in m and len(re.sub(r"\D", "", m)) >= 4:
            v.append(_value(m) / 100)
        out.append(v)
    return out


def _agree(tariff: float, income: float, volume: float) -> bool:
    if not (tariff > 0 and income > 0 and volume > 0):
        return False
    tolerance = max(TOLERANCE, 0.0051 / volume, 0.0051 / tariff)
    return any(abs(income / volume * k / tariff - 1) <= min(tolerance, 0.02) for k in (1.0, 1000.0, 0.001))


def _repaired(figure: str, incomes: list[float], volumes: list[float], low: float, high: float) -> float | None:
    """The printed tariff with one digit changed, where that alone makes income / volume agree («21 518,44» for 11 518,44)."""
    digits = [i for i, c in enumerate(figure) if c.isdigit()]
    if len(digits) < 4:
        return None
    hits = set()
    for i in digits:
        for d in "0123456789":
            v = _value(figure[:i] + d + figure[i + 1:])
            if d != figure[i] and low <= v <= high and any(_agree(v, r, q) for r in incomes for q in volumes):
                hits.add(v)
    return hits.pop() if len(hits) == 1 else None


def estimate_service(lines: list[str], i: int) -> str | None:
    """The service of the estimate the row i belongs to: named under the nearest «Тарифная смета …» heading above it."""
    for j in range(i, -1, -1):
        if re.search(r"^.{0,12}тарифн\w+ смет\w+", lines[j], re.I):
            found = krem.services_in(" ".join(lines[j:j + 4]))
            if len(found) == 1:
                return found[0]
            if found:
                return None
    return None


def estimate_levels(text: str, service: str, single_service: bool = True) -> list[dict]:
    """[{levels, line}] -- the tariff rows of the estimates whose figures satisfy income / volume = tariff, in page order.
    `levels` has one value per column (year or half-year) that could be checked. In an order on several services a row counts
    for the service its estimate is headed with."""
    _, low, high = UNITS[service]
    lines = [re.sub(r"[ \t]+", " ", x).strip() for x in text.split("\n")]
    lines = [x for x in lines if x]
    out = []
    for i, line in enumerate(lines):
        if not TARIFF.search(line) or NOT_A_LEVEL.search(line):
            continue
        cells = readings(line[TARIFF.search(line).end():])
        if not cells:
            continue
        if not single_service and estimate_service(lines, i) != service:
            continue
        window = lines[max(0, i - WINDOW):i]
        volumes = [v for x in window if VOLUME.search(x) for cell in readings(x[VOLUME.search(x).end():]) for v in cell]
        incomes = [v for x in window if INCOME.search(x) for cell in readings(x[INCOME.search(x).end():]) for v in cell]
        incomes += [a - b for x in window if re.search(r"всего доход", x, re.I) for a in numbers(x)
                    for y in window if re.search(r"необоснованн\w+ полученн", y, re.I) for b in numbers(y) if b < a]
        def checks(t: float) -> bool:
            return low <= t <= high and any(_agree(t, r, v) for r in incomes for v in volumes)
        printed = [cell[0] for cell in cells if low <= cell[0] <= high]
        if len(printed) > 2:                  # several years: every figure as printed, once two of them check
            levels = printed if sum(checks(t) for t in printed) >= 2 else []
        else:
            levels = [next(t for t in cell if checks(t)) for cell in cells if any(checks(t) for t in cell)]
        if not levels and len(cells) <= 2:
            figures = NUMBER.findall(line[TARIFF.search(line).end():].replace("|", "  "))
            fixed = _repaired(figures[-1], incomes, volumes, low, high)
            levels = [fixed] if fixed else []
        if levels:
            out.append({"levels": levels, "line": line})
    return out


def _unit_service(unit: str) -> set[str]:
    u = re.sub(r"\s", "", unit.lower())
    if "кал" in u:
        return {"HEAT"}
    if "кв" in u:
        return {"ELEC_TRANS", "ELEC_SUPPLY"}
    if u.startswith(("тыс", "1000", "мың")):
        return {"GAS_DISTR", "GAS_TRANS", "GAS_STORAGE", "GAS_RETAIL", "WATER_BULK"}
    return {"WATER", "WATER_BULK", "SEWER", "HOT_WATER", "GAS_DISTR", "GAS_RETAIL", "GAS_TRANS"}


def stated_levels(text: str, service: str) -> list[float]:
    """Tariffs named in the text of the order with the unit of the service, in order of appearance, repeats included."""
    unit, low, high = UNITS[service]
    flat = re.sub(r"\s+", " ", text.replace(" ", " "))
    out = []
    pairs = [(m.start(), m.group(1), m.group(2)) for m in STATED.finditer(flat)]
    pairs += [(m.start(), m.group(2), m.group(1)) for m in STATED_KAZAKH.finditer(flat)]
    for _, figure, measure in sorted(pairs):
        if service not in _unit_service(measure):
            continue
        v = _value(figure)
        if re.fullmatch(r"20[1-3]\d|\d", figure):       # «… на 2026 год …», «тенге/м 3»: not the figure of the tariff
            continue
        if unit == "тенге/1000 м3" and not re.match(r"(?:тыс|1000)", measure, re.I):
            v *= 1000
        if service == "WATER_BULK" and re.match(r"(?:тыс|1000)", measure, re.I):
            v /= 1000
        if low <= v <= high:
            out.append(round(v, 6))
    return out


def printed_levels(text: str, service: str, single_service: bool = True) -> list[dict]:
    """[{levels, line}] -- the rows «Тариф …» / «Среднеотпускной тариф …» / «Орташа босату тарифі …» whether or not they check."""
    _, low, high = UNITS[service]
    lines = [x for x in (re.sub(r"[ \t]+", " ", x).strip() for x in text.split("\n")) if x]
    out = []
    for i, line in enumerate(lines):
        m = TARIFF.search(line)
        if not m or NOT_A_LEVEL.search(line) or (not single_service and estimate_service(lines, i) != service):
            continue
        levels = [v for v in numbers(line[m.end():]) if low <= v <= high and v != 3]
        if levels:
            out.append({"levels": levels, "line": line})
    return out


def read_order(text: str, service: str, single_service: bool = True) -> dict:
    """{kind: ESTIMATE | TEXT | NO_CHANGE | None, level, levels, evidence} of one order for one service."""
    if text.startswith("[["):
        digital = text.startswith("[[DIGITAL]]")
        if not digital and not text.lstrip().startswith("[[PAGE]]"):
            return {"kind": None, "reason": "file not read"}
    else:
        digital = False
    flat = re.sub(r"\s+", " ", text)
    still = bool(NO_CHANGE.search(flat))
    found = estimate_levels(text, service, single_service)
    # in an order on two services measured alike nothing tells whose tariff the text names
    stated = stated_levels(text, service) if single_service or service in ("HEAT", "ELEC_TRANS", "ELEC_SUPPLY") else []
    everywhere = numbers(flat)            # the annex repeats the figure of the text, without its unit
    repeated = [v for v in dict.fromkeys(stated) if digital or stated.count(v) >= 2 or everywhere.count(v) >= 2]
    if found:
        levels = found[0]["levels"]
        return {"kind": "ESTIMATE", "level": levels[0], "levels": levels, "no_change": still, "evidence": found[0]["line"][:160],
                "rows": len(found)}
    if len(repeated) > 1:                 # «в размере 3146,32 тенге за Гкал без НДС, в том числе …»: the average, then the groups
        first = re.escape(f"{repeated[0]:.2f}".rstrip("0").rstrip(".").replace(".", ",")[-6:])
        if re.search(first + r"0?\b.{0,70}?(?:в том числе|в т\.ч|с дифференциац|он[ыі][нң] [іи]ш[іи]нде|онын ишинде)", flat, re.I):
            repeated = repeated[:1]
    if repeated:
        return {"kind": "TEXT", "level": repeated[0], "levels": repeated, "no_change": still, "evidence": ""}
    rows = printed_levels(text, service, single_service)
    for row in rows:                      # two rows of the order (two annexes, or its two languages) print the same levels
        twin = [r for r in rows if r is not row and r["levels"] == row["levels"]]
        if twin and all(v != int(v) for v in row["levels"][:1]):
            return {"kind": "PRINTED_TWICE", "level": row["levels"][0], "levels": row["levels"], "no_change": still, "evidence": row["line"][:160]}
    if still:
        return {"kind": "NO_CHANGE", "level": None, "levels": [], "no_change": True, "evidence": NO_CHANGE.search(flat).group(0)}
    return {"kind": None, "reason": "no level that checks", "no_change": False}


# ---------------------------------------------------------------------------------------- reading the files
REPO_ROOT = Path(__file__).resolve().parents[2]
STORE = REPO_ROOT / "metadata" / "krem" / "orders_read.csv"
FIELDS = ["id", "service", "method", "period", "levels", "object", "no_change", "evidence"]
FILE_HOST = "https://www.gov.kz"
BATCH, BUDGET = 60, 420          # files and seconds per run; about 40 decisions a month are published
MAX_PAGES = 30


def can_read() -> bool:
    if not (shutil.which("tesseract") and shutil.which("pdftoppm")):
        return False
    try:
        import cv2  # noqa: F401
    except ImportError:
        return False
    return True


def without_rules(img):
    """The page with the ruling lines of its tables painted out."""
    import cv2
    import numpy as np
    bw = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    h, w = bw.shape
    across = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(w // 25, 1), 1)))
    down = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(h // 45, 1))))
    out = img.copy()
    out[cv2.dilate(across | down, np.ones((3, 3), np.uint8)) > 0] = 255
    return out


def ocr_page(path: str) -> str:
    import cv2
    img = cv2.imread(path, 0)
    if img is None:
        return ""
    with tempfile.NamedTemporaryFile(suffix=".png") as clean:
        cv2.imwrite(clean.name, without_rules(img))
        return subprocess.run(["tesseract", clean.name, "-", "-l", "rus", "--psm", "6"], capture_output=True, timeout=180,
                              env={**os.environ, "OMP_THREAD_LIMIT": "1"}).stdout.decode("utf-8", "replace")


def file_text(content: bytes, extension: str) -> str:
    """The text of an order file; [[DIGITAL]] when it has a text layer, [[PAGE]] before every page read by tesseract."""
    with tempfile.TemporaryDirectory() as td:
        path = f"{td}/f.{extension}"
        Path(path).write_bytes(content)
        if extension == "docx":
            z = zipfile.ZipFile(path)
            x = z.read("word/document.xml").decode("utf-8", "replace").replace("</w:tc>", " | ")
            out = "[[DIGITAL]]\n" + re.sub(r"<[^>]+>", "", re.sub(r"</w:tr>|</w:p>", "\n", x))
            images = [n for n in z.namelist() if re.search(r"^word/media/.*\.(?:png|jpe?g|tiff?)$", n, re.I) and z.getinfo(n).file_size > 60_000]
            for k, name in enumerate(images[:MAX_PAGES]):
                page = f"{td}/m{k}.{name.rsplit('.', 1)[1]}"
                Path(page).write_bytes(z.read(name))
                out += "\n[[PAGE]]\n" + ocr_page(page)
            return out
        if extension != "pdf":
            return "[[UNSUPPORTED]]"
        text = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, timeout=60).stdout.decode("utf-8", "replace")
        if len(re.sub(r"\s", "", text)) > 800:
            return "[[DIGITAL]]\n" + text
        subprocess.run(["pdftoppm", "-r", "300", "-gray", "-l", str(MAX_PAGES), path, td + "/q"], timeout=180)
        return "".join("\n[[PAGE]]\n" + ocr_page(str(p)) for p in sorted(Path(td).glob("q*")))


# ---------------------------------------------------------------------------------------- what was read, and the change
PERIOD = re.compile(r"(20[12]\d)\s*[-–—]\s*(20[1-3]\d)")
QUALIFIERS = (("technical", r"техническ\w* вод|хозтехническ|техводоснабж|неочищенн"), ("drinking", r"питьев"), ("treatment", r"очистк\w* сточн|биологическ\w* очистк"),
              ("steam", r"\bпар[ауеом]*\b"), ("production", r"(?:по|на) производств\w*"), ("irrigation", r"орошен|полив"))
_NAME = r"[А-ЯӘІҢҒҮҰҚӨҺ][\w-]+(?: [А-ЯӘІҢҒҮҰҚӨҺ][\w-]+)?"
PLACE = re.compile(r"(?:\bпос[её]л\w*|\bпос\.|\bп\.|\bс\.|\bс[её]л(?:а|о|е|у)?\b|\bаул\w*|\bг\.|\bгород\w*|\bмикрорайон\w*|\bмкр\.?|\bст\.|\bстанци\w+)\s*"
                   rf"({_NAME}(?:(?:, | и |,)(?:с\.|п\.)? ?{_NAME})*)")


def title_object(title: str) -> str:
    """The words of a title that tell one tariff of a company from another: kinds of water, heat or sewage, and places."""
    low = title.lower().replace("ё", "е")
    found = [name for name, pattern in QUALIFIERS if re.search(pattern, low)]
    if re.search(r"снабжени\w* (?:тепл|электр)|сбыт", low) and not re.search(r"передач|распределен", low):
        found.append("supply")
    places = {w.strip().lower()[:7] for m in PLACE.finditer(title) for w in re.split(r", ?| и |с\.|п\.", m.group(1)) if w.strip()}
    return "+".join(found + sorted(places))


def title_period(title: str, count: int) -> str:
    """«2022-2026» when the title names a period of as many years as the estimate has columns."""
    for first, last in PERIOD.findall(title):
        if int(last) - int(first) + 1 == count:
            return f"{first}-{last}"
    return ""


def level_in(row: dict, year: int) -> float | None:
    """The level in force in a year: the only one, or the column of that year. A text that names several tariffs without saying
    which is the average gives none."""
    levels = [float(x) for x in row["levels"].split(";") if x]
    if len(levels) == 1:
        return levels[0]
    if row["period"]:
        k = year - int(row["period"][:4])
        return levels[k] if 0 <= k < len(levels) else None
    return levels[0] if len(set(levels)) == 1 else None


def store_row(doc_id: int, service: str, title: str, got: dict) -> dict:
    levels = got.get("levels") or []
    return {"id": str(doc_id), "service": service, "method": got["kind"] or "", "period": title_period(title, len(levels)) if len(levels) > 1 and got["kind"] != "TEXT" else "",
            "levels": ";".join(f"{v:g}" if v < 1e5 else f"{v:.2f}" for v in levels), "object": title_object(title),
            "no_change": "1" if got.get("no_change") else "", "evidence": re.sub(r"\s+", " ", got.get("evidence") or got.get("reason") or "")[:160]}


def load_store() -> dict[tuple[str, str], dict]:
    if not STORE.exists():
        return {}
    with STORE.open(encoding="utf-8", newline="") as f:
        return {(r["id"], r["service"]): r for r in csv.DictReader(f)}


def save_store(rows: dict[tuple[str, str], dict]) -> None:
    with STORE.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows[k] for k in sorted(rows, key=lambda k: (int(k[0]), k[1])))


DECISION = re.compile(r"^([A-Z]+)\.([A-Z_]+)\.([A-Z_]+)\.D(\d+)$")


def refresh(records: list[dict], documents: list[dict], today: date | None = None) -> list[str]:
    """Read the files of the decisions not read yet; returns the warnings. `documents`: entries of the gov.kz listing."""
    store = load_store()
    wanted: dict[str, list[str]] = {}
    for r in records:
        m = DECISION.match(r["item_code"])
        if m and (m.group(4), m.group(2)) not in store:
            wanted.setdefault(m.group(4), []).append(m.group(2))
    by_id = {str(d["id"]): d for d in documents if "id" in d}
    todo = [i for i in sorted(wanted, key=int, reverse=True) if i in by_id and _files(by_id[i])]
    if not todo:
        return []
    if not can_read():
        return [f"{len(todo)} orders not read: tesseract, poppler or opencv is not installed (fetchers/krem_orders.py)"]
    session, started, read, warnings = requests.Session(), time.time(), 0, []
    session.headers["User-Agent"] = "Mozilla/5.0"
    for doc_id in todo[:BATCH]:
        if time.time() - started > BUDGET:
            break
        url = _files(by_id[doc_id])[0]
        try:
            r = session.get(FILE_HOST + url, timeout=90)
            if r.status_code == 429:                       # the host asks to wait: the rest is read by the next run
                warnings.append("gov.kz answered 429 to an order file; reading stopped")
                break
            if r.status_code == 404:                       # removed from the site: recorded, so it is not asked for again
                text = "[[HTTP 404]]"
            else:
                r.raise_for_status()
                text = file_text(r.content, url.rsplit(".", 1)[-1].lower())
        except (zipfile.BadZipFile, KeyError):             # a damaged file stays damaged
            text = "[[ERROR]]"
        except (requests.RequestException, subprocess.SubprocessError) as exc:
            warnings.append(f"order {doc_id} not read: {type(exc).__name__}")
            continue
        for service in wanted[doc_id]:
            title = re.sub(r"\s+", " ", by_id[doc_id].get("title") or "")
            single = len(krem.services_in(title)) <= 1
            store[(doc_id, service)] = store_row(int(doc_id), service, title, read_order(text, service, single) if service in UNITS
                                                 else {"kind": None, "reason": "service without a unit"})
        read += 1
        time.sleep(0.7)
    save_store(store)
    left = len(todo) - read
    return warnings + [f"orders read in this run: {read}" + (f", left for the next: {left}" if left else "")]


def _files(doc: dict) -> list[str]:
    return [f for f in (doc.get("files") or [x.get("document") for x in doc.get("full_text") or []]) if f]


# steps outside are another tariff of the company (another service area, supply without transmission), not a decision's size
MIN_CHANGE, MAX_CHANGE = -50.0, 100.0
MAX_GAP_DAYS = 3 * 366


def _company(record: dict) -> str:
    parts = record["item_name"].split(" | ")
    name = next((p for p in parts[2:4] if "«" in p), "")
    return re.sub(r"[^\w]", "", name.lower().replace("ё", "е"))


def changes(records: list[dict], store: dict | None = None) -> dict[str, tuple[float, str]]:
    """{item_code: (change in %, how it was found)} of the decisions whose order gives it."""
    store = load_store() if store is None else store
    chains: dict[tuple, list] = {}
    out: dict[str, tuple[float, str]] = {}
    for r in records:
        m = DECISION.match(r["item_code"])
        row = store.get((m.group(4), m.group(2))) if m else None
        if not row:
            continue
        if row["no_change"] and m.group(3) in ("AMEND", "ORDER"):
            out[r["item_code"]] = (0.0, "0 %: смета изменена без повышения тарифа (по тексту приказа)")
        level = level_in(row, int(r["date"][:4]))
        company = _company(r)
        if level is not None and company:
            order = re.search(r" от (\d{4}-\d\d-\d\d)", r["item_name"])
            chains.setdefault((r["region"], company, m.group(2), row["object"]), []).append(
                (order.group(1) if order else r["date"], r["date"], int(m.group(4)), m.group(3), level, r["item_code"]))
    for chain in chains.values():
        chain.sort()
        for k, (signed, starts, _, kind, level, code) in enumerate(chain):
            before = [c for c in chain[:k] if c[3] != "TEMP_COMP" and c[1] < starts]      # a temporary tariff is not a base
            if code in out or not before:
                continue
            base = before[-1]
            # two levels decided for one month: two tariffs the title does not tell apart
            if len({c[4] for c in before if c[1] == base[1]}) > 1 or len({c[4] for c in chain if c[1] == starts and c[3] == kind}) > 1:
                continue
            gap = (date.fromisoformat(starts) - date.fromisoformat(base[1])).days
            change = 100 * (level / base[4] - 1)
            if kind == "TEMP_COMP" and change > 0:           # it pays consumers back: a rise means another base
                continue
            if gap <= MAX_GAP_DAYS and MIN_CHANGE <= change <= MAX_CHANGE:
                out[code] = (round(change, 2), f"{base[4]:g} -> {level:g} ({change:+.1f} %) по приказам")
    return out


UNSIZED = re.compile(r"снижение, размер не указан|размер изменения не указан")
SIZED = re.compile(r"[\d.]+ -> [\d.]+ \([-+\d.]+ %\) по приказам|0 %: смета изменена без повышения тарифа \(по тексту приказа\)")


def apply_changes(records: list[dict], store: dict | None = None) -> int:
    """Put the changes read in the orders into their decisions, in place; returns how many have one. A decision whose change
    is no longer found goes back to «размер изменения не указан»."""
    found = changes(records, store)
    for r in records:
        if not DECISION.match(r["item_code"]):
            continue
        if r["item_code"] in found:
            r["value"], how = found[r["item_code"]]
            pattern = SIZED if SIZED.search(r["item_name"]) else UNSIZED
            r["item_name"] = pattern.sub(lambda _: how, r["item_name"], count=1)
        elif SIZED.search(r["item_name"]):
            r["value"] = math.nan
            r["item_name"] = SIZED.sub("размер изменения не указан", r["item_name"], count=1)
    return len(found)


def level_records(decisions: list[dict], store: dict | None = None) -> list[dict]:
    """KREM_TARIFF_LEVELS: the level of every order that gives one for the year it takes effect in."""
    store = load_store() if store is None else store
    how = {"ESTIMATE": "сверено со сметой: доход / объём", "TEXT": "по тексту приказа", "PRINTED_TWICE": "напечатан дважды"}
    out = []
    for r in decisions:
        m = DECISION.match(r["item_code"])
        row = store.get((m.group(4), m.group(2))) if m else None
        level = level_in(row, int(r["date"][:4])) if row else None
        if level is None:
            continue
        parts = r["item_name"].split(" | ")
        company = next((p for p in parts[2:4] if "«" in p), "")
        out.append({"date": r["date"], "region": r["region"], "item_code": r["item_code"], "value": level, "item_name": " | ".join(
            x for x in (parts[0], parts[1], company, f"{UNITS[m.group(2)][0]} без НДС", how[row["method"]],
                        f"по годам {row['period']}: {row['levels'].replace(';', '; ')}" if row["period"] else "", parts[-1]) if x)})
    return out


def fetch(ds: dict) -> tuple[list[dict], dict]:
    """The levels behind the stored TARIFF_DECISIONS; the files are read by krem_tariffs.fetch (refresh)."""
    store = load_store()
    records = level_records(krem._stored(), store)
    by_method: dict[str, int] = {}
    for row in store.values():
        by_method[row["method"] or "unread"] = by_method.get(row["method"] or "unread", 0) + 1
    return records, {"frequency": ds["frequency"], "source_url": krem.DOCS_URL, "dataset_id": "metadata/krem/orders_read.csv",
                     "warnings": [f"orders by method: {dict(sorted(by_method.items()))}"], "note": ds.get("note", "")}


def listing_documents(raw_dir: Path) -> list[dict]:
    """The entries of the archived listings (data/raw/krem), newer files over older ones."""
    out: dict[int, dict] = {}
    for path in sorted(raw_dir.glob("krem_tariff_documents*.json.gz"), key=lambda p: p.name[-18:]):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            out.update({d["id"]: d for d in json.load(f)})
    return list(out.values())

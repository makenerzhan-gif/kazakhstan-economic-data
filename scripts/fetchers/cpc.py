"""Caspian Pipeline Consortium (КТК): oil loaded at the marine terminal by origin and stoppages of the pipeline
(added 2027-01-01). Source: the consortium's press releases, https://www.cpc.ru/RU/press/releases/<year>/Pages/default.aspx.

CPC_SHIPMENTS_BY_ORIGIN -- tonnes loaded at Yuzhnaya Ozereyevka in a month. From April 2018 to January 2022 CPC published a
    release a month with the split Tengiz / Karachaganak / Kashagan / other Kazakhstan producers / Russia; in 2016-2017
    the total only. Since then it gives yearly totals and no monthly figures. The history is data/reference/
    cpc_shipments_monthly.csv, built by parse_shipments() from the whole archive (1 365 releases, 2009-2026); each run
    reads the releases of this year and the last and adds any month stated again.
CPC_STOPPAGES -- an EVENT dataset, config/cpc_stoppages.yaml: one record per stoppage with a dated start, read in the
    releases by hand. A planned stop of the pipeline is stated in one form («… запущена в работу после 72-часовой
    плановой остановки»), so a new one is added by parse_planned_stop(); any other release whose title speaks of a stop
    and which the file does not know is a warning, to be read and entered.
"""
from __future__ import annotations

import csv
import html
import re
import time
from datetime import date, timedelta
from pathlib import Path

import requests
import yaml

from lib import dims, validation

REPO_ROOT = Path(__file__).resolve().parents[2]
SITE = "https://www.cpc.ru"
HISTORY = REPO_ROOT / "data" / "reference" / "cpc_shipments_monthly.csv"
HEADERS = {"User-Agent": "Mozilla/5.0"}
MONTHS = {m: i + 1 for i, m in enumerate("январь февраль март апрель май июнь июль август сентябрь октябрь ноябрь декабрь".split())}
GENITIVE = {m: i + 1 for i, m in enumerate("января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split())}
PREPOSITIONAL = {m: i + 1 for i, m in enumerate("январе феврале марте апреле мае июне июле августе сентябре октябре ноябре декабре".split())}
_ANY = {**MONTHS, **GENITIVE, **PREPOSITIONAL}
_M = "|".join(sorted(_ANY, key=len, reverse=True))
NUM = r"(\d{1,3}(?: \d{3})+)"
NAMES = {"TOTAL": "Отгрузка нефти на Морском терминале КТК, всего, тонн брутто",
         "TENGIZ": "Отгрузка КТК: нефть месторождения Тенгиз, тонн", "KARACHAGANAK": "Отгрузка КТК: нефть месторождения Карачаганак, тонн",
         "KASHAGAN": "Отгрузка КТК: нефть месторождения Кашаган, тонн", "OTHER_KZ": "Отгрузка КТК: нефть других казахстанских производителей, тонн",
         "KZ": "Отгрузка КТК: нефть казахстанских грузоотправителей, всего, тонн", "RU": "Отгрузка КТК: нефть российских грузоотправителей, тонн"}
STOP_TITLE = re.compile(r"останов|приостан|возобнов|временн\w+ вывод|ВПУ|инцидент|нештатн|внештатн|атак", re.I)
TYPES = {"PLANNED": "плановая остановка", "WEATHER": "шторм", "ATTACK": "атака", "REPAIR": "ремонт", "DEFECT": "повреждение или дефект",
         "SPILL": "разлив нефти", "INSPECTION": "предписание надзора"}
SCOPES = {"PIPELINE": "нефтепровод Тенгиз – Новороссийск", "TERMINAL": "отгрузка на Морском терминале", "PUMP_STATION": "нефтеперекачивающая станция",
          "SPM1": "причальное устройство ВПУ-1", "SPM2": "причальное устройство ВПУ-2", "SPM3": "причальное устройство ВПУ-3"}


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s)).replace("\u200b", "")).strip()


def _n(s: str) -> float:
    return float(s.replace(" ", ""))


def release_body(page: str) -> str:
    """The text of a release without the site's menus and the «Справочно» boilerplate."""
    t = _clean(re.sub(r"(?s)<(script|style).*?</\1>", "", page))
    t = t.rsplit("Контент страницы", 1)[-1] if "Контент страницы" in t else t
    return re.split(r"Справочно:|О компании Общая информация", t)[0].strip()


def parse_shipments(text: str) -> dict[tuple[str, str], float]:
    """{(month, item): tonnes} of one release. The split is taken only when it belongs to one month and adds up to the
    month's total within 1 %; the other Kazakhstan producers are the remainder where the release does not name them."""
    t = re.sub(r"(?<=\d) (?=\d{3}\b)", " ", text).replace("З а ", "За ")
    out: dict[tuple[str, str], float] = {}
    pair = re.search(r"за (\w+) объемы перевалки составили " + NUM + r" тонн\w*, за (\w+) – " + NUM + r" тонн", t)
    if pair:                                                       # «В августе-сентябре 2021 года …»: two months, one split
        year = re.search(r"(20\d\d) год", t).group(1)
        for m, v in ((pair.group(1), pair.group(2)), (pair.group(3), pair.group(4))):
            out[(f"{year}-{_ANY[m]:02d}-01", "TOTAL")] = _n(v)
        return out
    m = re.search(r"(?:\bЗа|По итогам|\bВ) (" + _M + r") (20\d\d) года? [^.]*?(?:\([^)]*\)[^.]*?)?(?:отгружено|перевалено|отгрузка на Морском Терминале составила|перекачено)"
                  r"(?: на экспорт)?(?: нефти)?(?: брутто)? " + NUM + r" тонн", t)
    if not m:
        m = re.search(r"Самым результативным месяцем (20\d\d) года стал (декабрь)[^.]*?перевалено " + NUM + r" тонн", t)
        if m:
            return {(f"{m.group(1)}-12-01", "TOTAL"): _n(m.group(3))}
        return out
    month, total = f"{m.group(2)}-{_ANY[m.group(1)]:02d}-01", _n(m.group(3))
    out[(month, "TOTAL")] = total
    parts = {}
    for item, pattern in (("TENGIZ", NUM + r" тонн\w* – это нефть месторождения Тенгиз"), ("KARACHAGANAK", NUM + r" тонн\w* – нефть месторождения Карачаганак"),
                          ("KASHAGAN", NUM + r" тонн\w* – нефть Кашаганского"),
                          ("RU", r"(?:еще|экспортировали) " + NUM + r" тонн\w*(?: нефти)?(?: брутто| отгруженной| поступил|\.)")):
        hit = re.search(pattern, t)
        if hit:
            parts[item] = _n(hit.group(1))
    if len(parts) == 4:
        rest = total - sum(parts.values())
        stated = re.search(r"(\d{1,3}(?: \d{3})*)(?: \(ноль\))? тонн\w* нефти от других казахстанских", t)
        other = _n(stated.group(1)) if stated else max(rest, 0.0)   # before October 2018 «других производителей» includes Russia
        if abs(rest - other) <= 0.01 * total:
            out.update({(month, k): v for k, v in parts.items()})
            out[(month, "OTHER_KZ")] = other
            out[(month, "KZ")] = other + sum(v for k, v in parts.items() if k != "RU")
    return out


def parse_planned_stop(text: str) -> dict | None:
    """{start, end, hours} of «<день> <месяц> <год> года … запущен… в работу после N-часовой плановой остановки»."""
    m = re.search(r"(\d{1,2}) (" + "|".join(GENITIVE) + r") (20\d\d) года[^.]{0,160}?после (\d{2,3})-часовой плановой остановки", text)
    if not m:
        return None
    end, hours = date(int(m.group(3)), GENITIVE[m.group(2)], int(m.group(1))), int(m.group(4))
    return {"start": end - timedelta(days=round(hours / 24)) if hours >= 24 else end, "end": end, "hours": hours}


def event_records(events: list[dict]) -> list[dict]:
    """One record per stoppage; value = its length in hours as stated, else from the dates, else NaN."""
    out = []
    for e in events:
        kind, scope = e["type"], e["scope"]
        if kind not in TYPES or scope not in SCOPES:
            raise validation.StructuralChangeError(f"cpc_stoppages.yaml: unknown type or scope in {e}")
        start, end = e["start"], e.get("end")
        if end is not None and end < start:
            raise validation.StructuralChangeError(f"cpc_stoppages.yaml: the stoppage of {start} ends before it starts")
        hours = e.get("hours")
        basis = "длительность по релизу"
        if hours is None and end is not None and end > start:
            hours, basis = (end - start).days * 24, "длительность по датам, с точностью до суток"
        elif hours is None:
            basis = "длительность не указана"
        name = (f"{TYPES[kind]} | {SCOPES[scope]} | {start:%d.%m.%Y} – {end.strftime('%d.%m.%Y') if end else 'окончание не указано'} | {basis} | "
                f"{'начало: ' + e['start_basis'] + ' | ' if e.get('start_basis') else ''}{e.get('note', '')} | {e['url']}")
        out.append({"date": start.isoformat(), "region": dims.NATIONAL, "item_code": f"{kind}.{scope}",
                    "item_name": re.sub(r"\s+", " ", name), "value": float(hours) if hours is not None else float("nan")})
    return sorted(out, key=lambda r: (r["date"], r["item_code"]))


def _get(url: str) -> str:
    for attempt in range(3):
        try:
            r = requests.get(url, headers=HEADERS, timeout=60)
            r.raise_for_status()
            return r.content.decode("utf-8", "replace")
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(3)
    raise AssertionError("unreachable")


def listing(year: int) -> dict[str, str]:
    """{release url: title} of a year."""
    page = _get(f"{SITE}/RU/press/releases/{year}/Pages/default.aspx")
    out: dict[str, str] = {}
    for href, text in re.findall(r'(?s)<a[^>]+href="([^"]+/releases/%d/Pages/2[^"]+)"[^>]*>(.*?)</a>' % year, page):
        title = _clean(text)
        if title:
            out.setdefault(href if href.startswith("http") else SITE + href, title)
    return out


_LISTINGS: dict[int, dict[str, str]] = {}


def recent_releases(today: date) -> dict[str, str]:
    """Releases of the last year and this one; the page of a year that has just begun may not exist yet."""
    for year in (today.year - 1, today.year):
        if year not in _LISTINGS:
            try:
                _LISTINGS[year] = listing(year)
            except requests.HTTPError as exc:      # CPC opens a year's page with its first release, some days into January
                if exc.response.status_code != 404 or year != today.year or today.month > 2:
                    raise
                _LISTINGS[year] = {}
    if not _LISTINGS[today.year - 1]:
        raise validation.StructuralChangeError("\n".join([
            "STRUCTURAL CHANGE DETECTED in cpc/press releases", f"WHAT CHANGED: no release of {today.year - 1} on {SITE}/RU/press/releases",
            "ACTION REQUIRED: inspect the page and update scripts/fetchers/cpc.py"]))
    return {**_LISTINGS[today.year - 1], **_LISTINGS[today.year]}


def fetch_shipments(ds: dict, today: date | None = None) -> tuple[list[dict], dict]:
    today = today or date.today()
    with HISTORY.open(encoding="utf-8") as f:
        values = {(r["date"], r["item_code"]): float(r["tonnes"]) for r in csv.DictReader(f)}
    for url, title in recent_releases(today).items():
        if re.search(r"отгрузк\w+ нефти|объем\w* отгрузки|рекорд", title, re.I):
            for key, v in parse_shipments(release_body(_get(url))).items():
                values.setdefault(key, v)
    records = [{"date": d, "region": dims.NATIONAL, "item_code": i, "item_name": NAMES[i], "value": v} for (d, i), v in sorted(values.items())]
    return records, {"frequency": "monthly", "source_url": f"{SITE}/RU/press/releases/Pages/default.aspx", "dataset_id": "press releases",
                     "note": ds.get("note", "")}


def fetch_stoppages(ds: dict, today: date | None = None) -> tuple[list[dict], dict]:
    today = today or date.today()
    doc = yaml.safe_load((REPO_ROOT / ds["file"]).read_text(encoding="utf-8"))
    events, warnings = list(doc["events"]), []
    known = {e["url"] for e in events} | set(doc["read_no_event"])
    for e in events:
        known |= set(e.get("also", []))
    for url, title in recent_releases(today).items():
        if url in known or not STOP_TITLE.search(title):
            continue
        stop = parse_planned_stop(release_body(_get(url)))
        if stop:
            events.append({"type": "PLANNED", "scope": "PIPELINE", "url": url, "note": title, **stop})
        else:
            warnings.append(f"new release to enter in {ds['file']}: «{title}» {url}")
    return event_records(events), {
        "frequency": ds["frequency"], "source_url": f"{SITE}/RU/press/releases/Pages/default.aspx", "dataset_id": ds["file"],
        "warnings": warnings, "note": ds.get("note", "")}



# data/reference/

Static reference tables that no updater refreshes (their sources publish them as one-off
research releases). Written 2026-09-25 for the gravity model of Kazakhstan's trade; the
trade flows, partner GDP/population and tariffs they pair with are item-level datasets in
`config/dims.yaml` (KZ_EXPORTS_BY_PARTNER, WITS_KZ_*, WDI_*, KZ_TARIFF_*), keyed by the
same ISO3 codes.

| File | Rows | Source |
|---|---|---|
| `cepii_geodist_kaz.csv` | 224 partners of Kazakhstan | CEPII GeoDist (Mayer & Zignago 2011), `https://www.cepii.fr/distance/dist_cepii.zip`, rows with `iso_o = KAZ`: `dist` (km between the most populated cities), `distcap` (capitals), `distw`/`distwces` (population-weighted), `contig`, `comlang_off`, `comlang_ethno`, `colony`, `comcol`, `curcol`, `col45`, `smctry` |
| `cepii_gravity_kaz.csv` | 7 009 rows: partner × year, 1992–2021 | CEPII Gravity database V202211 (Conte, Cotterlaz & Mayer 2022), rows with `iso3_o = KAZ`: distances (`distw_harmonic` is the recommended one), contiguity, languages, religion, `col_dep_ever` (a former dependency relation; 0 for every KAZ pair in this release, so the gravity model codes the former USSR itself), `sibling_ever` (both ex-dependencies of the same hegemon, e.g. KAZ–KGZ), `fta_wto`/`rta_type` (trade agreements notified to the WTO), `gatt_d`/`wto_o`/`wto_d` (membership; Kazakhstan joined the WTO on 2015-11-30), `eu_d`, `diplo_disagreement`, `scaled_sci_2021` (Facebook social connectedness). Only years in which the partner existed (`country_exists_d = 1`) are kept; CEPII carries a second, non-existent row for a few split or merged states (DEU, ETH, IDN, MYS, PAK, SDN, VNM, YEM, ANT) |

Kazakhstan's EAEU membership (from 2015; customs union with Russia and Belarus from
2010) shows up in `fta_wto`/`rta_type`. Note that CEPII codes `sibling_ever = 0` for
KAZ–RUS because Russia was the hegemon itself; use `col_dep_ever` for that pair.

## io/

BNS symmetric input-output tables («Затраты - Выпуск», 68 products, sheets 1–10 incl. the
direct-requirements matrix A and the Leontief inverse) and supply-use tables («Ресурсы -
Использование», 125 products × 72 industries, sheets 1–8), 2021–2024, one long gzip CSV per
kind and year (`table, row_no, row_code, row_name, col_no, col_code, col_name, value`;
thousand KZT, coefficients in tables 9–10). Built by `scripts/build_io_tables.py`, which
also writes `editions.csv` (element id, publication date, the L = (I − A)⁻¹ check). BNS's A is
flows divided by total resources at basic prices (output + imports), not by output.

## nf_receipts_kgd_history.csv

National Fund receipts by tax, thousand KZT, year to date (`indicator_id, date, value_thousand_kzt,
source_url`; 1 433 rows, 2002–2025 without 2005–2006): KGD «Динамика поступлений налогов и платежей
в Национальный фонд» (https://kgd.gov.kz/ru/section/dinamika-postupleniy-nalogov-i-platezhey-v-nacionalnyy-fond),
one by-tax workbook per year, read by row label; a workbook is kept only if its tax rows add up to
«ИТОГО по налоговым поступлениям» in every month (2005 does not; there is no 2006 file). Loaded once
on 2026-09-26 by `scripts/load_nf_receipts_history.py` (the page has not been updated since May 2025);
the workbooks are archived as `data/raw/minfin/minfin_nf_receipts_history_kgd_<year>_2026-09-26.*`.
The Minfin fetcher prepends the months before 2018 to the seven `NF_*_YTD` tax series while KGD
equals Minfin in every December both cover (2018–2024: all seven taxes, to the thousand tenge).

## nbk_base_rate_decisions.csv

Every NBK base-rate decision since 2015-09-02 with two dates: `announced` (the date in the heading of the press release) and
`effective` (the day the rate takes effect, the date of BASE_RATE); `rate`, `corridor_lower`, `corridor_upper` (% p.a.),
`press_release_url`, `press_release_sha256`. Unlike the other files here it is kept up to date: the NBK updater adds a row when
the schedule page shows a new decision (scripts/fetchers/nbk_decisions.py). Join to BASE_RATE on `effective`; the series
BASE_RATE_ANNOUNCED holds the same rates dated by `announced`. History loaded 2027-01-02 (93 decisions).

## bns_cpi_history.csv

The national CPI (all goods and services) and its three groups before Taldau, as BNS printed
them (`date, item, measure, value, source_url, source_note`; dates are the first day of the
month; 3 352 rows, 838 per item). `item`: TOTAL (all goods and services), FOOD
(«Продовольственные товары»), NONFOOD («Непродовольственные товары»), SERVICES («Платные
услуги»). For each item: `mom` (previous month = 100) and `ytd` (December of the previous
year = 100) 1991-01 – 2010-12, `yoy` (same month of the previous year = 100) 1994-01 – 2010-12
(nothing year on year was published for 1991–1993). Sources, all on stat.gov.kz, in order of
preference: «Цены в Казахстане за 1991-2021 годы» (element 17216, docx, table 1.1 Dec/Dec with
one column per item, tables 1.3–1.6 m/m for TOTAL, FOOD, NONFOOD, SERVICES), «Цены в Казахстане
в 1991-2000 гг.» (element 21933, pdf pp. 39–45, four columns: m/m, since December, and from
1994 year on year) and the monthly editions of «Индекс потребительских цен в Республике
Казахстан» (publication 166775, May 1999 – December 2010: html to June 2004, xls after). Every
month two or three of them print is the same number in all of them, with one exception kept as
the docx prints it and named in `source_note`: FOOD m/m June 2004, 100.0 in the docx and in the
edition's own m/m table, 99.9 in the edition's summary row «Продукты питания, напитки и
табачные изделия» (`PRINTED_DIFFERENCES` in the loader). The 154 rows per item from 2011-01
(every docx m/m month to 2021-12, and the Decembers of `ytd`/`yoy`) are the overlap with
Taldau 703076: the BNS fetcher prepends only the months before 2011 to CPI, CPI_YTD, CPI_YOY,
CPI_FOOD, CPI_NONFOOD, CPI_SERVICES and their _YOY, and stops if any overlap month differs
(`splice_cpi_history` in `scripts/fetchers/bns.py`). Built by `scripts/load_cpi_history.py`
(2026-09-28; the 142 archives are cached outside the repository, not in `data/raw`); the
identities between the three measures are checked there and in `tests/test_cpi_history.py`.
December on December, TOTAL: 1991 247.1, 1992 3060.8, 1993 2265.0, 1994 1258.3, 1995 160.3,
1996 128.7, 1997 111.2, 1998 101.9, 1999 117.8, 2000 109.8; FOOD: 1991 204.7, 1992 2108.3,
1993 2297.1, 1994 1155.7, 1995 158.7, 1999 120.6; NONFOOD: 1992 3897.8, 1993 1795.6, 1994
1159.9, 1995 133.5; SERVICES: 1992 3019.7, 1993 4143.4, 1994 2522.6, 1995 258.0.

## comtrade_kz_exports_fuels.csv (2026-12-03)

Kazakhstan's exports (UN Comtrade, public preview API, flow X, reporter 398, customs code C00, partner World), value in
USD: all goods (`total_usd`), HS chapter 27 mineral fuels (`hs27_usd`) and HS 2709 crude oil (`hs2709_usd`), 1995-2025.
Request: `https://comtradeapi.un.org/public/v1/preview/C/A/HS?reporterCode=398&period=<year>&flowCode=X&cmdCode=TOTAL,27,2709&customsCode=C00&motCode=0&partner2Code=0&partnerCode=0`.
Read by `EXPORTS_FUELS_SHARE_ANNUAL` / `EXPORTS_OIL_SHARE_ANNUAL` for 1995-2014 only. Where BNS has the year the two agree to
0.3 points in 2015-2019 and 2023-2025; in 2020-2022 Comtrade's total is 12-14 % below BNS's (2020: 41 874 against 47 541
million USD), so from 2015 the BNS sums are used.

## nf_annual_reports.csv (2026-12-03; 2001-2002 добавлены 2026-12-04, файл назывался nf_annual_reports_2004_2007.csv)

«Отчёт о поступлениях и использовании Национального фонда Республики Казахстан» (раздел 1 годового отчёта о формировании и
использовании фонда) за 2001, 2002, 2004, 2005, 2006 и 2007 годы, тыс. тенге, по статьям, как в указах Президента, которыми отчёты
утверждены (№ 867 от 7.05.2002, № 1072 от 21.04.2003, № 1640 от 1.09.2005, № 173 от 5.09.2006, № 343 от 5.06.2007, № 630 от 8.07.2008).
2001: начало периода в отчёте «-» (записано 0); «иные поступления» 98,7 млрд -- в основном средства от продажи доли государства в ТОО
«СП Тенгизшевройл» (674,4 млн долл. с капитализацией); использование -- компенсация потерь местных и республиканского бюджетов 7,5 млрд.
В 2001-2002 строки налогов -- сверхплановые поступления от организаций сырьевого сектора (2001: 88 528 743 тыс. тенге, раздел 3 указа № 867).
Полные тексты указов (раздел 2, баланс и отчёт о
доходах Нацбанка по доверительному управлению, и раздел 3) -- `data/raw/nf_reports/`. Источник: ИПС «Әділет»
(`https://adilet.zan.kz/rus/docs/U<год 2 цифры>000<номер>_`: U050001640_, U060000173_, U070000343_, U080000630_; страница строится на
JavaScript, скачана headless-браузером; 2001-2002 -- с зеркала zakon.uchet.kz: U020000867_, U030001072_).
Определения меняются: в 2001-2005 в фонд шло превышение поступлений от организаций сырьевого сектора над утверждёнными годовыми
объёмами (в 2001-2002 -- по видам налогов, в 2004-2005 -- в основном официальными трансфертами из республиканского бюджета), а с 1.07.2006 -- прямые налоги предприятий нефтяного сектора (КПН, налог на сверхприбыль, бонусы, роялти, доля
РК по СРП, рентный налог на экспорт); в 2006 г. до этой даты шёл прежний механизм. Строки сумм проверяются в `tests/test_nf_reports.py`.
Отчёт за 2003 год утверждён указом № 1381 от 9.06.2004, но к указу в базе не приложен; указ об отчёте за 2008 год не найден
(подробнее -- data/raw/nf_reports/README.md).

## cpc_shipments_monthly.csv

Oil loaded at the CPC marine terminal by origin (`date, item_code, tonnes, source_url`; 293 rows, 2016-11 to 2022-01): read on
2027-01-01 from the consortium's press releases by `scripts/fetchers/cpc.py` (`parse_shipments`). Totals of 2017-12, 2018-03, 2018-12
and 2019-12 are quoted in later releases; 2021-10 is the yearly total less the other eleven months. The file is the history of
CPC_SHIPMENTS_BY_ORIGIN; the fetcher adds any month CPC states again.

## local_budget_programmes.csv, local_budget_reports.csv

Субсидии АПК в местных бюджетах: программы 047 (в городах 044), 050 и 056 по регионам и годам, тыс. тенге, как в отчётах областей об
исполнении бюджета на gov.kz. 86 пар «регион — год» в 18 регионах, 2014-2025; 25 из них (Карагандинская, Кызылординская, Алматы и
часть лет Актюбинской, Атырауской, Костанайской, Мангистауской и Шымкента) -- из отчётов
управлений сельского хозяйства, прочитаны глазами (`adjusted` -- план этих отчётов); пропуск означает «отчёт не найден или не читается», а не
ноль. `budget`: region -- бюджет области с районами, oblast -- только областной бюджет (по этим программам суммы одинаковы);
`total_spending` -- все расходы из того же отчёта, для сверки со Статистическим бюллетенем; `member` -- файл внутри архива. Сами файлы
не сохранены, есть ссылка и sha256. Жетісу за 2024 год прочитан глазами со страницы 138 PDF. Читает и пополняет
`scripts/fetchers/local_budget_programmes.py`; `local_budget_reports.csv` (появится при первом поиске) -- список уже просмотренных файлов.

## bns_group_cpi.csv

Official CPI of the 10 % of the population with the lowest (D01) and the highest (D10) income, with the weights, 2001-2022
(612 rows; `value_published, unit, source_url, source_location, source_sha256` in every row): BNS «Индексы потребительских цен для
групп населения с различным уровнем среднедушевых денежных доходов» (stat.gov.kz, listings name=28171 and name=168466), 22 December
editions. `measure`: `yoy` (December on December), `avg_yoy` (year on year), `to_base` (base year in `unit`), `weight` (% of the group's
basket). BNS stopped the publication after December 2022. Read 2027-01-02 in the project kz-household-distribution
(`scripts/extract_official.py`); the files are not archived here. The header of the 2003 edition misprints the year as 2002 (`note`).
Served as CPI_BY_INCOME_DECILE_DEC, CPI_BY_INCOME_DECILE_AVG and CPI_WEIGHTS_BY_INCOME_DECILE.

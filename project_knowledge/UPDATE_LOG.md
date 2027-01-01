# Update Log

Recent entries, oldest first; append new ones at the end. Entries from 2026-08-30 to «2026-11-13 — budget receipts by every classification code (BUDGET_RECEIPTS_BY_CODE_YTD) (user: «Есть ли поступления в разрезе налогов?», «Да, подключи»)» are in docs/UPDATE_LOG_ARCHIVE.md in the
repository (not synced into the Claude Project). When this file grows past ~60 KB, move the oldest entries there.

## 2026-11-13 — statutory tax and contribution rates (TAX_RATES) (user: «Поищи ещё ставки по налогам?»)

**What.** `config/tax_rates.yaml` + dataset TAX_RATES (`manual_table`, `step: monthly`, agency `legal`): 22 items,
the rate in force in each month. VAT, CIT (standard; banks from 2026), PIT (base, top bracket, dividends), social
tax, social contributions, pension contributions of the employee and the employer, medical insurance (employer,
employee), MET on copper, zinc, gold, iron ore, uranium, coal, excises on cigarettes, petrol, diesel, the fixed
export duty on crude oil. Every value was read in the text of the act on zakon.uchet.kz (mirror of adilet.zan.kz,
which now serves an empty JavaScript shell); acts and articles are listed in the head of the yaml.

**Gaps instead of guesses.** `step_records` now takes `YYYY-MM: null`: the months after it are absent until the
next value. Used where the level was not read or there is no single rate: CIT 2009-2010, social tax 2002-2008
(regressive scales 2004-2008), dividends 2018-2022, metals MET 2018-2022, gold and uranium MET from 2026 (scales),
petrol excise 2018-01..2019-05, cigarettes 2011-2013, oil export duty before 2012 and from 2016-03 (price-linked).

**Numbers.** VAT 16 (2001-07), 15 (2004), 14 (2007), 13 (2008), 12 (2009), 16 (2026-01). Social tax 11 (2009), 9.5
(2018), 11 (2025), 6 (2026); net of social contributions it was 6 in 2018-2025 already. Social contributions 1.5
(2005), 2, 3, 4 (2009), 5 (2010), 3.5 (2018), 5 (2025). Employer pension contributions 1.5 / 2.5 / 3.5 (2024-2026).
Medical insurance: employer 1 (2017-07), 1.5, 2 (2020), 3 (2022); employee 1 (2020), 2 (2021). MET from 2023:
copper 8.55 (5.7 before), zinc 10.5 (7), iron ore 3.64 (2.8). Cigarettes 800 (2010-07) to 18 051 tenge per 1 000
(2026). Petrol 10 500 (2017-04), 24 435 (2020), 38 134 tenge per tonne (2022-04).

**Not found** (listed in the research note, not loaded): the month 20 % VAT began; the 2009-2010 CIT article; the
2002-2003 PIT and social-tax wording; original 2017-Code MET table; fuel excises before 2017-04; the oil export
duty acts of 2008-Q4 and of the 20 -> 40 step. Test: `test_tax_rates_step_series_and_gaps`.

## 2026-11-13 — TAX_RATES: the gaps of the first pass are filled (user: «Найди пропуски»)

**Source that unlocked it.** prg.kz keeps dated editions of each act (`prg.kz/m/amp/document/<edition id>/<page>/`,
«Данная редакция действовала до внесения изменений от …»); alta.ru/tamdoc shows customs and excise resolutions with
the superseded text. Both are commercial databases, not the official register; rate changes of 2002-2010 were
cross-checked against amending laws on zakon.uchet.kz. Notes: `docs/research_tax_gaps_A_2026-11-13.md`, `…_B_…`.

**Filled.** CIT 20 in 2009-2010 (Law 100-IV art. 4 suspended Code art. 147; 17.5 for 2010 and 15 from 2011 were
legislated and never applied); CIT 30 and VAT 20 from 1995-07. PIT 2002-2003 scale 5/10/20/30 (PIT is now the lowest
bracket, PIT_TOP the highest); dividends 15 in 2002-2006, 5 in 2018-2022. Social tax 21 in 2002-2003, first bracket
20 in 2004-2007 and 13 in 2008. MET metals unchanged 2009-2022 (copper 5.7, zinc 7, gold 5, iron ore 2.8); coal 0
to 2020, 2.7 from 2021; uranium 22 in 2009-2012 as in force (Law 61-V retroactively set 17.5 — not used), 18.5 in
2013-2022. New item MET_OIL_TOP: 18 in 2009-2026 (the 19 and 20 scheduled in 2008 never applied). Cigarettes 600
(2009), 800 (2010), 1 000, 1 250, 1 550 (2011-2013). Petrol 4 500 in 2009-2015, 10 500 from 25.11.2015 (PP 887,
not April 2017 as the first pass had it); diesel 540 to 2016-09. Oil export duty: 109.91 (from 17.05.2008), 203.8
(11.10.2008), 0 (26.01.2009), 20 (mid-August 2010), 40 (01.01.2011), 60 (mid-April 2013), 80 (12.03.2014), 60
(19.03.2015), 40 (2016-01).

**Corrections of the first pass.** EXCISE_CIGARETTES 800 starts 2010-01, not 2010-07; EXCISE_PETROL 10 500 starts
2015-12; oil-duty months moved to the month the rate applied for most of (2013-05, 2015-04). Order N 81 of 2016
was a step table; «duty = price» dates from Order 311-НҚ of 14.08.2023.

**Finding.** Tax Code 2025 art. 558 has no offset of social contributions against social tax (the 2017 Code art. 486
had one, and the 2001 Code art. 318 by July 2007). The nominal path 9.5 -> 11 -> 6 is therefore flat in net terms:
6 net in 2018-2025, 6 paid on top of contributions in 2026.

**Remaining gaps are structural** (no single rate): gold and uranium MET from 2026, diesel excise 2016-10..2022-03
(seasonal), oil export duty from 2016-03. Open: publication date of PP 805 (2008), PP 173 as signed, the 2017 Code
before the 19.04.2019 edition, the first three weeks of July 1995 for VAT. 23 items.

## 2026-11-13 — TAX_RATES re-verified independently (user: «Проверь ещё раз»)

A second reader re-fetched the acts for all 95 keys of `config/tax_rates.yaml` (note:
`docs/verify_tax_rates_2026-11-13.md`): 91 confirmed, no wrong number. Corrected: (1) EXCISE_PETROL and
EXCISE_DIESEL end at 2025-04 — PP of 28.04.2025 N 280 (in force 11.05.2025) made 38 134 and 35 726 a base plus 50 %
of the wholesale price above 214 584 / 284 350 tenge per tonne (95 % from 01.09.2026, PP 816), so there is no
single rate; the first pass had read «rates unchanged»; (2) OIL_EXPORT_DUTY_RATE 20 starts 2010-08 and 60 starts
2013-04 (the rate applied for most of those months); (3) PENSION_EMPLOYEE starts 2013-07 (Law 105-V): 10 % stood
in the 1997 law too, but the month it began was not read. Still resting on press only: the start days of the oil
duty in 2008-2009. Not re-read: PP 133 and PP 173 as signed, the 2017 Code before the 19.04.2019 edition.
Merging with PR #33 will conflict in six files (sources.yaml, update_dims.py, the two logs, DATA_CATALOG, the
unified file), not two.

## 2026-11-13 — bulletin history from 2013, National Fund taxes from KGD, tax schedules, rates checked on adilet (user: «Ок, начинай историю бюллетеня»; «по ставкам на налоги нужно сверить их с адилет. найди Нефтяные налоги в Нацфонд … Оцифруй как ряды … Доведи до конца пенсионные взносы»)

**Bulletin backfill.** `.github/workflows/backfill-bulletins.yml` (by hand, or on a push to a `claude/**` branch that
touches the readers) runs `backfill_minfin_bulletins.py --dims …` over every edition online (166 documents: monthly
from 2019, yearly archives 2013-2018) and commits to the branch it ran on; six minutes a run, five runs to get the
older layouts right. Result, all from 2013-01: RESOURCE_PAYMENTS_YTD 160 months; BUDGET_EXPENDITURE_ECONOMIC_YTD state and
republican budgets 155 months each, local 136;
BUDGET_RECEIPTS_BY_CODE_YTD state budget 154 months, republican 159. Cross-checks on every common month, no
difference: STATE.1 / 1011 / 1012 / 1051 / 1052 / 103 against the scalar tax series (98 months), REVENUE (153),
transfers (152), oil export duty (154 and 160), wages (88).
What the older editions do differently, now handled in `minfin_classification.py`: a fifth expenditure category
«Погашение займов» until 2021 (CAT5, inside «Всего»); receipts carry «Поступления займов» and «Используемые остатки
бюджетных средств» (stored as categories 8 and 9, inside «ПОСТУПЛЕНИЯ»), the latter without any code in the
republican table; «ПОСТУПЛЕНИЯ*» with an asterisk; «ДОХОДЫ» printed as 0 in the republican table of 2021-01..03
(row left out); 19 editions of 2015-2018 print fewer specifics than the subclass total (kept as printed, listed in
`reports/backfill_minfin_bulletins.md`). In archive mode a budget that does not add up is skipped without costing
the other budgets of its edition; the regular run still stops. A sheet with no «Всего» row is no longer accepted
(the first backfill run had let such sheets through unchecked; its data was discarded).
Useful: gov.kz `/uploads/…` files download from the sandbox with plain requests (only the listing API is 403), and
WebFetch reads the listing — 45 old editions were debugged locally that way.

**NF_RECEIPTS_BY_CODE_KGD_YTD** (`fetchers/kgd_nf.py`): KGD's monthly «Динамика поступлений в Национальный фонд в
разрезе КБК», 2021-01 .. 2026-09, seven oil-sector taxes and five other codes, sums checked. Equal to the Minfin
statement (NF_*_YTD) in every December of 2021-2025 and in June 2026; inside a year the two differ by payment
timing, so they are not spliced. January-September 2026: taxes 3 409.2 bn KZT (CIT 1 381.8, MET 710.4, PSA share
787.6, rent tax 360.4). Built from downloaded files; the document search on the live listing is unverified.

**TAX_SCHEDULES** (`config/tax_schedules.yaml`, 127 items, 98 in force today): oil MET scale 2009-2026 and the 2027
matrix, gas, gold, silver, uranium, rent tax on export (oil scale unchanged 2009-2026; coal 2.1, 4.7 from 2018,
abolished 2021), the oil export-duty table of 2016 and the formula of 2023, the fuel-excise formula of 2025-2026,
reduced VAT rates, and the duty rate of the month from agency reports (28 months, second-hand). Correction: the
7-10 mln t step of the oil scale was 14 % in 2009-2010, not 15.

**TAX_RATES against adilet.** adilet.zan.kz has an open JSON API with every dated edition
(`/api/documents/by-ngr/<id>`, `/api/documents/<uuid>/versions`). All 97 keys were read there: 96 confirmed in
value and month, none differs; the month of the 203.8 USD/t oil duty (2008-10) is not datable there. Changes:
PENSION_EMPLOYEE from 1998-01 (Law of 20.06.1997 N 136-I, art. 4 and 69); EXCISE_DIESEL monthly through 2016-2022.
Notes: `docs/verify_tax_rates_adilet_2026-11-13.md`, `docs/research_tax_scales_2026-11-13.md`.

**A push with red tests.** Commit f72772f went out with two failing tests because the exit code checked was the
pager's, not pytest's; fixed ten minutes later in fc3d972 (the tests encoded the old skip rule and a month without
transfers). Nothing reached main.

**Not done.** Monthly oil-duty rates 2016-2023 and the excise actually charged since May 2025 (the prices behind
them are not published where they can be read); the three bulletin datasets before 2013 (PDF volumes).
Tests: 930 passed.

## 2026-11-13 — industrial production level rebuilt; inflation models reviewed, corrected, regenerated (user: «проверь все расчеты в этой ветке», «Исправь и проверь все»)

**`ip` in model_data was wrong.** It was chained from IND_PROD_MONTHLY_MOM, which on Taldau is a first print that is
not revised: chained, it gives 98.4 for 2021 and 114.6 for 2025 against the official 103.6 and 107.7, and +94 % y/y
by September 2026. New op `chain_yoy` (build_model_data.py): the first year from the m/m chain (January 2014 = 100),
every later month = the level a year earlier x the y/y index. `ip_yoy` equals the published index in all 141
months; annual indices within 0.4 of official. Each calendar month is its own chain, so use `ip_yoy` / `ip_sa`,
not the m/m of the unadjusted level. Registered as `ind_prod_mom_not_revised` in config/source_issues.yaml.

**Inflation models** (branch `claude/inflation-svar-v2`, 100 files, merged into the working branch). All ten
scripts re-run and read line by line by two independent reviewers, the fixes then checked by a third
(docs/review_inflation_models_*_2026-11-13.md). Errors corrected:
- FEVD shares were share-by-share medians (rows summed to 0.83-0.89): now posterior means. SVAR v2, 8 quarters:
  external 37.6 %, tenge 18.4, supply 16.8, demand 10.2, policy rate 8.1, tariffs 5.6, non-oil deficit 3.3.
- `svar_v2/mean_<variant>.csv`: posterior-mean decomposition, adds up to inflation exactly; the chart uses it
  (group medians miss 2024Q4->2025Q4 by 0.78 pp; the median-target draw can sit far from the centre).
- `hd_v2.png` labelled the non-oil deficit as government consumption.
- `erpt_border`: the import price index is «December = 100», was read as m/m (food from the NEER 0.65, was 2.59).
- `erpt_neer`: «перенос 12м» is the cumulative response with the AR(2) terms (food 0.55, t 1.4; the lag sum alone
  0.14), delta-method t, an upper bound for persistent divisions.
- `shapiro_goods`: price innovation from the m/m equation, robust band (ambiguous months 31 %, were 46 %),
  official BNS weights. The first version of this fix lost 46 of 100 months because the BNS weight file has no
  split for 2015, 2018, 2021 -- caught by the check of the fixes; those years are interpolated.
- `bvar_sign`, `bvar_sign_ext`, `bvar_market`, `fiscal_lp`: committed files were from the STL data vintage and
  did not reproduce; regenerated. All scripts now reproduce byte for byte.
- GDP beyond BNS's adjusted series: X-13 of the extended unadjusted level (a nowcast, about 1.5 pp error).
Not changed, listed in models/README.md as limitations: recursive fiscal shock on a deficit ratio, tariff steps
that are in effect the regulated CPI (correlation 0.99), unit roots in 54 % of draws, `v2_ma4` and `v2_split`,
the 2022 episode behind USD > NEER, 20 clusters in the regional panel, BNS's adjusted GDP +6.5 % q/q in 2026Q2.
Not verified: how models/cpi_components/ was built (no script), the July 2017 amount against a primary source.
Tests: tests/test_models_inflation.py (6), two in tests/test_model_data.py; 938 passed.

## 2026-11-13 — the two points of the inflation models left unverified, now checked (user: «Почему не проверено 2 пункта»)

**July 2017 bank rescue.** The amount removed from the non-oil deficit was an estimate (total July expenditure
minus the August-September average, 2 135.8 bn tenge). Primary data: the republican budget's specific 169
«Прочие текущие затраты» in BUDGET_EXPENDITURE_ECONOMIC_YTD (loaded by today's bulletin backfill) took 2 109.6 bn
in July 2017 against 4.0 in June and 14.4 in August, so the one-off is 2 100.4 bn; `bank_rescue_2017()` reads it
from there. Decree No. 421 of 14.02.2017 (adilet.zan.kz) gives 1 092.9 bn of it as a targeted transfer from the
National Fund «для оздоровления банковского сектора»; no act was found for the remaining ~1 000 bn. Effect: the
non-oil deficit of 2017Q3 is 9.24 % of GDP (was 9.02); SVAR v2 variance shares move by at most 0.2 points
(demand 10.0, policy rate 8.3).

**Market core index** (`models/cpi_components/market_core_index.csv`): there is no builder script and no weights
for petrol, diesel, coal and regulated utilities in the pipeline, so it cannot be rebuilt exactly. Consistency
check instead: headline m/m inflation is reproduced within 0.1 pp in every year 2011-2025 as a weighted sum of the
market core, regulated utilities, fruit and vegetables, petrol and diesel, weights summing to about one (now a
test). Exact weights and the regional files remain unverified against a source.
## 2026-11-14 — Bulletin history 2005-2012 from the PDF editions; market core CPI with a builder; GDP SA and industrial production checked; KGD fetcher fix

**Minfin Statistical Bulletin, 2005-2012.** The editions before 2013 are PDF. New `scripts/fetchers/minfin_pdf.py`
(`pdftotext -tsv`: words with their place on the page; codes by column under the numbering row, values by the
right edge of the column) produces the sheets the spreadsheet readers expect; the same sum checks decide what is
loaded, with half a million of rounding per term for tables printed in whole millions and no «INCOMPLETE»
allowance before 2013. Loaded: `BUDGET_RECEIPTS_BY_CODE_YTD` state 81 and republican 80 of 96 months;
new dataset `BUDGET_EXPENDITURE_ECONOMIC_2005_2012_YTD` (the classification was renumbered from 2013: separate
dataset, no GFS bridge) state 91, republican 88; `RESOURCE_PAYMENTS_YTD` 20 months from 2010-12. State revenue
equals `STATE_BUDGET_REVENUE` on all 20 common dates. What is missing and why: `docs/minfin_bulletin_pdf_2005_2012.md`
(mostly tables that contradict themselves in the source). 2002-2004 use the pre-2005 classification and are not
read. `scripts/backfill_minfin_bulletins.py`: PDF editions, `--offline`, unrar for the RAR5 archive of 2012.

**Market core CPI.** `scripts/models/build_market_core.py` builds `models/cpi_components/market_core_index.csv`
(2011-01 … 2026-10) as the exact exclusion index on December = 100 indices; weights from BNS contributions
(2020 on) or regressions, inputs in `models/cpi_components/market_core/`. The old file (no builder) carried a
regulated-utilities weight of about 6 % for 2011-2023. `bvar_market`, `svar_v2` market variants re-estimated.

**GDP SA and industrial production** (`docs/check_gdp_sa_and_ip_2026-11-14.md`): both oddities are in the BNS
sources. `source_issues`: `qna_2026_first_estimate` (replaces `qna_production_2026_withdrawn`),
`ind_prod_mom_not_revised` rewritten (neither index is revised; the m/m is inconsistent from April 2024).

**KGD National Fund receipts.** The run of 2026-11-14 dropped eleven months of 2021 and of 2023 (a January
edition replaced the stored year); stored rows are now kept by month, the 308 rows are restored.
## 2026-11-22 — Pipeline check: December 2025 missing from every Minfin bulletin series; freshness check extended to item-level datasets

**Minfin bulletin, January-December 2025.** The edition (gov.kz document 964016, posted 2026-02-04) is titled only
«(Is developed in Kazakh and Russian, while English translation is not provided)»; every bulletin reader filtered
the listing by title, so December 2025 -- the year's total -- was missing from 27 scalar series (customs duties,
export duties on oil and oil products, property and land tax, wages, subsidies, capital expenditure and pensions of
the state, republican and local budgets, budget plans, net lending, transfers received, financial assets) and from
BUDGET_RECEIPTS_BY_CODE_YTD, BUDGET_EXPENDITURE_ECONOMIC_YTD, RESOURCE_PAYMENTS_YTD and REGIONAL_BUDGETS_YTD.
`fetchers/minfin.py`: `_is_bulletin(doc)` takes a document titled only with that note when its workbook has the
bulletin's tables 3, 4 and 8; all nine title filters use it. December 2025 loaded from the edition itself: only
that month added, no stored value changed. Checks: state revenue 29 871 047.8 and tax receipts 23 188 178.6
million equal STATE_BUDGET_REVENUE_YTD and STATE_TAX_REVENUE_YTD; state wages 4 632 146.9 equal in the scalar series
and in the economic classification. April 2026 stays missing: of the three documents titled «as of April 1, 2026»
the files hold January-February, January-March and January-May; the January-April edition was never posted.

**Freshness check.** `lib/staleness.py` checked only the scalar indicators; the 319 item-level datasets were not
checked, so two Taldau regional datasets that stopped at 2026-06 went unnoticed: INDUSTRY_SHIPMENTS_BY_REGION_MONTHLY
(index 701622) and FUEL_PRICES_BY_CITY (703115) -- the source's only segments end there, the other regional indices
run to 2026-09/10. `stale_datasets()` now covers config/dims.yaml; the 20 datasets past their limit carry
`stale_ok` with the reason (two Taldau stops, WITS and IMF dataflows to 2023 / 2024 Q1 / 2025 Q4, four historical
datasets).

**Also seen, not changed.** `tax_revenue_sa` in model_data stops at 2026-03: seasonal adjustment runs on the longest
gap-free stretch and the source gap (April 2026) leaves the post-gap stretch shorter for good. Run of 2026-11-18
took 1 h 56 min (usually 45-50): every source was slower, with one 33-minute stall in the KASE statements; 2026-11-21
was back to 51 min. EXCHANGE_RATES_OFFICIAL_MONTHLY failed once on 2026-11-21 (connection reset); its data run to
November 2026.
## 2026-11-22 — National Fund investment result for the year (item 4 of the Minfin report)

`NF_INVESTMENT_INCOME_YTD` has no December 2024 or 2025, correctly: the reports as of 1 January 2025 and 2026 have
no «investment income from the Fund management» line in receipts (receipts total 3 770 297 032 thousand tenge in
the report as of 1 January 2026 is the sum of its other lines). The full-year result is item 4 «Investment income,
TOTAL», printed from the year 2022 on and not read until now. Three new annual series (million KZT, dated 31
December), from the 106 archived reports:

| Year | NF_INVESTMENT_RESULT | _MANAGEMENT | _FX |
|---|---|---|---|
| 2022 | −826 513.5 | −2 656 312.8 | 1 829 799.3 |
| 2023 | 2 607 008.1 | 3 073 142.1 | −466 134.0 |
| 2024 | 7 070 737.2 | 2 406 901.5 | 4 663 835.7 |
| 2025 | 4 614 369.4 | 6 016 890.2 | −1 402 520.8 |

Checks: total = management + FX in every report (added to the report identities); the stock-flow identity of each
report (means at the end = beginning + receipts − application + item 4 + items 5-7) holds to 0.0 million; the FX
part has the sign of the year's USD/KZT change (+6.8 %, −1.6 %, +15.4 %, −4.0 %) and about the size of the
opening assets times that change (2024: 29 854 bn × 15.4 % ≈ 4 598 bn against 4 664; 2025: 34 730 bn × −4.0 % ≈
−1 393 bn against −1 403). The existing 15 National Fund series are unchanged (all 106 reports parse, 0 values
differ).
## 2026-11-26 — ARDFM banking series: a date shift applied on every run (BANK_NET_INCOME, BANK_ROA_MONTHLY, BANK_ROE_MONTHLY, BANK_LIQUID_ASSETS)

Found by a pipeline check. The four series carry `date_basis: next_period_start` (a bulletin «на 01.07.2026» is
June); `update_ardfm.py` shifts the fetched dates back one month. `_fetch_banking_series` merges the stored history
into the fresh records before that shift, so the history -- already in covered-period dating -- was shifted again
on every run (the case `lib/periods.apply_date_basis` warns about). Each run added a month at the front with the
earliest value and moved every later value one month back: BANK_NET_INCOME grew from 6 rows on 2026-09-26 to 66
on 2026-11-25, 60 of them 795.9 (May 2021 to April 2026), and every month from June carried the next month's
figure; the June edition (net income 1 195.6, ROE 24.14, liquid assets 21 945.4) had dropped out.

Fix: the stored history goes back to the bulletin's dating before the merge (`periods.shift_forward_one_period`,
`ardfm._date_basis`); three consecutive runs now give the same file (test). The four series are rebuilt from the
six bulletins as of 01.05 … 01.10.2026 (gov.kz documents 1025628, 1044228, 1055812, 1097084, 1097515, 1102005):

| 2026 | Net income, bn KZT (YTD) | ROA, % | ROE, % | Highly liquid assets, bn KZT |
|---|---|---|---|---|
| April | 795.9 | 3.71 | 24.85 | 20 367.4 |
| May | 1 035.7 | 3.58 | 23.81 | 20 996.0 |
| June | 1 195.6 | 3.65 | 24.14 | 21 945.4 |
| July | 1 396.5 | 3.50 | 23.20 | 23 189.4 |
| August | 1 609.9 | 3.50 | 22.90 | 23 157.7 |
| September | 1 811.7 | 3.50 | 22.70 | 22 919.5 |

The other ARDFM series take their date from the table's own column and have no date_basis; the 30 NBK series
with `next_period_start` do not merge stored history. No model_data variable uses these four series. The entries
in metadata/revisions for them from 2026-11-14 on record the drift, not source revisions.
## 2026-11-27 — Pipeline housekeeping: false revisions, history guard, shorter report, manifests, X-13 across a hole, IND_PROD_YTD_YOY

Ten of the twelve points of the 2026-11-26 review; no stored value of an existing series changes except the
seasonally adjusted tax receipts (below).

1. **False revisions.** `lib/revisions.changed`: two missing values are the same value. `detect_revisions` (scalar
   and item-level) compared `float(old) != float(new)`, and NaN != NaN, so every run wrote about 3 500 "revisions"
   NaN -> NaN for TARIFF_DECISIONS. `metadata/revisions/tariff_decisions_revisions.jsonl` held 175 970 lines
   (37 MB), every one of them NaN -> NaN; the file is removed.
2. **History guard** (`lib/history_guard.py`). After a run every changed processed file is compared with the
   committed one: first observation moved into the past, observations inserted inside the stored span or removed
   (scalar series; start and removals for item-level files), a run of identical values inside the old span longer
   than any before. Replayed on the eight latest runs it reports the ARDFM shift on each of the seven before
   the fix (four series, «start moved back» by a month each run), nothing on the run after it, and on
   2026-11-25 the history load of NON_OIL_BUDGET_DEFICIT. The findings are a section of the run report and open the run's issue
   (`run_issue.py`); they never block a run.
3. **Revisions in the run report** (`lib/run_report.py`): each series revised on the run's date -- observations,
   periods, largest relative change -- with the series revised on five or more earlier dates collapsed into one
   line. On 2026-11-25: 25 series, 7 seldom revised (US_NFCI 645 observations, CIS_POPULATION 17, the four ARDFM
   series, NON_OIL_BUDGET_DEFICIT 2021).
4. **Warnings in the run report.** The report of 2026-11-26 was 1.6 MB with 12 442 warning lines. It now prints
   only warnings the previous run did not raise and counts the rest by kind; the set of known warnings is
   `metadata/known_warnings.txt` (one hash per source/dataset/text), written by each committed run. The first
   run without the file records the baseline. The per-dataset cap of 30 warnings in item-level datasets now
   keeps the newest by date rather than the first 30 series.
5. **Download manifests.** `raw_store.write_download_manifest` keeps two manifests for an answer that does not
   change (first seen, latest download) instead of one per run; `dedup_raw.py --manifests` applied the same rule
   to the archive: 57 619 manifests -> 11 351 (46 268 removed, each identical to both neighbours apart from
   `downloaded_at`). `imf_dims.last_download` reads the date of the latest manifest as before.
6. **Schedule**: cron `37 5 * * 3,6` instead of `0 6 * * 3,6` (the November runs started 8-10 hours after the
   round hour). **Actions**: checkout v5, setup-python v6, upload-artifact v6, cache v5 (Node 24).
7. **Seasonal adjustment across a hole** (`x13.longest_run(max_gap)`, `x13.adjust(max_gap)`, spec key
   `x13: {max_gap: n}`): a hole of up to n periods is passed to X-13 as missing observations and every output is
   NaN there again. Set for `tax_revenue` (April 2026 is missing in the source): `tax_revenue_sa` now runs
   2018-01..2026-09 with April and May 2026 missing, instead of stopping at 2026-03; model (0 1 1)(0 1 1),
   M7 0.21, Q 0.35. The 2018-2026-03 values move by 0.6 % in the median (4.4 % at most) because the span and the
   chosen ARIMA model changed.
8. **IND_PROD_YTD_YOY** -- industrial production, January to the month on a year earlier (Taldau 701625,
   period 8), 154 observations 2014-01..2026-10 (October 103.5). `tests/test_ind_prod_consistency.py`
   (cross_source): January equals the monthly y/y in all 13 years; the cumulative index is within 0.5 point of
   the mean of the months except 2017-04..08 (April +4.3) and 2026-02..05 (February -1.4) -- recorded in
   `config/source_issues.yaml` (`ind_prod_ytd_2017`, `ind_prod_mom_not_revised`).
9. **observation_type** for three of the nine indicators without one: IMF_PPP_EXCHANGE_RATE (period_ratio: equals
   IMF_NOMINAL_GDP / IMF_GDP_PPP in all 40 years to 0.001 %), ECOMMERCE_SERVICES_VALUE (period_total),
   COMPUTERS_INTERNET_CONNECTED (point_in_time). The Taldau passports of the other six (read 2026-11-27:
   TOURISM_EMPLOYMENT, ORGANIZATIONS_USING_COMPUTERS, WORKERS_USING_COMPUTERS, WORKERS_USING_INTERNET,
   HOSPITAL_BEDS, ICT_SPECIALISTS) do not say whether the count is at a date or an average over the year; they
   stay unclassified rather than guessed.

Not done here: rewriting the repository history (needs the owner's decision) and branch protection for `main`
(a repository setting). Tests: 989.
## 2026-11-28 — Seventeen quarterly series reported stale: wage history from Taldau, euro area GDP moved to EA21

Run 112 listed 17 quarterly series whose last observation was 2026 Q1 (331 days, limit 330).

**Fourteen wage series** (AVG_WAGE_QUARTERLY, REAL_WAGE_INDEX_QUARTERLY and the six activities: mining,
manufacturing, agriculture, construction, finance, education). They are read from the BNS publication «Заработная
плата наемных работников (с учетом малых предприятий)», which carries one quarter per edition. The 2026 Q1
edition (element 346883, published 15.07.2026) announced the next for 28.09.2026; on 2026-11-28 it is no longer on
the wages page, no Q2 edition is there, and Taldau (indices 18935547, 19786379) also ends at 2026 Q1. So the
source is late, not the fetcher -- recorded as `stale_ok`. But each of the fourteen series was a single point:
the fetcher only ever saw one edition. Taldau holds them as series, and all fourteen 2026 Q1 values there equal
the publication (445 068; mining 1 020 632; manufacturing 508 854; the real index 99.8). The fetchers now lay
that history under the publication's quarters (`bns._with_taldau_wage_history`; a printed quarter is never
replaced, a Taldau outage changes nothing): the wage series have 41 quarters (2016 Q1-2026 Q1), the real wage
indices 33 (2018 Q1-2026 Q1). Values are as Taldau serves them (unrounded before 2021 for the national total).

**EA_GDP_REAL** (and FOREIGN_DEMAND_YOY built from it). The ECB stopped updating the euro area 20 series
(`MNA/Q.Y.I9...`, reference year 2015) at 2026 Q1 after Bulgaria joined; the current aggregate is euro area 21,
`I10` («Euro area 21 (fixed composition) as of 1 January 2026», reference year 2020), 1995 Q1-2026 Q3. The
fetcher reads I10 now. The whole history is replaced by the 21-country series: levels are 0.2-1.1 % higher in
every quarter, year-on-year growth differs by under 0.1 pt (2026 Q1: 0.58 % against 0.49 %). FOREIGN_DEMAND_YOY
now reaches 2026 Q2 (102.0); `ea_gdp` in model_data follows.

**QNA_GVA_BY_REGION_SECTION**: the BNS file (element 471384) itself ends at 2026 Q1 -- `stale_ok`.

Run 112 itself: 166 NBK series were not loaded (data.nationalbank.kz timed out for the whole run; previous
data kept, issue #44). The new report was 219 KB against 1.6 MB, the history guard found nothing, 119 new
manifests instead of about 2 000.

## 2026-11-30 — NBK open position: months at the edge of the source's window; retail volume index filled from the bulletin

Run 114 (the first with the NBK API back; all 166 NBK series loaded) reported one history-guard finding and four
monthly series newly stale.

**NBK_OPEN_POSITION** (history guard: «2 stored observations removed, 2023-11»). The NBK records page serves a
sliding window of three years (2023-12-01..2026-11-26 on 2026-11-30); the monthly series is rebuilt on every run
from the two Monetary Policy Report annexes (to 2024-01-31) and that window, and CORR_ACCOUNTS comes from the
window alone. As the window's first day moved through November 2023 the month was averaged over ever fewer days:
CORR_ACCOUNTS.AVG for 2023-11 went from -621.3 (2026-11-07) to -687.6 (2026-11-28) in ten recorded "revisions"
and was then dropped. From February 2027, past the end of the annexes, every item would have gone the same way.
Fix (`nbk_operations.keep_stored_months`): for the month the window begins in and all earlier months a stored
value stands; a window-only item is not started from a partly covered month. The two dropped 2023-11 values are
not restored -- they were partial-month figures from the start (the dataset was first loaded in November 2026).
The file's 1 566 values are unchanged; its rows are now in a fixed order (they were written in set order).

**RETAIL_TRADE_INDEX_YTD.** Taldau 702041 (period 8) had January-March and July 2026 and nothing after. The
monthly trade bulletin prints the same index for its reporting month (sheet 2, «отчетный период к
соответствующему периоду»; July 2026: 104.1 there, 104.1076 in Taldau). The fetcher now fills the months
Taldau lacks from the bulletin and keeps Taldau wherever it has a value. Loaded from the editions of April-October
2026 (elements 346323, 346655, 347237, 347844, 348870, 354951): 103.4, 103.6, 103.8, 104.5, 104.5, 104.7.

**Import price indices by HS section** (three datasets): Taldau 19073959 ends at 2026-07. The bulletin runs to
2026-09 but by CIS / rest of the world and commodity group names, not EAEU / non-EAEU and HS sections -- `stale_ok`.

The 1 152 "new" warnings of run 114 are the NBK datasets' usual ones: the baseline of known warnings was
written on 2026-11-28 while the NBK API was down.

**A host that does not answer is asked three times, not once per series** (`lib/host_breaker.py`, installed by
`update_all`). On 2026-11-28 data.nationalbank.kz accepted no connection all day; 166 NBK series each waited out
a connect timeout and the two runs took 2 h 23 min and 2 h 16 min instead of about 55 minutes. After three
connection failures in a row a host is skipped for five minutes (its series fail at once and keep their previous
data, as before), then one request is let through. A slow answer or an HTTP error does not count.

## 2026-11-30 — host_breaker removed: it discarded run 115

Run 115, the first with `lib/host_breaker` (added the same day), was not committed: 256 of 921 dataset updates
failed, over the 20 % gate. 166 were NBK (data.nationalbank.kz timed out again, as on 2026-11-28) -- alone 18 %,
under the gate, as in runs 112 and 113, which were committed. The other 88 were Minfin: after 38 indicators had
loaded, www.gov.kz failed to connect three times in a row at about 11:13 UTC and the breaker skipped the host for
five minutes; the Minfin indicators read cached workbooks and take under a second each, so all 88 that remained
ran inside that pause and were skipped without one more attempt. A slow failure had been the fetchers' only
backoff; the breaker removed it. The module, its tests and the call in `update_all` are removed. A long run
during an NBK outage (2 h 20 min) is the lesser cost: it is committed.

Not from the breaker, same run: 12 BNS trade datasets (elements 446905, 446906) stopped with a structural-change
error, and two IMF series got HTTP 403.

## 2026-11-30 — BNS trade workbooks: Kazakh region headings and footnote marks on HS codes (12 datasets)

Run 115 stopped the twelve `bns_trade` datasets with a structural-change error (the run itself was not committed
for other reasons, see the previous entry). The export and import workbooks (elements 446905, 446906; the export
file is byte-identical to the one archived on 2026-11-28) changed in two ways:

- the sheet of the current year («январь-сентябрь 2026г.») writes the region headings in Kazakh -- «Ақмола»,
  «Батыс Қазақстан», «Алматы» (the oblast), «Алматы қаласы» (the city) ... 17 of the 20; the earlier sheets keep the
  Russian ones. `bns_trade.KAZAKH_REGION_HEADINGS` maps them (the order of the blocks is the same in both
  spellings). Kept in the parser, not in dictionaries/regions.csv: «Алматы» alone is the city elsewhere;
- the natural gas line carries a footnote mark, `271121*` in the 2025 sheet and `271121**` in the 2026 one («в
  объем импорта природного газа из Российской Федерации включен газ казахстанского происхождения,
  возвращенный после переработки в РФ»). The mark is stripped; the line is data like any other.

All twelve datasets read again and gain September 2026 (exports 7 895.6 mln USD, imports 5 761.8 mln USD). BNS
also revised its preliminary January-August 2026 figures -- the revisions recorded today are the source's, all
inside 2026: e.g. natural gas exports in June 2026 from 9.7 to 126.3 mln USD (total exports of the month +117 mln).
Nothing before 2026 changed; the history guard reports nothing.

## 2026-12-03 — Oil, refined products and gas: monthly history from Taldau, annual oil from 1991 (11 indicators)

First batch of the oil-sector list. All BNS figures come from Taldau 701608 («Произведено продукции в натуральном
выражении»), which the table keeps in two segments (2014-2019, 2020 onward; `fetchers/bns_oil_gas.py`).

- `OIL_PRODUCTION` was 13 months accumulated from the monthly bulletin (2025-05..). It is now 166 months from 2013-01:
  2014 onward Taldau 701608, 2013 the sum of crude and condensate of the predecessor index 702142 (0.07 % under the
  annual figure), the bulletin only for months after Taldau's last. October 2026 is 8 556.7 in both. The six stored
  bulletin months 2025-05..10 are replaced by Taldau's, 0.13-0.34 % lower (2025-05: 8 338.7 -> 8 327.7; 2025-10:
  8 034.7 -> 8 007.4) -- recorded in `metadata/revisions/oil_production_revisions.jsonl`. 2010-2012
  monthly is not published anywhere open (annual 2009-2012: 76 482.6, 79 684.8, 80 060.9, 79 224.5).
- `OIL_PRODUCTION_ANNUAL` (1991-2025, thousand tonnes): BNS where Taldau has the year (2000-2002, 2009 onward), the
  Energy Institute figure otherwise; which years come from EI is in the metadata note. EI equals BNS to its rounding
  in all 16 shared years but 2025 (EI 99 375.6 = the sum of the twelve months, BNS annual 99 556.6, revised).
  `OIL_PRODUCTION_EI` (1985-2025) is EI alone, the cross-check series; it is a manual file
  (`data/raw/resource_history/manual_uploads`, energyinst.org refuses automated requests).
- Monthly months do not add up exactly to the revised annual figure: 2021 -0.23 %, 2022 -0.12 %, 2024 -0.21 %,
  2025 -0.18 %; 2014-2020 and 2023 within 0.03 %. `tests/test_oil_gas.py` allows 0.3 %.
- New monthly series: `REFINED_PRODUCTS_OUTPUT`, `GASOLINE_OUTPUT`, `FUEL_OIL_OUTPUT` (2014-01), `DIESEL_OUTPUT`
  (2015-01), `JET_FUEL_OUTPUT` (2019-01), `GAS_PRODUCTION` (gross, 2014-01, million m3), `GAS_PRODUCTION_ASSOCIATED`
  (2015-01). Crude refined (the input of the refineries) is published by neither BNS nor JODI, so `REFINING_RATIO`
  is products output over oil production -- a proxy, and named so in its metadata.
- Source problem registered, values kept: the products total is 2.1-2.2 times its four components in 2022-05..07 and
  2023-01 (usually 1.35-1.7) -- `config/source_issues.yaml`, `refined_products_total_2022_2023`.
- Not available automatically and not added: crude and condensate apart before JODI (next batch), re-injected gas
  (not in Taldau), proved reserves of EI/OPEC (energyinst.org, opec.org refuse requests; BNS SEEA 2014-2024 is in
  `natural_resources`).

## 2026-12-03 — GVA of the oil-and-gas sector as scalar series (7 indicators, from BNS 4445 and 5931)

The BNS publication «Динамика нефтегазового и сырьевого секторов» (element 4445, updated 2026-07-31) was already read
as the item-level datasets `OIL_GAS_SECTOR_GVA`, `_VOLUME_INDEX`, `_GDP_SHARE` (2010-2025); the oil-sector series are
now also scalars (`derived_from`, no new download):

- `GVA_OIL_GAS_SECTOR` (+ `_GDP_SHARE`, `_VOLUME_INDEX`): the whole «нефтегазовый сектор», 24 106 408.2 million KZT in
  2025, 15.1 % of GDP (25.3 % in 2010). It is wider than extraction: ОКЭД 06 and 09, refining, pipeline and rail/road/sea
  transport of oil and gas, wholesale and retail of crude, gas and fuels, oilfield services, pipeline construction
  (`dictionaries/oil_gas_sectors.csv`).
- `GVA_MINING_OIL` (+ `_GDP_SHARE`, `_VOLUME_INDEX`): lines 06 and 09 together as BNS prints them, 12 445 154.7 million
  KZT in 2025 (7.8 % of GDP; 16.5 % in 2010).
- `GVA_MINING_OIL_06`: the pure ОКЭД 06 line of element 5931, 2013-2025 (11 690 403.1 in 2025). Before 2010 BNS
  publishes no oil-and-gas split of value added at all (4439 has section B only, 1998-2009).
- 5931 and 4445 agree to the decimal in 2016 and 2018 (06 + 09), and not in 2017: 5 865 536.8 against 5 996 816.0, the
  section B of that sheet is 176 863.7 lower than 4439's. 5931's 2017 column is a stale vintage -- registered in
  `config/source_issues.yaml` (`gva_oil_06_2017`), values kept.
- Shares recomputed from `GDP_NOMINAL_ANNUAL` agree with the published ones to 0.25 pp at most (GDP vintages differ).
  `tests/test_gva_oil_gas.py`.

## 2026-12-03 — Oil-sector second batch: investment, headcount, producer prices, FDI, fuel prices, export shares (18 indicators)

- **Investment in ОКЭД 06** (`INVESTMENT_OIL_GAS`, 2003-2025, million KZT; `INVESTMENT_OIL_GAS_VOLUME_INDEX`, 2004-2025
  without 2009 and 2012): Taldau 701830 / 701852, the 06 child of section B (`fetchers/bns_oil_sector.py`, children of
  node 447279 requested with `parent_id`). 06 is 52.7 % (2025) to 85.7 % (2018) of section B. The break in `INVESTMENT`
  between 2016-2018 and 2019-2022 named in the request is not in the repository (only seven rounding revisions of 2016-2022
  in `metadata/revisions/investment_revisions.jsonl`), so no note on it was added; send the source if it exists.
- **Headcount** (`EMPLOYEES_OIL_GAS` annual from 2018, `EMPLOYEES_OIL_GAS_QUARTERLY` from 2015Q1): Taldau 702894, the
  payroll headcount of enterprises in 06 (about 49 000), not the employed of the labour-force survey; the two series differ at the
  year's end (2025: 49 216 against 48 773 in Q4). The «1.1 million» estimate of the ministry has no counterpart in BNS data and
  was not found anywhere in the repository.
- **Producer prices of 06** (`PPI_OIL_EXTRACTION_MOM`, `_YOY`, 2011-01..2026-10): Taldau 703039. Twelve monthly indices chained
  equal the year-on-year index to 0.25 points at most (test); December-on-December equals stat.gov.kz 1626 in all 15 years.
- **FDI** (`FDI_GROSS_INFLOW_MINING`, `FDI_GROSS_INFLOW_OIL_GAS`, quarterly 2005-2026Q2, million USD): derived from the
  item-level form 286 (`B`, `B.OIL_GAS`); 2025Q4 and 2026Q2 oil-and-gas inflow is negative (-72.3, -1 529.4), as NBK publishes.
  Before 2005 an older file (BPM5, `nationalbank.kz/file/download/18215`, 1993-2004) exists whose 2005-2012 values differ from the
  current series (2012: 22 469 against 28 885 million USD in total), so it is not spliced.
- **Fuel prices** (`FUEL_PRICE_AI92`, `_AI95`, `_DIESEL_SUMMER`, `_DIESEL_WINTER`): the national rows of `FUEL_PRICES_BY_CITY`
  (Taldau 703115) as scalars, up to 2026-06 (diesel winter to 2026-04, 62 of 148 months missing).
- **Export shares** (`EXPORTS_FUELS_SHARE` HS27, `EXPORTS_OIL_SHARE` HS2709, monthly 2015-01..2026-09; `_ANNUAL` 1995-2025):
  a new `over:` form of `derived_from` (a ratio of two lines of one dataset, `annual: true` sums twelve months, `before:` a
  reference CSV for earlier years). 1995-2014 is UN Comtrade (`data/reference/comtrade_kz_exports_fuels.csv`, request in its
  README); 2015 on is BNS. 2022 is missing in both annual series because the BNS sets lack 2022-09. Fuels were 25.0 % of
  exports in 1995, 76.4 % in 2014, 67.7 % in 2015, 54.5 % in 2025; crude 15.2 %, 67.5 %, 58.3 %, 50.5 %.

## 2026-12-03 — JODI-Oil: crude and condensate apart, crude exports, refinery output (8 indicators, new agency `jodi`)

`fetchers/jodi.py`, `data/raw/jodi/` (README there): Kazakhstan's monthly oil statistics as reported to the Joint Organisations
Data Initiative, thousand tonnes, from 2002. History from the all-years archives (23.6 and 58.8 MB, one-off), a run refreshes the
current year's two annual files (about 27 MB; last year's too until March) and keeps the stored rows if JODI is down.

- `OIL_CRUDE_PRODUCTION_JODI` (2002-), `OIL_NGL_PRODUCTION_JODI` (2016-): crude without condensate, and NGL = gas condensate.
  Crude + NGL equals BNS's `OIL_PRODUCTION` in the 128 months 2016-01..2026-08 to a mean of 0.03 % (largest 1.84 %, 2017-05).
  NGL before 2016 is partial (585 and 251 thousand tonnes in 2014 and 2015) and is not taken. Condensate 2016-2025: 11.6-13.3 Mt a year,
  12 672 in 2025; crude 65.6 -> 86.6 Mt (2016 -> 2025).
- `OIL_EXPORTS_JODI` (2002-): crude exports, volume. Against `OIL_EXPORTS_VOLUME` of BNS the median ratio is 0.996 (range 0.90-1.02).
- `REFINED_PRODUCTS_OUTPUT_JODI`, `GASOLINE_`, `DIESEL_`, `JET_FUEL_`, `FUEL_OIL_OUTPUT_JODI`: refinery gross output from 2002
  (jet from 2014-02), the long history of the BNS-based series. JODI's total does **not** show the spikes of BNS's total in
  2022-05..07 and 2023-01 (it is 32-36 % below BNS there) -- the second source for `refined_products_total_2022_2023`.
  Diesel is 6-17 % above BNS's in 2015-2016 (definitions differ).
- Source error registered, values kept: JODI's May 2017 production and refinery values repeat April 2017 in all seven flows
  (`jodi_2017_05_copied_april`).
- Gaps as published: crude production 2005-09..11, 2010-01..2012-12, 2013-11 (41 months); the same for the products; exports 71 months.
- Not taken: refinery intake (JODI's REFINOBS for Kazakhstan is a constant and one tonnage value), demand and stocks flows.

## 2026-12-03 — National Fund: annual reports 2004-2007 found and stored (no new indicators)

The reports «о формировании и использовании Национального фонда» that the Government publishes by presidential decree (Budget Code art. 130)
exist in the open legal database for 2004-2007; they are the only official source of the fund's receipts before the Minfin reports of 2018.
Found by decree number on ИПС «Әділет» (the page is JavaScript, read with the headless browser): № 1640 of 1 Sep 2005 (2004), № 173 of
5 Sep 2006 (2005), № 343 of 5 Jun 2007 (2006), № 630 of 8 Jul 2008 (2007). Texts: `data/raw/nf_reports/`; the lines of section 1 (thousand
KZT): `data/reference/nf_annual_reports_2004_2007.csv` (65 values), identities in `tests/test_nf_reports.py`.

- Receipts: 2004 139.3 bn, 2005 413.7 bn, 2006 774.3 bn, 2007 1 139.3 bn KZT; direct taxes of oil-sector enterprises 2006 672.1 bn, 2007
  1 037.1 bn; fund balance 667.0 / 1 080.0 / 1 853.4 / 2 733.4 bn at the year's end. Each report's lines add up to its total and the balance closes
  (2005 closing 1 080 011 008 against 2006 opening 1 080 010 632: 376 thousand, noted in the 2006 report).
- The 2007 report equals the KGD-based monthly series of the repository to the thousand tenge for CIT (693 042 316), excess profit tax
  (116 739 184), bonuses (10 965 412) and the PSA share (44 496 821). It also gives the **royalty**, 171 238 124 thousand in 2007 (67.5 bn in
  2005, 178.0 bn in 2006), which the KGD files lack: `NF_MET_YTD` starts in 2009, when the mineral extraction tax replaced it.
- The definition changes: until 30 Jun 2006 the fund received official transfers (the excess of the budget's receipts from the raw-material sector
  over their annual volumes); from 1 Jul 2006 the direct taxes of oil-sector enterprises. A series across 2005/2006 needs a note on that.
- Not found: reports for 2001-2003 (an adilet draft decree exists for 2001 only; a 2013 article says the 2003 report was never published) and 2008.
  Annual 2001-2003 receipts remain unavailable from open sources.

## 2026-12-03 — NF_OIL_RECEIPTS_ANNUAL (2004-2025) and the annual producer price index of oil and gas extraction (1992-2025)

- **`NF_OIL_RECEIPTS_ANNUAL`** (minfin, million KZT, annual): the taxes of oil-sector enterprises credited to the National Fund. 2004-2007: the annual
  reports (decrees 1640/2005, 173/2006, 343/2007, 630/2008; `data/reference/nf_annual_reports_2004_2007.csv`): 120.8, 343.6, 672.1, 1 037.1 bn KZT.
  2008 is **missing** (the royalty of that year is in no open source; the seven taxes of KGD without it would understate). 2009-2017: the sum of the
  seven `NF_*_YTD` taxes in December (1 371.4 bn in 2009, 3 467.4 bn in 2014, 1 130.1 bn in 2016); 2018 onward: `NF_OIL_DIRECT_TAXES_YTD` of the Minfin
  report as of 1 January (6 398.4 bn in 2022, 3 725.2 bn in 2025). The seven taxes equal the Minfin total to rounding in all eight years 2018-2025.
  Not one definition throughout: in 2004-2005 the fund received official transfers equal to the excess of the raw-material sector's receipts
  over their annual volumes (corporate income tax, royalty, PSA share only), from 1 July 2006 the taxes themselves. The fetcher reads gov.kz (403 from the
  session's sandbox, as on 30 Nov), so the processed file was written once from the stored `NF_*_YTD` series; the next scheduled run recomputes it
  from the Minfin reports (`tests/test_nf_oil_receipts_annual.py` runs the whole fetcher on those stored series).
- **`PPI_OIL_EXTRACTION_DEC_ANNUAL`** (1992-2025, December against the previous December) and **`PPI_OIL_EXTRACTION_AVG_ANNUAL`** (1998-2025, the year
  against the previous year): stat.gov.kz element 1626, sheet «ИЦП_ВЭД», the row «Добыча сырой нефти и природного газа» in the two blocks
  (`fetchers/bns_oil_sector.py::parse_ppi_oil_annual`). December of `PPI_OIL_EXTRACTION_YOY` equals the annual December index in 2011-2025. 1992 reads
  10 773.4 and 1993 635.9 (hyperinflation, as published); 2021 179.8 (Dec/Dec), 2025 86.4 (Dec/Dec) and 96.7 (year on year).
  The annual average-on-average index is another definition than the mean of the twelve monthly indices (2022: 137.6 against 140.3).
- Not done: the share of oil receipts in budget revenue (the fund's receipts are outside the state budget; the denominator needs a decision).

## 2026-12-03 — the repository stops growing by 23 MB a run: stable bytes in macro_dims_long.csv.gz

Audit of the pipeline (2026-12-03): `.git` was 1.5 GB after 2.3 months, 934 MB of it (67 %) 57 versions of `data/unified/macro_dims_long.csv.gz`
(16-24 MB each). Two causes, both fixed (`lib/dims.py`):

- 98 % of the 2.88 million rows carried today's date in `source_version` and `last_updated` (taken from the metadata of every dataset the run
  touched), so every run changed nearly every row. They now hold **the date the dataset's content last changed**, from `metadata/dims_content_dates.json`
  ({dataset: sha, changed}; the hash is of the processed rows, so a re-download of the same figures changes nothing). The first build stamps all 320
  datasets with 2026-12-03. `model_sync` quotes the field as «обновлено <date>»: it now means the last change of the data, not the last run;
  the run's own date stays in `metadata/<agency>/<id>.json` and in `reports/`.
- The gzip stream carried a timestamp and was one block, which Git cannot delta. It is now one gzip member per dataset with no timestamp or name
  (`gzip.open`, pandas and R read the members as one stream; the file path and columns are unchanged).

Measured on the real data (git gc --aggressive, two versions of the file): the old format adds **22 968 KB** for the second version; the new one adds
**84 KB** when three datasets changed and nothing when none did (identical bytes, nothing to commit). The one-off cost is this commit (24 MB).
The existing history is not rewritten; the rate of growth falls from about 0.4 GB a month to a few MB. README: the file is 744 MB plain
(the 61 MB in the old text was the size of 217 597 rows).

## 2026-12-03 — a conflicting bot commit is kept on a side branch and the run is repeated once (audit item 3)

Run 117 (scheduled, 05:32 UTC) loaded everything and then lost the data: its commit conflicted with four pull requests merged to main during
its three hours (`macro_long.csv`, `macro_wide.csv`, the `bns_oil_production` manifests), and the step ended with «Rebase onto origin/main
conflicts; not pushing». The step is now `scripts/ci/commit_and_push.sh` (tests: `tests/test_ci_commit_and_push.py`, throw-away repositories):

- no conflict: as before (rebase onto origin/main, push, retry for about half an hour);
- conflict: the rebase is aborted, the run's commit is pushed to the branch `bot/data-update-<time>` (nothing is lost, main is not touched),
  the step exits 2 and the next step dispatches `update.yml` once with `retry=true` on the current main (the concurrency group queues it behind
  the first run; a run started with `retry=true` does not start another).
- A conflict is not resolved by choosing a side: the run's files are a function of the code it started from, so «main's version» of a data file
  can undo the run's new month and «the run's version» can undo a code change that main made (an older fetcher's output with newer tests).
Permissions: `actions: write` for the dispatch. Merging while a run is going stays something to avoid (a repeat costs another run).

## 2026-12-03 — a host that is down costs seconds, not hours; an outage no longer counts against the failure limit (audit item 2)

`data.nationalbank.kz` accepted no connections from 28 November. Its 167 series each waited out a 30-second connect timeout in turn, so the runs took
2 h 23 min – 3 h 05 min (run 114, with the API up: 51 minutes), and the failure limit was close: 168 failed datasets of about 1 134 attempted is 14.8 %
against the 20 % at which the run is discarded (run 115 was, at 28 %).

- `lib/preflight.py`, called first in `update_all.main`: two probes (10 s, 10 s apart) of `data.nationalbank.kz`; a host that answers with any status is
  up. For a silent host every later request raises `HostUnreachable` at once (the guard sits on `requests.Session.request`, so `requests.get` too) and the
  fetcher ends as after a timeout -- «error», previous data kept. Other hosts and the other fetchers of the NBK updater (workbooks on nationalbank.kz) run as
  before. The host is probed again at most every 10 minutes and used again as soon as it answers.
- `failure_gate` leaves failures that carry the marker «unreachable at the start of the run» out of both the failed and the attempted count (they are still listed
  and still announced): one host being down is neither a shared-code bug nor a reason to drop the data of the other sources.
- Not the removed `host_breaker` (2026-11-30): that paused a host after three failures in the middle of a run and counted the skipped fetches as failures.
  Tests: `tests/test_preflight.py` (fast failure, other hosts untouched, return of a host, two probes, the gate: 167 outage failures of 467 pass, 100 real failures fail).

## 2026-12-03 — small items of the pipeline audit

- **Source issues.** Five entries of `config/source_issues.yaml` showed «no longer in the data -- source corrected? remove the entry». Four are resolved and
  now say so (`resolved:`; the catalog prints «resolved -- …» and skips the pin check): `exports_tonnage_2026_06` (BNS corrected the unit slip: June 2026
  FLAT_ROLLED 199 650.6 t, TOTAL 13 823 249.6 t instead of 834.7 and 848.3 Mt), `non_oil_deficit_2021` and `state_non_oil_deficit_2019_2021` (replaced in the
  pipeline by the identity), `nbk_iip_forms_stale_2024_2026` (IIP_NET carries the NBK workbook revision: end-2025 -35 639.2, 2026-Q1 -39 373.9 mln USD).
  The fifth, `gas_exports_preliminary`, is a standing caveat, not a pinned error: the pins are dropped and the evidence now has both revisions (April 2026
  7 763 -> 140 929, June 2026 9 745 -> 126 275 thousand USD).
- **Fuel prices.** The four `FUEL_PRICE_*` scalars carry the `stale_ok` of their dataset (Taldau 703115 ends in 2026-06), so they no longer head the list of
  series without new observations.
- **ECB 503.** `fetchers/foreign._get` retried only connection errors and timeouts; a 503 raised at once (EA_DEPOSIT_RATE on 2026-12-03). It now retries 5xx
  and 429 (three attempts, 5 and 10 s apart) and still raises at once on 4xx. `tests/test_foreign_get_retry.py`.
- **Six indicators without `observation_type`** (TOURISM_EMPLOYMENT, ORGANIZATIONS_USING_COMPUTERS, WORKERS_USING_COMPUTERS, WORKERS_USING_INTERNET,
  HOSPITAL_BEDS, ICT_SPECIALISTS): the Taldau passports of all six (indexes 77237378, 703648, 703675, 703676, 704310, 19096214) were read. None states the
  moment or period of the measurement (only the definition and «the sample is extended to the population» / «sum of employees and other workers»), so the
  gap stays a gap -- the field is filled from the source document or not at all.
- **Left as they are.** The 19 annual BNS series 702 days old (tourism satellite account, SNA aggregates, poverty and others): the 2025 tables are not published
  yet; the limit of 700 days is for annual series, and these lag by more than a year. The hole of 2022-09 in the exports sets is the registered
  `trade_national_row_2022_09`.

## 2026-12-04 -- observation_type from the BNS forms (1 of 6)

- **HOSPITAL_BEDS = `point_in_time`**: form 26-Сеть (Приложение 26 к приказу МЗ РК от 22.12.2020 № ҚР ДСМ-313/2020, ред. 30.11.2022), table 3100,
  «Число коек (фактически развернутых + свернутых на ремонт) на конец года»; the average-year beds are a separate column. That Taldau 704310 is the year-end
  figure is inferred from the level (about 105 thousand), not from its passport.
- **Five stay without a type** (TOURISM_EMPLOYMENT, ORGANIZATIONS_USING_COMPUTERS, WORKERS_USING_COMPUTERS, WORKERS_USING_INTERNET, ICT_SPECIALISTS): form 3-информ
  (приказ Комитета по статистике МНЭ от 05.02.2020 № 19, ред. 01.01.2026) names the moment only for the headcount (item 2); table 7 of the tourism satellite
  account names none. Recorded as `observation_type_not_stated` in config/source_issues.yaml so the reading is not repeated. 1056 tests pass.

## 2026-12-04 -- macro_long.csv no longer rewritten by every run

- Every row of `data/unified/macro_long.csv` carried the run's download date in `source_version` and `last_updated`, so each run
  rewrote all 105 thousand rows (run 120: 94 354 lines changed, 0.8 MB stored in Git, about 80-100 MB a year) while only a few
  series had new figures. `lib/unified.build_long` now takes the registry `metadata/content_dates.json` ({indicator: {sha, changed}},
  as `metadata/dims_content_dates.json` for the item-level file): the two columns are the date the series' content last changed.
  A series new to the registry starts from its metadata's `last_update_date`, so the switch changed 172 rows once (where the
  download and update dates differed). A rebuild with the same figures on a later date leaves the file byte-identical.
  `update_all.py` and `update_agency.py` pass the registry; `tests/test_unified_dataset.py` covers it. 1057 tests pass.

## 2026-12-04 -- audit: general-government quarters, and stale warnings that expire

- **GG_* 2020-Q2 recovered.** Minfin's Q2 2020 general-government file (document 70842) heads its columns «2019/1», «2019/2»;
  its «2019/1» equals the Q1 2020 file (38360) in taxes, social contributions and interest to every decimal, so it was 2020
  mislabelled. It was dropped as a header error and 2020-Q2 was missing from GG_TAXES, GG_SOCIAL_CONTRIBUTIONS, GG_INTEREST and
  GG_CASH_SURPLUS_DEFICIT. `fetchers/minfin.GG_HEADER_YEAR_SHIFT` reads it as 2020: Q2 taxes 1 838.9, social contributions
  392.4, interest 182.3, cash balance -1 608.7 bn KZT; Q1 takes the later edition's revised cash balance (-274.7 against -381.3).
  The processed files change at the next run. 2020-Q3/Q4 are in no document. source_issues: `gg_2020_header_year`.
- **GG_SOCIAL_CONTRIBUTIONS** 2021-Q2 (6.9 bn), 2022-Q4 (54.7 bn) and 2023-Q4 (1 263.0 bn) are out of line with the series. All 24
  raw files checked: revenue items add up to total revenue exactly, so they are as published. source_issues:
  `gg_social_contributions_erratic`.
- **`stale_ok_until`** (lib/staleness.py): a `stale_ok` reason can carry an end date (the next release, or a date to look again);
  after it the warning comes back by itself. Used for the 19 annual BNS series that repeated the same warning each run, each
  checked at the source on 2026-12-04: Tourism Satellite Account (10 series; the 2024 edition came out on 30.04.2026, 2025 is due
  30.04.2027 -- until 2027-05-15); national accounts SNA_AGGREGATES, SECTOR_ACCOUNTS, NET_LENDING_BY_SECTOR (bulletin of
  22.12.2025; next about 22.12.2026 -- until 2027-01-15); GDP_PER_CAPITA, WHOLESALE_TRADE, RETAIL_TRADE_VOLUME_INDEX,
  POVERTY_HEADCOUNT, INFORMAL_EMPLOYMENT_SHARE, HH_EXPENDITURE_BOTTOM_TOP_DECILE (Taldau's newest year is 2024, no release date --
  look again 2027-03-01). SNA_AGGREGATES' note said «years 2010–2025»; the file ends at 2024 (re-read). 1061 tests pass.

## 2026-12-04 -- NBK main-site fallback for the base rate, reserves and the National Fund

- data.nationalbank.kz (the NBK open-data API) has not answered since 2026-11-30; nationalbank.kz answers. On 04.12.2026 the MPC kept the
  base rate at 15.75 % (effective 07.12.2026) -- a decision the pipeline could not take in while the API was down.
- `scripts/fetchers/nbk_site_fallback.py`, used only when the API does not answer (no connection, timeout, 5xx; a 4xx is raised):
  - **BASE_RATE** from the page «График принятия решений по базовой ставке 2015–2026» (one page per year, the year's rubric read from
    the page's links). Its «Дата установления» is the API's effectiveDate: all 12 year pages against the 92 stored decisions agreed on
    every shared date (81, after reading «27.04 .2021»-style dates), holds included. The fallback reads this year's and last year's
    pages and stops if a shared date differs.
  - **FX_RESERVES, NATIONAL_FUND_ASSETS** from the site table «Международные резервы и активы Национального фонда РК» (whole USD
    million, dated on the first day of the next month like the API; equal to the API rounded on 106 months, checked 2026-11-26).
    The stored series is kept and only later months are added; the API's unrounded figure replaces them when it answers.
  - Live check 2026-12-04 with the API down: BASE_RATE gains 2026-12-07 15.75; FX_RESERVES and NATIONAL_FUND_ASSETS gain 2026-11-01
    (October's stock) 63 947 and 66 972. The processed files change at the next run.
- M0-M3 and the monetary base already come from the main site (money records) and are unaffected by the outage. The other 163
  API series still wait for the API. `tests/test_nbk_site_fallback.py` (fixtures trimmed from the pages). 1072 tests pass.

## 2026-12-04 -- gaps inside series listed in DATA_CATALOG.md

- `build_project_knowledge.build_gaps_section`: every annual, quarterly or monthly series with periods missing between its first
  and last observation, with the missing spans and whether config/source_issues.yaml names it. 95 series on 2026-12-04, led by
  the JODI series (2010-2012 not reported), seasonal winter diesel prices, the National Fund year-to-date taxes (2003-2006, 2018-05,
  2018-11, 2026-04..05 not posted by Minfin) and the KZT loan rates of 2007-2014.
- Checked against the raw API answers, not the pipeline: LOANS_* (form 445) are quarterly at the source until 2023-07 (report
  dates 2022-01, -04, -07, -10, 2023-01, -04, then monthly); INSURANCE_PREMIUMS_* (form 132) has no report date 2025-02..2025-12 in
  the answer of 2026-10-22. 1073 tests pass.

## 2026-12-04 -- IMF WEO projections moved out of macro_long.csv

- The 31 IMF WEO series carried their whole horizon in macro_long.csv / macro_wide.csv, so the «latest value» of IMF_GDP_GROWTH in
  latest/macro_latest.csv was the 2031 projection (3.6 %), and any panel built from macro_wide picked up 2026-2031.
- `lib/unified.write_unified`: rows whose `transformation` carries «IMF WEO estimate/projection» (fetchers/imf.py marks every year
  from the vintage's COUNTRY_UPDATE_DATE year on; the current vintage is 9/24/2026, so 2026-2031) go to
  `data/unified/imf_weo_projections.csv` (186 rows, same columns); macro_long.csv and macro_wide.csv keep the observed years
  (macro_latest now ends IMF_GDP_GROWTH at 2025, 6.5 %). update_all.py and update_agency.py use it.
- `model_sync.py` reads both files (`--projections`): the model keeps the whole WEO horizon of IMF_PPP_EXCHANGE_RATE. 1076 tests pass.

## 2026-12-04 -- GOV_DEBT: skipped documents are recorded

- The gap list showed GOV_DEBT missing ten quarters of 2018-2023 (2018Q3..Q4, 2019Q2, 2020Q1..Q4, 2022Q1, 2022Q4, 2023Q4). The run
  of 2026-12-04 listed 33 debt documents and parsed 25; the eight others (ids 547622, 367079, 260596, 80760, 80683, 52793, 47876,
  29643) were skipped without a reason (gov.kz answers 403 outside GitHub Actions, so they cannot be read from here).
- `fetchers/minfin.fetch_gov_debt` now writes each skip to the manifest (`skipped_documents`: id, title, created date, file,
  reason -- «no 'as of <Month d, yyyy>' line», «no 'Total State and State Guaranteed debt' row», or the download/parse error) and
  archives the downloaded file as GOV_DEBT_SKIPPED_<id>. The next run's archive is the material for fixing the parser.

## 2026-12-04 -- National Fund annual reports 2001 and 2002 found; 2003 and 2008 not published

- Found by scanning presidential decree numbers by title on zakon.uchet.kz (the adilet mirror with the same document ids; adilet's search
  needs credentials and search engines do not index these decrees): decree 867 of 7.05.2002 (report for 2001, U020000867_), decree 1072
  of 21.04.2003 (report for 2002, U030001072_), decree 1381 of 9.06.2004 (report for 2003, U040001381_ -- the base notes that the report
  was not attached to the decree). No decree on the 2008 report among the decrees of 2009 (nos. 500-990, January-October).
- Texts in data/raw/nf_reports/; section 1 of 2001 and 2002 added to data/reference/nf_annual_reports.csv (renamed from
  nf_annual_reports_2004_2007.csv). Both close: 2001 0 + 197 353 993 - 7 546 324 = 189 807 669 = the 2002 opening; 2002 closes at
  299 110 656 thousand tenge. 2001's oil lines sum to the 88 528 743 thousand of section 3 (above-plan raw-material sector receipts).
- NF_OIL_RECEIPTS_ANNUAL gains 2001 (88 528.743 mn KZT) and 2002 (39 781.113); 2003 and 2008 stay missing. The processed file changes at
  the next run. 1078 tests pass.

## 2026-12-04 -- EIA STEO estimates of Kazakhstan's oil output (issue #54, item 15)

- Two item-level datasets on the existing STEO parser (fetchers/eia.py), same workbook as EIA_STEO_PRICES:
  - EIA_STEO_KZ_CRUDE (table 3d, copr_kz): crude without condensate, million barrels a day, history 2022-01..2026-10 -- the
    secondary-source estimate of the kind used to monitor OPEC+ quotas. At 7.33 barrels per tonne within 3 % of
    OIL_CRUDE_PRODUCTION_JODI in every shared month (tested), two months ahead of JODI.
  - EIA_STEO_KZ_LIQUIDS (table 3c, papr_kz): crude + condensate + NGL, history to 2026-10 and EIA's forecast to 2027-12
    (transformation 'forecast'); about 8 % above BNS's oil with condensate, so it is for growth, not levels.
- The OPEC+ quotas themselves stay open (no machine-readable source; opec.org answers 403). 1079 tests pass.

## 2026-12-04 -- share of oil receipts in state revenue (OIL_REVENUE_SHARE)

- Denominator chosen by the user (variant A): the state's revenue without double counting = STATE_BUDGET_REVENUE («I. ДОХОДЫ», which
  includes the transfers the budget receives from the National Fund) minus STATE_TRANSFERS_RECEIVED_YTD in December, plus the oil
  taxes paid straight into the Fund (NF_OIL_RECEIPTS_ANNUAL). Two shares, as asked: OIL_SHARE (NF oil receipts only) and
  OIL_SHARE_WITH_DUTY (plus the crude export duty, OIL_EXPORT_DUTY, which is already inside the budget revenue), with the
  components in bn KZT. Item-level dataset OIL_REVENUE_SHARE, measure `oil_revenue_share` in fetchers/analytics.py.
- 2013-2025 (the transfers start in 2013). Without / with the duty: 2013 40.6 / 46.9 %, 2016 14.9 / 23.3 %, 2020 12.6 / 17.8 %,
  2022 29.0 / 36.3 %, 2024 15.0 / 21.3 %, 2025 13.1 / 19.3 %. A lower bound: oil companies' VAT and local taxes stay in the budget
  uncounted. 1081 tests pass.

## 2026-12-04 -- NBK site fallback for the effective exchange rates (formId=299)

- REER, NEER, REER_EX_OIL, NEER_EX_OIL and RER_USD/RUB/EUR/CNY read, when data.nationalbank.kz does not answer, the xlsx
  «Индексы эффективных обменных курсов тенге» of the page «Индексы эффективных обменных курсов» (sheet «Ежемесячные», from 1995-01;
  columns found by their titles, each with the «Период» column to its left). `nbk_site_fallback.merge_with_revisions`: the stored
  month stays where the file agrees to 1e-4, the file's figure is taken where it differs (a revision) and for months the store lacks;
  more than 3 differing months beyond 5 % of the shared ones, or any month off by more than 5 %, stops the fetch (a wrong column).
- Checked live 2026-12-04 with the API down: no new month on the site yet (REER and the bilateral rates end 2026-09, NEER 2026-10);
  the file revises 2026-07 and 2026-08 of REER, REER_EX_OIL and RER_RUB (REER 2026-08: 132.4104 against 132.39323), which the
  next run takes in as revisions. Tests on fixtures trimmed from the page and the file. 1085 tests pass.

## 2026-12-04 -- EIA International Energy Statistics: Kazakhstan's monthly oil from 1992 (EIA_INTL_KZ_OIL)

- BNS's monthly oil with condensate for 2010-2012 is in no open source: Taldau's oldest monthly index (702142) starts in 2013-01,
  the industry bulletin keeps three editions online, JODI has no Kazakh report for those months. EIA's International Energy
  Statistics bulk file (https://www.eia.gov/opendata/bulk/INTL.zip, open, 25 MB, monthly) carries crude oil including lease
  condensate (= BNS's «нефть, включая газовый конденсат»), NGPL and total liquids for Kazakhstan, monthly from 1992-01 to 2026-07.
- New item-level dataset EIA_INTL_KZ_OIL (fetcher eia_intl in fetchers/eia.py); only the lines of the three series are archived
  (32 KB), not the 25 MB file. Kept apart from BNS, not spliced.
- At the 2013-2026 median of 7.51 barrels per tonne: 2014-2025 annual sums within 2.5 % of BNS (2020 -0.06 %, 2025 -0.10 %);
  2008-2013 6-7.5 % below BNS (2010 -7.0 %, 2011 -5.7 %, 2012 -6.9 %), so before 2014 it gives the monthly profile, not the level.
  Tests on the parser and the comparison.
- `stale_after_days` (lib/staleness.py): a dataset's own staleness limit, for a source with a long, permanent publication lag -- EIA's
  international monthly series run 4-5 months behind (the November 2026 release ends 2026-07, 156 days before 2026-12-04, past the
  150 days of a monthly series); EIA_INTL_KZ_OIL is checked against 240 days, so a real stop is still noticed. 1088 tests pass.

## 2026-12-05 -- run 121 failed: a revised reserves month; KASE timeouts

- Manual run 121 (2026-12-05, 02:24-04:24 UTC) failed in its tests, so nothing was committed. tests/test_nbk_reserves_history.py
  compares the processed FX_RESERVES with data/reference/nbk_reserves_history.csv on shared months. The reference was loaded from
  NBK's page on 2026-11-26 with a preliminary October 2026 stock (2026-11-01: reserves 64 293, National Fund 66 932); NBK revised
  it on 2026-11-30 (63 947 and 66 972), and the site fallback of PR #64 took the revised figure. Fix: the reference reloaded with
  scripts/load_nbk_reserves_history.py (one row changed, that month), and the test skips the reference's last three months, which
  NBK revises after the fact (the API would have broken it the same way). The splice uses only months before 2018.
- The run took 2 hours because kase.kz answered 504 Gateway Time-out and connect timeouts for TONIA, SWAP_1D, the GS yield curve,
  KZ_EUROBOND_YIELD and KASE_INDICES (retried before giving up); NBK's API was still down (155 datasets not requested).


## 2026-12-11 -- NBK site fallback for loans, deposits, loan rates and inflation expectations (user: «делай резервные пути сейчас»)

- The API (data.nationalbank.kz) has not answered since 2026-11-30. Thirteen more series now fall back to NBK's main site when
  it does not answer (no connection, timeout, 5xx; a 4xx is raised), in `scripts/fetchers/nbk_site_fallback.py`
  («loans, deposits, expectations») with the wrappers `_api_or_site` / `_series_from_site` in `fetchers/nbk.py`:
  - LOANS_BUSINESS_KZT/_FX, LOANS_INDIVIDUALS_KZT/_FX (form 445): file «Кредиты банковского сектора экономике»
    (https://nationalbank.kz/ru/news/kredity-bankovskogo-sektora-ekonomike), 2022-01 on, header dates = report_date;
    equal to the stored API series on all 45 shared dates.
  - LOAN_RATE_ISSUED_LEGAL_KZT/_INDIVIDUAL_KZT (form 486): file «Ставки вознаграждения по кредитам, выданным БВУ» on the same
    page, 1997-01 on (currency labels «KZT» to 10.21, «в нац.валюте» from 11.21); equal on all 335 shared months to the API's
    six decimals, so the site's figure is rounded to six.
  - LENDING_RATE (form 27): sheet «Ставки», row «По всем кредитам», of the current year's file «Кредиты банковского сектора
    экономике, январь-…» (https://nationalbank.kz/ru/news/banking-sector-loans-to-economy-analytics); October 2026
    20.4190303856 = the API.
  - HOUSEHOLD_DEPOSITS_{FIXED_TERM,DEMAND,SAVING}_{KZT,FX} (form 261): records of «Вклады населения в банках Казахстана»,
    month of reporting_date = report_date of the next month; equal on all 46 shared months.
  - INFLATION_EXPECTATIONS (form 305): MEDIAN.EXPECTED_12M of the survey file (as INFLATION_EXPECTATIONS_SURVEY) rounded to
    one decimal; equal on all 129 shared months.
- Every fallback keeps the stored API series, checks every shared date (a disagreement stops the series) and adds only the dates
  after the last stored one; the three rate series (date_basis next_period_start) go a month forward before the merge, as fresh
  API records would. Dry run with the API marked down (2026-12-11): November 2026 added to the four loan and six deposit series
  and to INFLATION_EXPECTATIONS (11.4 %); the rates had no month beyond the API's yet. `tests/test_nbk_site_fallback_credit.py`.
  1116 tests pass.
- Not covered: the item-level datasets of the same forms (LOANS_*_BY_*, LOAN_RATES_BY_*), the business survey, the balance of
  payments, external debt and the other API-only series.

## 2026-12-11 -- CPI: months Taldau does not carry yet come from the BNS publication

- On 2026-12-09 and 2026-12-11 CPI, CPI_YOY and CPI_YTD (Taldau index 703076) still ended at October 2026, though BNS had released
  November in «Индекс потребительских цен и производные показатели» (Т-15-02-М, fetchers/bns_cpi.py; CPI_CONTRIBUTION_* and
  CPI_DETAIL_* already had it). The publication's national TOTAL, FOOD, NONFOOD and SERVICES rows equal the Taldau series on all
  268 shared months 2004-07..2026-10 (one exception: food y/y 2022-06, 119.3 against 119.2).
- `bns.extend_from_publication`: for CPI, CPI_YOY, CPI_YTD and the food / non-food / services series (m/m and y/y), the
  publication's months after Taldau's last are added when the two agree on the last 24 shared months; otherwise, or when the
  publication cannot be read, the Taldau series is kept as it is and the note says why. Taldau's figure replaces the added month
  once it arrives. The utilities groups have no matching publication row and are not extended.
- November 2026: CPI 100.8 m/m, 109.2 y/y, 108.3 against December; food 100.4 / 106.9, non-food 100.8 / 110.3, services
  101.3 / 111.3. `tests/test_cpi_publication_extension.py`; 1121 tests pass.

## 2026-12-11 -- NBK site fallbacks for the other API series (user: «Делай резервные пути для остальных рядов НБК»)

- Two registries, consulted only when data.nationalbank.kz does not answer (nbk._api_down; a 4xx is raised as before):
  `fetchers/nbk_scalar_fallback.py` (update_nbk._fetch) and `fetchers/nbk_dims_fallback.py` (update_dims._fetch). The stored
  series is kept; a site release may revise the latest 12 stored dates, every earlier shared date must agree (tolerance per
  series), later dates are added; flows with date_basis next_period_start go back to the API's dating before update_nbk
  shifts them. Dates known to differ when the fallback was built are listed (KNOWN_DIFFERENCES) and left alone.
- Scalar (65): balance of payments, its parameters (reserves and National Fund, import cover, shares of GDP), IIP, external debt
  in the standard and analytical presentations, private-sector debt, FDI net inflow (NBK's xlsx files, NBK_XLSX_FILES); KASE
  volumes, MEUKAM outstanding, NBK notes on the secondary market (statistics-page records); OTC FX rates and volumes (xls);
  National Fund transfers (page tables); pension savings and payments (workbooks); payments and remittances (sheet 4.1 of the
  Statistical Bulletin tables). Item-level (8): loan rates by maturity and purpose, loans issued / outstanding by industry,
  government securities outstanding and primary auctions, National Fund operations, pension fund flows.
- Every source was compared with the stored API series on all shared dates (4 sub-agent reports, 2026-12-11); dry run with
  the API down: November 2026 added to KASE volumes, OTC, NBK notes, primary auctions, the National Fund; 1 December to
  government securities outstanding; October 2026 to payments and remittances. BoP, IIP, external debt and pensions add
  nothing yet (the site ends where the store does).
- No fallback: the enterprise survey (only PDFs, mostly seasonally adjusted, next edition 2027-Q1; the business activity
  index xlsx is a revised vintage that differs from the API on every month), remittances by currency and NON_CASH_PAYMENTS_SHARE
  (no figures on the site), cashless payments / cash withdrawals by card (two site sources disagree on 2026-10), REMITTANCES_RECEIVED
  (2026-08 off by 1.76), insurance premiums (quarterly only), GOLD_BULLION_SALES, INFLATION_TARGET, the secondary-market dataset
  (revised months), FDI gross inflow and the debt-service schedule (sources found, not wired), LOANS_*_BY_PURPOSE,
  LOANS_BY_CREDITOR_TYPE, LOANS_MICROFINANCE_*, LOAN_PORTFOLIO_QUALITY. Superseded (stopped in 2024): CAPITAL_ADEQUACY_RATIO, NPL_RATIO,
  BANK_ROA, BANK_ROE, LOANS_TO_ECONOMY. OFC_* and NBK_MONETARY_SURVEY are already read from the records (nbk_records.py).

## 2026-12-11 -- more NBK site fallbacks, monthly loans 2022-2023, SEEA 2019 note (user: «Делай всё»)

- Site fallbacks added: OFC_NET_FOREIGN_ASSETS, OFC_CLAIMS_ON_NONRESIDENTS, OFC_LIABILITIES_TO_NONRESIDENTS,
  OFC_CLAIMS_ON_BANKING_SYSTEM (records of «Обзор других финансовых организаций», 16 quarters equal); NBK_MONETARY_SURVEY (all
  26 form-50 lines from the records of «Монетарный обзор НБК», signs of the «Минус» lines as in the form; 1 142 points equal;
  adds 2026-11-01 and 2026-12-01); FDI_GROSS_INFLOW_BY_INDUSTRY and _BY_COUNTRY (NBK's gross-inflow file, sub-codes and
  country aliases mapped; 4 364 and 6 929 points equal; zeros the store leaves out are not added).
- LOANS_BUSINESS_KZT/_FX, LOANS_INDIVIDUALS_KZT/_FX: the API gives only quarter ends for 2022-01..2023-07; the 12 months
  between (2022-02..2023-06) now come from NBK's monthly file «Кредиты банковского сектора экономике» when it agrees with the
  API on every shared date (nbk._fill_loan_months, on every run). The run report will list them once as «inserted».
- config/source_issues.yaml: seea_oil_extraction_2019 (BNS books 2019 oil extraction as a 94.5 Mt downward reappraisal;
  extraction 0.0).
- 1145 tests pass.

## 2026-12-12 -- NBK enterprise survey from its PDFs (user: «заранее начни разбор PDF опроса предприятий»)

- `fetchers/nbk_survey_pdf.py`: the quarterly review «Конъюнктурный обзор. Результаты опросов предприятий по экономике» and the
  monthly «Индекс деловой активности» are PDFs only; read with pypdf (pdftotext is not in the CI image). Site fallbacks
  (nbk_scalar_fallback, used only while the API does not answer) for DEMAND_DIFFUSION_INDEX, DEMAND_EXPECTATIONS_DIFFUSION_INDEX
  (the raw DI row of the demand table, checked against стр1 + 0,5*(стр2+стр4)), ENTERPRISE_DEBT_BURDEN, EXPORTERS_SHARE,
  IMPORTERS_SHARE, LOAN_RATE_ACCEPTABLE_FX (from the text) -- the latest 4 editions -- and BUSINESS_ACTIVITY_INDEX (first figure of
  the latest 3 monthly PDFs).
- These are first releases to one decimal: FIRST_RELEASE sources never revise a stored API figure and must agree with it on every
  shared date (2 at least). Checked 2026-12-12: the six latest quarterly editions equal the API on every shared date (demand DI:
  15 quarters); the monthly index equals it 2026-03..2026-10; adds BUSINESS_ACTIVITY_INDEX 2026-11 = 51.8. The quarterly series
  add nothing until the 2026-Q4 edition (late January 2027).
- Not read: LOAN_RATE_ACCEPTABLE_KZT (NBK revised the first release twice in 2026), loan terms, overdue shares, capacity
  utilisation, production / price / inventory indices (seasonally adjusted or absent in the PDFs), the by-sector datasets.

## 2026-12-20 — Tourism Satellite Account keeps the years Taldau stopped returning (user: «Restore tourism history»)

**What happened.** On 2026-12-19 Taldau returned only 2003-2004 and 2021-2024 for six TSA series (TOURISM_VALUE_ADDED,
_GDP_SHARE, _EMPLOYMENT, _EMPLOYMENT_SHARE, _INBOUND_CONSUMPTION, _OUTBOUND_CONSUMPTION); 2011, 2014 and 2016-2020
were gone (raw answers of 2026-11-25 and 2026-12-19 in data/raw/bns). The years still returned did not change, and
the run replaced each series whole, so history_guard reported 7 removed observations per series.

**Fix.** `keep_dropped_dates: "<reason>"` on an indicator: `update_bns.keep_dropped_dates` puts back the stored dates
a release no longer carries (before validation), the release wins on every date it carries, and the run logs a
warning naming the kept dates. Set on the six series; the 2011-2020 years are restored from commit 97e6b3448.
data/unified and model_data pick them up at the next run. Test: tests/test_bns_keep_dropped_dates.py.

## 2026-12-23 — run 132 stopped by two unreachable hosts; export tables read «Республика Казахстан» (user: «Да, сделай»)

**Run 132 (2026-12-23).** 245 dataset updates errored, above the 20 % limit, and nothing was committed: taldau.stat.gov.kz
(101 BNS series) and www.gov.kz (70 Minfin, 18 ARDFM) refused connections the whole run, on top of the 54 NBK series.

**Preflight.** `lib/preflight.PROBES` now also probes taldau.stat.gov.kz and www.gov.kz: when one does not answer, its
series are not requested and do not count against the failure limit, as for data.nationalbank.kz. A probe that connects
but times out reading counts as up (Taldau is often slower than the 10-second probe).

**Export tables.** From the January-October 2026 file (element 446905, already on 2026-12-19) the national-total row
reads «Республика Казахстан» instead of «Республики Казахстан»; seven export datasets stopped on a structural change
on 2026-12-19 and 2026-12-23. `bns.TRADE_TOTAL_ROW_LABELS` takes both forms; the live file parses through 2026-10.

**Report.** A `structural_change` now appears under «Failed this run — previous data kept» (and so in the run's issue);
until now only `error` did, which is why the 2026-12-19 report did not show the export tables.

**Not fixed.** SECTOR_ACCOUNTS: element 358455 («Национальные счета Республики Казахстан (2010-2024гг.)») is gone
(404); the next edition is not yet listed among stat.gov.kz collections (name=17236), so the previous data stay.

## 2026-12-23 — run 133: National Fund targeted transfer, Taldau empty answers (user: «Да»)

**Why the run failed.** One test, `test_budget_series_now_cover_december_and_2019_2021`: NF_TRANSFERS_YTD has
equalled STATE_TRANSFERS_RECEIVED_YTD in every common month since 2018 (97 months). Minfin's «Отчёт о поступлениях
и использовании Национального фонда на 1 октября 2026» (doc 1115950, posted 2026-12-21, the first edition after
«на 1 июля») gives 2 770 000 guaranteed + 264 378.274 targeted = 3 034 378.274 mln tenge for Jan–Sep 2026; the
Statistical Bulletin's transfers received are 2 770 000 to 1 October and to 1 November. The targeted transfer of
2026 Q3 is not in that row. The two sources disagree; the test now carries 2026-09 as a documented difference and
still checks every other month; the note is in the indicator's observation_evidence. To check against the annual
budget execution report.

**Taldau empty answers.** Seven regional indexes (701159, 701827, 702972, 703003, 703008, 703025) stopped as
«no national node» while Taldau timed out on other calls; an hour later the same calls answered with bytes identical
to 2026-11-25. `taldau_dims.fetch_regional` now asks an answer without the national node twice more (10 s apart);
if every miss is an empty tree it raises an ordinary error (an outage, previous data kept), and only a tree that
answers without the node is a structural change. Tests: `tests/test_taldau_empty_answers.py`.

**Follow-up (run 134, 2026-12-24).** The same test failed one assertion further: Minfin's printed non-oil deficit
for Jan–Sep 2026 is −3 099 021.4 − 2 770 000 − 1 586 906.7 = −7 455 928.0, i.e. it takes the budget's transfers,
without the 264 378.3 targeted transfer. The identity check now nets out the same documented difference. Tested with
NF_TRANSFERS_YTD 2026-09 = 3 034 378.274 written in. All other datasets updated except NBK (54, not requested) and
SECTOR_ACCOUNTS; the seven regional Taldau indexes came through.

## 2026-12-24 — National Fund transfers of 2026: reconciliation

- **Run 135.** Green; data committed in 1f7156755. NF_TRANSFERS_YTD 2026-09-01 = 3 034 378.274 mln (2 770 000 guaranteed plus 264 378.274 targeted).
- **Reconciliation.**
  - In 2022–2025, STATE_TRANSFERS_RECEIVED_YTD (Statistical Bulletin) and NF_TRANSFERS_YTD (NF report, guaranteed plus targeted) agree to the tenge.
  - The 2026 budget law (No 239-VIII) sets a guaranteed transfer of 2 770 000 mln and no targeted transfer. No 2026 decree on a targeted transfer has been published; decree No 1545 of 2026-11-02 covers 2027–2029.
  - At every 2026 date the bulletin row equals the guaranteed transfer alone: 230 000, 460 000, 800 000, 1 860 000, 2 770 000.
  - NBK monthly NF outflows (NATIONAL_FUND_TRANSFERS) sum to 3 035 bn for Jan–Sep, which matches the NF report, and to 3 682 bn for Jan–Nov. That is about 911 bn above the guaranteed transfer, and none of it shows in the budget bulletin. Press: informburo.kz, 2026-12-17; no official explanation.
- **Test change.** The divergence exception in tests/test_history_extensions.py is no longer the single 2026-09 value. It now nets out NF_TARGETED_TRANSFERS_YTD for every 2026 date, so the NF reports «на 1 ноября» and later will not fail the run. Tested by appending a simulated 2026-10-01 point.

## 2026-12-25 — the ~911 bn of 2026 NF transfers traced to the Infrastructure Development Fund (user: «Сверь 911 млрд», «Да, сделай PR»)

- **Monthly gap.** Cumulative NATIONAL_FUND_TRANSFERS (NBK) minus STATE_TRANSFERS_RECEIVED_YTD (bulletin), bn tenge:
  0 through July, 108 at end-August, 265 at end-September (equal to the NF report's targeted transfer of 264.4),
  498 at end-October, about 911 at end-November. The guaranteed 2 770 bn was used up by September.
- **Where it most likely went.** The Infrastructure Development Fund (ФИР):
  - a control cash account in the Treasury, created by point 4 of Government resolution No 676 ДСП of 2026-07-30
    (text not public);
  - rules: Minfin order No 543 of 2026-08-11;
  - funded by transfers from the NF under КБК 206301 (subclass 2063, Minfin order No 520 of 2026-08-03), outside
    the republican-budget transfer line that the bulletin row reads.
  - The gap opens in August, right after the fund was created. Approved projects at end-September: 133 for 900 bn
    (Kursiv, 2026-09-28).
- **Not established.** No official figure for the NF → ФИР transfers. Confirm with the NF report «на 1 января 2027»
  (targeted transfers of about 911 bn expected) and the annual budget execution report. gov.kz answers 403 from
  the session sandbox, so the consolidated budget report «на 1 декабря» (doc 1112089) was not read.
- **Change.** Note added to NF_TRANSFERS_YTD observation_evidence; no code or data change. The test rule of PR #92
  already nets out every 2026 targeted transfer.

## 2026-12-26 — SECTOR_ACCOUNTS: the 2010-2025 edition (user: «Проверь SECTOR_ACCOUNTS»)

- **Cause of the 404.** BNS removed element 358455 (2010-2024 edition) when it posted «Национальные счета Республики
  Казахстан (2010-2025)» on 2026-12-22 as element 358456 (xlsx, 385.5 KB, listed on
  /ru/industries/economy/national-accounts/spreadsheets/; not in the collections page name=17236). Same layout,
  one more sheet (2025).
- **Change.** element_id 358455 → 358456; note updated; stale_ok rewritten (until 2027-01-15) to cover the gap until the run loads 2025. No code change: a local
  `update_dims.py --only SECTOR_ACCOUNTS` parsed the new file without errors (data not committed; the next run
  loads it).
- **New year, million KZT.** 2025: household gross disposable income 72 240 677, final consumption 89 180 395, gross
  saving -14 464 077, net lending -18 603 636; economy net lending -7 113 383 (rest of the world +7 113 383);
  general government -3 967 987. HH_SAVING_RATE -19.4 % (2024 -9.6 %).
- **Revisions.** 31 points, all 2024: household B6g +0.61 %, B8g -6 778 304 → -6 398 548, economy B9
  -3 891 934 → -3 683 597, HH_SAVING_RATE -10.2 → -9.6 %.

## 2026-12-26 — household-sector reconciliation: HH_NET_FLOW_BANKS, HH_NET_LENDING_GAP (user: «Разбери падение нормы сбережения домохозяйств до −19,4 %», «Сделай сверку»)

- **Why.** The 2010-2025 sector accounts put households' saving rate at -19.4 % in 2025 (-9.6 % in 2024). About
  2/3 of the fall is consumption growing faster than disposable income (P3 +21.9 %, B6g +16.1 %), and about 1/3
  is the pension adjustment D8 (4.57 → 2.48 trn). Households' net borrowing was 18.6 trn, but bank deposits rose
  3.6 trn and bank loans to individuals 4.9 trn.
- **New derived annual series** (`derived_from.kind`, scripts/update_derived.py `hh_bank_flow` /
  `derive_household_check`), million KZT, dated 31 December:
  - `HH_NET_FLOW_BANKS`: Δ household deposits (KZT + FX revalued at the year-end USD rate) − Δ BANK_LOANS_STB_INDIVIDUALS,
    from NBK stocks dated 1 January.
  - `HH_NET_LENDING_GAP`: SECTOR_ACCOUNTS B9.S14 − HH_NET_FLOW_BANKS, from 2010.
- **Values (2010-2024 edition).** Bank flow: 2024 -1 620 bn, 2025 -1 150 bn. Gap: 2015 +1 190, 2016 -2 870,
  2020 -5 100, 2022 -6 890, 2024 -8 710 bn; 2025 about -17 trn once the run loads the 2010-2025 edition. The gap
  turns negative in 2016 and widens every year: households' B9 in the sector accounts behaves as a residual and is
  not usable as a behavioural saving measure.
- **Not in the bank flow:** MFO loans (from 2022, +0.1-0.4 trn a year), cash, pension assets (D8), securities.
- **Tests.** tests/test_derived.py: FX revaluation and the gap arithmetic; 1165 passed. No data committed: the
  next run writes data/processed/derived/hh_*.csv.

## 2026-12-26 — run 136 (manual, the scheduled Saturday run never started)

- **Run.** Green; data commit 989e0de02. It took 2 h 55 min, the longest so far: Taldau timeouts and 502s.
- **Failures.** 62 datasets failed and kept their previous data. 54 are NBK sources, not requested because
  data.nationalbank.kz is still down. The other 8 are Taldau: FIXED_ASSETS_GROSS_BY_SECTION, four import price
  indices by HS section, AGRI_PRODUCER_PRICE_INDEX_BY_REGION, VACANCIES_BY_REGION_QUARTERLY and
  INVESTMENT_BY_SOURCE_BY_REGION_YTD (timeouts, 502, empty trees).
- **SECTOR_ACCOUNTS.** Loaded from element 358456: 2025 present (HH_SAVING_RATE -19.359), 31 revisions of 2024.
  The interim stale_ok is removed.
- **New series.** HH_NET_FLOW_BANKS and HH_NET_LENDING_GAP were written. Gap: 2024 -8 332 bn, 2025 -17 456 bn.
- **Revisions.** 1 699 in 20 series. Most are RESOURCE_USE_MONTHLY (1 592, mostly 2025 months, median 2.2 %),
  back after the connection reset of run 135.
- **National Fund.** No new Minfin report on the NF («на 1 ноября») yet. The test rule of PR #92 was not exercised
  by a new point; tests passed.

## 2026-12-27 — annual budget plan from every bulletin edition (BUDGET_PLAN_BY_EDITION) (user: «согласен сбор рядов в открытом репозитории данных», «Создать ветку»)

- **Why.** The annual plan of republican-budget revenue existed only from 2025-03: the four scalar
  `REPUBLICAN_BUDGET_*_PLAN` series (and the four `STATE_BUDGET_*_PLAN`) read «табл 2» of the Statistical Bulletin
  from the editions the regular run sees. The plans of budget loans and of the acquisition of financial assets were
  not read at all. Errors of past plans need the history.
- **What.** Item-level dataset `BUDGET_PLAN_BY_EDITION` (`scripts/fetchers/minfin_budget_plan.py`, fetcher
  `minfin_budget_plan`): the column «на год с учётом корректировки» of «табл 2», every line, for the state budget
  (`STATE.*`) and the republican budget (`REP.*`) — REVENUE, TAX, CIT, PIT, SOCIAL_TAX, VAT, EXCISE, NONTAX,
  CAPITAL_SALES, SPECIAL, TRANSFERS, EXPENDITURE, EXP.01 … EXP.15, NET_LENDING, LOANS, LOAN_REPAYMENT, FIN_BALANCE,
  FIN_ACQUISITION, FIN_SALES, DEFICIT, NON_OIL_DEFICIT; 68 items, million KZT. A value is the plan for the WHOLE
  YEAR as printed in the edition for January-<month>, dated the first day of that month. Not a flow.
- **How the plan column is told.** By the printed percentage: execution / plan * 100 on «I. ДОХОДЫ» and
  «II. ЗАТРАТЫ» inside each budget's block (0.11 points). In all 164 editions it is the first column of the block
  named in the header; no edition needed the fallback.
- **Backfill.** Workflow `backfill-bulletins.yml`, started by hand on the branch with
  `datasets=BUDGET_PLAN_BY_EDITION yearly=2013-2018` (runs 52149944763 and 52151283751): 164 editions for the
  republican budget, 2013-01 … 2026-10; 163 for the state budget; 10 407 rows. Absent: 2020-04 and 2026-04 (no such
  edition; they are absent from BUDGET_RECEIPTS_BY_CODE_YTD too) and the state budget of 2014-10 (the printed 78.0 %
  on «II. ЗАТРАТЫ» does not follow from 6 229 043.9 / 8 168 988.4 = 76.3 %; left out, the republican budget of
  that edition is read).
- **Checks.** REP.REVENUE and STATE.REVENUE equal the scalar `*_PLAN` series on every common month (test).
  Republican revenue, outturn of the year (BUDGET_RECEIPTS_BY_CODE_YTD, REP.REVENUE, December) over the plan of
  the January edition: 2013 0.97, 2014 1.04, 2015 0.91, 2016 1.12, 2017 1.23, 2018 1.04, 2019 1.10, 2020 1.06,
  2021 1.11, 2022 1.24, 2023 1.09, 2024 0.97, 2025 0.99; over the plan of the December edition it is 0.97-1.06
  in every year. The plan is revised 2-4 times a year in 2013-2023 and not at all in 2024, 2025 and 2026 (to
  October). Budget loans and acquisition of financial assets: the December plan equals the outturn of
  RB_QUASIFISCAL_YTD (LOAN, EQUITY) to 0.01 trn in 2013-2023; loans in 2024 and 2025 fell short of it (0.44 trn
  against 0.59 and 0.51).
- **Notes of the editions (all 8).** 2021-01 … 2021-03: «ДОХОДЫ» of «табл 8 (дох)» is printed as 0 (known, see
  BUDGET_RECEIPTS_BY_CODE_YTD), «табл 2» has the figure. 2022-03 and 2021-10: four lines carry only the Kazakh
  label («жеке табыс салығы», «әлеуметтік салық», «Мемлекеттің қаржы активтерін сатудан түсетін түсімдер»,
  «Қаржылық активтерді сатып алу») and are not read in those editions. «hалог на добавленную стоимость» (Latin h,
  the 2025-12 and 2026-01 editions) is read as VAT.
- **Not in the bulletin.** The initially approved plan (the January edition is the closest); the plan by recipient
  of loans and equity; the plan of the next year before its January edition.
- **Not in this branch.** `data/unified/macro_dims_long.csv.gz`, `metadata/dims_content_dates.json` and
  `reports/backfill_minfin_bulletins.md` are left as on main, so that the branch does not conflict with the
  automated data commits; the next regular run puts the dataset into the unified file. The scalar `*_PLAN` series
  are unchanged.
- **Tests.** tests/test_minfin_budget_plan.py, 9 passed. Whole suite on Windows: the same 9 tests fail with and
  without the change (X13 binary, fork).



## 2026-12-28 — BUDGET_PLAN_BY_EDITION: numbers one row off their labels, Kazakh-only labels, the 2014-10 state budget (user: «Как исправить недостатки плана бюджета?», «Да, сделай PR»)

- **Why.** Asked to close the gaps of the dataset (four lines with a Kazakh label only; the state budget of 2014-10
  left out). Checking the accounting identities of each edition's plan while doing so showed a larger fault: in 11
  edition-budgets the numbers of the lines from «15. Трансферты» down stand one row above or below their labels in
  one budget's columns, so the plan was stored on the wrong items (net lending as transfers, loans as net lending,
  the deficit as sales of financial assets). 58 stored values were wrong, 11 items were present that the edition
  does not print.
- **What.** `scripts/fetchers/minfin_budget_plan.py`:
  - `identities()`: expenditure = the sum of its functional groups (when at least 10 are printed); net lending =
    loans - repayments; balance on financial assets = acquisition - sales; deficit = revenue - expenditure - net
    lending - that balance; 1 mln.
  - `realigned()`: when the identities fail, every one-row shift of a run of consecutive lines of «15. Трансферты» …
    «VI. Ненефтяной дефицит» into an empty neighbour is tried; if exactly one result satisfies all the identities it
    is taken and noted, otherwise the plan stays as printed with a note. Re-aligned: the state budget of 2021-07,
    2021-08, 2021-09, 2023-01, 2023-02, 2023-04, 2023-06, 2024-02, 2025-11, 2025-12 (numbers one row above their
    labels) and the republican budget of 2023-07 (one row below).
  - Kazakh labels of individual income tax, social tax, acquisition and sale of financial assets are patterns
    (2022-03: STATE.PIT, STATE.SOCIAL_TAX, STATE.FIN_SALES now read).
  - 2021-10: «Қаржылық активтерді сатып алу», then a second line labelled «Приобретение финансовых активов» on the
    line of the sales. The second is read as FIN_SALES (state: 176 511.7 - 880.6 = the balance 175 631.1); the
    republican acquisition, printed on that second line, is put back by the identity.
  - 2014-10, state budget: 78.0 % printed on «II. ЗАТРАТЫ», 76.3 % from 6 229 043.9 / 8 168 988.4. A block named in
    the header is read when the percentage fits on «I. ДОХОДЫ» and the plans of the functional groups add up to the
    plan of «II. ЗАТРАТЫ» (14 groups do): the misprint is in the percentage. Any other mismatch is refused as before.
  - A cell of blanks is read as empty (`qf.num` raises on it).
- **Data.** `backfill-bulletins.yml` on the branch, `datasets=BUDGET_PLAN_BY_EDITION yearly=2013-2018` (run
  52215283741): 10 443 rows (10 407 before); against main 47 values added, 11 removed, 58 changed, all in the
  editions named above; `metadata/revisions/budget_plan_by_edition_revisions.jsonl` lists the 58. The state budget
  now has 164 editions.
- **Still as printed, identities not holding (5 of 328 edition-budgets).** 2022-02 and 2022-03, both budgets: the
  acquisition of financial assets is not printed (the balance and the sales are); 2021-07, republican budget: the
  deficit is not printed. Not derived from the identities: a stored value is a printed one.
- **Not done.** 2020-04 and 2026-04 (no edition; the plan changed between March and May, so not carried over) and
  the initially approved plan need other sources (the monthly execution report on gov.kz, the budget laws); neither
  was checked from the pipeline.
- **Not in this branch.** `data/unified/macro_dims_long.csv.gz`, `metadata/dims_content_dates.json` and
  `reports/backfill_minfin_bulletins.md` are as on main; the next regular run rebuilds the unified file.
- **Tests.** tests/test_minfin_budget_plan.py: 16 passed (parser: Kazakh labels, the confirmed misprint and its three
  refusals, the second acquisition line, shifts up, down and partial, a plan no shift explains; data: the identities
  hold in every edition but the five). Whole suite: 1181 passed.

## 2026-12-28 — run 141 dropped TOTAL of INVESTMENT_BY_SOURCE_BY_REGION; the loader now refuses that (user: «Да»)

- **What happened.** Run 141 (52208989377, manual, success, data commit 3d259088a, 1 h 23 min; 63 datasets failed,
  NBK host down and Taldau outages). Taldau answered the item TOTAL of index 701827 with an empty tree, also after
  the two retries. `taldau_dims.fetch_regional` treats missing items as an outage or a structural change only above
  20 % of the items; one of eight is 12.5 %, so the dataset was written "ok" with a warning and without its 462
  TOTAL observations (2000-12-31 … 2025-12-31, the country and 21 regions). The history guard reported it in issue
  #99 after the fact. No other dataset lost stored observations in that run.
- **Data.** `data/processed/dims/investment_by_source_by_region.csv` restored from d9290cde2 (the commit before the
  run): the run changed nothing else in the file. The unified file is rebuilt by the next regular run.
- **Loader.** An item that has stored history and comes back with no record at all now fails the dataset whatever
  the share: RuntimeError (outage, previous data kept) when its tree was empty, StructuralChangeError when the tree
  had no national node. An item with no stored history stays a warning, and a code missing in one segment but read
  from another is not lost.
- **Tests.** tests/test_taldau_empty_answers.py: 7 passed (one item of eight: a warning without history, an outage
  with it, a structural change when the node is gone; the TOTAL is in the processed file).
- **Also in run 141, not acted on.** OIL_PRODUCTION 2025-07 … 2025-11 went back to the values held before
  2026-12-26 (8 034.7 -> 8 007.4 for 2025-10): Taldau has served two versions of these months within two days.

## 2026-12-28 — oil production: the flip of 2026-12-26 was a Taldau outage, not a revision (user: «Сверь добычу нефти», «Да»)

- **What happened.** OIL_PRODUCTION 2025-07 … 2025-11 rose by 12-27 thousand tonnes on 2026-12-26 (run 138) and
  went back on 2026-12-28 (run 141); OIL_PRODUCTION_ANNUAL 2000-2002 moved by 0.2-0.4 and back. On 2026-12-26
  Taldau answered the 2020-onward segment of index 701608 with an empty tree: the manifest of that download points
  at the 2-byte `[]` payload. `_root_values` read it as "a segment the table does not carry", so the monthly
  bulletin (preliminary figures) took over the months after 2019 that differ from Taldau, and the Energy Institute
  figures (rounded to 10 thousand tonnes) took over 2000-2002 of the annual series.
- **Which figures stand.** Taldau's, as the dataset's rule says and as stored now: 2025-07 8 607.1, 2025-08
  8 864.4, 2025-09 8 341.8, 2025-10 8 007.4, 2025-11 8 096.7 (bulletin: 8 631.5, 8 879.5, 8 354.2, 8 034.7,
  8 122.9). Taldau's answers archived on 2026-12-03 and 2026-12-24 carry the same 2025; the one of 2026-12-28 is
  byte-identical to 2026-12-24. The annual total does not adjudicate: the months of 2025 sum to 99 375.3 (Taldau)
  or 99 480.7 (bulletin) against the annual 99 556.6; the monthly sum is below the annual figure in 2022 (by 97.8)
  and 2024 (by 187.6) as well. 99 375.3 is the Energy Institute figure for 2025 (99 375.6).
- **Loader.** `bns_oil_gas._segment_values`: a segment that answers with no value although the stored series has
  years of that segment raises RuntimeError (an outage, the stored data is kept). Used for the two monthly
  segments of every product, the 2013 crude and condensate of 702142, and the three annual segments. A product
  that starts later (diesel 2015, jet fuel 2019) still has an empty first segment without error.
- **Data.** Unchanged. The 16 entries of 2026-12-26 and 2026-12-28 in
  `metadata/revisions/oil_production_revisions.jsonl` and `oil_production_annual_revisions.jsonl` record this
  outage and its reversal, not revisions by BNS; they are left as the record of what the pipeline saw.
- **Not covered.** `bns_oil_sector.py` reads its segments through the same `_root_values`; an empty segment there
  only leaves the series un-updated (no second source takes over), so it was left as is.
- **Tests.** tests/test_oil_gas.py: three new (empty 2020-onward segment with and without stored history; a
  product that starts later; an empty annual segment).

## 2026-12-28 — January-April 2020 of the bulletin found in the Kazakh attachment; January-April 2026 was never posted (user: «Дальше»)

- **Why.** BUDGET_PLAN_BY_EDITION (and every other bulletin dataset) lacked 2020-04 and 2026-04.
- **Probe.** `scripts/backfill_minfin_bulletins.py --probe` (new; run 52361248733 through `backfill-bulletins.yml`
  with `datasets=--probe`) asked gov.kz in Russian, Kazakh and English: each document by id, the budget direction's
  listing down to 2019-12 (1 200 documents) and five title searches, and listed every document created in
  2020-05 … 2020-07 and 2026-05 … 2026-07 with its attachments.
- **2020-04: found.** Document 37703, «Статистический бюллетень на 1 мая 2020 года» (posted 2020-05-29), attaches
  in Russian and English the workbook of document 31137 (January-March; the same file path). Its Kazakh version
  attaches another workbook, `/uploads/2020/5/29/f0af14ac…581596.xlsx`: tables 3, 7, 8, 10 are headed
  January-April 2020, «табл 2» gives 62 plan values and both budgets satisfy the identities.
  `minfin.CORRECT_ATTACHMENTS` points the document at that file for every bulletin reader. Plan, trn KZT, March ->
  April -> May 2020: republican revenue 11.206 -> 11.722 -> 11.722, republican expenditure 12.472 -> 13.828 ->
  13.803, republican deficit -1.598 -> -2.439 -> -2.439; state expenditure 14.905 -> 16.914 -> 16.933. The April
  2020 revision of the budget is in the April edition, not the May one.
- **2026-04: not published.** Postings of 2026: 2026-05-05 «на 1 апреля» (January-March; its Russian and Kazakh
  attachments differ in name but both are January-March) and 2026-07-03 «на 1 июня» (January-May). No bulletin
  document was created in June 2026 in any language, in the direction's listing or by title. The plan moved
  between the two (republican expenditure 26.276 -> 26.229 trn), so nothing is carried over.
- **Data.** Backfill run 52362211767, `datasets=BUDGET_PLAN_BY_EDITION yearly=2013-2018`: 10 505 rows (10 443
  before), 62 added, all of 2020-04-01; none removed or changed. 330 edition-budgets, the identities fail in the
  same five as before.
- **Other bulletin datasets.** BUDGET_RECEIPTS_BY_CODE_YTD, BUDGET_EXPENDITURE_ECONOMIC_YTD, RESOURCE_PAYMENTS_YTD,
  RB_QUASIFISCAL_YTD, REGIONAL_BUDGETS_YTD and the scalar bulletin series still lack 2020-04: the regular run reads
  only the latest editions, so they get it at their next backfill. Not run here: their year-to-date flows of May
  2020 change meaning when April appears, which needs its own check.
- **Not in this branch.** `data/unified/macro_dims_long.csv.gz`, `metadata/dims_content_dates.json` and
  `reports/backfill_minfin_bulletins.md` are as on main; the next regular run rebuilds the unified file.
- **Tests.** tests/test_minfin_budget_plan.py: two new (the document is read from its Kazakh attachment and the
  listing is not edited; 2020-04 is in the processed plan).

## 2026-12-28 — the budget plan: the law in every version (BUDGET_LAW_PLAN), April 2020 in every bulletin series, April 2026 not published (user: «Сделай все пункты по плану бюджета»)

- **1. The initially approved plan: new dataset BUDGET_LAW_PLAN** (`scripts/fetchers/budget_law.py`, agency `legal`).
  Article 1 of the fourteen laws «О республиканском бюджете на Y – Y+2 годы» (budget years 2013-2026), read on
  old.adilet.zan.kz in every version of each law (page «История изменений»; 37 versions dated within their budget
  year): revenue and its kinds, expenditure, net lending with loans and repayments, balance on financial assets with
  acquisitions and sales, deficit and non-oil deficit (also in per cent of GDP), financing. Stored monthly, the
  version in force at the end of each month, in million tenge, with the republican item codes of
  BUDGET_PLAN_BY_EDITION (REP.*) plus REP.FINANCING, the two deficits in per cent of GDP and REP.LAW_VERSION; 2 800
  rows. January is the law as adopted.
  - Checks per version (1 million): revenue = the sum of its kinds; net lending = loans - repayments; balance on
    financial assets = acquisitions - sales; deficit = revenue - expenditure - net lending - that balance; financing
    = -deficit. All 37 pass. The version of 2013-06-24 prints the deficit without its minus sign (870 572.9); the
    identity and the financing give the sign, and it is stored negative with a note.
  - **Cross-check against the bulletin.** The January edition of BUDGET_PLAN_BY_EDITION equals the law as adopted on
    every shared line in every year 2013-2026 (0.5 million), except two corrections already made in January: 2020
    (expenditure 190.6 million higher) and 2026 (48.0 million moved from the acquisition of financial assets to
    expenditure). So the bulletin's January edition is the initially approved plan, and both datasets confirm each
    other. Of 165 months with a bulletin edition, 88 carry the law's figures on every shared line; in the rest the
    bulletin's «с учётом корректировки» has moved without the law.
  - Versions per law: 2013 four (2012-11-23, 2013-06-21, 2013-06-24, 2013-11-29); 2014 three; 2015 three; 2016 three;
    2017 four; 2018 three; 2019 five; 2020-2024 two each (2020: 2019-12-04 and 2020-11-03 -- the April 2020 revised
    budget was a decree of the President, not a change of the law); 2025 and 2026 one each.
  - The law for 2027-2029 is not in LAWS: its id on adilet was not found (the site's search did not return it). To
    add by hand when known; the staleness check will flag the dataset in 2027 otherwise.
  - The processed file was produced here by `python scripts/update_dims.py --only BUDGET_LAW_PLAN` (old.adilet
    answers the sandbox); the unified file is left to the regular run.
- **2. April 2020 in the other bulletin series.** With `minfin.CORRECT_ATTACHMENTS` (the Kazakh attachment of
  document 37703, merged in #103):
  - Item-level datasets, `backfill-bulletins.yml` on the branch: BUDGET_RECEIPTS_BY_CODE_YTD +461 rows,
    BUDGET_EXPENDITURE_ECONOMIC_YTD +230, RESOURCE_PAYMENTS_YTD +12 (run 52366655794, yearly 2005-2018);
    RB_QUASIFISCAL_YTD +51, REGIONAL_BUDGETS_YTD +521 (run 52368001641, yearly 2013-2018). In each: rows of 2020-04-01
    only, none removed or changed. The first run, with 2005-2018, had also added four editions of 2011-2012 to the
    last two datasets, which start in 2013; they were reset to main and reloaded with the archives they were built
    from. April lies between March and May in the cumulative series (all 195 of the economic classification, 213 of
    219 receipt codes, 410 of 429 regional series; the rest carry refunds).
  - Scalar series (data/processed/minfin): the workflow does not commit them, so `update_minfin` was run here on that
    one workbook (downloaded from gov.kz/uploads, which answers the sandbox) through the backfill script's cache,
    with the listing replaced by document 37703 alone. 21 series gained 2020-04-30 and nothing else. Two files the
    run also touched were put back: GOV_ACCOUNTS_RECEIVABLE (its annual figures were overwritten by the 2020
    vintage) and STATE_BUDGET_DEBT_SERVICING (gained 2017 from the old edition). STATE_NON_OIL_DEFICIT_YTD has no
    April 2020: that edition does not print the line.
- **3. April 2026: no source.** `--probe` (runs 52368823697, 52369603534) searched gov.kz, project minfin, for
  everything dated «на 1 мая 2026» and for the execution reports. For 1 May 2026 Minfin posted only «Отчет об
  исполнении местного бюджета» (document 1012330); the reports on the republican and the state budget exist for
  1 June and 1 July 2026 (1023971, 1023954, 1040530) but not for 1 May, and the bulletin has no such edition. The
  law did not change in 2026. Nothing is carried over.
- **Seen on the way, not done.** The Treasury's monthly «Отчет об исполнении республиканского бюджета» (xlsx, the
  whole classification) carries three plan columns -- «утвержденный», «уточненный», «скорректированный бюджет» --
  next to execution. It would give the approved, the amended and the corrected plan by budget code every month it is
  posted; a separate dataset.
- **Not in this branch.** `data/unified/macro_dims_long.csv.gz`, `metadata/dims_content_dates.json` and
  `reports/backfill_minfin_bulletins.md` are as on main; the next regular run rebuilds the unified file.
- **Tests.** tests/test_budget_law.py (8: the wording of the 2026 and the 2013 law, the unsigned deficit, a version
  that does not add up, the history page, the version in force each month, fetch; data: identities every month,
  January equals the bulletin) and tests/test_bulletin_april_2020.py (8: every bulletin series with March and May
  2020 has April).

## 2026-12-29 — run 143 failed on a test of mine; the test is fixed (user: «как прошел прогон?»)

- **What happened.** Run 143 (52422987925, manual, main c32dcf961, 40 min) fetched everything but the 54 NBK
  datasets (data.nationalbank.kz did not answer the probe) and then stopped at the test step: `tests failed —
  production dataset changes will NOT be committed`. 1 failed, 1179 passed.
- **The test.** `tests/test_bulletin_april_2020.py::test_scalar_bulletin_series_have_april_2020`, added in #104,
  required that exactly one scalar series, STATE_NON_OIL_DEFICIT_YTD, lack April 2020, because the January-April
  2020 bulletin does not print the line. But before April 2022 that series is the identity deficit - National Fund
  transfers - oil export duty (`fetch_state_non_oil_deficit_ytd`), and with April 2020 now present in those three
  the run computed it. The data was right; the test demanded an absence the pipeline is built to fill.
- **Fix.** The test now requires that no series other than this one lacks April 2020; this one may lack it until
  a run has passed. No data change. The statement in the entry above that STATE_NON_OIL_DEFICIT_YTD has no April
  2020 holds only until the next run.

## 2026-12-29 — the history guard blocks: a file that loses stored observations is put back (user: «Есть ли предложения по улучшению работы пайплайна и качества данных?», «Да, сделай PR»)

- **Why.** `lib/history_guard` reported what a run did to stored history but never stopped it. In the fourteen runs
  before this date eight processed files lost stored observations (measured on the data commits): six tourism
  series cut to their last years on 2026-12-19, the 462 TOTAL observations of INVESTMENT_BY_SOURCE_BY_REGION on
  2026-12-28 (Taldau answered one item with an empty tree), and 8 observations of WDI_KAZ on 2026-12-24 (the World
  Bank withdrew them). Seven of the eight were faults, each repaired by hand days later (#87, #101). The loaders
  fixed since (#101 taldau_dims, #102 bns_oil_gas) each cover one reader; the same answer from another source
  would have gone through.
- **What.** `history_guard.enforce()`, called by `update_all` after the updaters and before the unified files are
  built: every processed CSV that lost stored observations since the commit the run started from is put back as
  committed (with its revision log), and its dataset is logged as failed -- «history guard: N stored observations
  would be removed (first..last; items …); the file is kept as committed». It appears in «Failed this run —
  previous data kept» and in the run's issue; the rest of the run is committed.
- **Not blocked.** A derived series (data/processed/derived, agency `derived`, `derived_from`): it follows its
  inputs -- unless another file was put back in the same run, when it is put back too. A series with
  `history_removal_ok: "<why>"` in its config entry, optionally `history_removal_ok_until: YYYY-MM-DD`. Set for
  WDI_KAZ (the World Bank withdraws values). New points, revised values, points before the old start and points
  inserted inside the stored span stay a report only.
- **What it does not do.** It compares keys (date, region, item), not values: a wrong value written over a right
  one is a revision, not a removal. A backfill or a load by hand is not guarded -- only `update_all` enforces.
- **If it blocks a real withdrawal.** The dataset stays frozen and is reported in every run until the config entry
  gets `history_removal_ok`; that is the intended cost of a false alarm.
- **Tests.** tests/test_history_guard.py: six new, on a temporary repository (a dataset that loses an item is put
  back with its revision log; new points and revised values pass; the standing and the dated exemption; derived
  series; no git; this repository's exemptions).

## 2026-12-29 — the identities of budget execution checked; three faults of the regional reader fixed (user: «Сделай проверку тождеств по исполнению бюджета»)

- **What was checked**, on the stored data:
  - state budget, табл 3 (scalar `STATE_*_YTD`), 168 months: deficit = revenue - expenditure - net lending -
    financial assets. One break, 2021-09 (-90 372.1), already in source_issues.
  - BUDGET_RECEIPTS_BY_CODE_YTD: specifics -> subclass -> class -> category. The loader checks these itself; apart
    from rounding in the PDF years, the only breaks are the 18 subclasses of 2015-2018 its note describes.
  - BUDGET_EXPENDITURE_ECONOMIC_YTD: a subclass = its specifics, 5 943 checks, one break (LOCAL.210, 2021-02, 17.2).
  - REGIONAL_BUDGETS_YTD, about 2 950 region-editions: revenue = its kinds; expenditure = its groups; balance =
    revenue - expenditure - net lending - financial assets; regions = all local budgets (0.5 %).
- **Faults of the reader found and fixed** (`scripts/fetchers/minfin_regions.py`):
  1. «Специальные поступления», a kind of revenue since the 2026 Budget Code, was not read: REV exceeded its kinds
     in every region of every 2026 edition (Aktobe, January-October 2026: by 15.7 bn). New item REV.SPECIAL.
  2. The January-August 2019 edition leaves the period cell of «II. ЗАТРАТЫ» empty in the region sheets; the reader
     then did not enter the section and dropped its fifteen groups. The section is now entered without its total.
  3. «табл 12» of the 2013-01 … 2014-11 editions is another table; its «социальный налог» row was stored as the
     national REV.SOCIAL_TAX (23.6 bn where the regions add up to 301.8 bn). A table 12 without «I. ДОХОДЫ» in the
     period column is not read.
- **Data.** Backfill run 52445769487 (`REGIONAL_BUDGETS_YTD`, yearly 2013-2018): 83 922 rows (83 499 before); +255
  EXP.01 … EXP.15 of 2019-08 (17 regions), +189 REV.SPECIAL of 2026, -21 national REV.SOCIAL_TAX of 2013-2014;
  nothing else changed.
- **Misprints of the bulletin, now in config/source_issues.yaml.** `regional_budgets_revenue_kinds_2023_11`: in all
  17 region sheets of January-November 2023 the kinds of revenue add up to exactly twice the revenue (Akmola: 1 091.2
  against 545.6 bn); the totals are in line. `regional_budgets_expenditure_2019_08`: no «II. ЗАТРАТЫ» in the region
  sheets, and the balance is printed as if expenditure were zero.
- **Small one-offs, listed in the test, not in source_issues.** 2013-04 Aktobe and North Kazakhstan: expenditure
  439.7 and 560.6 mln below its groups. 2014-07 Almaty region: balance 20.5 mln off. 2015-12: 19.0 bn that table 12
  books in group 12 is financial assets in the region sheets (regions 0.53 % below the total).
- **Permanent checks.** tests/test_budget_identities.py, eight tests marked `cross_source`: the run reports a break
  and commits the data all the same. Each known break is listed with its cause; a new one fails the check.
- **Not in this branch.** The unified file, `metadata/dims_content_dates.json` and the backfill report are as on
  main; the next regular run rebuilds the unified file.

## 2026-12-29 — items 2-11 of the list of open proposals (user: «Сделай все пункты с 2 до 11»)

- **2. Data tests no longer block a run.** The tests of mine that read processed files (tests/test_minfin_budget_plan.py,
  test_budget_law.py, test_taldau_empty_answers.py, test_bulletin_april_2020.py) are marked `cross_source`: the run
  reports a failure and commits the data. Run 143 of 2026-12-29 was lost to one of them. Parser tests stay blocking.
- **3. The 2027 budget in BUDGET_LAW_PLAN.** The law of 30 November 2026 № 14-I «О республиканском бюджете на
  2027-2029 годы» (old.adilet.zan.kz/rus/docs/Z2600000014; Parliament's numbering of laws restarted in autumn 2026, so
  the id was found by going through the ids, the site's search does not find it): revenue 25 443 bn, expenditure
  29 044 bn, deficit -4 565 bn (2.3 % of GDP); every identity of Article 1 holds. The law writes «теңге» in one
  place; the reader accepts it. A budget year is stored only up to the current month, so 2027 enters on 2027-01.
- **4. A conflict with main is rebuilt, not rerun.** scripts/ci/rebuild_on_main.sh, called by the update workflow
  when the run's commit does not rebase: if main changed none of the DOWNLOADED files the run changed
  (data/processed, data/raw, metadata, dictionaries), the run's downloaded files are laid over the new main and
  everything BUILT from them (unified datasets, project_knowledge, model_data, dashboard) is built and tested again
  with main's code (`python scripts/update_all.py --rebuild`, new), then pushed. Otherwise, or if the rebuild fails,
  one fresh run is started as before. Runs 117 and 137 were rerun whole (about three hours each) for conflicts in
  built files. The job now fails with «The run's data did not reach main» only when neither way worked.
- **5. New dataset BUDGET_EXECUTION_REPORT_YTD** (scripts/fetchers/minfin_execution.py): the Treasury's monthly
  «Отчет об исполнении республиканского / государственного бюджета на 1 …», 2017-12 … 2026-11 (213 reports,
  33 473 observations): for each line of the budget the APPROVED, AMENDED and CORRECTED budget of the year, the plan
  for the period and the execution -- revenue and its kinds, expenditure by the 15 functional groups, lending,
  financial assets, deficit, non-oil deficit, financing. The only source with the three annual plans side by
  side. Checks on all 213 reports: seven identities per report and measure -- two reports break one (the state
  budget's transfers of 2020-01 repeat the line above; its annual deficit of 2022-07 is 2.0 bn off its lines), both
  in config/source_issues.yaml. Against the other sources: APPROVED = the law as adopted in 1 385 comparisons of
  1 385; the state budget's execution = the bulletin's scalar series in every month but 2021-09 (the bulletin's own
  break); CORRECTED = the bulletin's plan on revenue, taxes and expenditure in all but two editions. 205 files were
  downloaded from gov.kz in the sandbox by the paths the probe listed; the four newest reports of each budget
  (2026-08 … 2026-11) were loaded from GitHub Actions (backfill run 52461787950). gov.kz's listing has to be asked
  with `Accept-Language: ru`: without it the English version answers, which holds 83 of the 107 reports of the
  republican budget and none after «на 1 июня 2025» -- the first two loads from Actions found nothing new for that reason.
- **6. «Not updated for days».** metadata/failing_since.json keeps, for every dataset whose update failed, the day
  its current row of failures began; the run report lists them by source («nbk: 54 dataset(s), the longest for 4
  days (since 2026-12-26)») and the run's issue carries the section. A dataset that updates again leaves the file.
- **7. Standing identity checks** for BUDGET_RECEIPTS_BY_CODE_YTD (revenue = categories 1-5, all receipts =
  categories 1-9, category = classes, class = subclasses in every edition since 2005; subclass = specifics since
  2013 with the 21 known breaks of 2015-2018 listed) and BUDGET_EXPENDITURE_ECONOMIC_YTD (total = categories =
  classes, class = specifics; one break, LOCAL.210 of 2021-02, 17.2 mln). `cross_source`.
- **8. bns_oil_sector.py**: an empty Taldau answer for years the stored series has is an outage (RuntimeError,
  previous data kept), for each segment of investment separately -- one empty segment would have cut
  INVESTMENT_OIL_GAS to the other segment's years.
- **9, 10. Backfill workflow**: commits data/processed/minfin too (a scalar load was lost before), has the inputs
  `scalars` and `probe`, and is started by hand only (a push used to start a second run that cancelled the first).
- **11. The history guard looks at values**, in three narrow shapes that a reader's fault produces and a revision
  does not (lib/history_guard.value_faults): the stored values moved one observation along the dates (12 dates or
  more, nine in ten of those that can show it); a run of identical values grew inside the stored span (the `flat`
  finding, now blocking); nine in ten stored observations of a file changed by one power of ten (a unit read
  differently). The file is put back as committed and the dataset listed as failed; `history_change_ok: "<why>"`
  exempts a series. On the last 40 data commits (1 334 file comparisons) none of the three fires. A general
  «values changed too much» rule is deliberately absent: sources revise history, and revisions are recorded.
- **Not in this branch.** The unified file and `metadata/dims_content_dates.json` are as on main; the next regular
  run rebuilds them.

## 2026-12-29 — NBK series that stand while data.nationalbank.kz is down: what can be backed up and what cannot (user: «Дальше»)

- **Finding.** The site fallbacks of 2026-12-11 work (in run 144 the balance of payments, external debt, KASE volumes,
  payments and the other 70-odd covered series updated from nationalbank.kz). The 54 NBK entries that failed in every
  run since 2026-12-26 are the ones with NO site source; my line «the fallback does not switch on» in the list of
  proposals was wrong.
- **Now backed up (5).** CASHLESS_PAYMENTS_COUNT / _VALUE and CASH_WITHDRAWALS_COUNT / _VALUE from the block
  «Платежные карточки***» of sheet 4.1 of the Statistical Bulletin tables, REMITTANCES_RECEIVED from «Объем полученных
  переводов» (fetchers/nbk_scalar_fallback.py BULLETIN_ROWS). Compared with the stored API series on every shared
  month: cash withdrawals equal on all 26; cashless differ only on 2024-10..12 (the site shows the revision the
  payment-card series already list in KNOWN_DIFFERENCES) and by the API's rounding of 2026-05; remittances received
  equal on 32 of 33 months (2026-08: 12 152.07 in the API, 12 150.30 on the site, left as the API has it). A dry run
  adds 2026-10 to all five: cashless 1 300.7 mln transactions and 17 068.6 bn tenge, cash withdrawals 18.0 mln and
  2 017.1 bn, remittances received 14 155.0 mln tenge. Caveat kept in the module: for the latest month the card block
  and the instruments block of the same sheet disagree (2026-10: 1 318.7 against 1 326.1 mln card payments), so
  cashless + cash need not equal PAYMENT_CARDS_* until the API answers.
- **No longer reported as failed (5).** CAPITAL_ADEQUACY_RATIO, NPL_RATIO, BANK_ROA, BANK_ROE, LOANS_TO_ECONOMY ended
  at the source in 2024 (`lifecycle: superseded…`, successors named in the config). While the API is down their
  stored series is returned as it is (nbk_scalar_fallback.kept) instead of five failure lines a run. Any other error
  than an outage is raised as before.
- **Still without a source (44), by cause.** Enterprise survey, 17 scalar series and 7 by-sector datasets: PDF only,
  the next edition in February 2027 (the PDF reader is prepared). Remittances by currency (6) and
  NON_CASH_PAYMENTS_SHARE: no figures on the site. Insurance premiums (2): the site is quarterly, the series monthly.
  GOLD_BULLION_SALES, INFLATION_TARGET, EXCHANGE_RATE_CNY_KASE, LOANS_MICROFINANCE_* (2): no site table.
  LOANS_*_BY_PURPOSE (2), LOANS_BY_CREDITOR_TYPE, LOAN_PORTFOLIO_QUALITY: the site groups differently.
  GOV_SECURITIES_SECONDARY_MARKET: the site's months are revised vintages. EXTERNAL_DEBT_SERVICE_SCHEDULE: a source
  exists but ends where the store does (2026-07-01), not wired.
- **Minfin's listing by language, checked on the probe of 2026-12-29:** the Statistical Bulletins are complete in the
  English listing the regular run reads (115 documents by two titles against 119 in the Russian one, the same
  editions); only the Treasury's execution reports are cut there.

## 2026-12-29 — site fallback for the external debt service schedule (user: «Дальше»)

- EXTERNAL_DEBT_SERVICE_SCHEDULE (form 346) gets a site source (fetchers/nbk_dims_fallback.py): NBK's file «Внешний
  долг по срокам, оставшимся до погашения (График платежей по обслуживанию внешнего долга, …)» on the page «Внешний
  долг», sheet «1. график ВД». All 121 items of 2026-07-01 (5 sectors x principal, interest x 11 horizons, and the memo
  row of repayment in goods) equal the stored API figures to 0.000001 mln USD; the sectors' principal adds up to
  187 871.07 mln USD = EXTERNAL_DEBT.
- The file carries the latest quarter only, so when NBK replaces it there is no point shared with the store. Such a
  source has to prove itself (`SELF_CHECKED`): the reader refuses a sheet whose sectors' principal does not add up to
  its «ВСЕГО ВД», or that does not give 121 items; the same quarter with other numbers is still a structural change.
- Nothing is added today: NBK's page still ends at 1 July 2026 (only the preliminary estimate of 1 October is
  posted, and it is not read). The final figures for 1 October usually come in early January; if the API is still
  down then, the dataset takes them from the site.

## 2026-12-30 — external debt and gross FDI fallbacks after NBK's release for Q3 2026 (user: «Да»)

- **What broke in the scheduled run 146.** NBK published external debt on 1 October and FDI for Q3. The debt file no
  longer has the sheet «2. аналитическое представление» (17 series failed), and the FDI file revised 29 of 4 364
  industry and 24 of 6 929 country points, all of 2026 Q1-Q2, which the fallback refused (2 datasets).
- **External debt, nine series** are now lines, or sums of lines, of the sheet «1. стандартное представление»
  (`ED_SUMS`): equal to the dropped sheet on all 50 quarters 2014-04..2026-07 of the file downloaded 2026-11-26, which
  had both. **Three** (PUBLIC_SECTOR, STATE_CONTROLLED, PRIVATE_SECTOR) come from the file of the public sector's debt in
  the extended definition: equal on 46 of 48 quarters, the other two (2026-04, 2026-07) revised by this release.
- **EXTERNAL_DEBT_DUE_WITHIN_YEAR** comes from the sheet «2. КВД» of the debt-by-remaining-maturity file. It carries one
  date, still 2026-07-01; the reader checks that the parts add up to the total before a new date is added.
- **No source: EXTERNAL_DEBT_LOANS, _DEBT_SECURITIES, _TRADE_CREDITS, _OTHER_LIABILITIES.** They include intercompany debt
  by instrument, and the site prints it undivided (82 529 mln USD on 1 October 2026). Without it loans would read about
  80 bn lower. They stay at 2026-07-01, before the revision, until the API answers.
- **Gross FDI** may now be revised in its latest 8 quarters (`REVISABLE`); every earlier point must still be equal.
- **Run 147 loaded both and was stopped by a test**, nothing committed: `test_oil_sector.py` expected exactly 86 quarters
  of gross FDI in mining and got 87. It and two annual counts of the same kind (oil and gas investment, 23 years; volume
  indices of oil and gas value added, 16) now check that no period is missing, whatever the length.

## 2027-01-01 — CPC shipments and stoppages, OPEC+ targets, oil plans, LPG price caps (user: «Сделай PR»)

- **CPC_SHIPMENTS_BY_ORIGIN** (fetchers/cpc.py): tonnes loaded at the marine terminal from Tengiz, Karachaganak, Kashagan, other
  Kazakhstan producers and Russia, 59 months of 2016-11..2022-01, split in 39. All 1 365 press releases of 2009-2026 were read. The
  parts add up to each month's total, and the months of 2018, 2019 and 2020 to CPC's yearly totals to the tonne. 2021-10 is the
  remainder of the year. CPC stopped these releases in 2022.
- **CPC_STOPPAGES** (config/cpc_stoppages.yaml): 45 stoppages of 2012-2026 with URLs. A new planned stop is added by itself; any
  other release about a stop is a warning, to be read and entered. Weather stops are incomplete.
- **OPEC_PLUS_KAZAKHSTAN** (config/opec_plus_kazakhstan.yaml): the target by month from 2023-04 and five versions of the
  compensation plan. Hand-kept, as opec.org refuses automated requests (403): enter a new target after each OPEC+ meeting.
- **OIL_PRODUCTION_PLAN_VINTAGES**: the Ministry of Energy's plan for 2026 as it fell from 100.5 to 95 mln t, and for 2027.
- **LPG_PRICE_CAPS** (fetchers/lpg_caps.py): wholesale cap from 2012-08 (29 acts) and retail caps by region (2020-04..2021-02,
  from 2024-07), read on old.adilet.zan.kz; new orders are found by the site's search.
- **Not found:** a plan by field, and monthly output by field or exports by route from an official page. САЦ ТЭК compiles both, but
  only Reuters' retelling is public; they wait for a table from САЦ ТЭК or the Ministry of Energy. Motor fuel caps are not
  entered: order V1500011165 is shown in its last redaction only.
- **Two faults of the new year, fixed in the same change.** NBK's base-rate page for 2027 lists the meetings with empty rates, and
  the site fallback of BASE_RATE failed on them: such rows are skipped. A test of the same fallback read the real date against a
  page saved in 2026 and failed from 1 January, which would have stopped every run; its date is now fixed.

## 2027-01-01 — three vintages of the Government forecast held the numbers of the edition before (user: «Да, исправить»)

GOV_MACRO_FORECAST_VINTAGES (config/gov_forecast_vintages.yaml), gov.kz record 26689, ПСЭР 2018–2022. Found while the vintages were
compared with the appendices in the project sgp-kz. Every cell was re-read on the pages of the PDFs; the ministry's comparison
tables (files 35433 and 35430) name the values of each edition. All years of 2017-08, and 2017-2018 of the other two, were wrong.

| Vintage | File was → is | Year | GDP, bn KZT | Real GDP, % | GDP, bn USD | KZT per USD | Brent | Oil, Mt | CPI, % |
|---|---|---|---|---|---|---|---|---|---|
| 2017-08 | 35438 → 35436 | 2017 | 49 740.6 → 51 855.3 | 102.5 → 103.4 | 150.7 → 156.4 | 330.1 → 331.6 | 50 | 81.0 → 84.5 | 6-8 |
| | | 2018 | 54 130.3 → 55 906.2 | 103.1 | 164.0 → 164.4 | 330.1 → 340.1 | 50 → 45 | 86.0 | 5-7 |
| | | 2019 | 58 571.9 → 60 800.0 | 103.0 → 103.5 | 177.5 → 178.8 | 330.0 → 340.0 | 50 → 45 | 87.0 | 4-6 |
| | | 2020 | 62 558.5 → 65 352.3 | 103.2 → 103.9 | 189.6 → 192.2 | 329.9 → 340.0 | 50 → 45 | 87.0 → 87.3 | 3-4 |
| | | 2021 | 66 905.8 → 70 362.3 | 103.3 → 104.0 | 202.7 → 206.9 | 330.1 → 340.1 | 50 → 45 | 87.0 → 87.5 | 3-4 |
| | | 2022 | 71 714.9 → 75 875.4 | 103.5 → 104.2 | 217.3 → 223.2 | 330.0 → 339.9 | 50 → 45 | 87.0 → 88.6 | 3-4 |
| 2018-04 | none → 35432 | 2017 | 51 855.3 → 52 413.4 | 103.4 → 104.0 | 156.4 → 160.8 | 331.6 → 326.0 | 50 → 54.4 | 84.5 → 86.2 | 6-8 |
| | | 2018 | 55 906.2 → 57 206.7 | 103.1 → 103.8 | 164.4 → 168.3 | 340.1 → 339.9 | 45 → 55 | 86.0 → 87.0 | 5-7 |
| | | 2019-2022 | unchanged | | | | | | |
| 2018-10 | 35432 → 35430 | 2017 | 52 413.4 → 53 101.3 | 104.0 → 104.1 | 160.8 → 162.9 | 326.0 | 54.4 | 86.2 | 6-8 → 7.1 (actual) |
| | | 2018 | 57 206.7 → 58 242.9 | 103.8 | 168.3 → 166.4 | 339.9 → 350.0 | 55 → 60 | 87.0 | 5-7 |
| | | 2019-2022 | removed | | | | | | |

- **2019-2022 of 2018-10 are absent, not carried over.** The October amendment is a table of 2018 only; its footnote sends 2019-2022
  to the 2019-2023 forecast (vintage 2018-08). 32 observations are gone for that reason; the yaml and dims.yaml say so.
- **2018-04 keeps 2019-2022**: its appendix prints them, equal to August 2017, with the footnote that they will be revised later.
- 53 changed values are in metadata/revisions with the reason «pipeline correction». The file format is unchanged. The unified file is
  rebuilt by the next automated run. Test: `test_government_forecast_2017_2018_vintages_hold_their_own_numbers`.
- **Not in the dataset** (gov.kz has them, not added): the editions of 2016-02-23, 2016-09-13, 2017-04-27 (file 35438, whose numbers
  stood under 2017-08), 2017-10-17, 2019-04-29, 2019-10-01.

## 2027-01-01 — six missing editions of the Government forecast added (user: «добавь недостающие редакции ПСЭР»)

GOV_MACRO_FORECAST_VINTAGES goes from 27 to 33 vintages (12 August finals, 8 first-stage drafts, 13 amendments; the note of the
dataset had miscounted the last two kinds). Every value was read on the pages of the documents on gov.kz.

| Vintage | Forecast | gov.kz record / file | What it holds |
|---|---|---|---|
| 2016-02 | 2016–2020, amendment 23.02.2016 | 26678 / 35408 | 2016; Brent 30 to 2020 |
| 2016-09 | 2016–2020, amendment 13.09.2016 | 26678 / 35407 | 2015 actual, 2016 |
| 2017-04 | 2018–2022, first stage 27.04.2017 | 26689 / 35438 | 2017-2022, all indicators |
| 2017-10 | 2017–2021, amendment 17.10.2017 | 26683 / 35417 | 2016 actual, 2017 |
| 2019-04 | 2020–2024, first stage 29.04.2019 | 287128 / 401894 | 2019-2024, all indicators |
| 2019-10 | 2019–2023, amendment 01.10.2019 | 24344 / 32143 | Brent 55 in 2019-2023 only |

- **Years and indicators an amendment does not give are absent**, as in 2018-10. 2016-02 has no appendix of its own: 2016 is the
  «Одобренный 23 февраля 2016 года» column of the September comparison table, Brent for 2017-2020 is from the consolidated text.
- **2019-10 amended the budget alone**; its macro table was not reissued. Brent is what the consolidated text states, unchanged since
  2019-03. Do not read the vintage as a new macro forecast.
- **Still missing:** the amendment of 2015-11-17 (protocol 47) to the 2016–2020 forecast. It is named on the title page of the
  consolidated text (file 35409); no document of it is in the record.
- Test: `test_government_forecast_amendments_hold_only_what_they_give`. The unified file is rebuilt by the next automated run.

## 2027-01-01 — tariff levels and sizes read in the scanned orders of КРЕМ (user: «Начни тарифы»)

- TARIFF_DECISIONS gave a size for 253 of 3 936 decisions, as the level is only in the attached scans. The files of all decisions (2 857, 2017-2026;
  their links were already in data/raw/krem) were read by tesseract: 703 decisions now have a size, 450 of them from the orders.
- **How a level is trusted** (fetchers/krem_orders.py): income / volume of the estimate equals the tariff printed under them (905 rows), the
  text of the order names it twice or the file has a text layer (619), or two rows print it (50). 1 809 of 3 543 stay unread: half of the
  amendments change an estimate without naming a tariff, and older scans are poor; 37 files are gone or damaged.
- **The 450 sizes:** 303 zeros (the estimate changed «без повышения тарифа») and 147 changes, median +6.9 %. Checked: 14 of 14 texts read by
  eye; the one change also announced in КРЕМ's news (gas, Karaganda, 2023-01: -24 %) reads -23.9 %.
- **Caveats.** The change is the average tariff without VAT, not the households'. It is missing where the previous order was not read, or where a
  company holds several tariffs the titles do not tell apart. New dataset KREM_TARIFF_LEVELS: 1 294 levels.
- New orders are read by the update run (tesseract installed in the workflow, at most 60 files and 7 minutes a run).
- PITFALL: gov.kz answers 429 to the order PAGES after about 15 requests; the files under /uploads are not limited at one a second.

## 2027-01-01 — exports of Almaty and Shymkent by product for 2023 restored (user: «Да»)

- **The gap:** in 2023 both cities had their total exports but no HS sections and no products. BNS has the lines; our loader withheld them.
- **Why:** on the sheet 2023 of the export workbook (element 446905) an empty second heading «г. Шымкент» (row 47675) stands right under «г. Алматы»
  (row 47674). The 4 607 lines of Almaty were counted as Shymkent's, neither city met its published total, and the check dropped both for
  all 12 months. Nothing wrong was stored.
- **Fix** (fetchers/bns_trade.py): an empty heading right under a heading with figures is skipped. The lines under it add up to Almaty's
  total in all 24 columns, and every region of 2023 now verifies. 2023: Almaty 7 137.6, Shymkent 785.9 mln USD.
- **Restored, nothing else changed:** 264 values per city in each of the two datasets by HS section, 228 in the volumes by product; in
  REGIONAL_PRODUCT_BALANCE exports, imports and apparent use of both cities.
- A region whose breakdown is withheld is now a warning of the run, and a test fails if a region lacks it from 2023 on.

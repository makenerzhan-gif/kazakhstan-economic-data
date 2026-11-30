# Update Log

Recent entries, oldest first; append new ones at the end. Entries from 2026-08-30 to «2026-11-07 — four datasets failing since mid-October fixed; natural-capital workflow limited to main» are in docs/UPDATE_LOG_ARCHIVE.md in the
repository (not synced into the Claude Project). When this file grows past ~60 KB, move the oldest entries there.

## 2026-11-07 — 22 item-level datasets: housing prices, loans by industry and purpose, NBK operations, gross FDI, price chains, forecasts (the «11 пунктов» request)

Item-level datasets 243 -> 265 (config/dims.yaml). New fetchers: fetchers/nbk_cube.py (sums of the NBK's fully
disaggregated open-data forms), fetchers/nbk_operations.py (interventions, open position, deposit auctions),
fetchers/manual_vintages.py (hand-kept forecast vintages); taldau_dims.fetch_regional gained per-item index_id,
quarterly/annual dating, `flat_regions` + `region_terms` (city lists) and `segments` (an index whose dimensions changed).

1. **Housing prices** (Taldau 703083 / 703116, monthly, by city): HOUSING_PRICE_INDEX_BY_CITY (new, resale, rent; m/m and
   y/y), HOUSING_PRICE_M2_BY_CITY (KZT per m2). National 2026-08: new +0.6 % m/m, +13.1 % y/y; 625 435 KZT/m2.
   sources.yaml had the index as frozen at 2020: only its quarterly period is.
2. **Loans by industry and purpose, mortgages** (NBK forms 488 stock / 493 issued, monthly from 2023-01): LOANS_STOCK_BY_INDUSTRY,
   LOANS_STOCK_BY_PURPOSE, LOANS_ISSUED_BY_INDUSTRY, LOANS_ISSUED_BY_PURPOSE. Form 488's second-tier banks at 2026-09-01,
   42 825 457.5 mln KZT, equal BANK_LOANS_STB_TOTAL to the tenge. Housing loans to individuals: stock 8 195.6 bn KZT
   (2026-09-01), issued 265.1 bn in August 2026. Form 47 (LOAN_PORTFOLIO_QUALITY): debt by days past due and provisions.
3. **NBK operations**: NBK_FX_INTERVENTIONS (net, mln USD, 1996-01 on; gold-mirroring FX sales from 2025-01),
   NBK_OPEN_POSITION (balance and instruments, monthly average and end of month, 2020-01 on; 2026-11-05 balance
   -8 705.65 bn KZT), NBK_DEPOSIT_AUCTIONS (monthly volume, number, weighted yield, 2019-02 on),
   GOV_SECURITIES_OUTSTANDING_BY_TYPE (form 430, incl. NBK notes; 454 129 mln at 2025-01-01 = the open position's notes).
4. **Gross FDI inflow** (forms 286 / 287, quarterly 2005 Q1 on): by industry and by country; totals equal in all 86 quarters
   (2024 17.9 bn USD, 2025 20.4 bn).
5. **Wages by region**: WAGE_BY_REGION_QUARTERLY (Taldau 702972, 2016 Q1 on; 2026 Q2 national 486 386, Astana 647 920 KZT).
6. **Agricultural producer prices**: AGRI_PRODUCER_PRICE_INDEX_BY_REGION (Taldau 703025; Taldau has no 2026-08).
7. **Construction prices and tariffs**: CONSTRUCTION_PRICE_INDEX_BY_REGION (total, works, machinery), FREIGHT_TARIFF_INDEX_BY_REGION
   (two Taldau segments stitched at 2026-01), COMMUNICATION_TARIFF_INDEX.
8. **Legal entities**: LEGAL_ENTITIES_BY_REGION (registered / active, 2011-01 on; 559 558 / 451 479 on 1 October 2026).
9. **Household debt**: IMF_FSI_HOUSEHOLDS (debt/GDP 15.3 %, debt/income 80.9 %, debt service 5.5 %, 2023 Q4; the IMF series
   stops in 2024 Q1); current household lending by purpose and overdue from forms 488 / 47 above. Not machine-readable:
   the Financial Stability Report, First Credit Bureau dashboards, number of borrowers.
10. **NBK forecasts**: config/nbk_forecast_rounds.yaml -> NBK_FORECAST_ROUNDS, 16 rounds Dec-2022 … Aug-2026 (GDP and CPI
    ranges, Brent); every number found in its report's text.
11. **Government forecast (ПСЭР)**: config/gov_forecast_vintages.yaml -> GOV_MACRO_FORECAST_VINTAGES, 27 vintages 2015-2026
    (GDP, growth, implied exchange rate, Brent, CPI band, oil output); the implied rate comes out round in every forecast
    year, which checks the transcription. Both YAML files are maintained by hand: a new NBK round four times a year, a
    new Government vintage each August (gov.kz misfiles them; the 2027-2029 forecast is under record 1060939).

Big forms are fetched in full once and then from 6 months back (API startDate); their pages are archived gzipped.
Tests: tests/test_new_sources_2026_11.py (12 + 2 cross-source), tests/test_dims.py config checks.

## 2026-11-09 — the second batch of missing indicators: loan rates by purpose, securities market, vacancies, investment by source, KASE, KMG, FAO, UN population, transport by mode, consumer sentiment (the «сделай все» request)

Item-level datasets 265 -> 282. New fetchers: fetchers/kase_dims.py (KASE indices from the TradingView feed, corporate
bond volumes from the news API), fetchers/kmg.py (the KazMunayGas quarterly databook), fetchers/world_misc.py (FAO, UN WPP);
nbk_cube gained "" codes (a field contributing nothing to the item), `distinct` rates datasets and `field_aliases`;
bns_dims a `year_rows_months` layout; nbk_expectations derives the consumer sentiment index.

1. **Oil by project**: KMG_OIL_PRODUCTION_AND_TRANSPORT (KMG databook, 2015 Q1 on): production by asset in KMG's share and
   Tengiz / Kashagan / Karachaganak at 100 % from the shares (2025: 39.0 / 17.9 / 10.9 mln t); transport by КазТрансОйл,
   the Kazakhstan-China pipeline, МунайТас and the CPC; export / transit / domestic shares. Field-level monthly output
   (Ministry of Energy briefings, gov.kz answers 403 from the sandbox) and crude exports by route (KazTransOil press
   texts, CPC annual releases) are not machine-readable and stay out.
2. **Business tendency surveys**: BNS discontinued them after 2024 Q4 (last release 15.01.2025); not connected. The NBK
   enterprise survey stays the live source.
3. **Labour market, high frequency**: VACANCIES_BY_REGION_QUARTERLY (Taldau 703008 vacancies, 702998 hires),
   EMPLOYEE_SEPARATIONS_BY_REGION_QUARTERLY (703003), REGISTERED_UNEMPLOYED_SHARE (monthly, national),
   REGISTERED_UNEMPLOYED (annual). Wage arrears: no live BNS series since 2016.
4. **Government securities**: GOV_SECURITIES_PRIMARY_AUCTIONS (form 17) and GOV_SECURITIES_SECONDARY_MARKET (form 16),
   monthly volumes by instrument and term from 2022-12 (NBK notes 942 107 mln KZT placed in August 2026).
5. **Loan rates**: LOAN_RATES_BY_PURPOSE (form 27, 2022 on; mortgage 10.69 %, consumer 22.29 % in August 2026; by
   enterprise size and maturity), LOAN_RATES_BY_MATURITY (form 486, 1997 on, six maturity buckets).
6. **KASE**: KASE_INDICES (INDEX_KASE from 2000, KASE_TR, KASE_BMY / KASE_BMC corporate bond indices from 2017, MM_INDEX,
   CAPBILLS_KZT; monthly average and end of month), KASE_CORPORATE_BOND_VOLUMES (primary / secondary, 2019 on).
7. **Trade in services**: by type already in IMF_BOP_QUARTERLY (CD_T.S*, DB_T.S*); NBK forms 447 / 448 (by country) are
   empty on the API. Nothing added.
8. **Tax arrears**: kgd.gov.kz is gone; the new portal has only a semi-annual xlsx with the national total (1.07 trn KZT at
   01.01.2026, 1.18 trn at 01.07.2026) and no tax or regional split. Not connected; Minfin remains the source for receipts.
9. **Investment by source of financing**: INVESTMENT_BY_SOURCE_BY_REGION_YTD (Taldau 701827, dictionary 459, 2018-01 on,
   by region) and INVESTMENT_BY_SOURCE_BY_REGION (annual 2003-2025). The five sources add up to the total; the GDP model's
   hand-entered budget investment (manual_inputs iok_budget_private_split) is the January first release, the annual
   revised figures are 2.7 % (2024) and 1.5 % (2025) higher.
10. **FAO_FOOD_PRICE_INDEX**: nominal FFPI and five sub-indices, 1990-01 on (September 2026 135.6).
11. **UN_WPP_POPULATION**: WPP 2024 for Kazakhstan, every variant, sex, 0-14 / 15-64 / 65+, fertility, life expectancy,
    net migration, 1950-2100 (medium 2050: 26.5 mln).
12. **High-frequency activity**: FREIGHT_BY_MODE_MONTHLY and FREIGHT_TURNOVER_BY_MODE_MONTHLY (BNS 445258 / 3885, rail,
    road, pipeline, air, sea, inland water, discrete months from 2007-01; rail from 2025 excludes empty wagons -- source
    issue freight_rail_empty_wagons_2025). Electricity consumption (KEGOC map, a snapshot without history), rail loading
    (КТЖ texts) and fiscal-receipt data (none published) stay out.
13. **Consumer confidence**: the NBK's «Индекс потребительских настроений» is reproduced from the household survey the
    pipeline already fetches (INFLATION_EXPECTATIONS_SURVEY items CSI, CSI.CURRENT, CSI.EXPECTATIONS, CSI.Q9 … Q25):
    May 2022 104.1, December 2023 115.7, October 2025 99.1 as published; monthly 2016-2025, quarterly from 2026.

Tests: tests/test_new_sources_2026_11b.py (11 + 1 cross-source).

## 2026-11-10 — derived analytics (block A) and 17 new sources (block B)

**A. Analytics derived by this repository** (scripts/fetchers/analytics.py, agency `derived`, computed in update_dims from the
processed files of the same run; not published by any source -- every note says how):
1. CORE_INFLATION_MEASURES: trimmed means (15 % / 30 %), weighted median, diffusion indices over 21 CPI components with the
   2022 BNS weights held fixed; the components' weighted mean tracks the published CPI (correlation 0.982 m/m, 0.992 y/y).
   October 2026: trimmed mean 9.0 %, median 8.5 %, CPI 9.2 % y/y.
2. MONETARY_CONDITIONS: real ex-ante (household expectations) and ex-post base rate, real TONIA, MCI = real-rate gap
   + 1/3 x REER gap (2016+ means). September 2026 real ex-ante rate 4.1 %.
3. OUTPUT_GAP: HP, one-sided HP, Hamilton (h=8, p=4), unobserved components on SA real GDP; 2026 Q2 +2.2 … +7.3 % (mean
   +4.2 %) -- the BNS SA series jumps 6.5 % q/q in 2026 Q2. Potential growth (HP) 5.2 % a year.
4. CREDIT_GAP: credit-to-GDP 25.1 %, Basel gap (one-sided HP, lambda 400 000) +3.8 pp, credit impulse -0.35 pp (2026 Q2).
5. FISCAL_STANCE: non-oil GDP, oil-gas share 15.5 %, non-oil balance -8.7 % of non-oil GDP, fiscal impulse -1.0 pp (2025).

**B. New data**:
6. FRED (monthly means): VIX, USD_BROAD_INDEX, USD_EME_INDEX, US_BAA_SPREAD (Moody's Baa less 10y; the ICE BofA HY spread
   is licensed for internal use and FRED keeps only three years of it), US_NFCI.
7. IMF PCPS: URANIUM_PRICE (1992 on, 72.47 USD/lb in 2026-09), CHROMIUM_PRICE, MANGANESE_PRICE. PCPS now also carries
   Brent (POILBRE): sources.yaml corrected; OIL_PRICE_BRENT stays World Bank.
8. SOVEREIGN_RATINGS: 61 actions of S&P, Moody's, Fitch since 1996 (config/sovereign_ratings.yaml), monthly notch and outlook.
9. Social standards: SOCIAL_STANDARDS (MRP, MZP, legislated VPM, minimum and base pension by effective month, from 1999;
   config/social_standards.yaml) and SUBSISTENCE_MINIMUM_BY_REGION (BNS price-based, Taldau 704492, 2011 on; from 2025 under
   region dictionary 4843 -- taldau_regional segments now take national_term, region_pos, item_pos and items; items take
   measure_id).
10. Enterprises: ENTERPRISE_PROFIT_LOSS_QUARTERLY (profit and loss by NACE section and region, large and medium, 2015 Q1 on;
    2026 Q2 balance 6 114 bn KZT) and ENTERPRISE_LOSS_MAKING_SHARE_QUARTERLY (31.1 %).
11. Labour: INFORMAL_EMPLOYMENT_SHARE (annual 2012-2024, 12.0 % in 2024; no quarterly series exists) and
    UNPRODUCTIVE_SELF_EMPLOYED_SHARE (quarterly 2020 on, 7.3 %).
12. Sector accounts: SECTOR_ACCOUNTS (new bns_dims layout sector_accounts, bulletin 358455, 2010-2024: disposable income,
    consumption, saving, GFCF, net lending by sector; household saving rate -10.2 % in 2024) and NET_LENDING_BY_SECTOR
    (Taldau 701002, 1993-2024).
13. Agriculture: LIVESTOCK_STOCK_MONTHLY and LIVESTOCK_PRODUCTION_MONTHLY (head, slaughter, milk, eggs by region).
14. FUEL_PRICES_BY_CITY: AI-92/95/98, diesel, LPG in 21 cities, 2011 on (AI-92 240 KZT/l in 2026-06).
15. Quasi-state debt: EXTERNAL_DEBT_STATE_CONTROLLED (+ guaranteed part; NBK form 350, quarterly 2014 on, 29.3 bn USD at
    2026-07-01) and QUASI_STATE_DEBT_ANNUAL (Supreme Audit Chamber total 29.19 trn KZT in 2025; Samruk-Kazyna, Baiterek,
    KMG borrowings from IFRS). Minfin publishes no quasi-state table.
16. Tax expenditures: no published series (only officials' totals); not added.

Fix: Minfin's 2026-10-01 debt edition is listed only under activity 565; the debt fetchers now take both listings.

Tests: tests/test_analytics.py (6), tests/test_new_sources_2026_11c.py (11).

## 2026-11-13 — a faster daily run; dollarisation and yield-curve spreads

**Run time** (the run of 2026-11-12 took 101 minutes: BNS 12, NBK 16, Minfin 38, other scalars 7, item-level datasets 28):
1. Minfin workbooks are parsed once per process (`minfin._open_workbook` keeps plain rows keyed by content): 35 indicators
   re-opened every edition of the 50-sheet Statistical Bulletin, about 49 s each -- some 28 minutes. Rows are identical to
   the old parse (checked on archived bulletins).
2. `gravity._get` stops asking a host that timed out or answered 5xx in the same run (api.worldbank.org cost 5 x 120 s on
   2026-11-10 and 2026-11-12); a 4xx does not trip it. WDI / WGI datasets are refreshed every 30 days, not daily.
3. update.yml: pip cache.
4. Schedule (owner's decision, 2026-11-13): the full run is twice a week, Wednesday and Saturday 06:00 UTC, not daily.
   Daily series are downloaded with their history, so nothing is lost between runs; the accumulating sources keep several
   editions online. A release reaches the repository up to four days late; workflow_dispatch runs it on demand.
Not done (need a decision): updaters in parallel, logs out of the repository.

**New derived datasets** (scripts/fetchers/analytics.py):
4. DOLLARIZATION: FX share of bank loans (1996 on: 44.9 % in 2009-02, 10.0 % in 2026-10), of business loans (2022 on,
   31.8 %), of household deposits (2023 on, 17.9 %). All-deposit dollarisation needs corporate deposits by currency (not held).
5. YIELD_CURVE_SPREADS: slopes 10y-1y (-1.26 pp in 2026-11, inverted), 10y-3m, 5y-2y; 1-year yield and TONIA less the base
   rate; real 10-year yield on household expectations. The sovereign USD spread already exists (KZ_EUROBOND_SPREAD).

Tests: tests/test_run_speed.py (3), tests/test_analytics.py (+1).

## 2026-11-13 — stale series explained, a skipped bulletin, parallel updaters, PR tests, dashboard; eleven new datasets (the «сделай все» request)

**Found and fixed**: the Statistical Bulletin posted 2026-11-05 is titled «Statistical Bulletin …» (capital B); nine
case-sensitive title tests in minfin.py skipped it, so every bulletin series stood one edition behind.

**Stale series** (scripts/lib/staleness.py): a report section and an Actions warning for series whose newest observation is
older than the frequency allows (daily 20, monthly 150, quarterly 330, annual 700 days). The 30 found: in 29 the source has
nothing newer (15 NF_*_YTD -- Minfin has posted no National Fund statement after 1 July 2026; five NBK form-314 bank ratios
frozen since 2024-04 and already superseded; retail food / non-food on Taldau to 2026-04; IMF CTOT to 2026-05; FSI_ROA / ROE
to 2025-Q4; passenger turnover, doctors, beds); NBK_DEBT is blank at the source from 2026-01. Each says why in
config/indicators.yaml (`stale_ok`, or the `lifecycle` it had) and is listed quietly; a new unexplained one raises the warning.

**Run**: BNS, NBK, Minfin and the small agencies in separate processes (update_all.PARALLEL_GROUPS; UPDATE_ALL_SERIAL=1 for
the old order); model_data/ rebuilt and tested at the end of the run, the previous panel restored on any failure;
docs/dashboard.html rebuilt (scripts/build_dashboard.py: ten charts, six tiles); logs/ no longer committed.
**CI**: tests.yml runs pytest on every pull request; update.yml opens an issue (label pipeline-run) when a run or a dataset fails.

**New derived datasets**: MONEY_MULTIPLIER, MONEY_VELOCITY, LABOUR_COST_INDICATORS (unit labour cost, productivity, real wage,
profit balance to GDP), REAL_SOCIAL_STANDARDS (real MZP and minimum pension, Kaitz index); DOLLARIZATION gains all deposits,
legal entities and individuals from 1998 (68.8 % of deposits in FX at 2016-01-01, 18.7 % at 2026-10-01).

**New data**:
1. DEPOSITS_BY_CURRENCY (fetchers/nbk_deposits.py): the NBK deposits page records, 346 months from 1997-12, by currency and
   holder. Open-data form 62 is not used -- its legal-entity rows disagree with the page for 2022 and at the latest date.
2. SOCIAL_FOOD_PRICES_WEEKLY (2026 basket, 31 items) and SOCIAL_FOOD_PRICES_WEEKLY_2022_2025 (19 items): Taldau 703112,
   weekly period; taldau_regional now reads `frequency: weekly` (each ISO week dated its Wednesday) and `national_only`.
3. WAGE_ARREARS_QUARTERLY: overdue and total wage payables of large and medium enterprises, 2015 Q1 on (Taldau 703173 / 703172).
4. Annual budget plan, eight scalars (STATE_BUDGET_*_PLAN, REPUBLICAN_BUDGET_*_PLAN: revenue, tax revenue, expenditure,
   deficit) from the bulletin's «табл 2»; parsed offline from 12 archived editions, the first run is the live check.
Already in the pipeline: Government accounts with the NBK (NBK_SURVEY_HISTORY item CB.n_d_a_minus_obligation, 3.9 trn KZT at
2026-11-01) and monthly physical output (INDUSTRY_PRODUCTION_PHYSICAL_BY_REGION_MONTHLY). Not found in machine-readable
form: housing purchase-sale deals (only a monthly news text). Not connected: the period plan from Minfin's monthly budget
execution report; the National Fund oil taxes from the cash-control-account report.

Tests: tests/test_run_speed.py, tests/test_analytics.py, tests/test_new_sources_2026_11c.py (904 in all).

## 2026-11-13 — tax receipts by economic activity: no KGD table exists; the Audit Chamber's structure and BNS environmental taxes connected instead

**Asked for**: annual tax receipts by ОКЭД from the State Revenue Committee (КГД), 2018-2025, with section B and its divisions 05-09.
**Result: not published.** Points checked on 2026-11-13 (details in config/sources.yaml, TAX_RECEIPTS_BY_OKED):
1. gov.kz, project kgd: title searches «ОКЭД», «видам экономической деятельности», «отрасл» return nothing; direction 655
   «Статистика» holds receipts by budget code, by region and by month (activities 88070, 83555, 59629, 87705, 87371, 87372 …);
   the files opened have no activity breakdown. «Среднеотраслевое значение КНН» has ОКЭД divisions 05-09 but ratios, not receipts.
2. portal.kgd.gov.kz: 403 content pages read, nothing by ОКЭД; every old kgd.gov.kz URL redirects to the portal's home page.
   web.archive.org was NOT reachable from the sandbox, so an archived file is not excluded.
3. data.egov.kz: taxpayer registers and the tax calendar only.
4. Minfin Statistical Bulletin (49 sheets): revenue by budget code only.

**Connected** (scripts/fetchers/tax_by_industry.py):
- TAX_STRUCTURE_BY_INDUSTRY: the Supreme Audit Chamber's chart «Структура налоговых поступлений бюджета (ГБ+НФ) в разрезе
  отраслей экономики» (source Minfin), six groups, 2017-2025, transcribed from the PDFs' text into
  config/tax_structure_by_industry.yaml. Mining: 40.9 (2017), 47.0, 43.1, 29.6, 35.7, 46.2, 36.3, 34.2, 31.2 % (2025).
  The fetcher adds CONSOLIDATED_TAX = December of STATE_TAX_REVENUE_YTD + NF_OIL_DIRECT_TAXES_YTD -- equal to the Chamber's
  totals for 2023-2025 (23 469.6, 23 509.5, 26 913.4 bn KZT) -- and <GROUP>.RECEIPTS = share x total, an estimate
  (mining 5 213 bn in 2018, 9 814 in 2022, 8 397 in 2025; the Chamber's text says 9.8 and 8.5 trn for 2022 and 2023).
- ENVIRONMENTAL_TAXES_BY_OKED: BNS environmental-tax account by ОКЭД section (element 478740), 2016-2025, four tax groups.
  Mining 2 861.8 bn KZT in 2025 (68 % of all environmental taxes), 27-35 % of the mining receipts estimated above: it
  covers the rent tax, excises and the mineral extraction tax, not income tax or VAT.
Reconciliations: sections + other payers = total on every sheet and year (enforced, tolerance 0.1 %); the four groups = the
total sheet; direct oil taxes to the National Fund are 44-65 % of the mining estimate (2018-2025).
**Not available anywhere found**: the split of mining into oil and gas (06) and metal ores (07). The Chamber's 2024
conclusion has a non-ОКЭД «oil sector / ore-mining sector» table (7 194.3 / 2 038.5 bn in 2023) that does not reconcile
with the chart and is not connected.

Tests: tests/test_tax_by_industry.py (5 + 1 cross-source).

## 2026-11-13 — the budget's economic classification in full, its GFSM bridge, and subsoil payments split oil / non-oil

Follow-up to the ОКЭД search: the Minfin Statistical Bulletin classifies EXPENDITURE by type (the economic classification), not
by industry, and so does the IMF's GFSM 2014 -- neither has an ОКЭД dimension. But the bulletin's RECEIPTS by budget code split
subsoil payments into «организации нефтяного сектора» (paid into the National Fund) and everyone else (the budget).
scripts/fetchers/minfin_classification.py, two datasets, January-to-month, million KZT:
1. BUDGET_EXPENDITURE_ECONOMIC_YTD: «табл 6» (state budget, subclasses), «табл 10» (republican) and «таб 11» (local) with
   specifics -- 254 items against the three lines the pipeline had (wages, capital, subsidies). Adds interest (210 / 220),
   goods and services (140-160), employers' contributions (120), transfers to individuals (320, pensions 323), loans and
   financial assets. GFS.21 … GFS.32 regroup the subclasses to GFSM 2014 (compensation, goods and services, interest,
   subsidies, grants, social benefits, other, nonfinancial assets; loans and financial assets, which GFS keeps below the
   line while the Kazakh budget counts them in the deficit). A bridge by subclass on a cash basis for the budget only: it
   does not equal IMF_GFS_OPERATIONS_KZT (general government with the National Fund; IMF annual data end in 2023).
   Checked in every edition: subclasses = category, categories = total. STATE.110 equals STATE_GOV_WAGES_EXPENDITURE on all
   12 common months. January-May 2026, state budget: 14 519 bn in all, wages 1 866, interest 1 930, transfers to individuals 3 157.
2. RESOURCE_PAYMENTS_YTD: «табл 4» -- mineral extraction tax, excess profit tax, bonuses, rent tax, PSA share, historical
   costs of the non-oil sector (NON_OIL_SUBSOIL), export duties on crude and oil products; OIL_SECTOR_NF and OIL_TOTAL from
   NF_OIL_DIRECT_TAXES_YTD for the months the National Fund statement covers. January-September 2025: non-oil subsoil
   payments 858 bn against 4 061 bn for the oil sector; January-May 2026: non-oil MET 838 bn (386 bn by March). EXPORT_DUTY_CRUDE
   equals the scalar OIL_EXPORT_DUTY on all 12 common months. NOT ОКЭД 06 / 07: «oil sector» is the Government's list of
   producers, the rest lumps metal ores, coal, uranium and gas; income tax and VAT of mining companies are outside.
Both start with the 12 editions archived in the repository (2025-02 … 2026-05) -- built offline, the gov.kz listing is not
reachable from the development sandbox -- and grow with every run; earlier years need backfill_minfin_bulletins.py --dims.
The order that defined the classification (Minfin order 403 of 18.09.2014) was replaced in April 2025 (order 180); the new
text was not found on the Minfin site and the classification here is read from the bulletin's own tables.

Tests: tests/test_minfin_classification.py (6 + 1 cross-source).

## 2026-11-13 — budget receipts by every classification code (BUDGET_RECEIPTS_BY_CODE_YTD) (user: «Есть ли поступления в разрезе налогов?», «Да, подключи»)

**What.** `minfin_classification.fetch_receipts` (fetcher `minfin_receipts`) reads every row of the Statistical
Bulletin's «табл 4» (state budget, items `STATE.*`) and «табл 8 (дох)» (republican budget, `REP.*`): 518 items,
5 434 rows, 12 editions (2025-02 .. 2026-05, the ones archived in `data/raw/minfin/`). Item code = budget + the
classification code: `TOTAL`, `REVENUE`, category (1 digit), class (3), subclass (4), specific (6 = the full
budget code). The code is assembled from merged cells: a row prints only the levels that change, the rest is
inherited from the rows above; «L01 …» fillers and the numbering row are skipped; the republican sheet is one
column to the right (found by the numbering row «1 2 3 4»).

**Renumbering.** The 2026 Budget Code inserted «Специальные поступления» as category 4 and moved transfers 4 -> 5,
repayment of budget loans 5 -> 6, sale of financial assets 6 -> 7. A category is recognised by its name and stored
under its 2026 number in every year (`RECEIPT_CATEGORIES`); an unknown category name stops the load. Specifics
are not renumbered; 105316 was reused (environmental fee in 2025, plant-resources fee from 2026; the environmental
fee is 401101 now), 201907 and 204110 changed meaning inside 2025 — `item_name` is the label of the edition.

**Checks.** In all 24 sheets: specifics = subclass, subclasses = class, classes = category, categories 1-5 =
«ДОХОДЫ», 1-7 = «ПОСТУПЛЕНИЯ» (`check_receipts`; a break raises StructuralChangeError). Against the scalar layer,
12 common months each, no difference: STATE.1 = STATE_TAX_REVENUE_YTD, 1011 = STATE_CIT_YTD, 1012 = STATE_PIT_YTD,
1051 = STATE_VAT_YTD, 1052 = STATE_EXCISE_YTD, 103 = STATE_SOCIAL_TAX_YTD, REVENUE = STATE_BUDGET_REVENUE_YTD,
5 = STATE_TRANSFERS_RECEIVED_YTD, 106110 = OIL_EXPORT_DUTY; 105306 = RESOURCE_PAYMENTS_YTD/MET_NON_OIL.

**Numbers** (state budget, bn KZT, January-May 2026 / January-November 2025): receipts 12 997.6 / 26 978.4; taxes
10 934.5 / 20 588.1; CIT 2 792.2 / 5 070.2 (large business 1 990.0 / 3 638.4); PIT 1 181.3 / 2 590.6; VAT
3 478.3 / 5 809.5 (domestic 1 741.4 / 2 637.3, imports from third countries 902.7 / 1 775.5, from the EAEU
650.0 / 1 116.6); excises 460.8 / 934.1; non-oil MET 838.1 / 1 092.8; export duty on crude 625.5 / 1 493.3.
January-March, 2026 against 2025: VAT 1 962.5 against 1 320.6 (+48.6 %, the rate went from 12 to 16 %), domestic
VAT 1 001.4 against 544.6.

**Limits.** Built offline from the archived editions (gov.kz listing is 403 from the sandbox); the first workflow
run will read the live listing. No 2025-04, 2025-05, 2025-12, 2026-04; before 2025-02 needs
`backfill_minfin_bulletins.py`. A line with no receipts is absent, not zero. Oil-sector taxes go to the National
Fund and are not in these tables. Tests: 5 new in `tests/test_minfin_classification.py`.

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

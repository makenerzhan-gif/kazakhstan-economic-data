# Update Log — archive (2026-08-30 .. 2026-11-14)

Older entries of project_knowledge/UPDATE_LOG.md, moved here on 2026-09-26, 2026-09-27 and later so the Claude Project's
context holds only the recent log. Oldest first; nothing edited.

## 2026-08-30 — repository scaffold
- Created repository structure (data/raw, data/processed, data/unified, metadata,
  dictionaries, project_knowledge, scripts, tests, reports, config, .github/workflows).
- Wrote shared pipeline library: raw storage (append-only, date-stamped), metadata
  schema, validation (schema/type/missing/duplicate/frequency/outlier/structural-change
  checks), documented transformations (level/log/diff/growth/YoY/QoQ/MoM/deflate/rebase),
  revision tracking, unified long+wide dataset builder, structured run logging.
- Wrote `update_bns.py` / `update_nbk.py` / `update_minfin.py` / `update_imf.py` /
  `update_all.py` orchestrators. No real fetchers implemented yet — every indicator
  currently logs `status=skipped` because no source has been confirmed. This is
  intentional: MASTER TASK rules forbid guessing an API/endpoint/dataset structure.
- Wrote unit tests for the parts that don't depend on live data (transformations,
  validation, revisions, unified dataset pivot, and orchestrator skip-behavior).
- Launched source research for all 4 agencies (BNS, NBK, Minfin, IMF) against the
  15-20 stage-1 indicators in `config/indicators.yaml`. Results will populate
  `config/sources.yaml`, `SOURCES.md`, and unlock real fetchers per indicator.

## 2026-08-30 — source research complete, 8/18 indicators connected end-to-end
- Source research finished for all 4 agencies with real, live-verified URLs (curl'd,
  downloaded, and in several cases unzipped/parsed to confirm structure) — recorded in
  `config/sources.yaml`. No endpoint, dataset ID, or column layout in that file was guessed.
- Implemented real fetchers and ran the full pipeline (download -> raw archive -> validate
  -> process -> metadata -> unified dataset -> tests -> report) against live sources for:
  BNS CPI (monthly, MoM), BNS UNEMPLOYMENT (quarterly, national), BNS GDP_NOMINAL (quarterly,
  cumulative YTD as published), NBK BASE_RATE (event-dated), NBK EXCHANGE_RATE (daily
  USD/KZT, last 14 days), IMF_GDP_GROWTH, IMF_INFLATION, IMF_CURRENT_ACCOUNT (WEO, annual).
- 10 indicators remain not connected, each for a documented reason in `config/sources.yaml`
  and `DATA_DICTIONARY.md`'s "Not yet connected" section: GDP_REAL (no machine-readable
  series located yet), BNS IND_PROD/INVESTMENT (URL confirmed, cube structure not yet
  parsed), BNS EXPORTS/IMPORTS (XLSX-only, not yet parsed), NBK M2/M3 (URL confirmed, but
  the row_code -> M2/M3 mapping needs the downloaded metadata XLSX parsed first), Minfin
  GOV_REVENUE/GOV_EXPENDITURE/GOV_DEBT (XLSX source confirmed and downloaded/inspected, but
  automated cell-level parsing deliberately not implemented yet -- sheet layout can shift
  between bulletin editions and a wrong guess would silently produce a wrong total).
- `pytest tests/ -q` — 24/24 passing.
- Wrote `scripts/build_project_knowledge.py` to auto-regenerate DATA_CATALOG.md,
  DATA_DICTIONARY.md, SOURCES.md, and latest/{macro_latest.csv,macro_metadata.json} from
  the current metadata/ + config/ state after every pipeline run.

## 2026-08-30 — re-verified 3 open questions before widening scope, 10/18 connected
Prompted by a review asking to check three specific claims rather than accept them at
face value. All three were re-checked live rather than reasoned about from memory:
- **GDP_REAL**: the earlier "not found" conclusion was premature. Taldau (a separate
  system from the /open-data/ file API) does publish it as "индекс физического объема
  ВВП" (indexId 2979005 production-method, 700974 final-use-method) — confirmed by
  reading Taldau's own category page. However its delivery mechanism is a full internal
  ExtJS single-page app with a stateful, multi-step AJAX protocol, not a one-shot file
  download. Reverse-engineered the term tree and found a real JSON export endpoint that
  responds HTTP 200 (so not CAPTCHA/login-blocked), but every parameter combination tried
  returned an empty result — the client evidently accumulates state across several prior
  AJAX calls before that endpoint returns data. Status is now `found_but_not_yet_parseable`
  (not `not_found`) in `config/sources.yaml`, with the exact endpoints/params tried recorded
  so the next attempt doesn't repeat this work blind.
- **IND_PROD / INVESTMENT**: re-checked by actually downloading and parsing the full files
  (previously only HEAD-checked). Both turned out to be the identical simple json_cube
  format already used for GDP_NOMINAL/UNEMPLOYMENT — not a harder merged-cell pivot table.
  This was genuinely "didn't get to it yet," not a harder technical problem, so both are
  now implemented (`scripts/fetchers/bns.py:fetch_ind_prod`, `fetch_investment`) and
  connected. Two real findings surfaced by actually parsing the data: both files contain
  only annual points (not monthly/quarterly as originally assumed in `indicators.yaml` —
  corrected); INVESTMENT's national-total combo appears as two non-overlapping cube slices
  (2016-2018 and 2019-2022), which looks like a methodology break — concatenated with the
  break recorded in metadata rather than silently smoothed over.
- **Cron schedule**: confirmed `.github/workflows/update.yml` already had a concrete value
  (`0 6 * * *`, daily at 06:00 UTC) — describing it as a "placeholder" in the stage-1 summary
  was imprecise phrasing on my part, not an actual gap. Reworded the comment so it reads as
  the deliberate default it is, and grounded the rationale in the confirmed NBK publication
  calendar and observed BNS/Minfin cadence from `config/sources.yaml`.
- 10/18 indicators now connected end-to-end (up from 8/18): added BNS IND_PROD and
  INVESTMENT. Remaining 8 not connected: GDP_REAL (found, not yet parseable — see above),
  BNS EXPORTS/IMPORTS (XLSX-only), NBK M2/M3 (row_code mapping unresolved), Minfin
  GOV_REVENUE/GOV_EXPENDITURE/GOV_DEBT (XLSX, cell-level parsing not yet implemented).
- `pytest tests/ -q` — 24/24 passing after the changes.
- Pushed to https://github.com/makenerzhan-gif/kazakhstan-economic-data (private repo,
  already existed empty under the user's account).

## 2026-08-30 — all 18/18 stage-1 indicators connected
Tackled the remaining 8: GDP_REAL's Taldau AJAX flow, Minfin XLSX parsing (all 3), and
NBK M2/M3 row mapping (BNS EXPORTS/IMPORTS were also outstanding but turned out
straightforward once actually attempted).
- **GDP_REAL** (the hard one): cracked by using the Claude Browser tool to instrument
  XMLHttpRequest in a real session, load the Taldau page, and capture the ACTUAL request
  its own ExtJS grid makes to `POST /ru/NewIndex/GetIndexTreeData`. The earlier blind
  attempts had hit the wrong endpoint and were missing `p_measure_id` plus the real meaning
  of `p_dicIds` (a classifier-dictionary id, not a term id). Independently re-verified with
  a plain, cookie-less `requests.post` — fully stateless, no session/auth needed. Now
  connected: physical volume index of GDP, production method, annual, 2000-2025.
- **NBK M2/M3**: the row_code -> M2/M3 mapping wasn't in any API response or the metadata
  XLSX (which explains the M0-M3 concepts but has no code column). Resolved by opening the
  human-facing table at nationalbank.kz in a real browser: its numbered rows ("4. M2", "5.
  M3") match `row_code` exactly, confirmed both structurally and by matching numeric values
  1:1 against the API. row_code=4 -> M2, row_code=5 -> M3.
- **BNS EXPORTS/IMPORTS**: XLSX-only, downloaded and parsed directly (54MB/93MB — large
  because BNS republishes full history every month, not deltas). National monthly total is
  literally row 4 of each year-sheet, labeled "Республики Казахстан". Set up **Git LFS** for
  `data/raw/bns/*.xlsx` and `data/raw/minfin/*.xlsx` (user's choice, asked explicitly given
  the ~1GB/year growth these two files alone would add to plain git history).
- **Minfin GOV_REVENUE/GOV_EXPENDITURE**: found a much safer source than the 50-sheet
  monthly bulletin — a small, purpose-built "Dynamics of execution of the republican budget"
  document (97KB), with the republic-level total on stable row labels ('I. INCOME',
  'II.Expences'). Discovered dynamically by title each run, not hardcoded. Frequency
  corrected to annual (was assumed monthly).
- **Minfin GOV_DEBT**: no combined dynamics file exists for debt, so this backfills from 23
  individual quarterly snapshot documents. Cross-checked 3 vintages (2021/.xls, 2024/.xlsx,
  2026/.xlsx) to confirm the target row's LABEL text is stable even though its position and
  column offset shift between editions — so the parser searches by label, not a fixed index.
  17/23 documents parsed (6 skipped — older/differently-templated files); real gaps exist in
  the resulting series (not interpolated). Values converted from the source's thousand-KZT
  unit to million KZT for consistency with revenue/expenditure.
- **18/18 stage-1 indicators now connected end-to-end.** `pytest tests/ -q` — 24/24 passing.
- Also corrected GOV_REVENUE/GOV_EXPENDITURE frequency from monthly to annual once their
  real source was found (see above).

## 2026-08-30 — first scale-up batch: 18 -> 37 indicators
User asked to scale toward the master task's eventual 100-150 indicator list. Proposed a
categorized ~25-indicator next batch (shared before researching, per the user's preference);
19 were connected, 4 hit genuine dead ends (documented, not silently dropped).

**Research method note:** the 4 parallel research subagents launched for this batch all
failed immediately on a session usage limit ("You've hit your session limit"). Rather than
retry the subagent mechanism, did the remaining research directly (Bash/WebSearch/WebFetch)
for the rest of this batch -- same rigor, just no subagent parallelism.

**Connected (19):**
- 8 BNS national-accounts indicators via Taldau, reusing (and generalizing) the exact
  mechanism cracked for GDP_REAL: GDP_PER_CAPITA, GDP_DEFLATOR, GFCF, GFCF_VOLUME_INDEX,
  NET_EXPORTS, HOUSEHOLD_CONSUMPTION, COMPENSATION_EMPLOYEES, AVG_WAGE. The last one
  (AVG_WAGE) needed a second round of browser XHR capture -- it's classified across 5
  dictionaries at once (region+industry+locality+size+sex), not just region, so the
  single-dimension GDP_REAL params (measure_id=7, dicIds=67) 500'd; captured the real
  5-dictionary request the same way as GDP_REAL and generalized `_fetch_taldau_annual_index`
  to accept measure_id/terms/dic_ids overrides.
- 5 NBK indicators: MONETARY_BASE/M0/M1 (same formId=51 dataset as M2/M3, just different
  row_code, verified against the human table the same way). FX_RESERVES and
  NATIONAL_FUND_ASSETS were both found in a single new dataset (formId=34) discovered while
  researching reserves -- confirmed via an exact internal-sum check (monetary gold + assets
  in CFC = the total row, to the cent, for a sample date).
- 3 Minfin indicators: GOV_HEALTH_SPENDING, GOV_EDUCATION_SPENDING, GOV_SOCIAL_SPENDING --
  functional-breakdown rows from the same small "Dynamics" file already used for
  GOV_REVENUE/GOV_EXPENDITURE, no new source needed.
- 3 IMF WEO indicators: IMF_UNEMPLOYMENT (LUR), IMF_GOV_BALANCE (GGXCNL_NGDP),
  IMF_GOV_DEBT (GGXWDG_NGDP) -- all standard WEO codes, verified live, worked on first try.

**Not connected, documented in `config/sources.yaml` (4):**
- PPI (industrial producer price index): the confirmed page/elementId (1626) is stale in
  CSV (data stops in 2013) and the JSON variant is malformed at the source (confirmed via a
  full, untruncated download matching Content-Length exactly -- not a network issue on our
  end). Checked 3 nearby elementIds; all are other price indices, not industrial PPI.
- DEPOSIT_RATE / LENDING_RATE: both NBK datasets (formId 268, 486) are real and live but
  have no aggregate/total row across their dimensions (agent x currency x term, etc.) --
  picking one specific cross-tab cell and calling it "the" rate would be misleading without
  further research into which combination is the conventional headline figure.
- RETAIL_TRADE, CONSTRUCTION: not resolved to a working source this session (retail trade's
  Taldau category didn't show an obvious turnover series; construction wasn't researched at
  all, deprioritized after the above took longer than budgeted).

**Sanity-checked before committing:** confirmed a real (not fabricated) 2010-2013 gap
present consistently across GFCF/NET_EXPORTS/HOUSEHOLD_CONSUMPTION but absent from
GDP_DEFLATOR/GDP_PER_CAPITA in the same Taldau category (likely a national-accounts
methodology revision that left those specific series unpublished for that window);
confirmed NET_EXPORTS' 2001-2002 negative values are real (pre-oil-boom Kazakhstan), not a
sign error. `pytest tests/ -q` — 24/24 passing (still no network calls). **37/37 confirmed
indicators connected end-to-end.**

## 2026-08-30 — second scale-up batch: 37 -> 58 indicators
User said to continue. This round prioritized near-zero-risk extensions of sources already
proven in the previous two batches, rather than new research: unused rows in the Minfin
"Dynamics" file already downloaded, and unused Taldau national-accounts indexIds already
found while researching GDP_REAL.

**Connected (21), all reusing already-proven mechanisms, no new source discovery:**
- 10 more Minfin fiscal indicators from the SAME Dynamics file as GOV_REVENUE/EXPENDITURE/
  health/education/social spending -- TAX_REVENUE, CORPORATE_TAX, VAT_REVENUE,
  GOV_DEFENSE_SPENDING, GOV_GENERAL_SERVICES_SPENDING, GOV_TRANSPORT_SPENDING,
  GOV_DEBT_SERVICING, NET_BUDGET_LENDING, BUDGET_DEFICIT, NON_OIL_BUDGET_DEFICIT. Had to be
  careful with substring matching -- 'BUDGET DEFICIT (SURPLUS)' alone would have ambiguously
  matched both 'V. BUDGET DEFICIT (SURPLUS)' and 'VI. NON-OIL BUDGET DEFICIT (SURPLUS)'.
- 11 more BNS national-accounts indicators via the same single-region-dimension Taldau
  mechanism as GDP_REAL (measure_id=7, dicIds=67) -- GDP_INCOME_METHOD, GROSS_OUTPUT,
  TAXES_ON_PRODUCTS, NET_TAXES_ON_PRODUCTS, SUBSIDIES, INTERMEDIATE_CONSUMPTION,
  GROSS_ACCUMULATION, IMPORT_VOLUME_INDEX, EXPORT_VOLUME_INDEX,
  TOTAL_CONSUMPTION_EXPENDITURE, CAPITAL_CONSUMPTION.

**Sanity-checked before committing:**
- GDP_INCOME_METHOD's 2025 value matches GDP_NOMINAL (production method) EXACTLY
  (159,608,552,900,000 both) -- GDP measured two different ways landing on the identical
  total is a strong independent cross-check, not a coincidence.
- Confirmed TAXES_ON_PRODUCTS minus SUBSIDIES does NOT equal NET_TAXES_ON_PRODUCTS exactly
  (documented in sources.yaml) -- this is real SNA methodology (SUBSIDIES here is the
  broader production+import concept, not the narrower product-specific one that actually
  nets against NET_TAXES_ON_PRODUCTS), not a data error. Flagged so nobody tries to
  reconcile the three and concludes something's broken.
- Idempotency re-check: re-running update_all.py touched only manifests/logs/reports (which
  carry timestamps) and the regenerated unified dataset -- zero actual data-file churn.

**58/58 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 24/24 passing.

## 2026-08-30 — third scale-up batch: 58 -> 67 indicators
Continued after the CI-observability and raw_store fixes were verified end-to-end (see the
separate CI incident entries). This batch covers NBK's remaining monetary/external categories
and 6 more IMF WEO series.

**Connected (9):**
- **IMF WEO** (6, standard codes, all worked first try): IMF_POPULATION (LP),
  IMF_NOMINAL_GDP (NGDP, national currency), IMF_NOMINAL_GDP_USD (NGDPD), IMF_GDP_PPP
  (PPPGDP), IMF_INVESTMENT_RATIO (NID_NGDP), IMF_SAVINGS_RATIO (NGSD_NGDP). Cross-check:
  IMF_NOMINAL_GDP's 2024 value (136,693,318,000,000 KZT) matches our own BNS GDP_NOMINAL
  series (136,693,318,300,000) to within 0.0000002%.
- **NBK REER/NEER** (formId=299): unlike deposit/lending rates, the *effective* exchange
  rate categories turned out to be clean basket-wide indices with no currency-pair
  dimension -- no aggregation risk. Used "Including oil trade" as primary.
- **NBK DEPOSITS_TOTAL** (formId=62, row_code=1): resolved the same way as the M2/M3/
  monetary-base row_code mapping -- cross-referenced the human-facing table and confirmed
  matching values (44,457,125.21 vs the page's 44,457,125).

**Not connected, documented (3), all for the same underlying reason:**
- NBK EXTERNAL_DEBT (checked both formId=358 and the plain-sounding formId=293 "External
  Debt") and NBK LOANS_TO_ECONOMY (formId=445): neither has an aggregate/total row across
  their dimensions, and EXTERNAL_DEBT's `investment_type` field shows what look like
  duplicate categories differing only by trailing whitespace -- computing our own sum was
  judged too risky (real double-counting risk, not just tedious). Same category of gap as
  DEPOSIT_RATE/LENDING_RATE from the second batch.

**Sanity-checked before committing:** REER (123) sits consistently above NEER (82) for the
same recent months -- expected direction given Kazakhstan's inflation has generally
exceeded its trading partners' over the base period, not a sign of a swapped calculation.
DEPOSITS_TOTAL (50.1M) sits between M2 (48.1M) and M3 (55.0M) for the same date --
structurally sensible given deposits-only vs. cash-inclusive aggregate definitions.

**67/67 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-30 — fourth scale-up batch: 67 -> 72 indicators
Continued via the same IMF WEO mechanism as the prior two batches (standard codes, no new
source discovery needed). Also spent significant time on BNS retail trade turnover via
Taldau, without success (see below) -- left undecided rather than guessed.

**Connected (5), all standard IMF WEO codes, verified live:**
- IMF_GOV_REVENUE_RATIO (GGR_NGDP) and IMF_GOV_EXPENDITURE_RATIO (GGX_NGDP), general
  government revenue/expenditure as % of GDP.
- IMF_EXPORT_VOLUME_GROWTH (TX_RPCH) and IMF_IMPORT_VOLUME_GROWTH (TM_RPCH), volume growth
  rates (not values), % change.
- IMF_CURRENT_ACCOUNT_USD (BCA), current account balance in USD level -- companion to the
  already-connected IMF_CURRENT_ACCOUNT (% of GDP).

**Sanity-checked before committing:**
- GGR_NGDP minus GGX_NGDP reproduces IMF_GOV_BALANCE (GGXCNL_NGDP) to within rounding for
  every shared year (e.g. 2031: 19.566% - 21.282% = -1.72%, matching GGXCNL_NGDP's own
  -1.72%) -- three independently-fetched WEO series agreeing internally.
- BCA (USD level) divided by NGDPD (nominal GDP, USD) reproduces BCA_NGDPD
  (IMF_CURRENT_ACCOUNT, % of GDP) almost exactly for every shared year (e.g. 2031:
  -$9.953bn / $501.68bn = -1.984%, matching -1.984% essentially exactly).
- Idempotency: re-running update_all.py touched only manifests (fresh `downloaded_at`
  timestamps, same-day content unchanged), logs, reports, and the regenerated unified
  dataset -- zero raw content-file churn.

**Investigated, not connected, no guess made:** BNS retail trade turnover ("Товарооборот
розничной торговли") via Taldau. Found three candidate indexIds via web search (704502,
701830, 703076). 704502 returns live data with the standard single-dimension mechanism
(measure_id=7, dicIds=67) but the values (~0.27-0.34, dimensionless, 2001-2024) don't look
like turnover in billions of tenge -- almost certainly a different indicator (a ratio or
coefficient), not retail trade. 701830 and 703076 both return HTTP 500 under the standard
mechanism, meaning (like AVG_WAGE) they likely need a non-default measure_id/dicIds
combination discoverable only via live-page XHR capture. Did not guess a mechanism or
substitute an unverified indexId. Left for a future session with fresh browser-capture
budget, or to be documented as `RETAIL_TRADE_NOT_CONNECTED` alongside the other
no-clean-aggregate gaps if not resolved.

**72/72 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-30 — resolved BNS retail trade: 72 -> 73 indicators
Follow-up within the same day: went back to the investigation logged as "not connected"
above and resolved it, per explicit instruction to finish it rather than move on.

**Connected (1):**
- RETAIL_TRADE: found the correct index via Taldau's own site search API (POST
  /ru/Search/getSearchPageGridData, keyword="розничной торговли") rather than continuing to
  guess from web-search indexIds -- the earlier candidates (701830, 703076) were both wrong
  (701830 turned out to be an unrelated fixed-capital-investment series). The real
  indicator, id=702038 ("Объем розничной торговли в стоимостном выражении", code 171202),
  is classified across 3 dictionaries (region, ownership form, goods type) like AVG_WAGE,
  and also 500'd under the default single-dimension guess. Cracked without a fresh XHR
  capture this time: read the already-loaded page's live ExtJS component tree directly
  (`Ext.ComponentQuery.query('treepanel')` -> the indexTreeGrid store's
  `lastOptions.params`) to recover the exact working request params (measure_id=1,
  dicIds=67,59,676, terms=741880,741907,741894) instead of trial-and-error guessing.

**Sanity-checked before committing:** values run ~558 billion KZT (2000) to ~27.7 trillion
KZT (2025) -- plausible scale and monotonic growth for nominal retail turnover. 2024->2025
nominal growth (~17.6%) is higher than BNS's own cited *real* (inflation-adjusted) growth
figures for the sector (~7%) -- expected, since this series is in value/nominal terms and
therefore also reflects price inflation, not a discrepancy.

**73/73 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-30 — fifth scale-up batch: 73 -> 91 indicators
Broadest single batch so far, spanning all four agencies. Proposed a ~23-candidate list
across BNS/NBK/Minfin/IMF up front, researched each live, connected 18 (2 candidates from
the original list -- POVERTY_RATE, individual-income/property/customs taxes, and
HOUSING_COMMISSIONED -- turned out not to have a clean matching series or fetcher-ready
structure and were left not_connected rather than forced in; NATIONAL_FUND_TRANSFERS wasn't
reached given time budget).

**IMF WEO (6), same proven mechanism, all standard codes:** IMF_GDP_PER_CAPITA_PPP (PPPPC),
IMF_GDP_WORLD_SHARE_PPP (PPPSH), IMF_INFLATION_EOP (PCPIEPCH), IMF_GOV_NET_DEBT_RATIO
(GGXWDN_NGDP), IMF_GDP_DEFLATOR_INDEX (NGDP_D), IMF_REAL_GDP (NGDP_R). Tried LE (employment
level) first -- returned 2 rows with empty OBS_VALUE for Kazakhstan in this vintage, dropped
rather than forced in. Cross-check: IMF_GOV_NET_DEBT_RATIO (8.99% of GDP, 2031) sits well
below IMF_GOV_DEBT's gross figure (32.11%), consistent with Kazakhstan's National Fund
assets offsetting gross liabilities.

**NBK (3), resolving three gaps explicitly logged as not_connected in earlier batches:**
- EXTERNAL_DEBT: found via `GET /api/v1/data/categories` (a full form catalog by human name,
  not used in earlier attempts) -- formId=353's "Absolute indicators - External debt" row
  (period='quarter' only) is a genuinely pre-aggregated headline total, unlike the two forms
  checked previously (358, 293). 85 rows, 2005-Q2 to 2026-Q2.
- LENDING_RATE / DEPOSIT_RATE: re-investigated the same forms flagged not_connected before
  (486, 268) plus a new one (27) -- found that formId=27 carries an explicit `agg_level`
  field (agg_level='1' = NBK's own currency-only-split aggregate) and formId=268's null
  deposit_term/deposit_type values are NBK's own "all terms/types" aggregation, not missing
  data. Used national-currency headline figures for both (56 and 43 monthly rows
  respectively). Sanity-checked: DEPOSIT_RATE (~14.7%) < BASE_RATE (16.75%) <
  LENDING_RATE (~20.8%) -- correct spread ordering.
- Caught and fixed a pagination bug during EXTERNAL_DEBT research: the API's `page` param is
  0-indexed and must be driven by the response's own `totalRows` field -- an off-by-one
  manual-testing script (page starting at 1) silently truncated results by ~500 rows before
  being caught by comparing against `totalRows`. The actual codebase's existing pagination
  (in fetch_fx_reserves etc.) was already correct; only ad-hoc research scripts had the bug.
- LOANS_TO_ECONOMY remains not_connected: also checked formIds 488/493 ("analytical
  representation") this batch -- both are pure microdata with no agg_level-style field and
  no null-as-aggregate pattern. No further formIds identified to try.

**BNS (6), all via Taldau's site search API (proven for RETAIL_TRADE) plus the live-ExtJS-
tree param-recovery technique (proven for AVG_WAGE/RETAIL_TRADE) for each multi-dictionary
index:** CONSTRUCTION (701885, resolves the "not researched" gap), POPULATION_BNS (703834,
average annual population), REAL_WAGE_INDEX (702976, inflation-adjusted companion to
AVG_WAGE), EMPLOYED_TOTAL (702840, companion to UNEMPLOYMENT), BIRTHS_TOTAL (703839),
DEATHS_TOTAL (703847). Cross-check: POPULATION_BNS's 2025 value (20,391,610.5) matches the
already-confirmed IMF_POPULATION (20,380,366) to within 0.06% -- two independent agencies
agreeing almost exactly. HOUSING_COMMISSIONED (701938) was found but left not_connected: its
period_id is 8 (monthly-cumulative) rather than 7 (annual) like every other connected BNS
Taldau indicator, and its date keys don't fit the shared annual-index helper's parsing logic
without a real risk of silent date collisions -- left for a dedicated parser in a future
session rather than rushed in.

**Minfin (3), same "Dynamics" file as TAX_REVENUE/CORPORATE_TAX/VAT_REVENUE and same
quarterly debt-snapshot documents as GOV_DEBT:** EXCISE_TAX_REVENUE (the third and last
tax-type row in the Dynamics file). GOV_DEBT_DOMESTIC / GOV_DEBT_EXTERNAL (the "1.1.
internal:" / "1.2. external:" breakdown of the "Republic of Kazakhstan Government Debt"
line -- found by printing every column of a real document, since the descriptive label
lives in the row's second cell, not the first). Verified: domestic (28.47T KZT) + external
(8.35T KZT) = 36.82T KZT, matching that line's own total to 5 decimal places -- but
explicitly documented as a NARROWER concept than GOV_DEBT itself (40.92T KZT, which also
includes State Guarantees and Subsidiary Liabilities), so the three won't sum together.
Individual income tax, property tax, and customs duties are not present in the Dynamics
file and would require the much larger (50-sheet) monthly Statistical Bulletin -- not
attempted this session given its documented structural-shift risk.

**91/91 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-30 — sixth scale-up batch: 91 -> 99 indicators
Proposed ~15 candidates across BNS/NBK/IMF up front (Minfin dropped from the proposal after
NBK's National Fund research turned up a better answer than a Minfin-side search would
have). Connected 8; industrial-production sub-indices (mining/manufacturing/electricity) and
POVERTY_RATE were searched for on Taldau with several phrasings and not found, left
not_connected rather than guessed.

**BNS (2), both resolving indicators found in the previous batch but left not_connected
because they didn't fit the existing annual-index parser:**
- PPI: abandoned the stat.gov.kz open-data route entirely (stale/malformed at the source,
  per the original not_connected notes) in favor of Taldau, found via site search (indexId
  703039). Same period_id=8 ("month with accumulation") complication as
  HOUSING_COMMISSIONED, but a cumulative AVERAGE not a SUM here -- confirmed non-monotonic
  within a year (2025: Jan=109.4 declining to Dec=107.1), which is itself the confirmation
  that December is BNS's own standard annual PPI figure (same convention as CPI's annual
  number).
- HOUSING_COMMISSIONED: built a shared `_fetch_taldau_annual_from_monthly_cumulative` helper
  (used by both PPI and this) that extracts only the December year-to-date-cumulative key
  per year as the annual total, instead of forcing period_id=8 data through the plain-annual
  helper (which would have silently collided multiple months onto one date). Confirmed this
  series is a genuine cumulative SUM (monotonically non-decreasing within 2025: Jan=38 ...
  Dec=986.2), a different cumulation type than PPI -- documented explicitly since the two
  indicators route through the same helper but mean different things.

**NBK (3), all newly discovered this batch, none previously attempted:**
- TONIA: NOT a formId-keyed Open Data form -- found via `/api/v1/data/indicators`, the small
  endpoint backing the homepage's own headline widget. Only a rolling ~6-month history is
  available (confirmed empty for 2020/2015 date ranges) -- documented as a real endpoint
  limitation, not a bug.
- NATIONAL_FUND_TRANSFERS: formId=470's `data_type='Transfers from National fund'` is a
  clean single-dimension series once the right data_type value was identified from the
  form's own catalog listing.
- KASE_USD_VOLUME: formId=35 (KASE trading results) is multi-dimensional overall, but
  picking type='Volume of trade...' + currency='US dollars' isolates a clean single series
  without summing across currencies.

**IMF WEO (3), level-value companions to ratios already connected:**
IMF_GOV_EXPENDITURE (GGX) and IMF_GOV_REVENUE (GGR) -- national-currency levels behind
IMF_GOV_EXPENDITURE_RATIO/IMF_GOV_REVENUE_RATIO, cross-checked by dividing through
IMF_NOMINAL_GDP and matching the ratio series to within rounding. IMF_CPI_INDEX (PCPI) --
index level behind IMF_INFLATION's % change. Tried NID/NGSD (investment/savings levels)
first; both returned zero populated rows for Kazakhstan (only their _NGDP ratio variants
exist), so neither was forced in.

**Sanity-checked before committing:** GGX/NGDP and GGR/NGDP both reproduce their respective
ratio series' 2031 values to within rounding. HOUSING_COMMISSIONED's December key confirmed
monotonic within-year (a sum); PPI's confirmed non-monotonic within-year (a cumulative
average) -- the two behaviors distinguished explicitly rather than assumed identical just
because they share a fetcher.

**99/99 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-30 — seventh scale-up batch: 99 -> 108 indicators
Crossed the master task's 100-indicator mark this batch. Proposed BNS trade/transport/
environment companions, NBK remittances, and IMF level-companions up front; agriculture
output and education enrollment were searched for but not found, left unconnected.

**BNS (5), all via Taldau site search + live-ExtJS-tree param recovery (by now a routine
mechanism):**
- WHOLESALE_TRADE (702020) -- direct companion to RETAIL_TRADE, same 3-dictionary shape.
  Cross-checked: 2024 wholesale/retail ratio (~2.0) matches the ~66%/33% split cited in
  independent BNS commentary found during RETAIL_TRADE's own research.
- RETAIL_TRADE_VOLUME_INDEX (702041) -- physical volume companion to RETAIL_TRADE's value
  series.
- EMISSIONS (705070) -- required a real unit correction: the raw API value is in
  KILOGRAMS, not the metric tonnes shown on Taldau's own human-facing summary page.
  Confirmed via an exact /1000 relationship between the two, then converted in the fetcher
  (only on the processed/derived values, raw bytes archived untouched, same pattern as
  Minfin's thousand-to-million-KZT conversion).
- FREIGHT_TURNOVER (702179) and PASSENGER_TURNOVER (702177) -- transport sector companions.

**NBK (2), both via formId=408 ("International remittances by IMTS"):** REMITTANCES_SENT
and REMITTANCES_RECEIVED. Unlike the loan/rate forms from earlier batches, this form
genuinely has an `imts='Total'` pre-aggregated row across all money transfer systems
(MoneyGram, Unistream, Contact, Golden Crown, UPT) -- confirmed present rather than assumed.
Government securities forms (17, 16) were also checked this batch and found to have the same
no-aggregate problem as the loan forms -- not connected.

**IMF WEO (2), level-value companions to ratios already connected:** IMF_GOV_BALANCE_LEVEL
(GGXCNL, national-currency level behind IMF_GOV_BALANCE's % of GDP) and
IMF_PPP_EXCHANGE_RATE (PPPEX, implied PPP conversion rate). Tried BM/BX (imports/exports of
goods, USD level) first; both returned zero populated rows for Kazakhstan, dropped rather
than forced in.

**Sanity-checked before committing:** GGXCNL/NGDP reproduces IMF_GOV_BALANCE's 2031 value
almost exactly. PPPEX (~250 KZT/int'l$) sits well below the market exchange rate (~486
KZT/USD) -- the expected direction for a developing economy's PPP discount. REMITTANCES_SENT
consistently exceeds REMITTANCES_RECEIVED across all 58 months, a stable and plausible
pattern rather than noise.

**108/108 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-30 — eighth scale-up batch: 108 -> 116 indicators
Switched technique for the harder BNS gaps this batch: instead of guessing keyword
phrasings (which had repeatedly failed for agriculture/industrial-sub-sector searches in
earlier batches), browsed the relevant Taldau category pages directly
(GetIndustryByID/<id>) and read off their "main indicators, RK totals" lists. This
immediately found AGRICULTURE_OUTPUT, which multiple keyword phrasings had missed entirely
despite being the very first item on its category's summary page.

**BNS (5):**
- AGRICULTURE_OUTPUT (701189) -- found via category browsing ("Статистика сельского,
  лесного, охотничьего и рыбного хозяйства"). Verified live: matches the category page's
  own displayed 2025 figure (9,704,982.0 million KZT) exactly.
- PER_CAPITA_INCOME (704447) and REAL_INCOME_INDEX (704449) -- found via category browsing
  ("Статистика уровня жизни"). Both worked with the plain single-dimension mechanism
  (measure_id=7, dicIds=67) directly, no live-ExtJS capture needed. POVERTY_RATE was looked
  for on this same category page and confirmed absent from the RK-totals list -- still not
  connected.
- TELECOM_SERVICES (702379) and DOCTORS_TOTAL (704315) -- found via keyword search
  ("связи", "численность врачей"). Industrial-production sub-sector indices (mining/
  manufacturing) were searched for again this batch with several phrasings and still not
  found.

**NBK (2):** INFLATION_EXPECTATIONS (formId=305, a genuinely single-dimension survey
series) and BUSINESS_ACTIVITY_INDEX (formId=339, index_type='Business activity index by
economy' is NBK's own pre-aggregated PMI-style headline). Government securities forms (17,
16) remain not_connected, same no-aggregate problem as before.

**IMF WEO (1):** IMF_STRUCTURAL_BALANCE (GGSB_NPGDP). Tried NGAP_NPGDP (output gap) first;
empty for Kazakhstan, dropped.

**Sanity-checked before committing:** PER_CAPITA_INCOME and REAL_INCOME_INDEX both match
their category page's displayed 2025 figures exactly (238,070 KZT and 98.9% respectively).
Business Activity Index hovers near the neutral 50 mark, as expected for a PMI-style survey
index. Structural balance sits close to but not identical to the headline actual balance
(-1.93% vs -1.97% for 2029) -- the expected small gap between the two measures.

**116/116 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-30 — ninth scale-up batch: 116 -> 123 indicators
Systematically browsed every remaining untouched Taldau category page this batch (external
trade, tourism, education, healthcare, services -- all empty or stale/2008-only) alongside
energy, which had two live current indicators. On the NBK side, checked several forms not
yet explored (Financial Soundness Indicators, non-cash payments, government securities in
circulation) for clean single-value picks.

**BNS (3):** ENERGY_INTENSITY and ENERGY_CONSUMPTION (found via category browsing --
"Статистика энергетики и товарных рынков" was the only one of six browsed categories with
live current data), ELECTRICITY_PRODUCTION (via keyword search, not on the category's own
short RK-totals list). Crude oil/gas production was searched for with several phrasings and
not found on Taldau.

**NBK (3):** NON_CASH_PAYMENTS_SHARE (formId=303, a short but clean 5-row annual series),
CAPITAL_ADEQUACY_RATIO and NPL_RATIO (both from formId=314, NBK's own IMF-standard
Financial Soundness Indicators -- picked already-computed ratios rather than attempting any
aggregation, since NBK publishes the ratios directly). Government securities in circulation
(formId=430) was also checked and found to have the same no-aggregate problem as the loan/
auction forms -- not connected.

**IMF WEO (1):** IMF_CPI_EOP_INDEX (PCPIE), the third leg of the CPI trio alongside
IMF_CPI_INDEX (average-period level) and IMF_INFLATION_EOP (% change).

**Sanity-checked before committing:** ELECTRICITY_PRODUCTION (~113.6-118.7 billion kWh)
matches Kazakhstan's known annual generation scale. ENERGY_CONSUMPTION's 2025 value
(80,050.5) matches the category page's own displayed figure (80,051, rounded) almost
exactly. CAPITAL_ADEQUACY_RATIO (~21.4-21.5%) sits well above the Basel minimum (~8%) and
NPL_RATIO (~2.9-3.3%) at a healthy level -- both plausible for Kazakhstan's banking sector.

**123/123 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-30 — tenth scale-up batch: 123 -> 127 indicators
Resolved the longest-standing open gap from this session: industrial-production sub-sector
indices (mining/manufacturing/electricity), searched for via Taldau keywords in at least
three earlier batches and never found. The fix was to stop searching Taldau and instead go
back to IND_PROD's own already-connected stat.gov.kz source file (element_id=5809) and
enumerate every distinct `industry` value present in it -- 405 total, full product-level
detail, but also the exact top-level NACE-style sections needed. The sub-sector data was
never a separate indicator to find; it was an unexplored dimension of a file already
connected two batches ago.

**BNS (3):** IND_PROD_MINING, IND_PROD_MANUFACTURING, IND_PROD_ELECTRICITY -- same source
file and mechanism as IND_PROD itself, same 15 annual periods (2009-2023), values (~99-106%
range) consistent with the whole-industry aggregate's own range.

**IMF WEO (1):** IMF_GDP_PER_CAPITA_NATIONAL (NGDPPC). Tried TX/TM (exports/imports of goods
and services, USD level) and TXG_D first; all empty for Kazakhstan, none forced in.

**Investigated and left unconnected:** NBK payment cards (formId=18) -- found a
null-as-aggregate pattern similar to earlier NBK wins, but the fully-aggregated rows
contained genuine duplicate (report_date, all-null-dims) pairs with DIFFERENT values and no
tiebreaker field to resolve which is correct -- rather than guess, left unconnected pending
a cleaner resolution. Government securities in circulation, external trade/tourism/
education/healthcare Taldau categories remain empty as established in prior batches.

**Sanity-checked before committing:** IMF_GDP_PER_CAPITA_NATIONAL's 2031 value is consistent
with IMF_NOMINAL_GDP divided by IMF_POPULATION's extrapolated trajectory. Sub-sector indices
sit in the same 99-106% band as the whole-industry IND_PROD aggregate, as expected.

**127/127 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-30 — eleventh scale-up batch: 127 -> 130 indicators
Resolved another long-standing gap this batch: LOANS_TO_ECONOMY, previously not_connected
across four separate raw-loan-microdata forms (445, 4, 488, 493), all lacking any
aggregation field. The fix mirrored IND_PROD_MINING's resolution pattern from the prior
batch -- go back to a form ALREADY connected for a different indicator (formId=314,
Financial Soundness Indicators, used for CAPITAL_ADEQUACY_RATIO/NPL_RATIO) and check its
other `indicator` values rather than searching for a new form. 'Total gross loans' was
sitting right there, already aggregated by NBK itself.

**NBK (1):** LOANS_TO_ECONOMY (formId=314, 'Total gross loans'), converted from the
source's thousand-KZT unit to million KZT for consistency. Also re-investigated the
NBK payment-cards duplicate-row issue flagged in the prior batch -- confirmed genuinely
unresolvable (two rows, identical on every field including report_date, different values,
no revision/vintage marker) -- left unconnected rather than guess.

**BNS (2):** FINAL_ENERGY_CONSUMPTION and RENEWABLE_ENERGY_SHARE, both found on the
"Статистика энергетики" open-data page's own "Динамические ряды" list -- a different
delivery mechanism (stat.gov.kz json_cube, same family as GDP_NOMINAL/IND_PROD) from the
Taldau mechanism used for ENERGY_INTENSITY/ENERGY_CONSUMPTION on the same page. Crude oil
and natural gas production were searched for again this batch (including inside a 41MB,
676-industry BNS open-data file) and still not found -- likely Ministry of Energy
territory, out of BNS's own published scope.

**Sanity-checked before committing:** FINAL_ENERGY_CONSUMPTION sits consistently below
ENERGY_CONSUMPTION (primary) for the same years, the expected direction since final
consumption excludes conversion/transformation losses. RENEWABLE_ENERGY_SHARE's 2025 value
(7.02%) matches the energy page's own displayed "Key Indicator" figure (7.0%, rounded).
LOANS_TO_ECONOMY (~25.9-30.3 trillion KZT) is a plausible scale for Kazakhstan's total bank
credit stock.

**130/130 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-30 — twelfth scale-up batch: 130 -> 133 indicators
Two new-territory research threads this batch, one abandoned and one that paid off
differently than intended.

**Abandoned: IMF GFS dataset.** Tried IMF's Government Finance Statistics dataflow
(IMF.STA:GFS_SOO) hoping for tax-type breakdowns (income/property/customs) to resolve the
long-standing individual-income-tax/property-tax/customs-duties gap. Unlike WEO's trivial
`{COUNTRY}.{CODE}` 2-key pattern, GFS has 8+ codelisted dimensions (SECTOR, GFS_GRP,
INDICATOR, INSTR_ASSET, GFS_STO, COFOG, etc.) with no simple wildcard query -- querying it
correctly would require substantial codelist research with real risk of guessing wrong
dimension values. Abandoned rather than fabricate a query.

**Minfin (3), a genuinely new fiscal scope found while chasing the same tax-breakdown
question:** discovered a "General government data ... (consolidated budget according to
IMF methodology)" document under Minfin's budget-document listing -- IMF GFS-methodology
general government (republican + local + social security funds combined), a BROADER scope
than every existing Minfin fiscal indicator (all republican-budget-only). Its own "Taxes"
row is a single aggregate too (no type breakdown, so the original question stays
unresolved), but the document itself is valuable: only one exists in the listing (unlike
GOV_DEBT's 23 snapshots), yet it already contains all 4 quarters of 2025 as separate
columns, so no historical backfill was needed. Connected: GG_TAXES, GG_SOCIAL_CONTRIBUTIONS,
GG_CASH_SURPLUS_DEFICIT. Values converted from the source's billion-KZT unit to million KZT.

**Sanity-checked before committing:** GG_TAXES summed across all 4 2025 quarters (~23.46
trillion KZT) exceeds TAX_REVENUE's republican-only 2025 annual figure (~14.46 trillion
KZT) -- the expected direction given the broader general-government scope. Documented
explicitly in both the fetcher and sources.yaml that these GG_* indicators should NOT be
expected to reconcile with the republican-budget-only indicators already connected.

**133/133 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-30 — thirteenth scale-up batch: 133 -> 134 indicators
Finally opened the Minfin "Statistical bulletin" document (49 sheets, 1.5MB) that
earlier sessions had explicitly set aside as too large/risky to attempt -- it turned out
perfectly parseable, and resolved the batch's headline target: CUSTOMS_DUTIES.

**Minfin (1):** CUSTOMS_DUTIES, from sheet "табл 8 (дох)" -- the full KBK (budget
classification code) breakdown of republican-budget revenue by exact tax/fee type.
'Таможенные платежи' (class 06/subclass 1) is a genuine, distinct line.

**Structural finding, not a new indicator:** the SAME sheet definitively confirms
individual income tax and property tax do not exist anywhere in the republican budget --
only 'Корпоративный подоходный налог' (corporate income tax) appears under the income-tax
category. This is consistent with Kazakhstan's budget code assigning individual income tax
and property tax entirely to LOCAL government budgets, explaining why no republican-level
document (Dynamics file, General Government IMF-methodology file, or this one) ever
surfaced them across three separate sessions of searching. Not pursued further --
extracting them would mean aggregating 17+ separate local budget execution reports, a real
methodological undertaking distinct from what this project's fetchers do elsewhere, not a
search failure. Documented in sources.yaml so a future session doesn't re-search for them
at the republican level.

**Critical data-quality catch:** this document series' TITLES ("Statistical bulletin as of
{Month} 1, {YYYY}") are unreliable -- three documents all titled "as of April 1, 2026"
turned out, on actually opening their sheets, to cover three different periods (Jan-Feb,
Jan-Mar, Jan-May 2026). Built the fetcher to parse each document's own internal period
header text instead ("январь-май отчет 2026 г."), never trusting the title. The resulting
series is genuinely year-to-date cumulative (resets near zero every January) -- confirmed
monotonic within each of the 13 available documents' respective years, and documented
clearly so the expected sawtooth pattern across year boundaries isn't mistaken for a bug.

**134/134 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-30 — fourteenth scale-up batch: 134 -> 135 indicators
Resolved the last of the session's headline gaps: poverty. Confirmed absent from the
"Статистика уровня жизни" category's own RK-totals list in an earlier batch, and multiple
keyword phrasings ("уровень бедности", "черта бедности") had failed -- a more specific
phrase ("доходами ниже величины прожиточного минимума") found it.

**BNS (1):** POVERTY_HEADCOUNT (code 64410201, "Общая численность населения с доходами
ниже величины прожиточного минимума") -- confirmed genuine via the indicator's own
"Паспорт" page (household budget survey sourced, official BNS methodology cited), not a
fabricated proxy. Values initially looked implausibly low (~90,000-147,000 persons against
a ~20M population) compared to commonly-cited international poverty rates, but confirmed
correct: they match the indicator's own displayed chart exactly, and BNS's national
subsistence-minimum threshold (a specific, narrower definition than international poverty
lines) genuinely produces a low measured share.

**Deliberately NOT computed:** a population-SHARE (%) version of this indicator. No such
series exists on Taldau (only headcounts and a households-count variant were found);
dividing the headcount by POPULATION_BNS ourselves would have been a fabricated derived
ratio, against this project's established practice of only publishing what the source
agency itself computes and publishes.

**Found but not implemented:** "Величина прожиточного минимума" (the subsistence-minimum
threshold itself, KZT/month) -- its Taldau tree returns a hidden intermediate node
requiring genuine parent/child recursion, a different and deeper API interaction pattern
than the one-shot flat query every other Taldau indicator in this project uses. Left for a
future session with budget to build that capability rather than rushed in.

**135/135 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — fifteenth scale-up batch: 135 -> 139 indicators
Went back into the "Statistical bulletin" document (the one that resolved CUSTOMS_DUTIES
last batch) to explore its other 48 sheets, having proven it worth the effort. Sheet
"табл 10" -- republican budget expenditure by ECONOMIC classification (type of spending:
wages/capital/transfers/subsidies), a genuinely different dimension from the FUNCTIONAL
classification (health/education/defense) already covered by GOV_HEALTH_SPENDING etc.

**Minfin (4):** GOV_WAGES_EXPENDITURE, GOV_CAPITAL_EXPENDITURE, GOV_PENSIONS_EXPENDITURE,
GOV_SUBSIDIES_EXPENDITURE -- each a single, exact-name-matched row, confirmed present
exactly once across all 13 currently-listed bulletin documents. Refactored CUSTOMS_DUTIES's
implementation into a shared `_fetch_bulletin_row(sheet_name, row_matcher, indicator_id)`
helper (verified the refactor preserves identical output before wiring in the new
indicators) so all 5 bulletin-sourced indicators share the same period-parsing, multi-
document iteration, and year-to-date-cumulative documentation established last batch.

**Sanity-checked before committing:** all 4 new series are monotonic within each of the 13
documents' years, consistent with the same cumulative pattern as CUSTOMS_DUTIES.
GOV_CAPITAL_EXPENDITURE's very low January figure (~1bn KZT vs ~440bn by June) is plausible
rather than alarming -- capital projects conventionally front-load spending later in the
fiscal year. GOV_SUBSIDIES_EXPENDITURE is explicitly documented as NOT expected to
reconcile with BNS's separate national-accounts SUBSIDIES indicator (different agency,
different concept, different measurement approach).

**139/139 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — sixteenth scale-up batch: 139 -> 140 indicators (small, disciplined)
Continued exploring the "Statistical bulletin" document's remaining sheets (табл 11, 13,
15, 16, 17, 18). This batch's headline is less about what was added and more about what
was deliberately NOT added, despite finding real candidate data.

**Minfin (1):** SUBVENTIONS_REPUBLICAN (sheet "табл 18", "Республикалық бюджеттен
субвенциялар") -- uses the SAME multi-year-annual-column layout as the small "Dynamics of
execution" file, so only the single most recent bulletin was needed (no 13-document
backfill), keeping this one low-risk despite coming from the same complex document as
CUSTOMS_DUTIES/GOV_*_EXPENDITURE.

**Investigated and explicitly declined:** "табл 13" (consolidated-budget execution report)
would have given a genuinely new CONSOLIDATED-level (all government levels + funds) budget
deficit measure -- a real, distinct fiscal indicator. Checked its structure across all 13
bulletin vintages and found the column layout (target name sometimes in column 1, sometimes
column 2) and row-label conventions (Roman-numeral prefixes present in some vintages,
absent in others) both vary in ways that risk silently landing on the wrong column or row
in some documents. This is the same category of risk that led to abandoning the IMF GFS
dataset earlier in the session -- rather than build fragile heuristics to paper over
inconsistent source structure, left it unconnected. Also re-confirmed from this table (a
third, independent document) that individual income tax and property tax remain absent even
at the broadest consolidated government level -- the local-budget-only conclusion from
CUSTOMS_DUTIES's batch stands.

Table 11 (local-budget economic classification, a mirror of табл 10) and table 17 (National
Fund portfolio composition, quarterly, USD-denominated) were also found and look genuinely
promising, but not pursued this batch given time already spent -- left for a future
session.

**140/140 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — seventeenth scale-up batch: 140 -> 144 indicators
Followed up on the two promising leads left unpursued at the end of the sixteenth batch:
табл 11 (local-budget economic classification) and табл 17 (National Fund portfolio
composition).

**Minfin (4):**
- LOCAL_GOV_WAGES_EXPENDITURE, LOCAL_GOV_CAPITAL_EXPENDITURE, LOCAL_GOV_SUBSIDIES_EXPENDITURE
  -- the direct local (regional) budget counterparts to GOV_WAGES_EXPENDITURE/GOV_CAPITAL_
  EXPENDITURE/GOV_SUBSIDIES_EXPENDITURE (табл 10, republican), sourced from sheet "таб 11"
  (confirmed the missing "л" is a stable Minfin typo across all 13 bulletin vintages, not
  edition-to-edition variance). Row labels each matched exactly once in all 13 vintages.
  NOTE: this local-budget sheet has no "Пенсии" (pensions) row at all -- pensions are not a
  local-budget expenditure category in Kazakhstan, so no LOCAL_GOV_PENSIONS_EXPENDITURE was
  added (not an oversight).
- NATIONAL_FUND_ASSETS -- total market value (USD) of the National Fund of Kazakhstan's
  investment portfolio, sourced from sheet "табл 17 кв+1мес" (name varies slightly across
  vintages -- "табл 17 кв" in the 2 oldest bulletins -- matched by prefix, not exact string).
  Structurally distinct from every other bulletin-sourced indicator so far: a point-in-time
  quarterly snapshot rather than a year-to-date cumulative flow, and denominated in USD, not
  KZT. Iterating across the 13 listed bulletins yielded 6 distinct quarter-end values
  (2024-Q4 through 2026-Q1, USD 57.9bn-63.9bn), each bulletin reporting whichever quarter had
  most recently closed as of its own publication. Originally sourced by Minfin FROM the
  National Bank RK per the sheet's own footer, republished in the Statistical Bulletin.

**144/144 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — eighteenth scale-up batch: 144 -> 148 indicators (with a caught duplicate)
Revisited табл 17 (the National Fund portfolio sheet used for the previous batch's
NATIONAL_FUND_ASSETS) to extract its sub-portfolio and asset-class breakdown, which had been
noted as present but not yet extracted.

**Important correction first:** while wiring up the new sub-portfolio rows, discovered that
NATIONAL_FUND_ASSETS (added in the seventeenth batch, minutes earlier) collides with an
ALREADY-EXISTING indicator of the exact same ID, sourced from NBK formId=34 (added in an
earlier session). Compared values: this sheet's 2026-Q1 total (USD 62,395,968,457) vs NBK's
2026-04-01 value (USD 62,395,954,208) -- a ~0.00002% difference, almost certainly the same
underlying valuation one day apart. The NBK series is also strictly better (monthly vs
quarterly frequency, longer history). **Removed** the duplicate minfin-sourced
NATIONAL_FUND_ASSETS entirely (indicators.yaml, update_minfin.py, sources.yaml, and the
fetcher function itself) rather than leaving two indicators with the same ID silently
colliding in indicator lookups and the unified dataset. Confirmed post-cleanup: zero
duplicate IDs across all 148 indicators, and the original NBK series (102 monthly rows,
untouched) still intact.

**Minfin (5, net +4 after the above removal):** NATIONAL_FUND_STABILIZATION_PORTFOLIO,
NATIONAL_FUND_SAVINGS_PORTFOLIO, NATIONAL_FUND_SAVINGS_BONDS, NATIONAL_FUND_EQUITIES,
NATIONAL_FUND_GOLD -- all from the same табл 17 sheet, genuinely new information NBK's own
formId=34 does not provide (only the grand total). Row order (Стабилизационный портфель /
Облигации / Деньги.../ Сберегательный портфель / Облигации / Акции / Золото / Балама
құралдар / Целевые талаптар / БАРЛЫҒЫ) confirmed byte-identical between the oldest (2024-Q4)
and newest (2026-Q1) bulletin vintages, 13 months apart. One genuine ambiguity handled: the
label "Облигации" (bonds) appears TWICE in the sheet -- once under the stabilization
portfolio (value consistently near-zero) and once under the savings portfolio (the real,
substantial figure, ~52-55% of savings). Resolved deterministically by ROW ORDER (take the
first "Облигации" row after the "Сберегательный портфель" header row), not by label text
alone -- verified live that this correctly grabs the substantial savings-portfolio figure
(USD 30.8-32.4bn across quarters) rather than the always-near-zero stabilization one.

**148/148 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — nineteenth scale-up batch: 148 -> 152 indicators
Explored the remaining unmapped sheets of the "Statistical bulletin" document (табл 15, 16,
19-29, 28), a mix of budget-execution, debt-servicing, procurement, and compliance tables not
yet touched in this session.

**Minfin (4):**
- GOV_ACCOUNTS_PAYABLE / GOV_ACCOUNTS_RECEIVABLE (sheets "табл 24 кв" / "табл 25 кв", state
  budget creditor/debtor arrears) -- same single-latest-document, multi-year-annual-column
  pattern as SUBVENTIONS_REPUBLICAN, now factored into a shared `_fetch_bulletin_annual_row`
  helper (SUBVENTIONS_REPUBLICAN refactored onto it too, output unchanged, re-verified live).
  GOV_ACCOUNTS_PAYABLE shows a striking ~3.4x rise from 2023 to 2025 (297.7bn -> 1,025.4bn
  million KZT) -- a genuine fiscal-health signal, not a data artifact (row label is an
  explicit "(1+2)" sum of the republican+local sub-rows above it).
- GOV_FINANCIAL_ASSETS_SOLD (sheet "табл 16", proceeds from selling state financial assets)
  -- year-to-date cumulative, 13-document backfill like CUSTOMS_DUTIES. One genuine wrinkle:
  the period phrasing differs between vintages (12 of 13 say "January-{end month}", the single
  oldest says just "{month}" with no range) -- handled with a regex that accepts either form
  rather than assuming the newer phrasing everywhere. The mirror row (new asset acquisitions)
  was consistently blank across all 13 vintages -- a real gap in the source, left unextracted
  rather than assumed to be always-zero.
- GOV_AUDIT_VIOLATIONS_AMOUNT (sheet "28 табл" -- note the reversed numbering, confirmed
  stable across all 13 vintages, not a typo) -- total amount of financial violations found by
  Minfin's own internal audit committee, a compliance/anti-corruption metric structurally
  unlike anything else connected so far. Confirmed genuinely YTD-cumulative (not point-in-
  time) by checking that values climb monotonically within each year before resetting in
  January. Uses an "as of {month} 1" Kazakh date convention unique to this sheet; only the 10
  month-name forms actually observed live are hardcoded -- the 2 unobserved ones (January, May)
  will safely skip rather than being guessed at if they ever appear.

**152/152 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — twentieth scale-up batch: 152 -> 156 indicators (with a caught date bug)
Explored the remaining previously-unlooked-at Statistical Bulletin sheets: табл 8 (расх)/9
(republican expenditure by departmental classification -- conceptually redundant with the
existing GOV_EXPENDITURE, not pursued), табл 26 (tax arrears), табл 27 (pension contribution
arrears), and табл 29 (state procurement).

**Important bug caught before committing:** the first implementation of TAX_ARREARS_TOTAL and
the two PENSION_CONTRIBUTIONS_* indicators stamped their records at year-end (Dec 31), reusing
_fetch_bulletin_annual_row's default date logic -- but these three sheets are explicitly "as of
January 1" point-in-time snapshots, not year-end annual reports, so every record was mislabeled
by up to 11 months. Caught by actually reading the test output's dates rather than just checking
record counts. Fixed by generalizing _fetch_bulletin_annual_row with a `date_for_year` override
(default preserves the existing Dec-31 behavior for every previously-shipped indicator) and
re-verified live that all three now stamp at YYYY-01-01. A reminder that "records extracted
successfully" and "records extracted correctly" are different checks -- worth eyeballing actual
values, not just counts, especially when introducing a new header/date convention.

**Minfin (4):**
- TAX_ARREARS_TOTAL (табл 26 пг) -- total overdue tax/payment debt owed to the republican
  budget by taxpayers, distinct from GOV_ACCOUNTS_RECEIVABLE (the budget's own settlement
  arrears). Matched by an EXACT (not substring) label match to avoid several subtotal rows in
  the same sheet that also contain "БАРЛЫҒЫ" as part of a longer compound label.
- PENSION_CONTRIBUTIONS_RECEIVED / PENSION_CONTRIBUTIONS_ARREARS (табл 27 пг) -- a genuine
  structural first: the same two years appear TWICE in this sheet's header (once for receipts,
  once for arrears), so the shared annual-row helper couldn't be reused directly; a bespoke
  fetcher partitions the 4 year-header matches into first-half (receipts) / second-half
  (arrears) by column order, verified live. Arrears are notably larger than receipts and
  growing faster -- a real pension-compliance signal.
- GOV_PROCUREMENT_TOTAL_VALUE (табл 29 пг) -- total value of concluded state procurement
  contracts. Structurally sparse: only published once a full calendar year closes (present in
  just 3 of 13 listed bulletins, covering 2 distinct years), so uses CUSTOMS_DUTIES-style
  multi-document iteration rather than the single-latest-document pattern. This sheet's value
  columns are in raw tenge, not million tenge like the rest of the document -- converted for
  consistency. A neighboring "savings/economy" column was left unextracted since its header
  states yet another, different unit within the same row -- flagged for a future, more careful
  pass rather than guessed at.

**156/156 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — twenty-first scale-up batch: 156 -> 161 indicators (resolves a long-standing gap)
Explored the remaining foundational Statistical Bulletin sheets (табл 1-7), left unlooked-at
since earlier passes focused on more specialized tables further into the document.

**Headline finding: individual income tax IS extractable after all.** Earlier this session
(and in prior sessions, per CUSTOMS_DUTIES's and SUBVENTIONS_REPUBLICAN's module comments),
individual income tax was investigated repeatedly and consistently found absent from every
REPUBLICAN-level document checked (the "Dynamics of execution" file, табл 8 (дох)) and even
the broadest CONSOLIDATED-government document (табл 13, ultimately not connected for unrelated
structural reasons) -- correctly concluded to be a genuinely local-budget-only tax under
Kazakhstan's budget code, and that conclusion was treated as closed. Opening табл 3
("Исполнение государственного бюджета" -- execution of the STATE budget, i.e. republican +
local combined, not just republican) this batch, individual income tax DOES appear there as a
real, distinct, non-zero line -- because it's collected at the local level but rolled up INTO
the state-level aggregate. This doesn't contradict the earlier research: cross-checked against
табл 7 ("Исполнение РЕСПУБЛИКАНСКОГО бюджета" specifically), no individual-income-tax row
appears there at all, confirming republican-level absence still holds. The lesson: "not found
in every document we checked" is not the same as "structurally absent everywhere" -- there was
still a STATE-level document not yet opened. Property tax was searched for in the same табл 3
breakdown and was NOT found itemized there either -- that specific question remains open.

**Minfin (5):**
- INDIVIDUAL_INCOME_TAX (табл 3) -- 1,992,384.85 (2023) to 2,859,192.36 (2025) million KZT.
- STATE_BUDGET_REVENUE / STATE_BUDGET_EXPENDITURE / STATE_BUDGET_DEFICIT /
  STATE_NON_OIL_DEFICIT (same sheet) -- broader-scope (republican + local combined) companions
  to the existing republican-only GOV_REVENUE/GOV_EXPENDITURE/BUDGET_DEFICIT/
  NON_OIL_BUDGET_DEFICIT, using the same multi-year-annual-column single-latest-document
  pattern established for SUBVENTIONS_REPUBLICAN.

**161/161 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — twenty-second scale-up batch: 161 -> 166 indicators (a shared-helper bug caught and fixed)
Followed up on the previous batch's discovery: табл 4 (STATE-level revenue KBK detail, the
state-budget counterpart to табл 8 (дох)) for the property-tax half of the individual-income-
tax question, and табл 6 (STATE-level economic classification) to complete the wages/capital/
subsidies trilogy already covered at republican and local level.

**Two real data-quality issues found and fixed in табл 4, neither guessed at:**
1. The Russian label for property tax ("Налоги на имущество") is unreliable -- several older
   bulletin vintages render it as "Hалоги на имущество" with a LATIN 'H' substituted for the
   Cyrillic 'Н', a genuine artifact in Minfin's own spreadsheet template. Confirmed by directly
   inspecting the raw string in a failing document rather than assuming a transcription error.
   Fixed by matching the KAZAKH label instead, which is byte-identical across all 13 vintages.
2. **A latent bug in the shared _fetch_bulletin_row helper**, discovered only because this
   sheet's row-padding happened to vary: the helper's "-2" value-column convention (used by
   every sheet since CUSTOMS_DUTIES) silently landed on a None padding cell in 4 of 13
   vintages, because this specific row's trailing-cell count genuinely differs between
   documents (7, 9, or 10 elements for the same logical row). The fetcher didn't error --
   it just quietly returned 9 records instead of 13, which only stood out because 13 was the
   expected count from prior sheets. Fixed by adding a `value_col` override to the shared
   helper (default -2 preserved, zero behavior change for every other already-shipped
   indicator -- explicitly re-verified live on CUSTOMS_DUTIES and STATE_GOV_WAGES_EXPENDITURE
   after the change). A reminder to keep checking record counts against expectations, not just
   "did it return something," even for indicators built on well-established shared helpers.

**Minfin (5):**
- PROPERTY_TAX / LAND_TAX (табл 4) -- resolves the property-tax half of the question left open
  by last batch's INDIVIDUAL_INCOME_TAX discovery.
- STATE_GOV_WAGES_EXPENDITURE / _CAPITAL_EXPENDITURE / _SUBSIDIES_EXPENDITURE (табл 6) --
  completes the republican/local/state trilogy alongside the existing GOV_*_EXPENDITURE and
  LOCAL_GOV_*_EXPENDITURE indicators.

**166/166 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — twenty-third scale-up batch: 166 -> 168 indicators (first new BNS pass this session)
User asked directly what's still missing for a comprehensive analysis of Kazakhstan's economy.
Answered by category breakdown of the current 166 indicators, and flagged migration and
trade-by-partner/commodity as the most realistic gaps to close within the existing 4 sources
(BNS/NBK/Minfin/IMF), as opposed to genuinely out-of-scope items (oil/gas production volumes,
which live with KMG/the energy ministry, not these 4 statistical agencies).

Checked trade-by-partner first: downloaded and inspected the actual EXPORTS/IMPORTS source
files (56MB/93MB XLSX) already used for the existing totals -- confirmed they break down by
HS/TNVED commodity code and by Kazakhstan REGION, but NOT by partner country. Trade-by-partner
would need a genuinely different, not-yet-located BNS dataset -- left unpursued rather than
searched further this batch.

**BNS (2), the first new BNS indicators added this session (every prior batch was Minfin):**
MIGRATION_ARRIVALS / MIGRATION_DEPARTURES -- found via Taldau's keyword search ("миграция"),
which returned 21 related indicators (internal migration; CIS/non-CIS partner breakdown;
demographic breakdowns by marital status/education/occupation); picked the "all flows" totals
as the clean headline pair over the more granular variants. Classified across 4 dictionaries,
cracked via the same live-ExtJS-component-tree technique established for AVG_WAGE/RETAIL_TRADE/
CONSTRUCTION/POVERTY_HEADCOUNT (Claude Browser tool, reading the page's own already-loaded grid
component's live request params rather than guessing). Verified live, then cross-checked against
known history: 2000 shows 155,749 departures vs only 47,442 arrivals -- a large net outflow
consistent with Kazakhstan's well-documented post-Soviet emigration wave -- reversing to a net
inflow by 2025 (23,761 arrivals vs 7,608 departures).

**168/168 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — twenty-fourth scale-up batch: 168 -> 169 indicators (a latent date bug fixed pre-emptively)
Continued the BNS/Taldau research from the previous batch. Checked several candidate gaps via
keyword search: non-resource ("несырьевой") export share/value (found, but data stops at 2019
-- stale, not pursued), a narrow ICT-hiring-difficulty survey metric (not a general labor-market
indicator, skipped), and a manufacturing export/import combined index (needs multi-dimensional
classification, not pursued this batch).

**BNS (1):** LABOR_PRODUCTIVITY (code 111216) -- worked with the default single-dimension
params, unusual for Taldau indicators this session (most need live-ExtJS-tree parameter
recovery). 26 fresh annual values through 2025.

**A real latent bug found and fixed while investigating, before it could ship wrong data:**
found a housing price index (code 261605, "Индексы цен на рынке жилья") that turned out to be
QUARTERLY (period_id=5), not annual like every other Taldau indicator connected so far. Testing
it exposed that `_fetch_taldau_annual_index`'s date-stamping always assumed year-end (Dec 31)
regardless of what period the response's own data keys actually represented -- for a quarterly
index this would have silently collapsed all 4 quarters of a year into duplicate December-31
records, corrupting the series. Decided NOT to add the housing index itself (its own displayed
period range on BNS's site ends at Q4 2020 -- discontinued/stale, not a fetcher problem), but
fixed the underlying bug anyway since it would bite the next quarterly index someone connects:
the response's 'yMMYYYY' keys already carry the true month, so the fix parses that directly
into a proper quarter-end (or year-end) date instead of assuming year-end. Re-verified live
against GDP_REAL to confirm zero behavior change for every already-shipped annual indicator.

**169/169 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — twenty-fifth scale-up batch: 169 -> 171 indicators (closes two long-flagged gaps)
Self-directed batch: checked the existing indicator set for FDI (foreign direct investment)
coverage and confirmed a real gap -- only domestic fixed-capital INVESTMENT existed, no
cross-border investment flow. Explored NBK's full category tree via GET
/api/v1/data/categories (a much richer structure than any single form browsed before) and
found both FDI and a genuine answer to the long-standing "no aggregate found in NBK forms
16/17/430" government-securities gap.

**A real scare, investigated and ruled out before it cost anything:** while designing the
pagination for these two new fetchers, noticed page=0 and page=1 appeared to return byte-
identical content in a quick small-pageSize test -- raising the alarming possibility that
EVERY existing NBK indicator using the established page-loop pattern (M2, M3, FX_RESERVES,
EXTERNAL_DEBT, etc.) might be silently missing its most recent data, since a full-page
duplicate would make the loop's "stop when we've fetched totalRows" check trigger too early.
Verified properly at production pageSize (500) before concluding anything: page=0 and page=1
are NOT duplicates at real page size -- adjacent pages simply share one overlapping boundary
row (harmless), and the small-pageSize test that suggested otherwise was a coincidence of tiny
sample size. No existing indicator was affected; this was confirmed, not assumed, before
moving on.

**NBK (2):**
- FDI_NET_INFLOW -- net foreign direct investment inflow to Kazakhstan, BPM6 directional
  principle, found in NBK's balance-of-payments category among ~20 sibling FDI series (gross/
  net, by country, by sector); picked the standard aggregate over the breakdowns. 85 quarterly
  points, 2005-2026, genuinely volatile including negative (net-disinvestment) quarters.
- GOV_SECURITIES_MEUKAM -- re-investigated the government-securities gap and confirmed the
  earlier "no aggregate" conclusion still holds (checked all 14 instrument-type values in the
  source, genuinely no "Total" row) -- rather than fabricate a sum ourselves, connected only
  the single largest component (МЕUКАМ, medium/long-term treasury bonds, ~22.4 trillion KZT,
  an order of magnitude larger than everything else combined), labeled precisely as that one
  instrument rather than overstated as "the market."

**171/171 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — twenty-sixth scale-up batch: 171 -> 175 indicators
User asked for a broad ~50-100 candidate list for a comprehensive economic analysis; responded
with a categorized backlog (prices, labor detail, business demography, external sector, financial
sector, tourism, ICT, demographics/social, energy, NBK survey results), honestly caveated that not
all would pan out. This batch worked the external-sector portion of that list.

Refactored FDI_NET_INFLOW/GOV_SECURITIES_MEUKAM's duplicated pagination loops into a shared
`_fetch_nbk_form_paginated` helper (re-verified both indicators identical post-refactor) before
adding new NBK forms on top of it -- same "factor out on the 3rd+ use" discipline applied
throughout this session.

**NBK (4):**
- IIP_NET / IIP_ASSETS / IIP_LIABILITIES (formId=309, "International Investment Position:
  standard presentation") -- found among ~16 classification dimensions by filtering for the
  three completely UNCLASSIFIED headline rows per period. Cross-checked internal consistency
  (Assets - Liabilities = Net to the cent for multiple quarters) before trusting the discovery.
  22 quarterly points, 2021-2026, USD million.
- CURRENT_ACCOUNT_BALANCE (formId=324, "Current account of the balance of payments") -- same
  unclassified-headline-row pattern, was literally the first row returned by the API. 24
  quarterly points, 2020-2026, USD million, recently in deficit (plausible for Kazakhstan given
  FDI-related income outflows).

**175/175 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — twenty-seventh scale-up batch: 175 -> 178 indicators (financial sector)
Continued working the candidate backlog from the earlier ~50-100 list: financial-sector
indicators (bank profitability, pension fund assets).

**NBK (3):**
- BANK_ROA / BANK_ROE (formId=314, same Financial Soundness Indicators form as
  CAPITAL_ADEQUACY_RATIO/NPL_RATIO) -- checked the form's other ~35 `indicator` values and
  found two more clean single-valued series. Also explicitly investigated and declined two
  more from the same list: "Total assets" has three distinct values per date with no visible
  disambiguating field (a genuine unresolved source ambiguity, not guessed at), and
  "Residential real estate prices (% change/12mo)" is exactly 0.0 for all 18 periods -- an
  unreported placeholder, not real data.
- PENSION_FUND_ASSETS (formId=25) -- total pension savings held by Kazakhstan's Unified
  Accumulative Pension Fund (UAPF/ЕНПФ). Most rows in this form are flow data (contributions,
  payouts, fees); the total stock figure was found as the one row per month with every
  sub-classification field empty. 43 monthly points, 2023-2026, 27.07 trillion KZT as of
  2026-08 -- a plausible scale for Kazakhstan's largest institutional investor.

**178/178 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — twenty-eighth scale-up batch: 178 -> 180 indicators (insurance premiums)
Continued working the candidate backlog: insurance-sector indicators.

**NBK (2):**
- INSURANCE_PREMIUMS_GENERAL / INSURANCE_PREMIUMS_LIFE (formId=132, "Total statement on
  insurance premiums of insurance (reinsurance) organizations") -- matched rows where
  `pnl_subtype` = "Insurance premiums accepted under insurance contracts",
  `insurance_type` = "Total", `insurance_org_type` in {General, Life}, and no residency
  breakdown applied. 31 monthly points each, 2023-02 to 2026-07, YTD-cumulative KZT
  (confirmed cumulative by inspecting the within-year value pattern), converted
  thousand -> million KZT. The form has no combined General+Life total row -- connected
  both organization types separately rather than fabricate a sum, per the project's
  standing no-fabricated-aggregates rule.
- Also inspected formId=450 ("Main financial indicators of the insurance market") as a
  candidate for claims/other insurance metrics; declined for now -- no clear
  indicator-name field to key off safely without guessing row semantics.
- Refactored `_fetch_iip_row`-style page loop usage; both new fetchers reuse the shared
  `_fetch_nbk_form_paginated` helper directly (no new pagination code written).

**Pipeline note:** the first full-pipeline verification run for this batch returned exit
code 4 with no captured output (likely a transient issue with the background task
runner or a momentary network blip on one of the ~180 live source fetches). Re-ran
immediately in the foreground: completed cleanly, exit code 0, all 180/180 indicators
`ok` in the run log, 29/29 tests passing. Treated as a one-off transient failure, not a
regression -- both new fetchers were independently verified correct before and after.

**180/180 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — twenty-ninth scale-up batch: 180 -> 182 indicators (pensions + reserve adequacy)
Continued working the candidate backlog: explored the rest of NBK's category tree
(`GET /api/v1/data/categories`) beyond formIds already used, and found two more clean
indicators plus two more confirmed declines.

**NBK (2):**
- PENSION_PAYMENTS (formId=29, "Information on the volume of pension savings...") --
  total pension savings payments made from UAPF/ЕНПФ. The unclassified top-level total
  row (`class_type='Pension savings payments'`, `row_code='Pension savings payments'`)
  is duplicated across `type` values (thsd. tenge / Units for headcount / Units for
  transaction count) at the exact same row_code+class_type -- filtering on
  `type='thsd. tenge'` was required to land on exactly one row per date. 44 monthly
  points, 2023-01 to 2026-08, YTD-cumulative KZT.
- RESERVES_IMPORT_COVER (formId=469, "The indicators of the adequacy of the
  international reserves...") -- months of import cover provided by Kazakhstan's
  reserves. A small, clean 5-indicator form. 50 quarterly points, 2014-Q1 to 2026-Q2,
  smooth and continuous throughout.

**Declined (2), both confirmed by direct inspection, not guessed:**
- INSURANCE_CLAIMS (formId=133) -- the natural pairing with last batch's premiums
  indicators. Unlike premiums, the net-claims-expense rows have no `insurance_type`
  ='Total' value, only Compulsory/Voluntary-personal/Voluntary-property sub-totals with
  no published combined figure. Summing them ourselves would fabricate an aggregate the
  source doesn't publish.
- RESERVES_GUIDOTTI_RATIO and the same form's other two percent-denominated indicators
  (formId=469) -- found a genuine, CURRENT source-side structural break: starting
  exactly the 2026-01-01 report, all three percent-type series drop ~100x in magnitude
  while still labeled `value_type1='percent'` (e.g. Guidotti ratio: 135.9 -> 1.495
  between 2025-10-01 and 2026-01-01), and one of them's `indicator` label field is
  missing entirely from those two dates onward. The unaffected "months of import cover"
  series (RESERVES_IMPORT_COVER, connected above) shows no break across the same
  dates, ruling out a fetcher bug -- this is a live problem in NBK's own published data.
  Reconciling it would require guessing whether to rescale old or new values, which the
  MASTER TASK rules forbid. Declined.

**182/182 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — thirtieth scale-up batch: 182 -> 186 indicators (enterprise survey) + faster verification
First pass through NBK's "Survey Results" -> "Enterprise Monitoring" category, which had
been flagged as unexplored since the earlier gap analysis.

**NBK (4):** the quarterly business-tendency survey breaks each diffusion index down by
`industry`, but also publishes a genuine economy-wide `industry`='All sectors' aggregate
row — the source's own aggregate, so no fabrication was needed. Diffusion index runs
0-100 with 50 neutral (>50 expansion), the standard PMI-style convention, confirmed here
by the actual/expectations pairing and the values oscillating around 50.
- PRODUCTION_VOLUME_DIFFUSION_INDEX / PRODUCTION_EXPECTATIONS_DIFFUSION_INDEX
  (formId=365) — 42 quarterly points each, 2016-Q2 to 2026-Q3.
- DEMAND_DIFFUSION_INDEX / DEMAND_EXPECTATIONS_DIFFUSION_INDEX (formId=366) — 86
  quarterly points each, 2005-Q2 to 2026-Q3, the longest history found in any NBK survey
  form so far.

**Tooling: `scripts/update_agency.py` added.** Per-batch verification had been running
`update_all.py`, which re-fetches all 186 indicators from all four agencies (~20 min,
dominated by the Minfin XLSX bulletin downloads) even when a batch only touches one
agency's fetchers. The new script runs just the named agency updater(s), then rebuilds
the unified dataset and runs the tests exactly as `update_all.py` does — the unified
rebuild stays correct because it reads `data/processed/`, where the untouched agencies'
CSVs persist from the previous full run. Verified on this batch: 3m37s instead of ~20
min, and the rebuilt unified dataset was confirmed to still carry all 186 indicators
across all four agencies (imf/nbk/bns/minfin), not just the re-fetched NBK ones. This is
a verification shortcut only — `update_all.py` remains the production/scheduled path,
since only a full run refreshes every agency's data.

**186/186 confirmed indicators connected end-to-end** (43/43 NBK re-verified live this
run; other agencies unchanged since the 182/182 full run earlier today).
`pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — thirty-first scale-up batch: 186 -> 205 indicators (rest of Enterprise Monitoring)
Swept the remaining NBK Enterprise Monitoring forms in one pass, probing ten forms
concurrently rather than one at a time. Every series below reuses the same
`_fetch_enterprise_survey_index` helper (industry='All sectors' + indicator_code) added
last batch, so this was 19 new indicators with no new fetching logic.

**Verification tightened.** For each candidate the point count was checked to EXACTLY
equal the number of calendar quarters in its own date range (42 for 2016-Q2..2026-Q3, 86
for 2005-Q2..2026-Q3, 26 for 2020-Q2..2026-Q3) — a stronger check than "no duplicate
dates", which would pass a series with gaps.

**NBK (19):**
- Prices/inflation pressure: RAW_MATERIALS_PRICE_* and FINISHED_GOODS_PRICE_* (actual +
  expectations, 86 quarters back to 2005-Q2) — cost-push and output-price gauges;
  FINISHED_GOODS_PRICE_EXPECTATIONS is the firm-side counterpart to the household-side
  INFLATION_EXPECTATIONS. IMPORT_PRICE_* (actual + expectations) for imported inflation.
- Activity: CAPACITY_UTILIZATION (weighted-average % of capacity in use — a standard
  output-gap/slack measure), INVENTORIES_* (actual + expectations).
- Credit conditions: LOAN_RATE_ACCEPTABLE_KZT/FX and LOAN_TERM_ACCEPTABLE_KZT/FX — the
  rate and maturity enterprises report as acceptable for borrowing (a willingness
  measure, to be read against the actual LENDING_RATE, not as a market rate).
- Corporate stress: OVERDUE_ACCOUNTS_PAYABLE_SHARE, OVERDUE_ACCOUNTS_RECEIVABLE_SHARE,
  OVERDUE_BANK_LOANS_SHARE (the survey-side counterpart to the banking sector's
  NPL_RATIO), ENTERPRISE_DEBT_BURDEN.
- Trade participation: EXPORTERS_SHARE, IMPORTERS_SHARE.

**Declined (1):** formId=360 "Change in average wage" — every row is labeled
`period='quarter'`, but printing the actual dates showed the series is SEMI-ANNUAL
(Apr/Oct for actual, Jan/Jul for expectations), switching to consecutive quarters only in
2026. Labeling a mid-series frequency change as "quarterly" would mislabel the data, and
there is no single honest frequency for it, so it is left unconnected. Caught by not
trusting the row's own `period` field.

**205/205 confirmed indicators connected end-to-end** (62/62 NBK re-verified live via
`scripts/update_agency.py nbk` in 4m01s; unified dataset confirmed to still carry all 205
across imf/nbk/bns/minfin). `pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — thirty-second scale-up batch: 205 -> 226 indicators (credit, deposits, payments, external debt)
**Discovery method changed.** Instead of reading one form at a time, wrote a structural
probe that fetches a form in full, groups every row by its complete classification
signature, and reports only the groups that form exactly one row per report_date across
the whole history. That turns "read the form and guess which row is the headline" into a
mechanical check, and it surfaced far more usable series per form than manual reading had.

**New shared fetcher `_fetch_nbk_exact_row(form_id, match, ...)`.** `match` pins every
classification field that must be set; a row qualifies only if it matches all of them AND
has no other classification field set, so a row carrying an extra breakdown dimension can
never be mistaken for the headline figure. It then asserts exactly one row per date — which
is itself the structural-change guard: a new upstream breakdown dimension raises
`StructuralChangeError` rather than silently returning one arbitrary sub-row of several.

**Real source defect found and handled honestly.** During verification four of the six
loan series failed while two identical-shaped ones passed. Cause, confirmed by fetching
formId=445 twice and diffing: the NBK API returns the SAME field with DIFFERENT CASING
between otherwise identical requests — `period` came back as both `'month'` and `'Month'`.
Some forms also pad labels (formId=340 reports `type` as `' mln USD'`, leading space). So
exact-string pinning is fragile for reasons that have nothing to do with the data. The
helper now compares values case-insensitively and whitespace-stripped; only presentation
differs, the classification is identical. This was diagnosed by reproducing the difference,
not by loosening the match until it passed.

**NBK (21):**
- Credit by borrower and currency (formId=445, 43 monthly pts from 2022-01):
  LOANS_BUSINESS_KZT/FX, LOANS_INDIVIDUALS_KZT/FX, and the non-bank
  LOANS_MICROFINANCE_INDIVIDUALS/BUSINESS — gives both the household-vs-corporate split and
  the corporate side of credit dollarization.
- Household deposits by currency and type (formId=261, 43 monthly pts from 2023-01):
  HOUSEHOLD_DEPOSITS_{FIXED_TERM,DEMAND,SAVING}_{KZT,FX} — the standard deposit
  dollarization pairs.
- Payment system value (formId=419, 71 monthly pts from 2020-01): PAYMENTS_TOTAL_VALUE,
  CASHLESS_PAYMENTS_VALUE, CASH_WITHDRAWALS_VALUE, PAYMENT_CARDS_VALUE — the KZT-value
  counterpart to the existing NON_CASH_PAYMENTS_SHARE.
- External debt maturity split (formId=340, 47 quarterly pts from 2014-Q4):
  EXTERNAL_DEBT_LONG_TERM/SHORT_TERM (159.2 + 23.6 = 182.8 bn USD, consistent with the
  known level), plus PRIVATE_EXTERNAL_DEBT_INTERCOMPANY (87.2 bn — the dominant component,
  largely oil-sector parent-to-subsidiary financing rather than market borrowing) and
  PRIVATE_EXTERNAL_DEBT_BANKS_OTHER_LT.
- GOLD_BULLION_SALES (formId=476, 36 quarterly pts from 2017-Q3) — retail gold demand.

**226/226 confirmed indicators connected end-to-end** (83/83 NBK re-verified live in
4m20s; unified dataset confirmed to carry all 226 across imf/nbk/bns/minfin).
`pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — thirty-third scale-up batch: 226 -> 237 indicators (remittance & external-debt composition)
Second sweep with the structural probe, over ten more NBK forms.

**NBK (11):**
- Remittance currency composition (formId=411, 58 monthly pts from 2021-09):
  REMITTANCES_{SENT,RECEIVED}_{USD,KZT,RUB} — the currency breakdown behind the existing
  REMITTANCES_SENT/RECEIVED totals. Notable in the current data: tenge-denominated
  outbound transfers (38.1 bn KZT) now exceed USD-denominated ones (20.0 bn).
- External debt by sector and instrument (formId=293, 26 quarterly pts from 2020-Q1):
  EXTERNAL_DEBT_GOV_LOANS_LT, EXTERNAL_DEBT_BANKS_LOANS_LT,
  EXTERNAL_DEBT_BANKS_SECURITIES_LT, EXTERNAL_DEBT_OTHER_SECURITIES_LT — complements last
  batch's maturity split with the who-owes-what-instrument dimension.
- GOV_SECURITIES_SECONDARY_NBK_NOTES (formId=16, 44 monthly pts from 2023-01) — secondary
  market turnover in NBK Notes, a liquidity measure distinct from the outstanding stock.

**Considered and skipped** (documented so the next sweep doesn't re-litigate them):
formId=408 (remittances by transfer system) would largely duplicate the existing
REMITTANCES_SENT/RECEIVED totals and contains unlabeled non-'Total' rows whose meaning is
not stated; formId=22 (UAPF portfolio structure) only exposes per-manager shares, not a
portfolio-wide allocation; formId=32 and 283 are per-company rather than economy-wide;
formId=486 (loan interest rates, 331 dates back to 1997) yielded no clean one-row-per-date
series under the probe and needs its own structural pass rather than a guess.

**237/237 confirmed indicators connected end-to-end** (94/94 NBK re-verified live in
4m23s; unified dataset confirmed to carry all 237). `pytest tests/ -q` — 29/29 passing.

## 2026-08-31 — thirty-fourth batch: unit-label bug FIXED, plus tourism (237 -> 247)

### Corrected a shipped mislabeling: six BNS series were declared "million KZT" but hold KZT
Found while checking units before adding new BNS indicators, not by chance. GFCF's stored
value is 3.92e13; read as "million KZT" that implies 3.9e19 KZT, which is impossible
(Kazakhstan's GDP is ~1.5e14 KZT). Read as plain KZT it is 39.2 trillion — the right order
of magnitude for Kazakhstan's gross fixed capital formation.

The decisive evidence was internal to the repo: BNS indicators added later already use
`unit: "KZT"` and sit at the SAME magnitude — GDP_INCOME_METHOD 159.6 trillion labeled
"KZT" next to HOUSEHOLD_CONSUMPTION 88.2 trillion labeled "million KZT". Same scale, two
different labels; the later convention is the correct one, because Taldau publishes these
in KZT.

Corrected to `unit: "KZT"` (values untouched, since the values were never wrong — only the
label was): **GDP_NOMINAL, INVESTMENT, GFCF, NET_EXPORTS, HOUSEHOLD_CONSUMPTION,
COMPENSATION_EMPLOYEES**. Anyone who had compared BNS GDP_NOMINAL against NBK M3 using the
declared units would have been off by a factor of 1,000,000. Re-ran the BNS pipeline so the
fix propagated into `metadata/` and the unified dataset — verified in
`data/unified/macro_long.csv` that all six now carry `unit=KZT`, matching GDP_INCOME_METHOD.

### Automated Taldau (BNS) discovery
Built the BNS counterpart to the NBK structural probe: search Taldau's own API
(POST `/ru/Search/getSearchPageGridData`) for candidate indexIds, then trial-fetch each with
the project's default national params to see which resolve. Note the search endpoint returns
HTTP 500 for a bare `keyword` body — it needs `page`/`start`/`limit` too, which is why
earlier sessions found "no generic search API". Indexes returning HTTP 500 on the trial
fetch are reported separately: those are multi-dictionary indexes needing real params
captured from a live page, NOT missing data.

### BNS (10) — first tourism indicators, from BNS's Tourism Satellite Account
TOURISM_VALUE_ADDED (1.42 trillion KZT) and TOURISM_GDP_SHARE (1% of GDP);
TOURISM_EMPLOYMENT (613,802 persons) and TOURISM_EMPLOYMENT_SHARE (6.7% of all employed);
TOURISM_INBOUND_CONSUMPTION (1.32 trillion KZT, the tourism-export side) and
TOURISM_OUTBOUND_CONSUMPTION (1.90 trillion KZT, the import side — Kazakhstan is a net
outbound-tourism spender); and the trip/night counts TOURISM_INBOUND_TRIPS,
TOURISM_DOMESTIC_TRIPS, TOURISM_OUTBOUND_TRIPS, TOURISM_INBOUND_NIGHTS (published only from
2020, so these are deliberately short series).

Several tourism parent aggregates were **skipped as implausible**: Taldau reports code
115301 "Промежуточное потребление в сфере туризма" as 79.2 trillion KZT while its own
sub-item is 3.36 trillion, and 115701 as 33.0 trillion against a 1.65 trillion sub-item.
Those parents cannot both be right and are not internally consistent, so they were left
unconnected rather than published with a guess about which reading is intended.

**247/247 confirmed indicators connected end-to-end** (68/68 BNS re-verified live in 53s).
`pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — thirty-fifth batch: life expectancy (247 -> 248), plus a full four-agency run
Ran `update_all.py` across all four agencies for the first time since the per-agency
verification shortcut was introduced: **247/247 ok, exit code 0**. That confirms the
shortcut had not been hiding anything — BNS, NBK, Minfin and IMF all still work together,
and the corrected KZT unit labels propagated correctly.

**BNS (1): LIFE_EXPECTANCY** (Taldau indexId 703906, code 614101), 25 annual points
2000-2024. This is a multi-dictionary index (region 67, locality type 64, sex 576) that
returns HTTP 500 under the default params, so its real params were captured from the live
page's own ExtJS store and then re-verified with a plain stateless request.

**Unit caveat, verified rather than assumed.** The source returns this series under
`measure_id=154`, and those values are MONTHS, not years — 905.28 for 2024, not 75.4.
Confirmation is independent of any assumption: dividing by 12 reproduces Kazakhstan's
published life expectancy across the entire series *including the COVID dip* — 65.45
(2000), 72.41 (2016), 71.37 (2020), 75.44 (2024). A wrong scale factor would not reproduce
that shape. The values are stored exactly as the source returns them, in months, with the
unit label stating so and the note giving the /12 conversion; they are deliberately NOT
silently divided, since the division is our inference and the months figure is the
source's actual output.

**Note for the next BNS sweep:** most remaining BNS gaps (fertility, birth/death rates,
ICT household access, R&D, crime, environment) are multi-dictionary indexes that return
HTTP 500 on the default params. They are not missing data — each needs one live-page param
capture, exactly as done here. The Taldau probe already lists them separately from genuine
misses, so the work is enumerated rather than open-ended.

**248/248 confirmed indicators connected end-to-end.** `pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — thirty-sixth batch: FX market and non-bank financial sector (248 -> 258)
Started a systematic sweep of every NBK form not yet used. Enumerated them by diffing the
API's own category tree (239 forms) against the form ids referenced in
`scripts/fetchers/nbk.py` (42 in use), leaving 197 to probe — so remaining coverage is now
an enumerated list rather than guesswork.

**NBK (10):**
- OTC foreign exchange market (formId=41, 44 monthly pts from 2023-01):
  EXCHANGE_RATE_EUR_OTC, EXCHANGE_RATE_RUB_OTC, EXCHANGE_RATE_USD_OTC and the matching
  turnover series FX_OTC_VOLUME_{USD,EUR,RUB}. This fills a real gap — until now the only
  exchange rate in the dataset was the official USD/KZT rate, with no EUR or RUB at all.
  These are market bid rates, a different concept from the official rate, and are labeled
  as such so they are not mistaken for it.
- Other financial corporations (formId=26, 15 quarterly pts from 2023-01):
  OFC_NET_FOREIGN_ASSETS, OFC_CLAIMS_ON_NONRESIDENTS, OFC_LIABILITIES_TO_NONRESIDENTS,
  OFC_CLAIMS_ON_BANKING_SYSTEM — the non-bank financial sector (pension fund, insurers,
  brokers). Internal cross-check passed exactly: claims 12,029,184 − liabilities 3,308,881
  = net 8,720,303 million KZT.

**Self-inflicted failure worth recording.** The first verification run of this batch failed
with 69 errors — a `ConnectionResetError` followed by cascading DNS `NameResolutionError`s.
Cause was mine, not the source's: a 6-worker form probe was left running in the background
against the same host while the pipeline fetched. Nothing was corrupted, and the pipeline
behaved exactly as designed — it errored loudly and **refused to rebuild the unified
dataset**, rather than writing a partial one. Re-ran with nothing else touching the API:
104/104 ok. Lesson for future sweeps: never run the probe concurrently with a pipeline run.

**258/258 confirmed indicators connected end-to-end** (104/104 NBK re-verified live in
6m14s). `pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — thirty-seventh batch: full external-debt decomposition (258 -> 273)
**Selection heuristic that worked.** The probe's second sweep flagged 47 forms with clean
series, but most are per-country / per-region / per-activity breakdowns that would add
hundreds of granular series. Sorting instead by *how few* clean series a form has turned
out to identify the headline forms precisely: formIds 348/349/350/351 have only 5-8 each,
which is the signature of a top-level breakdown rather than a long tail.

**NBK (15)** — Kazakhstan's gross external debt, now decomposed three independent ways:
- By resident sector (formId=349): EXTERNAL_DEBT_GENERAL_GOVERNMENT, _CENTRAL_BANK,
  _BANKS, _OTHER_SECTORS, plus EXTERNAL_DEBT_EX_INTERCOMPANY — the market-borrowing
  measure, which matters here because intercompany lending dominates the headline figure
  (largely oil-sector parent-to-subsidiary financing rather than real market debt).
- By government participation (formId=350): EXTERNAL_DEBT_PUBLIC_SECTOR,
  _PRIVATE_SECTOR, _GOV_GUARANTEED.
- By financial instrument (formId=351): EXTERNAL_DEBT_LOANS, _DEBT_SECURITIES,
  _TRADE_CREDITS, _CURRENCY_DEPOSITS, _SDR, _OTHER_LIABILITIES.
- Rollover risk (formId=348): EXTERNAL_DEBT_DUE_WITHIN_YEAR — debt due within a year on a
  *remaining*-maturity basis (43.0 bn USD), deliberately distinct from the existing
  EXTERNAL_DEBT_SHORT_TERM, which is on an *original*-maturity basis (23.6 bn USD).

All 49 quarterly points each, 2014-Q2 to 2026-Q2.

**The total row was deliberately not re-added.** It is already held as EXTERNAL_DEBT, and
was checked to be identical (182,778.238991 mln USD at 2026-04-01) rather than assumed to
be.

**Three independent arithmetic cross-checks, all exact to the cent** — computed from the
actually-fetched series, not from the source's presentation:
- sector split: 16,541.49 + 2,381.79 + 19,152.14 + 57,324.44 = 95,399.86 = EX_INTERCOMPANY
- public + private = 182,778.24 = EXTERNAL_DEBT
- six instrument categories = 182,778.24 = EXTERNAL_DEBT

Each difference came out to 0.0000, which is strong evidence the right rows were matched.

**273/273 confirmed indicators connected end-to-end** (119/119 NBK re-verified live in
6m20s). `pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — thirty-eighth batch: external buffers and the financial account (273 -> 280)
Final probe sweep over the last 87 unused NBK forms, completing the enumeration of all 239
forms in the API's category tree.

**A label-alignment check that changed the outcome.** Two sibling forms looked equally
attractive — 484 (current account, comparative) and 485 (financial account, comparative),
both 85 quarterly points back to 2005. Before using either, their `code` labels were tested
against values:
- **485 PASSED** — two independent exact matches against already-shipped indicators: its
  "Reserve assets in months of import" equals RESERVES_IMPORT_COVER to the digit
  (9.752253), and its "Reserve assets, end of period" equals formId=469's reserve level
  exactly (66,786.22 mln USD).
- **484 FAILED** — its row labelled "Import of goods and services" carries 32.64 while the
  row labelled "in % of GDP1" for the same Debit/Goods-and-services cell carries 18,511.96.
  The percent and USD-million figures are swapped relative to their labels. Using it would
  mean guessing which label belongs to which value, so it was declined and documented.

That 485 passed the same test 484 failed is what makes this a source defect in 484 rather
than a misreading of the API.

**NBK (7), all 85 quarterly points from 2005-Q2:**
- RESERVES_AND_NATIONAL_FUND (128.6 bn USD) — NBK reserve assets plus National Fund foreign
  assets, Kazakhstan's total external buffer. Deliberately distinct from the existing
  monthly FX_RESERVES (NBK only) and NATIONAL_FUND_ASSETS (fund only); the levels of those
  two were NOT re-added from this form, only the combined figure and the ratios.
- RESERVES_AND_NF_IMPORT_COVER (18.8 months) — broader than RESERVES_IMPORT_COVER (9.8
  months), which counts NBK reserves only.
- RESERVES_AND_NF_GDP_SHARE, NATIONAL_FUND_GDP_SHARE, RESERVE_ASSETS_GDP_SHARE.
- FINANCIAL_ACCOUNT_BALANCE — the direct counterpart to CURRENT_ACCOUNT_BALANCE, which the
  dataset had been missing.
- BOP_OVERALL_BALANCE_GDP_SHARE.

**A generator guard that caught a real ambiguity.** The fetchers' match dicts were pulled
programmatically out of the probe results (rather than retyped) and asserted to reproduce
the exact values seen. That assertion fired: selecting on investment type "National Fund"
by substring also matched "Reserve assets and National Fund", so two different series
qualified. Fixed by requiring an exact field match — the wrong series would otherwise have
been silently published under the National Fund name.

**280/280 confirmed indicators connected end-to-end** (126/126 NBK re-verified live in
6m32s). `pytest tests/ -q` — 29/29 passing.

### NBK form coverage closed out (scope decision, 2026-09-01)
The NBK sweep is finished and the remaining surface is now *enumerated*, not unknown. Of
the 239 forms in the API's category tree, **49 are connected**; all **197** others were
probed. 106 of those do hold clean series, but every one is a per-country /
per-region / per-activity / per-company breakdown — formId=436 (IIP by countries) alone
yields 2,064 clean series, 442 yields 1,380, 493 yields 1,343, 355 yields 936. The
headline aggregate behind each was already taken from the corresponding top-level form, so
connecting them would add thousands of granular series without adding an economic concept
the dataset lacks. **Reviewed and decided out of scope** — recorded in `config/sources.yaml`
under `NBK_FORM_COVERAGE` so a later session does not re-run the sweep to rediscover it.
The decision is reversible: re-running the probe reproduces the list if a country or region
cut is ever wanted.

Heuristic worth carrying forward: **forms with FEW clean series (5-8) are the top-level
breakdowns; forms with hundreds are the granular tails.** That single ordering is what
found the external-debt decomposition and the balance-of-payments comparative forms.

## 2026-09-01 — reliability fix and two corrections found while verifying
No new indicators in this entry; it records three things found by checking rather than by
adding.

### 1. imf.org transport flakiness — retry added (transport errors only)
The full four-agency run at 280 indicators came back 279 ok / 1 error: IMF_POPULATION died
on `ConnectionResetError 10054`. Re-running IMF alone then failed on a *different* pair
(IMF_INVESTMENT_RATIO, IMF_GOV_NET_DEBT_RATIO) — a moving target, which is the signature of
flaky transport rather than a problem with any one dataset.

`imf._download` now retries up to 3 times with linear backoff, and **only** on
`ConnectionError`/`Timeout`. HTTP status errors are deliberately NOT retried: a 404 or 500
can mean the dataset moved or changed shape, and the MASTER TASK rules require that to fail
loudly rather than be smoothed over by repetition. Retries print to stderr so a flaky
source stays visible instead of silently passing. Verified: the next IMF run came back
31/31 ok with exactly one retry message in the output — the reset happened and was
recovered, rather than the problem simply not recurring.

### 2. The pipeline's fail-loudly behaviour confirmed working
Worth recording because it is the project's central safety property: on the run with the
IMF error, `update_all.py` correctly refused to publish — `reports/update_report_2026-09-01.md`
shows `Unified dataset updated: False`. The failed indicator did not reach the unified
dataset, and no partial rebuild happened.

### 3. A flaw in how these runs were being verified
Runs had been checked with `python scripts/update_all.py 2>&1 | tail -N`. **That reports
`tail`'s exit code, not the pipeline's** — so a non-zero exit from the pipeline would have
been read as success. It did not cause a wrong conclusion here (the per-indicator run log
and the report were also inspected, and they told the true story), but the habit was
unsound. Verification should read the run log / report, or capture the exit status without
a pipe, as done from here on.

### 4. Category inconsistency corrected
LIFE_EXPECTANCY had been added with `category: demography` while the seven existing
population/health indicators use `category: demographic`. Corrected to `demographic`; the
field is not consumed by the unified builder or metadata, so this is a catalogue-consistency
fix only.

**Still 280/280 indicators, all four agencies verified live.** `pytest tests/ -q` — 29/29.

## 2026-09-01 — thirty-ninth batch: the Taldau browser dependency is GONE (280 -> 287)
The long-standing BNS blocker is solved. Multi-dictionary Taldau indexes — fertility,
mortality, ICT, R&D and the rest — no longer need a live browser session to obtain their
parameters. **Two plain HTTP calls now do it**, which turns BNS from roughly two browser
round-trips per indicator into the same batch workflow used for NBK.

### The method
1. `GET /ru/NewIndex/GetIndex/<INDEX_ID>?keyword=` and scrape the server-rendered JS literal
   for `options.measure.id` — that is `p_measure_id`. It must be `options.measure`, **not**
   `preferredMeasure`, which lists alternative display units and would give a wrong measure.
2. `POST /ru/NewIndex/GetSegmentList` with `node=<ID>&indexId=<ID>&periodId=<P>&keyword=`
   returns the valid dictionary combinations. Element `[0]` is the site's own default (its
   `indexShortController.fOnSectionStoreLoad` does `var selRec = rec[0];`); `p_dicIds` is
   that element's `dicId` split on `+`, and `p_terms` is its `termIds` verbatim.

No cookies, session or CSRF token are involved.

### It was verified before being used, not taken on trust
The method came out of a multi-agent investigation whose independent verification phase
never ran (the agents hit a usage limit), so it arrived as **one agent's unverified claim**.
It was therefore re-tested here from scratch against three parameter sets captured by
browser in *earlier* sessions — independent ground truth the investigation never saw:
LIFE_EXPECTANCY/703906 (measure 154, dicIds 67,64,576), RETAIL_TRADE/702038 (measure 1,
dicIds 67,59,676, 3 segments) and CONSTRUCTION/701885 (dicIds 68,60,71,2987, 6 segments).
All three reproduced exactly, and RETAIL_TRADE's fetched value matched the already-shipped
series (27.7 trillion KZT).

### The trap in this method, and a bug in my own check for it
Segment `[0]` is only the *default* selection — it is **not** guaranteed to be a total. For
indexId 703694 (households with ICT) it resolves to the device type "Телевизор"; for 702755
(enterprises with innovations) to "Подвергавшиеся усовершенствованию + Дополнительные
услуги". Publishing either under the index's general name would be plainly wrong.

The prober therefore flags whether every term is a total — and that check was itself wrong
at first: `termNames` are separated by `' + '`, not by commas, so splitting on commas made
the whole multi-term string count as a total merely because it contained "РЕСПУБЛИКА". Fixed
to split on `+`, after which 702755 and the age-specific fertility index 703842 (15-19 лет)
were correctly reclassified as slices and excluded.

### BNS (7)
- **CRUDE_BIRTH_RATE** (16.43 per 1000, 24 pts from 2001), **CRUDE_DEATH_RATE** (6.61),
  **TOTAL_FERTILITY_RATE** (2.57 children), **INFANT_MORTALITY_RATE** (5.85 per 1000 live
  births), **UNDER5_MORTALITY_RATE** (8.10), **STILLBIRTH_RATE** (5.58).
- **INNOVATION_EXPENDITURE** (1.59 trillion KZT, published only from 2022).

**Independent arithmetic cross-check.** The published rates were checked against series
already in the dataset: `BIRTHS_TOTAL / POPULATION_BNS × 1000` reproduces the published
CRUDE_BIRTH_RATE to two decimals for every year 2021-2025, and the same holds for deaths
and CRUDE_DEATH_RATE. The 2021 death rate of 9.61 against a normal ~6.6 is the COVID spike,
which is the right shape for that year.

**287/287 confirmed indicators connected end-to-end** (76/76 BNS re-verified live).
`pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — fortieth batch: ICT, e-commerce and health capacity (287 -> 297)
First batch built entirely on the new GetSegmentList method — no browser involved at any
point, and the whole batch was discovered, verified and wired in one pass.

**BNS (10):**
- ICT in organisations, with unusually long histories: ORGANIZATIONS_USING_COMPUTERS (20 pts
  from 2005), COMPUTERS_IN_ORGANIZATIONS and COMPUTERS_INTERNET_CONNECTED (21 pts from
  2004 — read together they give a connectivity ratio, 90% in 2024), WORKERS_USING_COMPUTERS
  and WORKERS_USING_INTERNET (19 pts from 2006).
- E-commerce: ECOMMERCE_RETAIL_ORDERS (22.7 million orders) and ECOMMERCE_SERVICES_VALUE
  (451.8 bn KZT), both published only from 2022.
- Health capacity: HOSPITAL_BEDS (104,989), HOSPITAL_BEDS_PER_10K (53.08) and
  DOCTORS_PER_10K (40.57).

Every one was confirmed to be an all-totals slice (`term_names` = "РЕСПУБЛИКА КАЗАХСТАН +
Всего [+ Всего...]") before being connected, per the segment-0 caveat.

**A duplicate avoided by checking rather than assuming.** The doctor-headcount index 704315
turned out to be exactly the already-connected DOCTORS_TOTAL (83,379 in 2024, identical), so
only the density measure was added from that family.

**A cross-check that did NOT come out exact — and why that is fine.** Computing
`DOCTORS_TOTAL / POPULATION_BNS × 10000` gives 40.85 for 2023 against the published 40.57 —
a consistent +0.66% across every year tested. This was investigated rather than waved
through or reported as a match. POPULATION_BNS is the *average annual* population, while the
doctor headcount is measured *at end of year*; dividing an end-of-year numerator by an
end-of-year population (larger than the average by roughly half the ~1.3% annual growth)
reproduces exactly that ~0.65% gap. So the two series are each internally consistent, but
DOCTORS_PER_10K is **not** reproducible from the other two, and is published as the source
gives it rather than recomputed.

**297/297 confirmed indicators connected end-to-end** (86/86 BNS re-verified live).
`pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — forty-first batch: SME sector, housing investment, ICT workforce (297 -> 305)
**BNS (8):**
- The SME block, 20 annual points each from 2005: SME_GDP_SHARE (38.9% of GDP in 2024),
  SMALL_BUSINESS_GDP_SHARE (32.2), MEDIUM_BUSINESS_GDP_SHARE (6.7),
  SMALL_BUSINESS_VALUE_ADDED (43.9 trillion KZT) and MEDIUM_BUSINESS_VALUE_ADDED (9.2
  trillion). This closes a real gap — the dataset had no measure of the private
  small-business economy at all.
- HOUSING_INVESTMENT (3.85 trillion KZT, 13 pts from 2013) — the residential component
  behind the broader INVESTMENT series.
- ICT_SPECIALISTS (43,413 people) and GRADUATES_HIRED (44,644, 25 pts from 2001).

**Two independent cross-checks, both passed:**
1. Internal to the source: SMALL + MEDIUM GDP shares equal the published SME share with
   **0.00 difference** for every year 2021-2024 (32.2 + 6.7 = 38.9).
2. Against a *different* BNS series already in the dataset: SME value added divided by
   GDP_INCOME_METHOD reproduces the published SME share to within 0.12 percentage points
   across 2020-2024, and exactly for 2020 and 2024. That is a real check — it uses the
   income-method GDP series, which has nothing to do with how these SME figures were
   fetched, and it simultaneously confirms the KZT scale of both.

**Deliberately not connected, recorded in sources.yaml under BNS_ENVIRONMENT_AND_CRIME:**
- *Air emissions* — Taldau 705098 stops at 2021 and reports 1.04 million tonnes, while the
  already-connected EMISSIONS series is broader (2.28 million tonnes) and runs to 2025.
  Connecting the candidate would add a series that looks like the existing one but
  contradicts it. Same for the emission-source counts, which also end in 2021.
- *Crime* — all 22 candidates return an **empty** GetSegmentList at periodId=7, so no
  annual national parameters could be resolved. Recorded as unresolved, **not** as "no data
  exists": these are likely published on a different periodicity.
- *Water* — no genuine candidates. Taldau's search matches substrings, and "вода" only hit
  "восстановления" inside unrelated education indicators.
- *Education* — headline schooling metrics (enrolment, student numbers) were not located;
  what surfaced was mostly discontinued or narrow. The two usable ones are connected above.

**305/305 confirmed indicators connected end-to-end** (94/94 BNS re-verified live).
`pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — forty-second batch: government debt structure (305 -> 310)
Applied the NBK enumeration approach to Minfin: downloaded the latest Statistical Bulletin
and listed **all 49 sheets**, diffing them against the sheets this module already mines.
Result: 20 mined, 29 not — and Minfin's remaining surface is now an enumerated list rather
than an open question.

**A sheet with a layout unlike any other used here.** "табл 22 кв" is a WIDE point-in-time
series: one column PAIR per reporting date (млн тенге, then млн долл. США), 22 dates from
2020-01-01 to 2026-07-01 — not the year-to-date-column-per-bulletin-edition shape the other
sheets use. A new parser, `_fetch_debt_structure_row`, handles it.

**Row codes in this sheet are not unique**, which is the real hazard: "1" and "2" appear
under section I (government / National Bank debt) *and again* under sections II and III as
their internal/external split. Matching on the code alone would silently return the wrong
row. Every lookup is therefore anchored to its section ("I.", "II.", "III.") **and**
verified against an expected Russian label before any value is read; a re-ordering upstream
raises `StructuralChangeError` instead of quietly producing wrong numbers.

**Minfin (5):** STATE_DEBT_TOTAL (38.50 trillion KZT), STATE_GUARANTEED_DEBT (2.41
trillion), LOCAL_GOV_DEBT (2.77 trillion), GOV_DEBT_EUROBONDS (4.81 trillion) and
GOV_DEBT_EXTERNAL_USD (17,192 million USD).

**Three cross-checks, all exact:**
- I + II + III = 38,495,061.56 + 2,414,476.28 + 6,000 = **40,915,537.84**, which equals the
  already-connected GOV_DEBT to the cent — confirming these are components of it, not a
  competing measure.
- Section I is *not* simply 1+2+3. The sheet's own footnote says it excludes mutual claims,
  and subtracting row 3.1 (local-government debt owed to the Government, 1,101,375.43)
  reproduces I exactly. The discrepancy was chased down rather than ignored.
- The USD column checks against the sheet's own stated rate: 8,352,366.46 / 485.82 =
  17,192.4 versus the published 17,192.31.

**A duplicate caught before it shipped — and a subtler danger with it.** The first pass also
generated GOV_DEBT_DOMESTIC and GOV_DEBT_EXTERNAL, which the duplicate-ID check rejected:
both already exist, sourced elsewhere, with *identical* values. Worse, the generated
functions were named `fetch_gov_debt_domestic`/`fetch_gov_debt_external` — the same names as
the existing ones, so appending them **shadowed** the originals in the module. The values
happened to match, so nothing would have looked wrong. The whole batch was reverted with
`git restore` and regenerated with those two dropped, rather than patched in place.

**Declined and recorded** (in `sources.yaml`, `MINFIN_BULLETIN_SHEET_COVERAGE`):
- 20 of the 29 unmined sheets are `табл 12.1`–`табл 12.20`, per-region budget execution —
  the granular class already ruled out of scope for NBK.
- `табл 19 кв` (dividends on state shareholdings): the execution figure is stored as the
  **string** `'75945,7**'` with a footnote marker, and its own sub-item (78,612.9) *exceeds*
  the total it belongs to, which the sheet attributes to returned mis-transfers. Publishing
  it would mean picking an interpretation the source itself flags as irregular.
- `табл 23` (primary placement of government securities): per-auction with multi-level
  maturity headers; a monthly placement total would have to be summed across columns by us.
- `табл 5`, `9`, `15`: per-agency departmental granularity.
- `табл 12`, `20 кв`, `21 кв` remain genuinely unexplored candidates.

**310/310 confirmed indicators connected end-to-end** (59/59 Minfin re-verified live).
`pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — forty-third batch: local budgets (310 -> 316)
Closed a real structural gap. The dataset covered Kazakhstan's **republican** budget in
considerable detail but had no measure of the **local** budgets at all — which is where most
education and housing/utilities spending actually happens.

**Minfin (6)**, from Statistical Bulletin sheet "табл 12" (Исполнение местных бюджетов):
LOCAL_BUDGET_REVENUE (17.04 trillion KZT in 2025), LOCAL_BUDGET_EXPENDITURE (16.74),
LOCAL_BUDGET_TAX_REVENUE (8.73), LOCAL_BUDGET_TRANSFERS (7.72),
LOCAL_EDUCATION_EXPENDITURE (6.31) and LOCAL_HOUSING_UTILITIES_EXPENDITURE (2.69).

What these immediately show: transfers from the centre fund **45.3%** of local revenue
against 51.2% from local taxes, and education alone is **37.7%** of all local spending.

**No new parser needed** — `_fetch_bulletin_annual_row` was reused unchanged, and its
existing default behaviour turned out to be exactly right here for two separate reasons that
were *checked live rather than assumed*:
- The sheet's current-period column is headed "2026 ж. қантар-маусым есеп", which the default
  regex skips because 'есеп' is not immediately after the year.
- 2025's merged header sits over the ANNUAL sub-column, so the annual figure (17,039,798.7)
  is picked rather than the January-June one (8,223,337.6) sitting beside it.

**A row-matching trap avoided.** A plain substring match for "Налоговые поступления" also
matches "**Не**налоговые поступления" one row below if case is disregarded, and matching
"Образование" alone would collide with other rows. The matchers therefore support an
exclusion term and use numbered prefixes ("4. Образование"), and the tax row was verified to
return 8,725,097.5 rather than the non-tax 425,962.4.

**Verified identity (2025):** tax 8,725,097.5 + non-tax 425,962.4 + capital sales 172,470.9
+ special 0 + transfers 7,716,267.9 = **17,039,798.7**, exactly the sheet's own "I. ДОХОДЫ".

Only 3 annual points (2023-2025) exist in this sheet — short, and stated as such rather than
padded.

**316/316 confirmed indicators connected end-to-end** (65/65 Minfin re-verified live).
`pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — forty-fourth batch: budget financing flows (316 -> 322)
The last two substantive unmined sheets — "табл 20 кв" (financing by counterparty sector)
and "табл 21 кв" (by financial instrument). With these, the Minfin bulletin enumeration is
worked through.

**Minfin (6), 14 quarterly points each, 2023-Q1 to 2026-Q2:** BUDGET_FINANCING_TOTAL,
_DOMESTIC, _EXTERNAL, _LONG_TERM_BONDS, _BANKS (who actually funds the deficit) and
_INTL_ORGANIZATIONS.

### The reading that would have been wrong
These sheets mix annual columns (2018-2022) with quarterly ones (2023 onward), and the
quarterly magnitudes *look* like the annual ones — which invites reading Q4 as the year
total and the quarters as year-to-date cumulative. **That reading is wrong.** The columns are
PER-QUARTER flows.

This was settled against an independent series rather than by inspection: summing the four
quarters of each year reproduces the already-connected STATE_BUDGET_DEFICIT **to the cent**
— 2023: 2,811,100.59, 2024: 3,586,041.85, 2025: 4,383,871.07, each matching the published
deficit exactly (|sum + deficit| = 0.00). Financing covers the deficit, three years running.
Had the cumulative reading been used, every published value from 2023 on would have been
wrong, and nothing about the numbers themselves would have looked odd.

A second check also passed exactly: domestic + external = total, 0.00 difference in every
quarter.

### Two structural hazards handled
- **Two side-by-side column groups.** Columns 1-19 are the STATE budget; columns 20-38
  repeat the identical period layout for the REPUBLICAN budget. Reading a column index
  without establishing its group would silently mix two different budgets. The boundary is
  located from the header row, never hardcoded, and only the state-budget group is published.
- **A sheet name with a trailing space** — `'табл 21 кв '` — which is what made an earlier
  lookup fail with a KeyError. Sheets are now matched on a stripped prefix.

The 2018-2022 annual columns are deliberately **not** spliced onto the quarterly series:
different frequency, and combining them would misrepresent both.

**322/322 confirmed indicators connected end-to-end** (71/71 Minfin re-verified live).
`pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — exchange rate repaired: 14 points -> 1369
First item from the sector coverage audit. No new indicator: this fixes the one the dataset
already had and could not use. **EXCHANGE_RATE held only 2026-08-19..2026-09-01** — fourteen
days of the most-used macro series in the country — because the fetcher re-pulled a fixed
14-day window every run and discarded everything older.

Now **1369 daily points, 2021-05-10 to 2026-09-01**, range 414.67-549.15. The unified dataset
grew from 10,869 to 12,225 observations on this one repair.

### Three things established live before rewriting
1. **No range interface.** `tdate` alongside `fdate` is silently ignored — the response still
   covers the single `fdate`. `rates_all.xml` is only today's snapshot across 48 currencies.
   One request per date is the only route, so the backfill was ~1,360 requests.
2. **The window is limited and rolling.** 2020, 2015, 2010, 2005 and 2000 all answer
   "информации нет"; 2022-2026 answer normally; the boundary sits in early May 2021. Because
   it rolls forward, history reachable today stops being reachable later — so the fetcher now
   **accumulates**: it reads what is already processed, requests only missing dates plus the
   last two weeks, and merges. Steady-state cost is ~85 requests per run, not 1,360.
3. **The source substitutes a wrong value at the window edge.** This is the part worth
   remembering.

### The trap: a wrong value that looked completely valid
07.05.2021 is a Kazakhstan public holiday. Instead of the "информации нет" it returns for
dates *outside* the window, the endpoint returned **464.77 — the latest rate available at
request time** — while both neighbouring days were 426.99. An 8% one-day round trip that
never happened.

Nothing inside that response looked wrong. It was self-consistent, carrying `change=+37.78`,
which reconstructs 426.99 exactly. It was caught only by comparing the value against its
neighbours after the fact.

Handled two ways: the series starts 2021-05-10, past the edge; and `_assert_no_isolated_spike`
raises on any point that moves >5% from the previous day and >5% back on the next. That check
was **validated against a real event before being trusted** — the Feb-Mar 2022 devaluation ran
428 → 503 over two weeks, a sustained move, and the check stays silent through it, while
firing on nothing across the whole 1367-point backfill. Scanning the backfill also confirmed
the substitution is not systemic: 24 business days inside the window return an honest refusal.

### A self-inflicted break, recorded because it was nearly invisible
The first attempt spliced the new function in by replacing everything from `def
fetch_exchange_rate_usd(` to the next `def` — which also deleted the module-level constants
sitting between them (`MONETARY_AGGREGATES_URL`, `ROW_CODE_M2`, `ROW_CODE_M3`). **122 of 126
NBK indicators then failed** with `name 'MONETARY_AGGREGATES_URL' is not defined`. The
pipeline caught it correctly and refused to rebuild the unified dataset, so nothing wrong was
published. Restored with `git restore` and re-applied by finding the function's true end —
the first following line at column 0 — rather than the next `def`.

**322/322 indicators, 126/126 NBK re-verified live.** `pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — rolling windows stopped leaking; annual inflation found (322 -> 324)
Second item from the coverage audit. The exchange rate was not the only series bleeding
history: **three NBK endpoints serve only a recent window and silently drop what falls out
of it.** Established live rather than assumed:

| endpoint | window | parameters |
|---|---|---|
| `get_rates.cfm` | opens early May 2021 | no range interface at all |
| `/api/v1/data/base-rate` | fixed 15 most recent decisions | ignores `limit`, `size`, `count`, `pageSize`, `page`, `fromDate`, `startDate`, `dateFrom`, `all`, `years` — all ten tried, all return exactly 15 rows |
| `/api/v1/data/indicators` | rolling ~6 months | accepts `from`/`to`, ignores `fromDate`/`toDate`; even so, 2010-2015, 2020-2022 and 2024-2025 all return zero rows |

A fetcher that returns only the current window therefore loses data on every run. BASE_RATE
and TONIA now accumulate through a shared `_merge_accumulated` helper, the same fix applied
to EXCHANGE_RATE. Nothing is recovered retroactively — the point is that nothing more is lost.

### Two new indicators, from an endpoint already in use
The indicators widget behind NBK's homepage carries **four** fields, not just the `tonia` one
the project was reading: `baseRate`, `tonia`, `annualInflation`, `inflationTarget`.

**ANNUAL_INFLATION** closes a gap the audit had marked critical: the existing CPI series holds
only month-on-month percent change, so a year-on-year rate could not be read off it at all.
Now 7 points, 12.2% (Feb 2026) declining to 10.2% (Aug 2026), against **INFLATION_TARGET** of
5.0%.

Both are stored **event-dated, not daily**. The source stamps a value on every calendar day,
but annual inflation only steps when a CPI reading is released — across the 186-day window it
took 7 distinct values, changing on 2026-03-03, 04-02, 05-05, 06-02, 07-02 and 08-04. Storing
it daily would bury six real releases under 186 repeated rows. Dates are the day the figure
**appeared**, not the month it refers to: that mapping was not verified, so it is not asserted.

### A judgement call reversed after checking the output
BASE_RATE was first given the same repeat-collapsing as annual inflation, and the series
dropped from 15 points to 6. That is wrong: this endpoint returns one row per **MPC decision**,
and a decision to hold the rate is itself an event. Collapsing silently discarded every hold.
Repeat-collapsing is right for a figure carried between releases and wrong for a record of
decisions — the two look identical in the data and are not. Reverted; 15 decisions retained.

**324/324 indicators, 128/128 NBK re-verified live.** `pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — yield curve: investigated across three sources, not connected
Third item from the audit's monetary block, and the first one that does **not** end in a new
series. Recording it as a negative result with the evidence, so the search is not repeated.

- **NBK Open Data** — all three forms of the Securities category checked in full: formId=17
  (primary auctions), 16 (secondary market), 430 (outstanding stock). Every row in 17 and 16
  carries `type='Transactions volume (mln. tenge)'` and nothing else; 430 carries only
  `'mln. of KZT, end of period'`. **There are no yield fields anywhere in NBK's securities
  data** — volumes and stocks only.
- **Minfin bulletin, sheet "табл 23"** — yields *do* exist here. Header column 20 is "ставки
  вознаграждения (интереса), %", with cut-off rates by instrument and maturity (MEOKAM-60,
  MEUKAM-96/156/180, METISKAM-48/84), stored as decimals despite the percent header (0.1502 =
  15.02%, plausible against a 16.75% base rate). Two problems: the sheet is per-auction
  **within one month**, so a series means stitching 13 vintages for ~13 months; and a single
  month can hold two auctions of the same maturity on the same date with different cut-offs —
  23.06.2026 has two MEUKAM-96 results, 14.29% and 15.76%. A date-keyed series cannot hold
  both, and every tie-break is either arbitrary or an aggregate the source does not publish.
- **KASE** — the natural home for yields and for the missing stock index. The site responds
  (`/ru/gsecs/` is ~5 MB) but exposes no JSON surface: `/api/` 404s, `robots.txt` 404s, and the
  page contains **zero** paths matching `api|json|data|ajax|export`. Figures are server-rendered
  HTML, so this route means table scraping — a new agency, a new fetcher, and a parser bound to
  page markup.

**Not connected because publishing it would require inventing a tie-break rule, not because
the data is missing.** The per-auction yields are real and could ship as an event-dated series
(one point per auction, no aggregation) once a rule for same-date same-maturity collisions is
decided — that is a call for the data owner, not one to make silently.

**Still 324 indicators.** `pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — the oil block: partly closed, and the gap named precisely (324 -> 329)
Fourth item from the audit, and the one it called the largest: Kazakhstan is an oil exporter
and the dataset contained **nothing about oil** — no price, no production, no oil-linked
revenue. Five indicators now exist; what is still missing is stated exactly rather than left
implied.

### IMF (3) — price and commodity terms of trade
Listing `/structure/dataflow/IMF.RES` turned up two flows sitting beside the WEO one already
in use: **PCPS** (Primary Commodity Price System) and **CTOT** (Commodity Terms of Trade).

- **OIL_PRICE** — 415 monthly points, 1992-01 to 2026-07, 80.19 USD/bbl. This is IMF's APSP,
  the average of Brent, Dubai Fateh and WTI. PCPS has **no standalone Brent series**: its
  indicator codelist was read, and the only crude entries are POILAPSP and POPEC (OPEC
  basket) — every other `*OIL*` code is an edible oil. Labeled as a **world** price, not a
  Kazakhstan export price: KEBCO trades at a differential to Brent this does not capture.
- **COMMODITY_TERMS_OF_TRADE** and **COMMODITY_TERMS_OF_TRADE_FIXED_WEIGHTS** — 413 monthly
  points each from 1992. The source publishes rolling- and fixed-weight variants; rather than
  pick one silently, both are carried. Note this is *commodity* terms of trade, covering the
  commodity basket only — the audit asked for the broader measure, and this is not it.

**A key-discovery trap worth remembering.** This API answers a WRONG series key with **HTTP
200 and an empty body**, not an error — so a mistyped key looks like a working request that
found nothing. Five plausible Brent keys all returned 200 with only a header row. The real key
was read off a full wildcard download, which also revealed that PCPS's COUNTRY dimension holds
the aggregate `G001`, not a country code. The parser's error text now says this outright, so
the next person who hits an empty result is told where to look.

### Minfin (2) — oil-linked budget revenue, named for what it is
Scanning **every** sheet of the bulletin for oil mentions produced a result that shaped the
naming: almost every oil-mentioning row in the budget classification is a **non-oil variant**
— "excluding receipts from oil sector organisations". **The source publishes no single
"oil revenue of the budget" line.**

Two rows are the exception, and are unambiguous: **OIL_EXPORT_DUTY** (crude oil export customs
duty, 901,338 million KZT Jan-Jun 2026) and **OIL_PRODUCTS_EXPORT_DUTY** (10,130 million).
They are named as export duties, **not** presented as total oil revenue, which would overstate
what the source gives.

### Still missing, stated precisely
**Oil production volumes are not in BNS's searchable index.** Probed with "нефти", "нефть",
"сырой", "конденсат", "добыча", "уголь", "уран" — all return zero candidates; "нефт" returns
ten, every one about retail petroleum products or storage tanks. Crude output is simply not
reachable through the Taldau search that works for everything else here, and would need a
different route (energy ministry or an operator). Oil export value and volume are likewise
absent: the existing EXPORTS series is a single total with no commodity breakdown.

**329/329 indicators** (34/34 IMF and 73/73 Minfin re-verified live).
`pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — oil exports: an earlier conclusion of mine was wrong (329 -> 331)
The previous entry recorded that oil export value and volume were "absent" from BNS. **That
was wrong, and it was wrong in the most avoidable way**: the data sat in the very workbook
this project already downloads for EXPORTS. Only the national TOTAL row was ever being read.
The same sheet carries a full HS-code breakdown, and each month spans three columns —
tonnes, additional unit, thousand USD — so both the volume and the value of crude exports
were there the whole time.

The lesson is not "search harder". It is that **an already-connected source was never fully
read**, and a negative conclusion was drawn about a file that had not been looked past row 4.

**BNS (2):** OIL_EXPORTS_VOLUME and OIL_EXPORTS_VALUE, HS 270900, 89 monthly points,
2019-01 to 2026-06.

### Summing regions — and earning the right to do it
There is **no national product block**: crude oil appears only inside the 10 regional blocks
that export it, so a national figure requires summing regions. That is normally exactly the
self-made aggregate this project refuses to publish. It was allowed here only after proving
the partition is complete and non-overlapping:

- every code in column A is **6 digits** — 12,230 rows checked, so the breakdown is flat and
  there are no chapter subtotals to double-count;
- summing **all** product rows across **all** regional blocks reproduces the published
  national total **to the last decimal**: 14,202,968.530 tonnes and 6,471,046.013 thousand
  USD for January 2026, a difference of 0.000000%.

That proof is **re-run on every fetch**, not just once. It holds for **178 of 180** month/unit
checks across 2019-2026.

### The guard fired on its first real run, and that changed the design
The two failures are both in 2022 — worst **+1.513%** in September — around the mid-2022
creation of the Abai, Jetisu and Ulytau regions. My first version raised on any mismatch and
so refused the entire indicator over two bad months out of 180. That is disproportionate:
those months are now **skipped and reported on stderr**, while a broad failure (>10% of
checks) still raises, because that would mean the structure changed rather than one month
being odd.

Worth noting plainly: verifying the partition on a single sheet was **not** sufficient
evidence for all sheets. The guard caught what my spot-check had missed.

### Validated against two independent facts
- **Annual volumes**: 70.0, 70.6, 65.7, 60.6, 70.7, 71.0, 76.3 million tonnes for 2019-2025 —
  matching Kazakhstan's known crude export level of roughly 65-75 Mt a year.
- **Implied price**: dividing value by volume tracks the world OIL_PRICE within about
  5 USD/bbl every year (2022: 97.1 vs 96.4; 2023: 81.7 vs 80.6; 2024: 82.4 vs 79.2). Monthly
  implied prices wobble far more, which is the shipment-versus-payment lag, not a parsing
  error — stated rather than smoothed over.

**331/331 indicators** (96/96 BNS re-verified live). `pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — oil production found; the second wrong conclusion corrected (331 -> 332)
Pointed at the right publication by the user. **OIL_PRODUCTION** now exists: crude oil
including gas condensate, thousand tonnes, monthly.

This is the second negative conclusion in two entries that turned out to be wrong, and the
reason matters. Oil production genuinely **is** absent from the places that were checked —
Taldau's full 3,700-indicator catalogue, and the stat.gov.kz industrial cubes, which are
index-only and stop at 2023. What was not checked was the **publication** layer:
"Основные показатели работы промышленности Республики Казахстан", sheet 3 ("Произведено
продукции в натуральном выражении"), row "Нефть, включая конденсат газовый, тыс.тонн".

Enumerating a source's *databases* is not the same as enumerating what it *publishes*. Both
oil misses came from stopping at the first layer.

### Implementation notes
- Each edition reports **one month**, in columns [previous month, reporting month, YTD, same
  month last year, same period last year], so one download yields three monthly points. The
  YTD columns are a different frequency and are deliberately not mixed in.
- The site keeps a **short archive** — three monthly editions on 2026-09-01 — so the series
  is **accumulated across runs** and grows month by month, as EXCHANGE_RATE does. It starts
  with 7 points and has gaps, which is stated rather than filled.
- **Element ids are resolved from the page on every run, never hardcoded**: editions are
  republished under new ids, and the HTML card-to-id mapping proved unreliable when parsed
  directly. Only workbooks that actually contain the expected sheet and row are used, and the
  reporting month comes from each file's own cover date rather than from the page text.

### Validated three ways
- Year-to-date for 2026 reads 53,208 thousand tonnes over seven months (~91 Mt/year) against
  58,358 for the same period of 2025 (~100 Mt/year) — an 8.8% year-on-year fall, consistent
  with Kazakhstan cutting back from its 2025 record.
- ~100 Mt of 2025 output against **OIL_EXPORTS_VOLUME**'s 76.3 Mt for the same year is a 76%
  export ratio, the rest refined domestically — the right shape for Kazakhstan, and a check
  that uses an indicator added only an entry earlier.
- An initial reading of "~91 Mt/year" as the general level was **wrong** and was corrected:
  it is the 2026 pace, not the 2025 one. Recorded because the first draft of the source note
  asserted it.

**332/332 indicators** (97/97 BNS re-verified live). `pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — monthly industry, and the staleness finding answered (332 -> 336)
Sheet 2 of the same publication that supplied OIL_PRODUCTION. This is what answers the
audit's **staleness** finding rather than its coverage findings: IND_PROD and its three
sub-indices are annual and stop at **2023**, because they come from the stat.gov.kz cubes,
which are no longer updated. The publication layer carries the same concepts monthly and
current.

**BNS (4):** INDUSTRIAL_OUTPUT (5.48 trillion KZT in July 2026),
INDUSTRIAL_PRODUCTION_INDEX (year-on-year, 100.1), MINING_OUTPUT and MANUFACTURING_OUTPUT.
The two sector series give the resource-versus-processing split the dataset lacked.

The old annual series are left in place rather than deleted: they hold 2009-2023 history the
monthly ones cannot reach, and the note on each new indicator says which is which.

### The unit is written three different ways
The guard on the value unit **fired twice during development**, and each time it was a real
variant, not a false alarm: editions write it as `млн. теңге`, `млн.теңге` (no space) and
`млн. тенге` (Russian **е** for Kazakh **ң**). Same unit every time. The check now strips
whitespace and accepts either spelling — the same class of source inconsistency as the
Latin/Cyrillic **Н** found earlier in Minfin's property-tax rows.

Worth stating plainly: the guard was written to catch a rescaling, and what it actually
caught was spelling drift. It still earned its place — without it, a genuine unit change
would pass silently, and the two variants would have been discovered only by someone
noticing odd numbers later.

### Internal check
At July 2026: mining 2,539,304 + manufacturing 2,605,482 = 5,144,786 against total industry
5,479,507. The 334,721 difference is electricity and water supply, which the same sheet
reports separately (water alone is 54,991) — so the sector rows account for the total.

**336/336 indicators** (101/101 BNS re-verified live). `pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — fixed capital investment, and a trap that cost a wrong series (336 -> 338)
Third staleness fix from the publication layer: the annual INVESTMENT series stops at **2022**.
INVESTMENT_FIXED_CAPITAL and INVESTMENT_INDEX now carry current, monthly-published figures —
11.46 trillion KZT for January-July 2026, growing 8% year on year in real terms.

The figures are **year-to-date cumulative, not monthly flows**. The sheet compares against
"соответствующему периоду прошлого года", and 11.46 trillion over seven months is about 19.6
trillion a year, which is Kazakhstan's actual investment scale — a single month could not be.
Labelled as cumulative rather than quietly mixed in with monthly series.

### The section mixes monthly and annual editions
This is the trap, and it produced a visibly wrong series before it was caught. The
investment section publishes **monthly** editions alongside an **annual** one. Read naively —
"published in month M, therefore reports month M−1" — the annual file (published 03.07.2026)
became *June 2026* at **23.5 trillion**, against July's 11.46.

A cumulative series cannot fall. That impossibility is what exposed it; nothing about 23.5
trillion looks wrong in isolation, and it sits in exactly the range a plausible figure would.

Two fixes, because one was not enough:
- Editions are now told apart by the **gap to their next publication**, which each file states
  on its own cover — about a month for monthly, a year for annual. That removes the bad row.
- A **monotonicity check** raises if a year-to-date value ever falls inside a calendar year.
  That is the property that caught this, so it is now enforced rather than relied on being
  noticed. The periodicity filter is the fix; the monotonicity check is the net beneath it.

After the fix the series reads 3.46, 4.94, 6.74, 9.51, 11.46 trillion for March-July 2026.

**338/338 indicators** (103/103 BNS re-verified live). `pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — export and import price indices (338 -> 340)
Closes a high-priority external-sector gap. The dataset held physical **volume** indices for
trade but no **price** indices, so nominal trade movements could not be split into price and
quantity, and terms of trade could not be built from actual trade at all —
COMMODITY_TERMS_OF_TRADE from the IMF covers only the commodity basket.

June 2026: export prices **127.8**, import prices **101.6** year on year — a sharp
terms-of-trade gain, and in the same direction as the oil price over that window.

### Two ways this file could have been read wrong
- **Its cover carries no publication date**, unlike every other publication used here. The
  reporting month is taken from the sheet's own header text instead ("Июнь 2026г. к"), which
  is the better source anyway: it states the period the numbers describe rather than when the
  file was posted.
- **The total row carries seven comparisons side by side** — against the previous month,
  against last December, against the same month a year earlier, against December 2020, and
  three quarterly ones. Only the third is a normal year-on-year monthly index. Picking the
  wrong column would have produced a series that passes any plausibility check while meaning
  something else entirely: the December-2020 base column reads **234.4** for exports, which
  looks like a perfectly reasonable index number.

One edition sits on the page at a time, so the series accumulates across runs and starts with
a single point — stated rather than padded.

**340/340 indicators** (105/105 BNS re-verified live). `pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — annual inflation: it was inside a file already being downloaded (340 -> 342)
Closes the audit's **critical** inflation gap. The audit's own wording was that CPI carries
only month-on-month change, "from which a year-on-year rate cannot be read directly" — and
that was true of the *series*, but not of the *file*. Element 1549 has a comparison-type
dimension with **thirty** values, and the project was filtering on one of them.

**This is the same mistake as the oil exports, in a different file**: an already-connected
source read only along the axis first needed. Twice in one session, a "missing" indicator was
sitting inside a download the pipeline already performs.

**BNS (2):** CPI_YOY (178 monthly points, 2011-01 to 2025-10) and CPI_YTD (cumulative since
December, the form Kazakhstan's own commentary quotes).

The comparison dimension also holds fixed bases at December 2000, 2001, 2002, 2005, 2010,
2015, 2018, 2020 and 2022. The **product** dimension, though, holds only "Товары и услуги" —
so the audit's food / non-food / services split is genuinely not in this file and stays open.

### Verified two independent ways
- **Against our own CPI**: compounding twelve month-on-month changes reproduces the published
  year-on-year index to within **0.11 index points** (rounding) for every month tested —
  111.79 vs 111.8, 112.23 vs 112.2, 112.57 vs 112.6.
- **Against a different source**: 12.6% here for October 2025 runs into 12.2% in February 2026
  and 10.2% by August 2026 in the NBK-sourced ANNUAL_INFLATION added earlier today. Two
  agencies, one trajectory.

**342/342 indicators** (107/107 BNS re-verified live). `pytest tests/ -q` — 29/29 passing.

## 2026-09-01 — monthly retail and wholesale trade (346 indicators, 14,084 observations)

- Closed the audit's monthly-retail gap in the real sector. `RETAIL_TRADE_MONTHLY`,
  `WHOLESALE_TRADE_MONTHLY`, `RETAIL_TRADE_INDEX_MONTHLY`, `WHOLESALE_TRADE_INDEX_MONTHLY`
  from the BNS publication "Статистика внутренней торговли".
- Same staleness pattern as industry and investment: `RETAIL_TRADE`, `WHOLESALE_TRADE` and
  `RETAIL_TRADE_VOLUME_INDEX` already existed but are all ANNUAL, from the stat.gov.kz cubes.
  The publication layer carries the same concepts monthly and current.
- **Finding the section took three wrong guesses.** `stat-dom-trade`, `stat-trade` and
  `stat-domestic-trade` all return HTTP 500. The real slug is `local-market`, and it sits under
  `/economy/` rather than `/business-statistics/`. Guessing URL paths kept failing; enumerating
  the site's own industry index (26 sections) found it immediately. Recorded because this is the
  third time this session that guessing a BNS path cost more than reading a listing.
- Two repeated-label traps, both caught before they produced wrong numbers:
  - Sheet 1 repeats every row label — "Розничная торговля, всего" appears once nationally and
    again under a "Сельская местность" heading for rural areas alone (718.9bn against 9,016bn
    KZT). Matching is first-hit.
  - Sheet 2 carries "Республика Казахстан" twice, under separate "Розничная торговля" and
    "Оптовая торговля" headings. Lookups are anchored to the section heading — the same fix the
    Minfin debt-structure rows needed.
- Added a genuine cross-check: sheets 1 and 2 independently publish the reporting month's value,
  so the index fetchers compare them and refuse the edition on a mismatch. All four editions
  online agreed exactly.
- Scale cross-check against the existing annual series: May 2026 retail of 1.93 trillion KZT
  annualises to ~23 trillion against annual `RETAIL_TRADE` of 23.56 trillion for 2024.
- Reporting month read from the sheet's own header ("май 2026г."), not the publication date.
- Four editions online (April–July 2026), so these series ACCUMULATE across runs.
- Verified live: 111/111 BNS fetchers OK, `pytest tests/ -q` 29/29 passing.

### Real-sector audit items still open
Quarterly real GDP — the national-accounts section holds labour-productivity publications, and
the quarterly GDP cube (element 4439) has only a regional dimension, no physical-volume index.
CPI breakdown by group (food / non-food / services) — confirmed absent from element 1549, whose
product dimension holds only the "Товары и услуги" total. Both need a different dataset.

## 2026-09-01 — monthly construction (348 indicators)

- `CONSTRUCTION_OUTPUT` and `CONSTRUCTION_INDEX` from the BNS publication "Основные показатели
  предприятий и организаций, осуществляющих строительную деятельность". Closes the audit's
  construction gap in the real sector.
- **The mixed-periodicity trap again, and this section is worse than investment**: it publishes
  monthly (+30d), quarterly (+91d) and annual (+367d) editions under the SAME sheet name and the
  SAME row label. The annual edition reads 10.85 trillion KZT for 2025 and would have been stored
  as a monthly year-to-date point — the same failure that produced the bogus 23.5-trillion "June"
  investment figure before the edition-gap filter existed.
- This cover, unlike the investment one, states both facts outright: the date of the next release
  (so the cadence is known rather than guessed) and the period covered ("Январь-июль 2026 года").
  The reporting month is now READ from the cover instead of inferred from the publication date,
  and editions are admitted only when the release interval is monthly. The annual edition fails
  both tests independently — its period text carries no month name.
- Values are year-to-date cumulative and guarded for monotonicity within each calendar year.
  April–July 2026: 1.74, 2.41, 4.07, 5.06 trillion KZT — strictly increasing.
- 5.06 trillion for seven months against 10.85 trillion for all of 2025 is not a contradiction of
  the +15.3% the same row reports: Kazakhstan's construction is strongly back-loaded.
- Verified live: 113/113 BNS fetchers OK, 29/29 tests passing.

### Agriculture: monthly output not found in this section
The agriculture section (`stat-forrest-village-hunt-fish`) holds grain balances, livestock,
sown-area and greenhouse publications, plus long-run ANNUAL regional series in a different
"Показатель" format (2000 onward, by KATO region). Monthly gross agricultural output is not
among them. Not connected rather than guessed at.

## 2026-09-01 — quarterly labour market and wages (356 indicators, 14,106 observations)

- Eight indicators from two BNS publications: "Основные индикаторы рынка труда" and
  "Численность наемных работников, фонд заработной платы, среднемесячная заработная плата".
  `LABOR_FORCE`, `LABOR_FORCE_PARTICIPATION_RATE`, `EMPLOYED_QUARTERLY`, `UNEMPLOYED_PERSONS`,
  `YOUTH_UNEMPLOYMENT_RATE`, `LONG_TERM_UNEMPLOYMENT_RATE`, `AVG_WAGE_QUARTERLY`,
  `REAL_WAGE_INDEX_QUARTERLY`.
- Closes the audit's participation-rate gap, which was missing entirely. Without it a falling
  unemployment rate cannot be told apart from people leaving the labour force.
- Both sections mix annual and quarterly editions under identical titles and sheet names — the
  construction trap again. The discriminator here is cleaner than a release-interval heuristic:
  quarterly editions name their quarter on the cover ("I квартал 2026 года"), annual ones say
  "2025 год". Both the cover quarter and the release interval must agree.
- **Added an identity check that is not a restatement**: the labour table states labour force,
  employed and unemployed independently, so employed + unemployed must equal the labour force.
  It runs on the already-open worksheet at no extra download. Verified it FIRES on a wrong value
  rather than only passing on a right one — a guard that never fires is worthless. Both editions
  agree exactly: 9,392,025 + 446,049 = 9,838,074 for Q1 2026.
- Wage cross-check across independent sources: annual `AVG_WAGE` reads 443,315 KZT for 2025 and
  the quarterly publication reads 445,068 KZT for Q1 2026.
- Youth unemployment (3.0%) sits BELOW the headline rate (4.5%) — the reverse of the usual
  pattern, recorded so it is not read as a labour-market strength without checking.
- Real wages flat (99.8) while nominal wages rose 11.5% year on year.
- Verified live: 121/121 BNS fetchers OK, 29/29 tests passing.

### Process note — the escaping trap, hit again
Splicing code through a shell heredoc lost one backslash level and wrote a literal newline inside
a string literal, breaking the module. Two lessons, both now applied: build the replacement text
in a scratchpad FILE rather than inside a heredoc, and validate before writing rather than after —
the previous attempt wrote the broken file first and only then discovered it would not parse.

## 2026-09-01 — monthly transport (360 indicators, 14,118 observations)

- `FREIGHT_TURNOVER_MONTHLY`, `PASSENGER_TURNOVER_MONTHLY`, `FREIGHT_CARRIED`,
  `PASSENGERS_CARRIED` from "Основные показатели работы транспорта по видам экономической
  деятельности". Closes the audit's turnover gap: `FREIGHT_TURNOVER` was annual and
  `PASSENGER_TURNOVER` was annual and stopped at 2016.
- **The cells in this sheet are TEXT, not numbers.** openpyxl returns `'540451.13'` as a string.
  The `isinstance(cell, (int, float))` filter that every other fetcher in the module uses would
  have found an empty list here and returned nothing — a silent miss, not an error. Values are
  parsed from text, and columns are addressed by absolute position rather than by position among
  the numeric cells, which is meaningless when some cells hold a dash.
- The cover carries no publication date, only the period ("Январь-июль 2026 года") — which is the
  better of the two anyway, and is what the reporting month is taken from.
- **One reconciliation passed and one failed, and the failure is recorded rather than papered
  over.** Freight turnover: 298,327.53 mln t-km for January–July 2026 annualises to 511 bn
  against 512.6 bn in the annual series for 2025 — effectively exact. Passenger turnover:
  54,627.9 mln p-km annualises to about 94 bn against 266.8 bn in the annual series for 2016,
  roughly a third of the old level.
- Since freight from the *same row* reconciles, the passenger discrepancy is not a units or
  scaling error in the sheet. The cause is not established: the long-run archive in that section
  covers passengers *carried*, a different indicator, so nothing published there resolves it.
  The two passenger series are kept separate and marked "do not splice". Left as an open question
  instead of an invented explanation.
- Year-to-date values guarded for monotonicity; three editions online (May–July 2026), strictly
  increasing on all four series.
- Verified live: 125/125 BNS fetchers OK, 29/29 tests passing.

## 2026-09-01 — monetary and fiscal audit items investigated, three declined with evidence

No new indicators in this entry. Three audit gaps were chased to a firm answer and recorded so
they are not re-investigated from scratch.

**Bank total assets and capital — declined.** Three NBK forms could have carried them; all three
were probed live and all three are unusable:
- `formId=1` "Total balance sheet of tier two banks" — 1,918 rows, 44 monthly dates, 41 clean
  series. It lists 45 individual balance-sheet account groups and publishes **no total** for
  assets, liabilities or equity. Summing the asset lines would publish an aggregate the source
  does not itself publish.
- `formId=60` "Сведения о собственном капитале, обязательствах и активах" — the title promises
  exactly this, but it is per-bank (23 banks) and **ambiguous**: seven rows per bank-date with
  every field identical and only the amount differing. The API strips the line-item labels, so
  which row is assets and which is capital cannot be known. Same failure mode as `formId=484`.
- `formId=50` "Монетарный обзор Национального Банка" (the NBK balance sheet, also an audit item)
  — 24 clean monthly series, but its only classification field is `row_code` (`1`, `1.1.1`, `2`,
  `3.3`) with no labels anywhere in the response.

**Correction to an earlier conclusion.** The `NBK_FORM_COVERAGE` note recorded that the 197
unconnected forms are "granular breakdowns". That description was too coarse for `formId=1`: a
balance sheet's top lines would be headline indicators, not a breakdown. They are simply absent
from the form. The scope note now says so specifically rather than resting on the blanket claim.

**National Fund inflows — not available.** The bulletin's National Fund sheet
(`табл 17 кв+1мес`) was dumped: it carries only the portfolio composition (stabilisation and
savings portfolios, bonds, equities, gold, alternative instruments, targeted requirements, total),
all already connected. No inflow row exists there. Left open rather than substituted with a
different concept.

All three become connectable immediately if NBK publishes the `formId=50` row-code legend or adds
a line-item field to `formId=60`.

## 2026-09-01 — income inequality and poverty depth (364 indicators, 14,124 observations)

- `GINI_COEFFICIENT`, `DECILE_INCOME_RATIO`, `POVERTY_DEPTH`, `POVERTY_SEVERITY` from sheet 5 of
  the quarterly BNS publication "Основные показатели дифференциации доходов населения".
  Closes the audit's Gini gap: the dataset held `POVERTY_HEADCOUNT` but nothing about how income
  is *distributed*, so a falling poverty rate could not be told apart from a widening gap above
  the poverty line. Gini 0.283 for Q1 2026, decile ratio 5.66.
- **The country row is labelled in Kazakh** — "Қазақстан Республикасы" — even in the
  Russian-language file, where every other publication in this project uses "Республика
  Казахстан" or "Всего". Matching on the Russian form finds nothing.
- The sheet publishes two Gini coefficients, over decile and quintile groups (0.283 and 0.269).
  The decile one is the headline; the quintile variant is a methodological alternative of the
  same concept and was deliberately not added as a second series.
- Reused `_quarterly_editions` unchanged — the annual-versus-quarterly cover filter built for the
  labour market applied here without modification.

### My own mistake, caught and fixed before commit
I registered these four under a new `category: social`, inventing a thirteenth category for four
indicators. That is the same error as the earlier `demography`/`demographic` slip. Corrected to
follow the existing convention: the two poverty measures go to `demographic` alongside
`POVERTY_HEADCOUNT`, the two distribution measures to `labor` alongside `PER_CAPITA_INCOME` and
`REAL_INCOME_INDEX`. Eleven categories, as before.

### Housing price index — not connected, two independent reasons
It exists on Taldau (index 703083, "Индексы цен на рынке жилья") but is unusable as a current
indicator, both verified live:
1. **Frozen.** Segment metadata reports maxDate 2020-12-30, and a live fetch returned 35 quarterly
   points from 2012-03-31 to 2020-12-31 and nothing after — six years stale.
2. **The default segment is the wrong concept.** Taldau's `segment[0]` is "Арендная плата за
   неблагоустроенное жилье" — rent for unimproved housing, a sub-category, not the headline
   sale-price index. Same trap already recorded in `TALDAU_PARAM_DISCOVERY` (the ICT index
   defaults to "Телевизор"). No endpoint for enumerating a dictionary's terms could be found
   (`GetTermList`, `GetDicTerms`, `GetTermTreeData` all 404), so the right housing category could
   not be selected without a browser session.

Not in the publication layer either — the route that rescued `OIL_PRODUCTION` and the industry
series after Taldau failed for them. The prices section publishes transport tariffs,
socially-significant food prices, export/import price indices and retail food prices; the
construction section publishes no price tables at all.

## 2026-09-01 — balance of payments sub-balances (368 indicators, 14,225 observations)

- `BOP_GOODS_BALANCE`, `BOP_SERVICES_BALANCE`, `BOP_PRIMARY_INCOME`, `BOP_SECONDARY_INCOME` from
  NBK `formId=324` — the form already supplying `CURRENT_ACCOUNT_BALANCE`. 24 quarters,
  2020-04-01 to 2026-04-01.
- Closes the audit's BoP gap. The dataset held the current account as one number, so the deficit
  could not be decomposed — and for Kazakhstan the decomposition *is* the story: in Q2 2026 goods
  ran a **surplus** of 4,068.9 mln USD while primary income ran a **deficit** of 5,956.5 mln.
  The current account deficit is an income deficit, not a trade deficit — profit repatriation by
  foreign investors in oil. That means it can worsen in a strong oil year, which the headline
  number alone completely hides.

### Rejected formId=481 despite four times the history
`481` ("standard presentation") carries the same five lines back to 2000-04-01 and its headline
matches the stored series to six decimals. It was fully built out, tested, and then rejected: on
**ten quarters in 2023–2024 it returns two different amounts under an identical classification
signature** — 2023-04-01 goods as both 5,169.046879 and 5,232.056879, a 1.2% gap, with nothing in
the row to tell them apart. They look like two vintages of a revised figure with no vintage field.
Taking the larger, the smaller, or the last-returned would each be a guess. Forms 479 and 483 have
the same defect on two quarters each. `324` has none.

### Three things this cost, recorded because they are easy to repeat
1. **Reading the field list off row zero understates the form.** My first probe reported four
   classification fields. The form actually has fourteen — `instrument_type_code`,
   `instrument_subtype1..4_code`, `investor_type_code`, `sector_economy_type_code` and others
   appear only on subsets of rows. Pinning four fields matched 208 rows I thought were one series.
2. **My first identity check was unsound and passed anyway.** It built a dict keyed by date and
   silently overwrote duplicate rows, so it compared whichever row came last and reported "holds
   exactly on all 105 quarters". Once duplicates were handled properly the same data raised. A
   check that cannot fail is worse than no check, because it is quoted as evidence.
3. **`481` serves exact duplicates at scale** — 28,704 rows returned, matching its own
   `totalRows`, of which only 14,975 are distinct, some repeated four times inside a single page.
   Harmless in itself, but it is what made the unsound check look like it passed.

### Two traps that the full-signature pinning caught
- On `324` the code `Goods` appears **twice**: the goods balance, and a sub-item under
  Travel → Personal for goods bought by travellers, 0.0 throughout. Only the instrument fields
  distinguish them.
- `324` writes the unit as `mln USD` while `481` writes `USD mln` — the same field, words in the
  opposite order, in two forms of the same publication. `324` also pads `instrument_type_code` as
  `" Goods and services"` and capitalises `period`. Stripping and case-folding absorb the padding
  and the casing but not the word order; that had to be read off a live row.

The accounting identity is now re-checked on every fetch — goods + services + primary + secondary
must equal the current account — and it was verified to **fire** when a component is perturbed by
50 mln, not merely to pass on real data. In the unified dataset the four components sum to exactly
the stored `CURRENT_ACCOUNT_BALANCE` (−2008.012157 for 2026-04-01).

Verified live: 132/132 NBK fetchers OK, 29/29 tests passing.

## 2026-09-01 — state budget execution within the year (374 indicators)

- Six year-to-date series from sheet "табл 3" of the Minfin Statistical Bulletin:
  `STATE_BUDGET_REVENUE_YTD`, `STATE_BUDGET_EXPENDITURE_YTD`, `STATE_BUDGET_DEFICIT_YTD`,
  `STATE_NON_OIL_DEFICIT_YTD`, `STATE_NET_BUDGET_LENDING_YTD`,
  `STATE_FINANCIAL_ASSETS_BALANCE_YTD`. Closes the audit's monthly-budget-execution item.
- The dataset already read this exact sheet — but only its **annual** column, giving three points
  each ending at 2025. The fiscal position could not be tracked within a year at all. Column 5 is
  the current year-to-date figure, and across the thirteen bulletin vintages it gives 11 in-year
  points from 2025-03-31 to 2026-06-30. The source was already connected; a column was being left
  unread. That is the third time this session the gap turned out to be inside a source already in
  use, after oil exports and the CPI comparison dimension.
- Two of the six were not in the dataset at any frequency: net budget lending and the balance on
  financial-asset operations — the two lines that sit between the revenue-expenditure gap and the
  headline deficit.
- **The budget identity is checked, not assumed**: revenue − expenditure − net lending − financial
  assets balance = deficit. All five are published independently on the sheet. For January–June
  2026: 15,036,307.107 − 16,677,640.518 − 255,161.716 − 379,454.476 = −2,275,949.603, exactly the
  stated line V. Verified across **all 11 dates** by cross-checking the six series against each
  other — zero discrepancies — and the guard was verified to **fire** when the deficit lookup is
  pointed at the non-oil deficit row instead.
- Two layout traps: `_fetch_bulletin_row`'s default `value_col=-2` lands on the *Russian label*
  here, since this sheet puts its labels in the last columns; and rows must be matched on the full
  section text, because "III. ЧИСТОЕ БЮДЖЕТНОЕ КРЕДИТОВАНИЕ" and "VI. НЕНЕФТЯНОЙ ДЕФИЦИТ" collide
  with looser matching.
- `_fetch_bulletin_row` gained an optional `note_override`: its built-in note says "republican
  budget only", true of every sheet it served until "табл 3", which is the **state** budget
  (republican plus local). Shipping the default note would have misstated what the numbers cover.
  Existing callers are untouched.
- The series reset each January (26.8 trillion KZT by 2025-11-30, then 1.83 trillion at
  2026-01-31) — the expected cumulative pattern, not a collapse.

### External debt service — not connected
Two NBK forms carry the phrase; both were probed live and neither is usable, for the same two
reasons. `formId=346` and `formId=393` are **forecasts** — their `repayment_type` values are
literally "Principal (forecast)" and "Interests  (forecast)" — and neither publishes a **total**:
both break the forecast across 11–13 forward repayment windows and 4–5 sectors with no "Total"
member in either dimension. Summing the windows would be an aggregate the source does not publish.
The interest component of actual service sits inside `BOP_PRIMARY_INCOME`, which is connected.

## 2026-09-01 — completing the KASE form; dollarization and the stock index declined (378 indicators)

- `EXCHANGE_RATE_CNY_KASE`, `KASE_CNY_VOLUME`, `KASE_EUR_VOLUME`, `KASE_RUB_VOLUME` from
  `formId=35` "Results of trades on KASE" — a 2×4 grid of which exactly one cell was being read.
- **The Chinese yuan was absent from this dataset entirely** — no KASE rate, no OTC rate, no
  volume, at any frequency — although China is one of Kazakhstan's largest trade partners and this
  form was already being downloaded every run for `KASE_USD_VOLUME`. Fourth time this session the
  gap sat inside an already-connected source, after oil exports, the CPI comparison dimension and
  the state budget's year-to-date column.
- Cross-check against an independent series: dividing the NBK official `EXCHANGE_RATE` by the KASE
  yuan rate gives an implied USD/CNY of **7.24 at end-January 2025**, matching the market rate
  then, drifting smoothly to **6.62 by end-August 2026**. Two series from different collection
  processes agreeing on a third quantity neither of them mentions.
- Scope decision: the KASE rates for USD, EUR and RUB were deliberately left out. `EXCHANGE_RATE`
  (official) and `EXCHANGE_RATE_*_OTC` (over-the-counter) already cover those currencies, and a
  third near-identical rate per currency invites silent substitution in analysis. The yuan is
  different because nothing covered it at all.

### Dollarization — not connected
`formId=42` "Information on the structure of deposits" is the obvious source and does carry the
needed `currency` dimension (National / Foreign, 44 monthly dates). It is still unusable: it
returns **ten rows per (date, currency) with ten different amounts and no field distinguishing
them** — verified live on 2026-08-01, National currency, amounts from 1.35 to 19,444.60 bln tenge
with every classification field identical. Taking the largest as the total would be an
interpretation the source does not state. This is the **third** NBK form found with that exact
defect, after `formId=60` (bank capital and assets) and `formId=484`.

Household deposits split by currency *are* held with proper labels (from `formId=261`), so a user
can compute a household dollarization ratio from published components. It is not published here
because building it means summing three series into an aggregate the source does not publish.

### KASE stock index — still not connected
`formId=35` is the only KASE form in the NBK API and carries FX trading only. Confirms the earlier
finding: kase.kz responds but exposes no JSON surface, so the index needs HTML scraping — a new
agency and a parser tied to page markup. Four guessed API paths all returned 404, consistent with
that.

## 2026-09-02 — NBK form re-sweep, and transaction counts (384 indicators, 14,771 observations)

I recorded earlier that the blanket verdict "the 197 unconnected NBK forms are granular
breakdowns" was too coarse, after `formId=1` turned out to be a balance sheet whose top lines
would be headline indicators. This is the follow-through on that admission rather than leaving it
as a footnote.

### The re-sweep
All 176 currently-unconnected forms, one page each, classified by **what their classification
fields actually are** rather than by how many series they yield:

| | |
|---|---|
| 84 | geographic, per-entity or per-industry breakdowns |
| 60 | multi-dimensional breakdowns |
| 16 | no classification field at all — but 3 to 86 **unlabelled rows per date** |
| 4 | only an unlabelled `row_code` |
| 11 | few enough series to be headline candidates |
| 1 | empty |

The 16 "no classification" forms are not single-series forms, as their shape suggests — they are
label-stripped, the same defect already recorded for `formId=60`, `formId=42` and `formId=484`.
That defect is now known to affect **at least twenty forms**, which is a more useful thing to know
than the count of breakdowns.

Of the 11 candidates, checked one by one: `formId=417` has no unambiguous series at all;
`formId=61` has exactly one and nothing else; `formId=181` is clean only on its Euro leg;
`formId=396` duplicates external debt already held. Two were worth connecting.

### formId=33 — the strongest-looking find, declined
"Official Foreign Exchange Rates on average for the period": official averages for USD, EUR, RUB,
CNY and GBP, properly labelled. Declined for two reasons, both established live.

**Its `report_date` is shifted one month forward of the period it describes.** The form reports
472.1259 at 2026-08-01, which is the average of the daily official `EXCHANGE_RATE` over **July**
(472.12); and 487.8527 at 2026-07-01, which is the **June** average (487.85). Nothing in the API
says so. Connecting it naively mislabels every point by a month. Recorded because the finding is
reusable by anyone who reads this form later.

**15 of 44 dates carry more than one value per currency** with nothing to separate them. For USD
that could be resolved against the daily series already held — but for EUR, RUB, CNY and GBP there
is no independent daily series to disambiguate with, so it would mean guessing on a third of the
history. USD would add nothing anyway: the daily official rate is already the authoritative source.

### What was connected: transaction counts
`PAYMENTS_TOTAL_COUNT`, `PAYMENT_CARDS_COUNT`, `CASHLESS_PAYMENTS_COUNT`,
`CASH_WITHDRAWALS_COUNT` (formId=418, 71 months from 2020-01) and `REMITTANCES_SENT_COUNT`,
`REMITTANCES_RECEIVED_COUNT` (formId=412, 58 months from 2021-09).

The dataset held the corresponding **values** but no counts, and value alone cannot separate
people spending more from people transacting more often.

Cross-check against the value series on all 71 shared dates: a cashless payment averages
12,600–13,600 KZT through H1 2026, a cash withdrawal 113,000–123,000 KZT — withdrawals about
**nine times larger per transaction**, the expected shape, and confirmation that the two forms
share a date convention with no shift.

**The source's own Total does not always add up, and that is reported rather than enforced.**
Summing the ten instrument rows equals the published Total exactly on 66 of 71 months. On five —
2020-06, 2022-07, 2024-10, 2024-11, 2024-12 — the parts *exceed* the stated total, by 1,515 to
14,962 thousand transactions, with all ten instruments present. A hard guard would fail on real
published data, so this follows the `OIL_EXPORTS_VOLUME` precedent: check every run, print the
failing months to stderr, raise only if more than a tenth fail. **The published Total is what is
stored** — the parts are not summed to replace it. The separate card identity (cashless +
withdrawals = payment cards) does hold everywhere and is enforced as a hard guard.

Verified live: 142/142 NBK fetchers OK, 29/29 tests passing.

## 2026-09-02 — ARDFM added as a fifth agency; the banking block is unfrozen (393 indicators, 14,798 observations)

The audit's single remaining real defect is closed. `NPL_RATIO`, `CAPITAL_ADEQUACY_RATIO`,
`BANK_ROA`, `BANK_ROE` and `LOANS_TO_ECONOMY` had been stuck at 2024-04-01 since NBK `formId=314`
stopped updating, and the sweep of all 239 NBK forms confirmed no replacement existed there.
Banking supervision belongs to ARDFM, which publishes the figures **monthly**.

Nine indicators: `BANK_NPL_90_SHARE`, `BANK_NPL_90_AMOUNT`, `BANK_LOANS_TOTAL`,
`BANK_PROVISIONS_IFRS`, `BANK_CAPITAL_ADEQUACY_K1`, `BANK_CAPITAL_ADEQUACY_K2`,
`BANK_ROA_MONTHLY`, `BANK_ROE_MONTHLY`, `BANK_NET_INCOME`.

### Getting to the source
ARDFM has no API and finreg.kz no longer resolves. Its content sits behind the **same gov.kz
content-manager API that already serves Minfin**, under `projects=ardfm` — 2,700 documents. The
banking bulletin is located by the API's `title` filter, found by probing: the endpoint answers
400 naming the offending parameter for anything unsupported, so `q`, `search`, `name`, `text` and
`filter` were ruled out and `title` confirmed in a single pass. Documents are found by title, not
id, because each monthly edition is a new document.

The bulletins are **PDF**. pypdf extracts them cleanly and is now a dependency. `pdftotext` drops
every Cyrillic character on these files — it returns digits and Latin only, which looks like a
partially-working extraction rather than a failure.

### Three traps, all of which would have produced plausible wrong numbers rather than errors
1. **Every headline figure appears twice** — once in the narrative commentary, once in the table —
   and the two *disagree*, because the narrative rounds and compares against the same date a year
   earlier while the table compares against the start of the year. For ROA at 01.07.2026 the
   narrative reads "составило – 3,7% (4,6% на аналогичную дату)" and the table reads
   "4,21% 3,65%". The narrative comes **first**, so a first-match lookup silently takes the
   rounded figure on the wrong comparison basis. Every lookup is anchored to its table heading —
   and to that heading's *last* occurrence, because the contents page repeats "Таблица N." as a
   dotted line.
2. **The capital ratio labels nest**: `k1` is a prefix of `k1-2`, a different ratio on the next
   row (19.7% against 20.1%). Matched with a trailing space plus a column-count check.
3. **The row label must be stripped before parsing**, or the "90" in "свыше 90 дней" becomes part
   of the value. My first probe did exactly that, and also turned `k1 19,7%` into `119.7%`.

### The source contradicts itself on one row, and that is recorded rather than smoothed
`Провизии по МСФО` is printed **negative** in the 01.05 and 01.06.2026 editions and **positive**
in the 01.07.2026 edition, while the shared 01.01.2026 figure is 1,925.9 in both presentations.
It is a formatting change, not a data change, so the magnitude is stored and the sign discarded —
keeping it would have manufactured a swing of twice the value between two consecutive months.
I had written a note claiming a "sign-consistency guard" before implementing one; the note now
describes what the code actually does.

### Not spliced onto the frozen series
Different compiler, monthly rather than quarterly, definitions not verified to match. Levels are
consistent with where NBK left off — NPL 3.06% (2024-Q2) against 4.12% now, ROA 4.95% against
3.65%, ROE 31.7% against 24.14%, CAR 21.44% against k2 20.5% — which is reassuring but is not
grounds for joining them. `BANK_LOANS_TOTAL` differs by concept as well: loans to the economy
against all bank loans.

Three editions online, so these accumulate like the BNS publication-layer series.
Verified live: 9/9 ARDFM fetchers OK, 29/29 tests passing. Five agencies now:
NBK 9,037 observations, BNS 2,539, IMF 2,400, Minfin 795, ARDFM 27.

## 2026-09-02 — the rest of the ARDFM bulletin (404 indicators, 14,831 observations)

Eleven more series from the tables left unread in the first pass: balance sheet, deposits,
liquidity, and the sector's size relative to GDP. Two of them close audit items that NBK could
not answer.

- **`BANK_ASSETS_TOTAL`** — 74,226.8 bln KZT at 01.07.2026. This is the figure the audit asked
  for and NBK could not supply: `formId=1` lists 45 balance-sheet lines and publishes no total at
  all, `formId=60` returns seven unlabelled rows per bank-date. ARDFM publishes it outright.
- **`BANK_DEPOSITS_INDIVIDUALS_FX_SHARE`** — 20.2%, down from 21.8% at the start of the year. A
  **published** dollarization measure, where NBK's `formId=42` had the right currency dimension
  but ten unlabelled rows per date-currency. Household deposits only, so narrower than the audit
  asked — but published rather than constructed.
- `BANK_LOANS_TO_GDP` (27.3%) was listed in the audit as something to *derive*. The source
  publishes it directly, so nothing is computed.

Also: `BANK_ASSETS_GROSS`, `BANK_LIABILITIES_TOTAL`, `BANK_CLIENT_DEPOSITS`,
`BANK_DEPOSITS_LEGAL_ENTITIES`, `BANK_DEPOSITS_INDIVIDUALS`, `BANK_LIQUID_ASSETS`,
`BANK_ASSETS_TO_GDP`, `BANK_DEPOSITS_TO_GDP`.

### The asset rows are not in the table that names them
"Таблица 2. Структура совокупных активов" extracts as a heading and nothing else — its data is a
chart. The asset rows are in the document all the same, and fall inside **table 1's** span in
every edition. They are anchored there rather than to the heading that names them.

And the labels nest again, exactly like `k1`/`k1-2`: "Всего активы" is a prefix of "Всего активы
(без учета резервов (провизий))", and **both rows carry five numbers**, so the column-count check
cannot separate them. The net figure is matched with an explicit exclusion.

### A new cross-table identity, verified to fire
Tables 8 and 9 are compiled separately: table 9 splits client deposits into legal entities and
individuals, table 8 carries the total. They reconcile on all three editions — 19,581.9 + 28,586.4
= 48,168.3 exactly, 19,634.2 + 29,311.6 = 48,945.8 exactly, 20,579.9 + 30,136.2 = 50,716.1 against
a published 50,716.0, one rounding step. The guard was verified to **fire** when the
legal-entities lookup is pointed at the individuals row.

### Two things checked rather than assumed
The bulletin publishes **two** asset measures without saying which feeds its GDP ratio.
74,226.8 / 163,678.5 = 45.35% against a published 45.3%, while gross assets would give 46.7% — so
the ratio is built on **net** assets, and that is now recorded.

Gross assets minus IFRS provisions does **not** reproduce net assets: 70,901.9 against a published
70,774.1, a gap of about 120 bln at both dates. So provisions are not the only difference and
neither figure is derived from the other here.

### The column-date lookup had to be rewritten
In the 01.06.2026 edition a chart is extracted *ahead of* the table it belongs to, putting table
16's real header on line 33 of its span — counting lines from the top found nothing. The header
is now anchored to its own marker. A chart axis in the same span reads "01.01.26 01.02.26
01.03.26 01.04.2026 01.05.2026 01.06.2026", mixing two- and four-digit years; requiring four
digits rejects the short ones and the header anchor keeps the long ones out of range.

Verified live: 20/20 ARDFM fetchers OK, 29/29 tests passing.

## 2026-09-02 — loan quality by borrower segment, and concentration (414 indicators)

Ten more series from the ARDFM bulletin: tables 5, 6 and 7 (loan quality for corporate, retail
and SME borrowers), the share-capital line from the funding table, and table 15 (concentration).
The ARDFM block is now 30 indicators and the bulletin's substantive tables are read.

### The headline NPL rate is an average of divergent trends
The aggregate 90-day overdue share is 4.12%. Underneath it, at 01.07.2026:

| segment | book, bln KZT | 90+ overdue | year-to-date change in overdue amount |
|---|---|---|---|
| corporate | 6,428.2 | **2.0%** | −20.8% |
| SME | 12,172.8 | 3.9% | **+40.1%** |
| retail | 25,848.9 | **4.8%** | +15.8% |

Corporate credit is shrinking (−11.1% year-to-date) and its bad debt is falling. SME is the
fastest-growing book *and* the fastest-souring one. Retail is the largest book and carries the
highest bad-debt share, which is what pulls the headline up. None of that is visible in the
aggregate, which is the argument for taking the segments separately.

### The three segments do not sum to the total, and that is left alone
Corporate + retail + SME = 44,449.9 bln against a published `BANK_LOANS_TOTAL` of 44,754.2 — a
residual of about 304 bln, stable at 304–322 bln (~0.7%) across all three editions. Something
sits outside the three named categories and the bulletin does not say what. No identity is
asserted, nothing is derived from the difference, and the caveat is recorded on each segment so
nobody sums the three and reads the shortfall as an error.

### Concentration is the context for every aggregate here
The five largest banks hold 69.2% of assets, 72.7% of deposits and **75.8% of loans**. Lending is
the most concentrated of the three, so the segment NPL rates above are largely a statement about
five institutions rather than about a market.

### Share capital is a component, not equity
`BANK_SHARE_CAPITAL` (1,600.6 bln, 2.2% of funding) is paid-in capital only. The bulletin
publishes **no** balance-sheet equity total anywhere — which is why `BANK_LIABILITIES_TOTAL` has
no equity counterpart and why assets = liabilities + equity still cannot be checked. The funding
table also carries four numbers per row rather than the five of tables 4–8, and the column count
is asserted per row.

### Process note
I edited `config/indicators.yaml` and `update_ardfm.py` while a full five-agency run was in
flight. The running process had already imported its fetcher registry, so the new indicators
could not appear in that run's output — its result is a snapshot of the previous state, not of
this one. Verification was redone afterwards rather than read off a run that could not have
included the change.

Verified live: 30/30 ARDFM fetchers OK, 29/29 tests passing.

### A defect in my own module, found by the source refusing to talk to me
The first thirty-indicator run failed: gov.kz started refusing connections partway through, and
the pipeline correctly declined to rebuild the unified dataset. The cause was mine, not the
source's. Every indicator here is a separate fetcher and each one walks all listed editions, so
thirty indicators over three bulletins meant **ninety downloads of a ~450 KB PDF and ninety pypdf
parses per run** — about 40 MB, all of it the same three files.

Both are now cached per process. A fresh run still re-downloads, so the append-only raw archive
still records today's bytes, but within one run each document is fetched once and parsed once.
The first fetcher takes 31 seconds and the rest take about a tenth of a second each; the whole
module now runs in 26 seconds against a source that was previously being hammered.

Retries were added at the same time, covering `ConnectionError` and `Timeout` only — never an
HTTP status, for the same reason as the IMF module: a 404 or a 500 is information about the
source, and retrying it hides a real change behind a delay.

## 2026-09-03 — core inflation (418 indicators, 14,917 observations)

`CORE_CPI_YOY_EX3`, `CORE_CPI_QOQ_EX3`, `CORE_CPI_YOY_EX7`, `CORE_CPI_QOQ_EX7` from Taldau. The
audit listed core inflation as a monetary-sector gap and it had never been searched for.

**The source publishes two core baskets, not one** — and they are separate Taldau indexes rather
than two terms of one dimension. `55056856` excludes fruit, vegetables, petrol and coal;
`55056857` also excludes regulated utilities and rail transport. The parent index `703082`
("Базовый индекс потребительских цен") returns an empty segment list for every period tried, so
it is a catalogue heading, not a series.

### `periodId=5` is quarterly here, not monthly
This was the trap. Fourteen points span 2023-03-31 to 2026-06-30, and the period-on-period reading
is 102.6–103.2 — which as a *monthly* rate would annualise to about 36% and as a *quarterly* rate
to about 11%, matching the year-on-year reading of 111.4 on the same rows. Reading it as monthly
would have overstated inflation threefold while still looking like a perfectly plausible index.

### The chaining check settles three questions at once
Chaining four consecutive quarter-on-quarter indices reproduces the year-on-year index to within
±0.1 **across the entire history of both baskets**. That confirms the comparison terms are
correctly identified, that `periodId=5` really is quarterly, and that both comparison bases come
from the same underlying data. It is also the kind of check that could only pass if all three were
right, which is why it was worth running rather than asserting.

### An ordering worth noticing
Core ex-7 (111.9) reads **above** core ex-3 (111.4). Excluding administered prices *raises*
measured inflation, which says regulated utilities and rail transport were rising more slowly than
the rest of the basket. That is information, not noise.

Cross-checked against independently sourced headline series: `CPI_YOY` 112.6 for October 2025 and
the NBK-sourced `ANNUAL_INFLATION` falling from 12.2% in February 2026 to 10.2% by August. Core
sitting just below headline is the expected relationship.

### Two of the four unsearched indicators are not statistical series
- **Minimum wage** — zero results in Taldau under three wordings. Expected on reflection: it is a
  *legislated* figure set annually in the republican budget law, not a statistical observation, so
  it does not belong to a statistics catalogue. It would have to come from legal text, which is a
  different kind of source from everything else here.
- **Grain harvest** — "валовой сбор зерна" returns nothing; "валовый сбор" returns three indexes,
  all of them about **flowers**. "зерновых культур" returns twenty, but they are stocks held,
  receipts and inter-regional purchases rather than the harvest. Recorded as *not found* rather
  than *not published*: this was a keyword search against the catalogue, which is weaker evidence
  than the structural probes used elsewhere.

Verified live: 133/133 BNS fetchers OK, 29/29 tests passing.

## 2026-09-03 — wages by economic activity (430 indicators, 14,929 observations)

Twelve series — average wage and real wage index for mining, manufacturing, agriculture,
construction, finance and education — from **the same sheet that already supplied
`AVG_WAGE_QUARTERLY`**. That fetcher read the `Всего` row; twenty more sit below it, one per
activity. This is the fourth time in this project that a gap turned out to be inside a source
already connected.

### The aggregate hides a four-to-one spread

| activity | wage, KZT | real index |
|---|---|---|
| mining and quarrying | 1,020,632 | 99.1 |
| finance and insurance | 941,411 | 104.6 |
| manufacturing | 508,854 | 103.2 |
| **national average** | **445,068** | **99.8** |
| construction | 427,282 | 99.3 |
| education | 315,100 | **93.3** |
| agriculture | 268,096 | **107.5** |

### The real index is where the sector detail earns its place
It moves in *opposite directions* across activities while the national figure sits still:
education 93.3 and arts 93.1 against administrative services 111.6 and transport 104.6, with the
aggregate at 99.8. Public-sector real pay was falling while private services rose — and
`REAL_WAGE_INDEX_QUARTERLY` shows neither. Two more pairings worth noting: mining pays the most
and its real pay was *falling*; agriculture pays the least and had the strongest real gain.
Construction volumes grew 15.3% year on year while real pay in the sector did not.

Six activities were taken rather than all twenty-one — they span the wage distribution and the
public/private divide, which is what the aggregate cannot show. The rest are on the same sheet
with the same lookup. Rows are matched exactly rather than by prefix, since "Горнодобывающая
промышленность и разработка карьеров" and "Обрабатывающая промышленность" end in the same word.

### ARDFM's other sector bulletins are discontinued
Checked by title: pension latest 01.12.2020, securities market 01.10.2011, non-banking 01.04.2024,
microfinance 2023, insurance 2005–2011 with no dated editions. Searching for current replacements
returned only regulatory acts. Only the banking bulletin is maintained.

### A correction to my own method
I first reported "3,200 ARDFM documents, none updated in 2026". **That was false** — the banking
bulletins carry 2026 update dates. The `projects=ardfm` pagination is broken: pages 0 and 1 come
back identical, 500 unique ids out of 600 fetched, and the ordering reaches 2008–2010 by page 5
without surfacing recent items. No sort parameter is accepted. The title filter is the only
reliable access path, so absence found by paging that endpoint is not evidence of anything, and
the scope note now says so.

Verified live: 145/145 BNS fetchers OK, 29/29 tests passing.

## 2026-09-03 — CPI moved to a live channel; a date-convention defect found and fixed

A request to delete the 18 "stale" indicators turned into a review, because the flag was mine and
deserved checking before anything was deleted. Three of the eighteen were false positives and the
review found three defects in work shipped earlier the same day.

### CPI had not stopped; its delivery channel had
Open-data element 1549 ends at October 2025 — confirmed by downloading the 6 MB file and reading
its own `PERIOD` column, so the source and not the fetcher. Taldau index 703076 carries the same
series through July 2026.

**The switch was checked before it was made.** Across all 178 overlapping months, for all three
comparison bases, cube and Taldau agree to within 0.05 index points — zero discrepancies, same
start (2011-01), nine more months. That is a channel that stopped, not a series that ended, and it
is the difference between repointing and replacing. `CPI`, `CPI_YOY` and `CPI_YTD` now come from
Taldau; 178 → 187 points each.

### Three defects in my own recent work
1. **Core inflation was connected quarterly when monthly exists.** `periodId=4` is monthly and `5`
   is quarterly; I used 5 and got 14 points where 42 were available. Fixed, and
   `CORE_CPI_QOQ_*` renamed to `CORE_CPI_MOM_*` — "quarter-on-quarter" had become wrong.
2. **The Taldau manifest reported `annual` for every series** regardless of period, which was
   simply false for the quarterly and monthly ones. Frequency is now derived from `period_id`.
3. **`BASE_RATE` was declared daily** while its own fetcher note said "event-dated … not literal
   daily observations". Actual spacing is 49 days — MPC meetings. Corrected to `irregular` rather
   than loosening the staleness threshold to fit a wrong label.

### The date-convention defect, and how far it reached
Moving CPI to Taldau changed its dates from month-**start** to month-**end**, because the Taldau
helper stamped every frequency at period end. That silently broke every join between CPI and the
monthly production, trade and labour series. **A join that returns nothing raises nothing** — it
had to be found by looking, and it was found by counting conventions rather than by any test.

Checking the rest showed the problem was wider than the change that exposed it: 113 of 125 monthly
series used month-start, 12 used month-end, and five of those twelve were mine from earlier in the
session (the two trade price indices) or the IMF module's (`OIL_PRICE` and two commodity
terms-of-trade series). All monthly series are now on month-start — **125 of 125**. `CPI_YOY` and
`OIL_PRICE` now share 187 dates; they shared none.

Quarterly and annual carry the same split (82 start / 40 end, and 35 start / 120 end). That is
pre-existing and was **not** touched — changing 75 series on a convention question is the user's
call, not a side effect of a CPI fix.

### Where the staleness count landed
18 → 14. The remaining fourteen are the cases where the replacement is genuinely shorter than the
original, and the recommendation is unchanged: mark them superseded rather than delete. Deleting
`IND_PROD` (15 points from 2009) to keep `INDUSTRIAL_PRODUCTION_INDEX` (4 points from 2026) trades
years of history for months, and the ARDFM banking series explicitly cannot be spliced onto the
NBK ones they replace.

Verified live: 430/430 indicators OK in a clean full run, 29/29 tests.

## 2026-09-03 — lifecycle marks instead of deletion

The 14 remaining flagged series are marked rather than deleted, plus `FREIGHT_TURNOVER` which is
superseded without being stale — those are different properties and the marks now say which.

Three statuses instead of one, because lumping them would have hidden the distinction that
matters:

| status | count | meaning |
|---|---|---|
| `superseded` | 5 | a replacement is connected and **reconciles** with the original |
| `superseded_not_spliceable` | 6 | a replacement exists but the two **must not be joined** |
| `stale_source` | 4 | no replacement; the publisher is simply behind |

The middle category is the one worth having. Five of its six are the NBK banking series replaced
by ARDFM ones: different compiler, monthly rather than quarterly, definitions not verified to
match, and for `LOANS_TO_ECONOMY` a different concept as well (loans to the economy against all
bank loans). The sixth is `PASSENGER_TURNOVER`, where the monthly series is **not** a continuation
— 266.8 bn p-km here against about 94 bn annualised there, while freight from the same source
reconciles almost exactly, so it is not a units error and remains unexplained.

Each mark carries `superseded_by` and a one-line reason in `lifecycle_note`, so the reason travels
with the data rather than living only in this log.

**Why not delete.** The replacements are shorter than the originals by a wide margin: `IND_PROD`
has 15 points from 2009 against 4 in the monthly index from 2026; the five NBK banking series have
18 points from 2020 against 3 in the ARDFM ones. Deleting would trade years of history for months,
and for the six not-spliceable cases it would not even produce a continuous series.

The catalogue artifact was rebuilt on the new numbers (15,072 observations) with a status column,
a "only marked" filter, and the reason on hover.

## 2026-09-03 — observation type as a field, and the date convention derived from it

A note from the user: an indicator can be measured **as at a date** (1 January 2026) or **over a
period** (January–March 2026), comparisons run year-on-year, quarter-on-quarter, month-on-month or
date-against-the-same-date, and the source states which. None of that was recorded anywhere in the
dataset — and I had already been stopped by exactly this distinction, then worked around it.

`TAX_ARREARS_TOTAL` is недоимка, a **stock** read "as at" its date. `PENSION_CONTRIBUTIONS_RECEIVED`
sits on the same sheet with the same date and is поступления, a **flow** over a year. That is why
annual dates were left alone in the convention sweep. The right answer was not "leave it" — it was
"record what the number is".

### The information cannot be recovered from prose
An automated pass over `sources.yaml` notes classified 51 indicators. On manual review roughly
**thirty were wrong**. The exchange rate for the yuan and the National Fund stabilisation portfolio
were filed as "year-to-date" because that phrase appears in their notes describing something else
in the same table; `RETAIL_TRADE_MONTHLY` was filed as cumulative even though its own note says
"single month (not cumulative)". Three index series were filed as totals.

So the field is populated **only from source documents read directly**, and every entry carries the
evidence: "сноска: среднегодовые за 12 месяцев", "обложка: Январь-июль 2026 года", "колонка 2:
отдельный месяц".

| `observation_type` | count | meaning |
|---|---|---|
| `point_in_time` | 28 | a stock or rate **as at** the date |
| `period_total` | 23 | a flow **over** the period — 7 of them `cumulation: year_to_date` |
| `period_average` | 20 | an average over the period |
| `comparison_index` | 21 | the value **is** a comparison between two periods |

**92 of 430.** The other 338 carry no type at all — a visible, tracked gap rather than a silent
default. Filling it means re-reading each source, which is the only way it can be filled honestly.

### The type now drives the date convention
`point_in_time` series are exempt from normalisation: their date **is** the measurement, and a
balance at 30 June is not a balance at 1 June. That settles the annual question on the merits
instead of by majority vote, and it is why `lib/periods.py` takes the type as an argument.

### Two duplicates fell out
`EXPORT_PRICE_INDEX` and `IMPORT_PRICE_INDEX` each held June 2026 **twice** — 127.8 at both
2026-06-01 and 2026-06-30 — a duplicate created by my own partial fix, where the fetcher had moved
to month-start while the stored file still held month-end and the accumulate merge kept both. Same
value, so nothing was lost; the count fell from 15,072 to 15,070 because two duplicates went away.

Verified live: 430/430 in a clean full run, zero convention warnings, 29/29 tests.

### Still only in prose
The comparison basis of the 21 index series — year-on-year, month-on-month, against December —
lives in the note and the unit string. That is the next field of the same kind.

## 2026-09-03 — observation type from source metadata, not prose (163 of 430)

Continues the pass begun above, and changes how it's done: everything from here on cites the source
statement it came from, not a note written earlier in the project.

The IMF batch (28) comes from the official WEO codelist, fetched from the SDMX structure endpoint.
The names state the answer outright: `PCPIE` is "End-of-period", `PCPI` is "Period average",
`NGDP_RPCH` is "Percent change", "Gross debt" is a stock. Three indicators whose names don't say —
the GDP deflator, the PPP conversion rate, the unemployment rate — are left unclassified rather than
assumed.

The Taldau batch (43) comes from the methodological passport each index publishes, carrying
"Определение показателя" and "Методика расчета". Classifying from those is reading the source; a
first attempt classified from prose notes written earlier in the project and got roughly thirty of
fifty-one wrong.

The passport rules needed two rounds. The first ordering sent `COMPUTERS_IN_ORGANIZATIONS` to
`period_total` on the phrase "за отчетный период", when its own definition says the computers are
those "находившиеся на балансе" — a stock; `DOCTORS_TOTAL` the same way, on "в среднем за год". That
phrase describes the reporting period, not the nature of the quantity, so the specific wordings run
first now.

A fifth type, `period_ratio`, is added for series like "% of GDP" and rates per 1000 population —
neither summable across periods nor a stock at a date. 23 series are that shape.

**163 of 430.** 267 remain, concentrated in NBK (130) and Minfin (79). 29/29 tests.

## 2026-09-03 — NBK observation types from pinned fields and form names (251 of 430)

Two kinds of evidence for NBK. The strongest is the value the fetcher already pins: several forms
state the answer outright — "Stocks (mln. tenge)", "Balance (mln. tenge)", "mln. of KZT, end of
period", "Transactions volume", "Average rate - bid". Where that's absent, the form name from the
API's own category tree settles it where the concept is unambiguous: external debt and the
international investment position are positions by definition; KASE trade results and remittance
amounts are turnover.

Three corrections, each the same mistake in a different guise — a rule matching the container rather
than the quantity:

`EXCHANGE_RATE_CNY_KASE` nearly went to `period_total` because its form is "Results of trades on
KASE", which carries both turnover and rates. The unit is now checked before the form name, so a
rate can never again be classified from its form's title.

Reading only the `type` field missed the reserve series, whose decisive phrase sits in `code`:
"Reserve assets + Foreign assets of the National Fund, end of period". All pinned fields are searched
now, not just `type`.

`RESERVES_IMPORT_COVER` and `RESERVES_AND_NF_IMPORT_COVER` are the same concept on different forms
and were landing on different types. Import cover is a stock expressed in months, so the unit decides
it now, not the form.

**251 of 430.** 179 remain: Minfin 79, BNS 52, NBK the rest. 29/29 tests.

## 2026-09-03 — Minfin observation types (330 of 430)

Three kinds of evidence already sitting in the repository — none of it a guess about what a name
implies.

Twenty-three settled by the unit string itself, already reading "million KZT, year-to-date
cumulative" or "million KZT, flow during the quarter" from when the sheet's column header was first
read. Twelve debt series settled by notes recorded at the time of reading the source, stating
point-in-time outright — `GOV_ACCOUNTS_PAYABLE` and `GOV_ACCOUNTS_RECEIVABLE` follow from their own
notes: creditor and debtor arrears are balances, not flows.

The remaining budget series were settled empirically. `GOV_EXPENDITURE`, `TAX_REVENUE` and their
siblings hold exactly one observation per calendar year at a plausible annual magnitude — 25 trillion
KZT of expenditure in 2025 — so they're annual totals, not year-to-date figures that happen to be
sampled in December. The National Fund portfolio series are quarter-end holdings from a sheet dumped
earlier that carries only portfolio composition.

**330 of 430.** 100 remain: BNS 52, NBK 42, IMF 6. 29/29 tests.

## 2026-09-03 — BNS observation types (370 of 430)

Two sources: the Taldau passport already fetched during the earlier pass — most of these indicators
were in that pass's skip list because they didn't match its rules, not because evidence was missing
— and the fetch-investigation notes already in `sources.yaml`.

Explicit period wording carried most of it. `GRADUATES_HIRED`: hired "в отчетном периоде".
`CAPITAL_CONSUMPTION`: value decline "в течение отчетного периода". `EMPLOYED_TOTAL`: LFS
reference-week methodology, "в течение определенного короткого периода, равного одной неделе" — the
same evidentiary basis already used for the quarterly labour-survey indicators. The System of
National Accounts family (`GFCF`, `GROSS_OUTPUT`, `GROSS_ACCUMULATION`, `INTERMEDIATE_CONSUMPTION`,
`COMPENSATION_EMPLOYEES`, `AGRICULTURE_OUTPUT`, business and tourism value-added) are
production-account flow concepts by SNA definition — output and value added are inherently measured
over an accounting period, not stocks at a date.

`GDP_NOMINAL` stands out: its `json_cube` response carries periods literally named "Январь-Март",
"Январь-Июнь" — evidence of year-to-date cumulation visible in the response structure itself, not in
a prose note.

Twelve indicators were left deliberately unclassified here for the first time — the same twelve that
"добей последние 13" would later chase down to nine. Their processing-method field says only "данные
выборочной совокупности распространены на генеральную совокупность" (sample data scaled to the
population), which describes how the estimate was produced, not when it applies. Not evidence of
stock vs. flow vs. average, so no rule fires: `HOSPITAL_BEDS`, `ICT_SPECIALISTS`,
`ORGANIZATIONS_USING_COMPUTERS`, `COMPUTERS_INTERNET_CONNECTED`, `WORKERS_USING_COMPUTERS`,
`WORKERS_USING_INTERNET`, `ELECTRICITY_PRODUCTION`, `ENERGY_CONSUMPTION`, `ECOMMERCE_SERVICES_VALUE`,
`TOTAL_FERTILITY_RATE`, `POVERTY_HEADCOUNT`, `TOURISM_EMPLOYMENT`.

**370 of 430.** 60 remain: NBK 42, BNS 12, IMF 6. 145/145 BNS fetchers live, 29/29 tests.

## 2026-09-03 — final NBK batch (411 of 430)

41 of the last 42 NBK indicators, closing all but one gap in the agency. Three kinds of evidence not
used in earlier batches.

A verified identity as evidence: `CURRENT_ACCOUNT_BALANCE` is `period_total` not from its form or
unit, but because this session had already proved goods + services + primary + secondary income (all
`period_total` flows) sum to it within 0.01 across 105 quarters. If the parts are flows, the sum is a
flow.

A form name stating its own construction, quoted rather than inferred: `FDI_NET_INFLOW`'s form is
titled "Direct investments ... flows for the period". `DEPOSIT_RATE` and `LENDING_RATE` come from
forms literally named "Средневзвешенные ставки" (weighted-average rates). `ENTERPRISE_DEBT_BURDEN`
and `CAPACITY_UTILIZATION` carry `indicator_code` values of "Average debt burden" and "Capacity
utilization - Weighted Average" — the source's own field.

A field within one form that differs from its siblings: `PENSION_FUND_ASSETS` matches
`class_type='Pension savings'`, an accumulated stock, distinct from the receipts/disposals flow rows
the same form also carries. Reading only the form name would have missed this.

Twelve diffusion indices (0–100, 50 = neutral) from the NBK Enterprise Monitoring business survey are
`period_average` as the standard, internationally-defined construction of that statistic — a
net-balance reading representing the survey period, not a comparison between two periods.

`INFLATION_EXPECTATIONS` is the one left unclassified: a survey percentage that's neither a stock nor
a summable flow, with no source text confirming whether it's reported as a mean, median, or something
else.

**411 of 430.** 19 remain: BNS 12, IMF 6, NBK 1. 142/142 NBK fetchers live, 29/29 tests.

## 2026-09-03 — final IMF batch (416 of 430)

Five of the last six IMF indicators, from a codelist not checked in the earlier WEO pass. `CTOT`
(commodity terms of trade) describes its own indicator as "June 2012 = 100" — a fixed-base index,
`comparison_index` by that explicit construction, same base for both the standard and fixed-weights
variants.

`IMF_GDP_DEFLATOR_INDEX`: the WEO codelist description groups the GDP deflator explicitly alongside
"producer or consumer price indices" as the implicit counterpart to those explicit ones — classified
`comparison_index` on that basis rather than `period_ratio`, since the source frames it as the same
family as CPI/PPI.

`OIL_PRICE`: APSP is named "Average Petroleum Spot Price" and documented as "the simple average of
Brent, Dubai Fateh and WTI" — `period_average`, directly from the name and the fetcher's own
docstring.

`IMF_UNEMPLOYMENT`: WEO's own description frames it as a bare ratio (unemployed / labor force), but
Kazakhstan's unemployment rate is compiled by BNS using LFS reference-week methodology, already
confirmed as the basis for the equivalent national series (`period_average`). Classified consistently
with that traced national methodology rather than the IMF cross-country boilerplate.

`IMF_PPP_EXCHANGE_RATE` stays unclassified: its codelist description is generic boilerplate that
doesn't settle stock vs. average.

**416 of 430.** 17 remain: BNS 12, NBK 1, IMF 1. 34/34 IMF fetchers live, 29/29 tests.

## 2026-09-03 — INFLATION_EXPECTATIONS closes NBK; IMF_PPP_EXCHANGE_RATE confirmed at its limit (417 of 430)

`INFLATION_EXPECTATIONS` found via a channel not checked before: the NBK form metadata endpoint (a
different API surface from the Taldau passport mechanism used for the BNS batches) states the source
outright — "results of the households survey on inflationary expectations", Данные=Aggregated. Same
evidentiary basis already used for the Enterprise Monitoring diffusion indices: a survey statistic
representing its period. Closes NBK except for the one indicator that genuinely lacks evidence.

`IMF_PPP_EXCHANGE_RATE` was checked one level deeper before giving up on it: the raw WEO CSV carries
a `STATISTICAL_MEASURES` column, empty for every other indicator in this project but populated "RT"
for this one. Decoded via the SDMX codelist, RT is "Rate: A measure that expresses the frequency of
occurrence of an event... in relation to another quantity" — the exact same generic boilerplate
already seen, and rejected as decisive, for `IMF_UNEMPLOYMENT`'s `LUR` code. Confirmed rather than
assumed that there is nothing more specific to read.

The 12 remaining BNS indicators were re-verified exhaustively rather than left as a known gap: every
field of every Taldau passport was searched for time-marker wording this time, not just the six
fields checked in the earlier batches. One match came back, and it was spurious — "накоплен" inside
an unrelated department name ("Управление счетов накопления"), not evidence about the indicator
itself. The 12 stand confirmed as lacking source evidence, not merely unexamined.

**417 of 430.** 13 remain: BNS 12, IMF 1. 142/142 NBK fetchers live, 29/29 tests.

## 2026-09-03 — comparison basis for all 44 comparison_index indicators, and a three-year-old misclassification caught

Same discipline as `observation_type`: what basis a comparison index compares against — year-on-year,
month-on-month, a year-to-date base, or a fixed historical base — becomes a queryable field instead
of living only in prose.

Most of the 44 already carried the answer in their own unit string, written when the indicator was
connected and verified live: "same month previous year = 100" is `yoy`, "previous month = 100" is
`mom`, "December of previous year = 100" is `ytd_base`. For annual-frequency series worded "% change
vs previous period", the basis follows from the frequency itself — at annual frequency, "previous
period" is definitionally "previous year".

Four indicators carried only a bare "index" unit and needed a live check of the raw data rather than
a guess from the label. `NEER` and `REER`: the value hits exactly 100.0 at 2016-12-01, and only
there, across all three variants of the same NBK form (nominal, real, real effective) — not a
coincidental near-100 reading but a genuine rebase point. `IMF_GDP_DEFLATOR_INDEX`: exactly 100.0 in
2005. Both `fixed_base`, with the base date now recorded in `comparison_basis_evidence`.

The fourth, `BUSINESS_ACTIVITY_INDEX`, turned out to be misclassified from the very first NBK batch,
months earlier in the project: it had matched the generic `^index` unit rule as `comparison_index`
without anyone checking what the data actually does. The live check shows a range of 36.4–51.7
clustered around 50 — a diffusion index (50 = neutral), not a fixed-base index — and its form sits in
the same "Survey Results → Enterprise Monitoring" category as the twelve diffusion indices already
classified `period_average`. Corrected. This is the same failure mode already hit and fixed three
times in this project — a rule matching the container label rather than the quantity's actual
behaviour — caught this time only because the data was checked before the classification was trusted.

**430 indicators, 15,071 observations, 417 with `observation_type`, 44 with `comparison_basis`.**
142/142 NBK fetchers live, 29/29 tests.

## 2026-09-03 — the last 13: four more resolved via a new source, nine confirmed at the limit

Thirteen indicators had no source text specific enough to classify: 12 from BNS, one from IMF
(`IMF_PPP_EXCHANGE_RATE` — checked against every structural column the SDMX dataflow carries,
including `STATISTICAL_MEASURES`, down to a `RT` code that decodes only as generic "Rate", the same
dead end already hit for `IMF_UNEMPLOYMENT`'s `LUR`). Told to close them, the right move was not to
re-read what had already come up empty — it was to find sources not yet checked. `stat.gov.kz` turns
out to publish its approved methodologies at `/ru/methodology/`, indexed by topic, each document
carrying an approval date and registration number. That was new this session.

Four indicators resolved:

- **`POVERTY_HEADCOUNT`** — the poverty methodology document: built on ВОДХ, the household
  living-standards sample survey, and "Уровень бедности рассчитывается на квартальной и годовой
  основе". Same survey underlies `GINI_COEFFICIENT` and `POVERTY_DEPTH`, already `period_average`.
- **`TOTAL_FERTILITY_RATE`** — the fertility-indicators methodology: the total fertility rate
  "характеризует среднее число детей, рожденных одной женщиной... при условии сохранения
  интенсивности повозрастной рождаемости за расчетный год" — an explicit average, built from one
  calendar year's age-specific rates.
- **`ELECTRICITY_PRODUCTION`** and **`ENERGY_CONSUMPTION`** — the fuel-energy balance methodology
  states the balance as an identity: "Общее первичное потребление энергии и ее эквивалентов =
  статья 1.1 (производство) + статья 1.2 (импорт) – статья 1.3 (экспорт) – статья 1.4 (бункеровка)
  – статья 1.5 (изменение запасов)". Production and consumption are both terms in a sum of period
  flows — the same construction already used for `CURRENT_ACCOUNT_BALANCE` — and the balance keeps
  stocks (запасы, "at start/end of year") as a separate, explicitly labelled line, not mixed in.

Nine stayed unclassified, now confirmed rather than merely unchecked:

- `ORGANIZATIONS_USING_COMPUTERS`, `COMPUTERS_INTERNET_CONNECTED`, `WORKERS_USING_COMPUTERS`,
  `WORKERS_USING_INTERNET` all trace to the same BNS annual ICT-in-organizations survey (the English
  name "Workers Using a Computer **at Work**" rules out the household survey as the source). The
  methodology document says only "проводится на годовой основе выборочным методом" — that is
  cadence, how often the survey runs, not a reference-period statement of what the number represents.
  The household side of the same document *does* carry real reference-period language ("последним
  трем месяцам, предшествующих интервью"), which is exactly why it would have been a mistake to
  borrow it here — it describes a different survey.
- `ICT_SPECIALISTS` and `ECOMMERCE_SERVICES_VALUE` — the same ICT methodology never uses
  "специалист" or "работник", and never describes an own-site sales concept; zero occurrences,
  not weak ones.
- `TOURISM_EMPLOYMENT` — both tourism methodology documents read in full, including one approved
  31.07.2026 that BNS has not used before this archive search (mobile-positioning-based visitor
  counting). Neither touches employment; the newer one is entirely about identifying trips from
  telecom signalling data.
- `HOSPITAL_BEDS` — the methodology archive has no health or medicine section at all.

**421 of 430.** Verified: 29/29 tests, BNS live fetch clean.

## 2026-09-03 — cumulation stops lying to the outlier check

`observation_type` and `comparison_basis` had a real consumer already sitting in the pipeline, not a
hypothetical one: `validate_outliers` compares each observation to the one before it and warns past a
50% swing. Nobody had told it that 34 indicators are `cumulation: year_to_date` — a value that is
*supposed* to climb through the year and drop back at every January reset. Every one of those resets
was going through as a false "jump".

`GDP_NOMINAL` in this run's own report: ~60 warnings, one for nearly every quarter boundary since
2010, each one just the source's own accounting doing what year-to-date accounting does — 34.1
trillion in January, 70.9 trillion in April is not the economy grabbing +108% in a quarter, it's Q1
plus Q2 sitting next to Q1 alone.

The check now takes `cumulation` and, for `year_to_date` series, compares each observation's *own
-period contribution* — itself minus the previous observation in the same calendar year, reset at the
year's first observation — instead of the raw cumulative total. Wired through the one place all five
agencies already read indicator metadata (`_meta = _indicator_meta(...)`) into the one place they all
call `validation.run_all`, so the fix is a single line in each orchestrator.

`GDP_NOMINAL` live: 60 warnings to 5. The 5 that remain are real and worth having: every one is a
Q3-to-Q4 step, 50-59%, recurring nearly every year since 2019 — Kazakhstan's Q4 nominal GDP genuinely
running well above Q3, not a reset artifact. Three tests lock the behaviour in: a plain series still
flags a real jump, a YTD series's January reset produces zero warnings, and a genuine mid-year spike
in a YTD series is still caught (proving the fix retargets the check rather than disabling it).

Minfin's YTD budget series (`CUSTOMS_DUTIES`, `PROPERTY_TAX`, `GOV_WAGES_EXPENDITURE` and others, 23
of the 34 total) still carry real warning counts after the fix — checked `CUSTOMS_DUTIES` directly:
April and May 2025 are simply absent from the stored data, so the March-to-June step is genuinely
three months of contribution next to the one-month step that follows it. That is a pre-existing gap
in what the source publishes, not something `cumulation` was ever positioned to fix, and it is left
alone here.

Verified live across all four agencies that carry a `year_to_date` series — BNS (145/145), Minfin
(79/79), NBK (142/142), ARDFM (30/30) — plus a clean import of `update_imf.py`, whose edit is a
provable no-op: IMF carries zero `year_to_date` indicators. 32/32 tests (29 plus the three new).

## 2026-09-04 — this folder had not been current since 2026-09-01

`build_project_knowledge.py` regenerates `DATA_CATALOG.md`, `DATA_DICTIONARY.md`, `SOURCES.md` and
`latest/{macro_latest.csv,macro_metadata.json}` — the only files that reach the Claude Project
"Экономика Казахстана" once someone clicks Sync now. Its own docstring says to run it after
`update_all.py`. Nothing ever called it: not `update_all.py`, whose own docstring lists "refresh
metadata/project_knowledge" as one of its steps and then doesn't do it, and not the CI workflow,
which only calls `update_all.py`. Every file in this folder except this log — the one file edited by
hand all session — carried a 2026-09-01 timestamp while the repository moved from 342 indicators to
430, gained the entire `observation_type`/`comparison_basis`/`cumulation` field system, and added a
fifth agency. None of that had reached the folder this pipeline exists to keep current.

`SOURCES.md` is the clearest proof: it listed four agencies. ARDFM — added 2026-09-02, 30 indicators
— had no row, because nothing had regenerated the file since before ARDFM existed.

Fixed by calling `build_project_knowledge.main()` from `update_all.py`, placed after the test gate
passes and before the run report is written — so a run that fails validation or tests leaves this
folder at its last known-good state rather than publishing something broken, which is also why the
call is a direct one, not wrapped in try/except: a failure here should stop the run loudly, the same
as everywhere else in this pipeline. Regenerated now by hand to catch up immediately rather than
waiting for tomorrow's scheduled run: **430/430 connected**, `SOURCES.md` now lists five agencies.

Also dropped a hardcoded "Stage 1 (15-20 indicator pilot)" from the catalog's own title — the count at
the bottom of the file is generated from the real total already: no reason for the title to freeze a
number the moment it was written. Same staleness, smaller instance: `README.md` still said "four
sources," "18 pilot indicators," and listed `{bns,nbk,minfin,imf}` in the repository layout with
ARDFM absent from all three. Corrected to the current counts.

**Known gap, not fixed here:** `DATA_DICTIONARY.md`'s per-indicator entries come from
`metadata/{agency}/{id}.json` — source, unit, frequency, period, methodology, transformation,
revision status — and that file has no `observation_type`, `comparison_basis`, or `cumulation` field.
The dictionary synced into the Project still can't tell a reader whether a value is a stock, a flow,
or a comparison already, or what a comparison is measured against. The metadata this session built
specifically to answer that question lives in `config/indicators.yaml`, which this generator doesn't
read from at all.

## 2026-09-04 — the deferred phase starts: a curated correlation pass

Both `README.md` ("No econometric modeling yet") and `project_knowledge/README.md`
("Modeling is a deliberate later phase") named this and put it off until the dataset
itself was solid. Told to start it, "just compute correlations" was the wrong first
move: the project has a strict, consistently-enforced rule against publishing an
aggregate a source doesn't itself publish, and two real landmines in the data make a
naive correlation wrong outright -- annual dates are deliberately left on mixed
period-start/period-end convention across indicators (`scripts/lib/periods.py`), and
34 indicators are year-to-date-cumulative, where a raw January-to-December comparison
reads a normal reset as a collapse.

Two background research passes and one design pass went into this before any code, and
the design itself surfaced two pieces of already-written, already-tested, completely
unused infrastructure: `scripts/lib/transformations.py` (yoy/qoq/mom/growth_rate/
deflate/rebase_index, docstring'd with exact formulas, called by nothing outside its
own test file) and `config/frequency.yaml` (per-indicator cross-frequency aggregation
rules -- `EXCHANGE_RATE: mean`, `GOV_REVENUE: sum`, `M2: end_of_period` -- read by no
code anywhere). This phase is what finally wires both in, rather than reinventing
either.

**What shipped**, a first slice, deliberately small:

- `transformations.decumulate_ytd` -- the one real gap in that module. Converts a
  year-to-date cumulative series to its own-period contribution (same logic
  `validate_outliers` already computes inline for the outlier check, now reusable for
  anything that needs the de-cumulated series itself). Tested against the exact
  fixtures already proven correct in `test_schema.py`'s YTD outlier tests, so the new
  reusable version is checked against already-correct behaviour, not a fresh guess.
- `scripts/analysis/` (`pairs.py`, `correlate.py`, `report.py`) + `scripts/
  analyze_correlations.py` -- a manually-run script (not wired into `update_all.py` or
  CI) that correlates 6 hand-picked pairs from `data/unified/macro_long.csv`: headline
  vs core inflation, oil price vs USD/KZT, REER/NEER vs CPI, government revenue vs
  expenditure, oil price vs crude export value. Every pair carries a written rationale
  (why it was picked) and interpretation (what to weigh while reading the result) --
  both human-authored in `pairs.py`, not generated, since a script narrating its own
  economic story would be exactly the kind of unearned confidence this project has
  avoided everywhere else.
- Four guardrails that refuse rather than guess: an indicator carrying a `lifecycle`
  flag (a known structural break) is rejected unless explicitly acknowledged in
  `pairs.ACKNOWLEDGED_LIFECYCLE`; an IMF `international_projection` series (WEO
  forecasts through 2031 baked into the same column as actuals) is rejected unless
  `pairs.FORECAST_CUTOFF_YEAR` states the last real year; a cross-frequency pair with
  no entry in `config/frequency.yaml`'s aggregation rules is rejected rather than
  assigned a guessed method; two annual series with different date conventions are
  rejected rather than silently joined on the wrong year-anchor.
- Output lives under a new top-level `analysis/` -- deliberately not `data/processed/`,
  `config/indicators.yaml`, or `project_knowledge/` -- so nothing computed here can be
  mistaken for a connected, source-published indicator. `analysis/README.md` states
  this up front, in the same register as `project_knowledge/README.md`'s "what NOT to
  expect here," and lists the full candidate set including what was left out of v1 and
  why (`UNEMPLOYMENT` vs wages: only 10 points, source stopped mid-2025 -- too weak to
  lead with).

**Verified, not assumed**: two of the six results (`GOV_REVENUE`/`GOV_EXPENDITURE`
r=0.904 n=11; `OIL_PRICE`/`EXCHANGE_RATE` r=0.063 n=62) were computed independently by
hand against the live repo before being written into the plan, then reproduced exactly
by the finished script. `OIL_PRICE` vs `EXCHANGE_RATE` is worth reading in full as an
example of the standard this output holds itself to: r=0.063 is reported as a real,
checked near-zero result over 2021-2026, explicitly followed by why that is not the
same claim as "oil doesn't matter to the tenge" (NBK manages the rate rather than
floating it; monthly averaging blurs timing; the window spans very different regimes).

13/13 relevant new tests (53/53 total), `git status` confirms nothing outside
`analysis/`, `scripts/`, and `tests/` changed -- no new dependency, `pandas` already
covered it.

Deliberately out of scope: seasonal decomposition and forecasting (both need
`statsmodels`; forecasting additionally risks the WEO-contamination problem above),
statistical significance testing (needs `scipy`), any all-pairs matrix, and syncing
this output into `project_knowledge/`/the Claude Project -- an explicit follow-up
decision once this output's shape has been reviewed, not bundled in here.

## 2026-09-04 — two more correlation pairs, one of them a direct test of the other

Added the two v1.1 candidates already named and deferred in the previous entry:
`CPI_YOY` vs `CORE_CPI_YOY_EX7` (r=0.980, alongside the existing ex-3 pair at r=0.991
-- both strong, as expected from core being a subset of the headline basket) and
`OIL_PRICE` vs `OIL_EXPORTS_VOLUME` (r=-0.048, n=88).

The second one is worth a note: it was added specifically to test a hypothesis the
`OIL_PRICE` vs `OIL_EXPORTS_VALUE` pair's own interpretation had raised -- that
value's weak correlation with price (r=-0.170) might be because export value also
moves with shipped volume, independent of price. A near-zero price-vs-volume
correlation is exactly the supporting evidence for that: volume really does appear to
move roughly independently of price in this data, over 2019-2026. Recorded in
`pairs.py` as a cross-reference between the two entries rather than as a coincidence.

Both indicators checked clean against the guardrails before adding (no `lifecycle`
flag, no `cumulation`, not an `international_projection` series) -- no new
`ACKNOWLEDGED_LIFECYCLE`/`FORECAST_CUTOFF_YEAR` entries needed. 8 pairs now, still
under the 10-pair cap `test_pairs_config.py` enforces. 53/53 tests, no code changes --
this was purely `pairs.py` config plus the `analysis/README.md` count update.

## 2026-09-04 — lag scans, and a pattern they actually surfaced

The correlation pass's own report had flagged this as unbuilt: `OIL_PRICE` vs
`EXCHANGE_RATE`'s interpretation said outright "a same-month linear read may
understate a lagged or asymmetric response... a lagged version is a reasonable
next step, not built here." Built it -- as an extension of the existing
mechanism, not a new module: `correlate.lagged_correlation(x, y, lag)` correlates
`x[t]` against `y[t+lag]` (positive lag = x leads y), `lag_scan` runs it across
`-max_lag..+max_lag`, and `Pair` gained an opt-in `max_lag` field. Sign convention
verified empirically before trusting it in the report -- a first attempt at the
verification used a straight linear ramp for x and got r≈1.0 at every single lag,
which proved nothing (a monotonic ramp correlates with any shift of itself);
redone with a non-monotonic fixture and a known y[t]=x[t-2] construction, which
correctly peaks at exactly lag=+2, r=1.0, and nowhere else.

Enabled on the three pairs where a delayed or asymmetric response is
economically plausible: `OIL_PRICE` vs `EXCHANGE_RATE`, vs `OIL_EXPORTS_VALUE`,
vs `OIL_EXPORTS_VOLUME`. The other five (contemporaneous-by-construction pairs
like the two core-inflation ones, or GOV_REVENUE/GOV_EXPENDITURE at n=11 where
a lag scan would shred an already-small sample further) were left at the
default `max_lag=0`.

**What it found**: `OIL_PRICE` vs `OIL_EXPORTS_VALUE` goes from r=-0.170 at
lag 0 to r=0.746 at a 3-month lag (n=85) -- a real, coherent pattern, not
noise-fishing, because the companion pair (`OIL_PRICE` vs
`OIL_EXPORTS_VOLUME`) shows nothing comparable at *any* lag tested (best is
0.124). Read together: price affects recorded export *value* with roughly a
quarter's delay -- plausible given shipping/settlement/invoicing lags on
commodity exports -- while the physical *volume* shipped moves independently
of price at every lag checked. `OIL_PRICE` vs `EXCHANGE_RATE`'s lag scan, by
contrast, found nothing at any shift (strongest is r=-0.168) -- a real
negative result that reinforces the original near-zero contemporaneous
reading rather than hiding a stronger one.

Report output added a per-pair lag table plus a "strongest same-window
reading" callout, worded as descriptive on purpose: scanning several lags and
reporting the best one is itself a multiple-comparisons problem, stated
explicitly in the report's own Methodology section, not just here. 5 new
tests (58/58 total): zero-lag matches the contemporaneous figure, the known
lead-lag construction resolves to the right lag and sign, correlate_pair
wires max_lag through correctly (and leaves it off when unset), and the
report renders the table. No new dependency.

## 2026-09-04 — significance testing, and what it changes about how to read the pairs

Every report in this analysis phase had carried the same disclaimer since the first
one: "No statistical significance testing... a coefficient alone is not proof of a
relationship." Closed that gap with `scipy` (first new dependency this project has
added since `pypdf`) -- `scipy.stats.pearsonr` replaces the separate `pandas.Series
.corr()` call everywhere a correlation is computed, since it returns the identical r
plus a p-value in one call rather than computing r twice through two libraries.

Every pair and every lag-scan point now carries a two-sided p-value (H0: no linear
correlation) and a plain "significant / not significant at 5%" label, computed by
`correlate.pearson_with_p`, which returns `(None, None, n)` below n=2 or for a
constant series -- same "undefined, not zero" treatment already used throughout this
module, not a new exception path.

**What it actually changed about how to read the existing 8 pairs**: not much shifted,
but two things sharpened. `GOV_REVENUE` vs `GOV_EXPENDITURE` (r=0.904, n=11) had been
flagged with "treat as descriptive, not confirmatory" purely because of its small
sample -- the p-value (<0.001) says the relationship is strong enough that even 11
points rule out "no relationship" convincingly; the earlier blanket small-n caveat was
more cautious than the number itself warrants. The opposite lesson showed up in
`REER`/`NEER` vs `CPI`: both read as "significant at 5%" (p=0.007, p<0.001) on
correlations of only -0.197 and -0.245 -- large n (186, 187) makes weak relationships
easy to detect, so "significant" here says nothing about size. Both `analysis/README.md`
and every report's own Methodology section now say this directly, with these two pairs
named as the live example, not a hypothetical one.

The lag scan's "strongest same-window reading" callout now shows its p-value too --
`OIL_PRICE` vs `OIL_EXPORTS_VALUE`'s lag+3 finding (r=0.746) comes in at p<0.001, which
is additional, real evidence for reading it as a genuine pattern rather than one of
seven lags landing high by chance. The report's own methodology text is explicit that
this is still not corrected for running multiple tests (one per pair, one per lag) --
scipy gives p-values, not a multiple-comparisons correction, and none was added.

6 new tests (64/64 total): pearson_with_p matches pandas' r exactly and handles n<2 and
constant-series edge cases without raising (scipy raises below n=2, returns nan+a
ConstantInputWarning for a constant series -- both now handled explicitly rather than
left to propagate), report formatting for p-values and the significance label, and the
new headline line renders correctly. requirements.txt gained `scipy>=1.11`.

## 2026-09-04 — Bonferroni correction, and it actually separates two pairs that looked alike

`analysis/README.md` had named this as the one gap left after significance testing
landed: "No multiple-comparisons correction (Bonferroni or similar) on the
significance tests, even though this report runs several of them." Closed without a
new dependency -- Bonferroni is arithmetic (divide alpha by the number of tests), not
a library call.

`report._count_tests` counts every distinct test a report actually represents: one
per pair's headline correlation, plus one per non-zero lag on the three pairs with a
lag scan -- a scan's own lag-zero point is the same test as that pair's headline, not
counted twice. Today's report: 8 pairs + 3 pairs x 6 non-zero lags = 26 tests, giving
a corrected threshold of 0.05/26 = 0.0019. Each result now states whether it survives
that threshold, but only when the uncorrected 5% test already passed -- a reading
that misses the easy bar trivially misses the stricter one too, so saying so twice
would be noise, not information. (Caught this exact redundancy in the first version
of the test for it, which asserted a Bonferroni clause on a non-significant p-value
and failed against the actual, more sensible behavior -- fixed the test, not the
code, once it was clear which one was right.)

**What it changed**: `REER` vs `CPI` (r=-0.197, p=0.007) reads "significant at 5%"
uncorrected but does *not* survive Bonferroni correction; `NEER` vs `CPI` (r=-0.245,
p<0.001), its near-twin by construction, does. The two had looked like duplicates of
each other from r alone -- the correction is what actually tells them apart. The
`OIL_PRICE` vs `OIL_EXPORTS_VALUE` lag+3 finding (r=0.746, p<0.001) survives too,
real additional confidence that it's a pattern and not one of 26 tests landing low
by chance.

1 new test (65/65 total) plus a fix to one existing one. `analysis/README.md` and
each report's own Methodology section now explain the correction directly, with
REER/NEER named as the live example rather than a hypothetical one.

## 2026-09-04 — seasonal decomposition, the next slice of the analysis phase

Asked for "seasonal decomposition and forecasting" together. Two background research
passes plus a Plan-agent design pass ran first, and both converged on shipping
decomposition alone: a full sweep of all 247 monthly+quarterly indicators' actual
processed CSVs (not assumed) found only **4** indicators genuinely economically-seasonal
with enough dense, gap-free history for STL to mean anything -- `CPI`, `EXPORTS`,
`IMPORTS`, `GDP_NOMINAL`. The "obvious" candidates -- industrial production, retail
trade, construction, tourism -- are all brand-new series with 3-5 data points, onboarded
in just the last few months, unusable despite being exactly what you'd reach for first.
Forecasting is a comparably-sized second design (backtest methodology, model choice,
the WEO-forecast-year guardrail `analysis/README.md` already warned about) -- bundling
both would mean reviewing two independent designs in one pass for no size reason: 4
targets is smaller than the correlation phase's own opening commit (8 pairs, 12 files).

`statsmodels>=0.15` is the first new dependency since `scipy`. Verified installable
before committing to the design (`pip install --dry-run`): a prebuilt wheel exists for
this environment's Python 3.14, no compilation, no conflicts against the existing
numpy/pandas/scipy.

**New shared module, not feature-local**: `scripts/analysis/timeseries.py::prepare_level`
carries the same decumulation/lifecycle/forecast-cutoff guardrails
`correlate.prepare_indicator` already has, but returns the level as-is rather than a
growth-rate transform (STL separates trend/seasonal/residual out of the level itself;
growth-rate-ing first would hand it an already partially-deseasonalized series). Built
shared, not folded into `decompose.py`, specifically so the next slice (forecasting)
reuses it without a third copy-paste -- this is what actually implements the
contamination guard the README already promised, not just names it. One new guardrail
beyond what correlation needed: after decumulation, the series is reindexed onto a
regular calendar grid and refused if that reveals a gap -- all 4 targets are gap-free
today, but the pipeline re-runs daily, and this is what keeps that true going forward.

`scripts/analysis/decompose.py`: STL (`statsmodels.tsa.seasonal.STL`), `robust=True`
fixed for every target (each window contains at least one large transient shock -- 2020
COVID, the 2022 KZT devaluation -- and a non-robust fit would let one anomalous period
distort the seasonal estimate for that calendar position across every year). Reports the
average seasonal effect by calendar month/quarter (12 or 4 rows, not a dump of every
observation), trend direction, and seasonal strength via the standard Hyndman &
Athanasopoulos measure (`max(0, 1 - Var(resid)/Var(seasonal+resid))`, not
`Var(seasonal)/Var(original)` -- the naive version would be dominated by trend for
`GDP_NOMINAL` specifically). A `MIN_CYCLES=3` guardrail (stricter than STL's own ~2-cycle
minimum) refuses a target outright rather than decomposing it with a louder caveat.

**Verified, not assumed** -- ran the real script against the live data before writing
anything about its output: `GDP_NOMINAL` comes back with seasonal strength 0.985, Q4
running far above Q1-Q2 every cycle -- the same Q3-to-Q4 pattern the outlier-check work
found independently weeks ago while fixing `validate_outliers`'s cumulation-awareness,
now confirmed a second way. `IMPORTS` (0.688) shows meaningfully more seasonal structure
than `EXPORTS` (0.204); `CPI` is weakest of the four (0.174) once the 2022 devaluation's
inflation spike is downweighted by `robust=True` rather than read as a permanent
November/December effect. Caught and fixed two real bugs from that live run before
trusting the report: a duplicated "rose, rose" in the trend-direction line, and
unreadable 13-digit `GDP_NOMINAL` figures with 3 decimal places of false precision --
both fixed (thousands separators, 2 decimals uniformly) and reverified.

The STL-recovery test is worth naming: a synthetic 8-year series with a *known*,
deliberately irregular seasonal pattern (not a symmetric sine, which could mask an
off-by-a-few-months alignment bug) recovers every month to within 0.05 of the true value
and seasonal_strength=1.0 -- checked by actually running it during implementation, not
assumed from the formula being "obviously correct."

22 new tests (87/87 total): `test_timeseries.py` (guardrails, including the new gap
check), `test_decompose.py` (the seasonal-recovery test, `_variance_explained` hand-
computed against real arithmetic, guardrail propagation, report rendering),
`test_seasonal_targets_config.py` (mirrors `test_pairs_config.py`, plus a
period-matches-real-frequency check `pairs.py` doesn't need). `transformations.py`'s
`seasonal_adjust_placeholder` got a docstring-only update pointing at where the real
implementation actually lives (`git diff` confirms no behaviour change) -- it stays a
documented no-op rather than a thin pandas-wrapping stub, since `transformations.py` is
deliberately pandas-free and STL genuinely needs a date-indexed `pandas.Series` plus
`statsmodels` itself.

Deliberately out of scope: forecasting (the named next slice -- `timeseries.py` is
already built for it to reuse), any indicator beyond the 4 verified targets, charting
(the calendar table is useful without one), CI wiring, `project_knowledge/`/Claude
Project sync (same open decision the correlation phase already deferred).

## 2026-09-04 — forecasting, closing out the "seasonal decomposition and forecasting" request

The deferred second half of the request decomposition shipped alone above. Same 4
curated targets (`CPI`, `EXPORTS`, `IMPORTS`, `GDP_NOMINAL`), independently
re-justified in a new `scripts/analysis/forecast_targets.py` against this pass's own
guardrail rather than inherited from `seasonal_targets.py` -- the same "a different
pass's decisions aren't inherited" split every override dict in this codebase already
keeps. `scripts/analysis/timeseries.py::prepare_level` is reused exactly as built
(`git diff` confirms zero changes to it, `transformations.py`, `requirements.txt`, or
`test_timeseries.py`) -- this is the payoff of building it shared during the
decomposition slice instead of folding it into `decompose.py`.

**Model choice, verified before committing to it**:
`statsmodels.tsa.exponential_smoothing.ets.ETSModel`, fixed spec ETS(A,A,A) --
additive error, additive trend, additive seasonal -- not the classic
`statsmodels.tsa.holtwinters.ExponentialSmoothing`. Ran both during planning: the
classic implementation's fitted result has no `get_prediction()`, only `.simulate()`
(manual quantile-taking needed for an interval, and a bare int as `rng=` throws a live
`FutureWarning` on the installed statsmodels 0.15.0). `ETSModel.fit(disp=False)` gives
`get_prediction(...).summary_frame(alpha=0.05)` with clean `mean`/`pi_lower`/`pi_upper`
columns, closed-form for this additive spec. **Two fits per target**: a *backtest* fit
trained on all but the last `horizon` observations, scored (MAE/RMSE/MAPE) against the
real, already-known holdout actuals; a separate *forward* fit trained on the full
series, forecasting `horizon` periods beyond the last real observation with a 95%
interval -- labeled UNVERIFIED in the report, since no held-out actual exists for those
periods by construction. `horizon` is 12 for monthly targets, 4 for quarterly
(`PERIOD_TO_HORIZON`, a one-year-ahead framing for both). `MIN_CYCLES=3` gates the
post-holdout training length this time, not the full series -- independently
redeclared in `forecast.py`, not imported from `decompose.py`, same reasoning as
always: it gates a different quantity here.

**A real bug found during planning, not assumed away**: the level `prepare_level`
returns has no `.index.freq` set, so `ETSModel` warned on every single fit ("No
frequency information was provided..."). Verified independently before accepting the
fix, not just trusting the planning pass's claim: `warnings.simplefilter("error")`
around the fit (any warning would raise) fired zero warnings after adding
`s = s.asfreq(timeseries.FREQUENCY_OFFSET[meta["frequency"]])` right after
`prepare_level` returns, with identical values and length confirmed before/after.
Reuses the shared `FREQUENCY_OFFSET` constant directly -- it has to be the exact grid
`prepare_level`'s own gap-check already validated, not a second value that could drift
from it. **A second bug found while reading the live-generated report, not by any
test**: the training-window line read "Training window: 2011-01-01 .. 175
observations." -- a count sitting where an end-date belongs, inconsistent with the
adjacent Holdout line's `start .. end (count)` format. Fixed by adding `train_start`/
`train_end` fields to `BacktestMetrics`, populated from the training split's own index,
and reverified the fix changed only the rendering, not the underlying numbers (MAPEs
identical before/after to 2 decimals).

**Verified, not assumed** -- ran the real script against the live data before writing
anything about its output: CPI backtest MAE=0.27 RMSE=0.36 MAPE=0.27% (n=187,
train=175, the deepest training-length margin of the four at 4.86x); EXPORTS
MAE=735,042.76 RMSE=1,046,230.93 MAPE=10.54% (n=90, train=78, tightest margin at
2.17x, and per the decomposition pass also the least seasonal structure of the four --
seasonal strength 0.204); IMPORTS MAE=464,109.00 RMSE=583,477.33 MAPE=8.10% (same
construction and margin as EXPORTS); GDP_NOMINAL MAE=1,656,615,106,823.13
RMSE=2,038,155,631,710.74 MAPE=3.57% (n=66, train=62, 5.17x margin, despite forecasting
raw 13-digit KZT figures). No pass/fail threshold on any of these -- every MAPE is
reported as-is, EXPORTS' double-digit figure included, matching this project's
"report the number, don't hide it" pattern throughout.

The synthetic-recovery test is worth naming, same spirit as `decompose.py`'s: an
8-year, zero-noise series with a known, deliberately irregular (non-sinusoidal)
seasonal pattern and a linear trend recovers a near-exact backtest (MAE/RMSE both
~0 to 4 decimal places) -- `ConvergenceWarning` suppressed only inside this one test
(a fully deterministic series is a known statsmodels MLE edge case, verified none of
the 4 real targets ever trigger it, so production code leaves it unsuppressed).

19 new tests (106/106 total): `test_forecast.py` (MAE/RMSE/MAPE hand-computed against
`actual=[10,20,30]`/`forecast=[12,18,33]`, the synthetic-recovery test, all 4
guardrails -- below-minimum training length, period-vs-frequency mismatch,
horizon-vs-period mismatch, unwrapped `timeseries.SeriesGuardrailError` propagation --
and report-rendering assertions including the UNVERIFIED label and the corrected
training-window date-range format), `test_forecast_targets_config.py` (mirrors
`test_seasonal_targets_config.py`, plus a horizon-matches-`PERIOD_TO_HORIZON` check and
a test that loads the real unified dataset and statically re-verifies each target's
post-holdout training length still clears `forecast.MIN_CYCLES * period` -- the same
quantity the runtime guardrail checks, caught here if a target's history ever shrinks).

Deliberately out of scope: `STLForecast`/`SARIMAX` as alternative models (verified
working during planning, not built -- a second hyperparameter set for no clear v1
benefit), automatic model-order selection, damped trend, multiplicative
seasonality/error, any target beyond the 4, CI wiring,
`project_knowledge/`/Claude Project sync (same deferred decision as decomposition),
multi-step-ahead accuracy decay (one MAE/RMSE/MAPE per target across the whole
holdout, not broken out by how many periods ahead -- a real, named, unanswered
follow-up question).

## 2026-09-04 — charting, visualizing both analysis passes' output

Asked what's next after forecasting shipped; recommended charting since both passes'
own docs already named it as a natural follow-on "once this output's shape has been
reviewed" -- it had been reviewed twice by then. Scope confirmed before starting:
decomposition + forecasting only, not the correlation pass's lag scans. Went through
Plan Mode again -- an Explore agent read the 4 decomposition-side files in full, a
Plan agent designed and partially verified the approach against live data (both
read-only), and I independently re-read the report/CLI files myself and re-verified
every cited line number before writing the plan.

**Zero changes needed to `decompose.py`** -- `seasonal_by_period` (the 12/4-row
table the report already renders) was already everything a seasonal-effect bar chart
needs. Confirmed live before committing to this: re-running `decompose.run_all()`
reproduced the exact already-shipped seasonal strengths (CPI 0.174, EXPORTS 0.204,
IMPORTS 0.688, GDP_NOMINAL 0.985). `forecast.py` needed two small, free additions --
a new `HistoryPoint(date, value)` dataclass, a `history` field on `ForecastResult`,
and a `predictions` field on `BacktestMetrics` -- retaining two values
(`s`, the prepared series, and `backtest_forecast`) that `forecast_target()` already
computed and previously discarded once reduced to MAE/RMSE/MAPE. Not new modeling
work: a forecast chart with no historical context can't show whether a forecast
looks plausible relative to where the series came from, and the backtest's own
predicted values are the visual form of what "backtest" means. Verified live during
planning: capturing `s` and `backtest_forecast` for CPI reproduced the exact
already-shipped backtest MAE (0.2748380824808585) from the captured values
themselves, and grep confirmed only 2 real construction sites exist for
`BacktestMetrics(`/`ForecastResult(` in the whole repo (`forecast.py` and
`tests/test_forecast.py`'s `_sample_result()`) -- the "adding a required dataclass
field breaks an existing fixture" gotcha that has hit this project a few times now
had a fully known, small blast radius here.

`matplotlib>=3.11`/`pillow>=12.3` are the new dependencies. Verified installable via
dry-run during planning, then actually installed for real and smoke-tested headless
(`matplotlib.use("Agg")`, real `savefig`, real `PIL.Image` open, real
`plt.close(fig)`/`get_fignums()` check) before writing any chart-rendering code --
zero warnings under `warnings.simplefilter("error")`. New shared
`scripts/analysis/charts.py` (mirrors `timeseries.py`'s shared-plumbing role):
`chart_filename()` (pure naming, importable by the zero-I/O report modules without
pulling in matplotlib.pyplot), `add_disclaimer()` (a small "DERIVED, NOT SOURCED"
caption stamped into every chart image itself -- a PNG can be shared standalone,
disconnected from its report's surrounding disclaimer text, and this project has
been strict everywhere else about that exact risk), `save_figure()` (stamps the
disclaimer, saves, and closes the figure -- matplotlib leaks every created figure
until `plt.close()` runs). Two new feature-local chart-builder modules,
`seasonal_charts.py`/`forecast_charts.py`, each a thin `render_target_chart()` +
`render_all()` pair, called from `decompose_seasonality.py`/`forecast_series.py`
before the report string is built (so the markdown image link's target already
exists by the time it's referenced). `seasonal_report.py`/`forecast_report.py`
stayed genuinely zero-I/O -- they only import `charts.chart_filename`, never
`charts.save_figure`.

**Verified, not assumed** -- ran both real scripts end to end after wiring: identical
MAPE/seasonal-strength numbers as before (confirms the new fields changed nothing
about the underlying computation, only what's retained), 8 real PNGs written,
~394KB total (seasonal charts ~21-27KB each, forecast charts ~67-75KB each at
DPI=120). Opened the real generated CPI and GDP_NOMINAL charts from both passes
before trusting them -- same "read the live output before committing" discipline
that caught 2 real bugs in the decomposition/forecasting report text earlier this
session. All four looked right: CPI's seasonal bar chart shows the winter-high/
summer-low pattern the report text already described; CPI's forecast chart clearly
shows the 2015-16 and 2022 devaluation spikes, a backtest line tracking the actual
closely, and a widening 95% band in the UNVERIFIED region; GDP_NOMINAL's forecast
chart rendered its 13-digit KZT scale as a clean `1e13` axis offset with no extra
formatting code needed, and its sharp annual Q4 spikes (matching the 0.985 seasonal
strength already reported) are visually obvious in both the actual and backtest
lines.

7 new tests (113/113 total): `test_charts.py` (naming convention,
`save_figure`/`add_disclaimer` against real rendered figures, a subprocess-based
check that importing `charts` alone never pulls in `matplotlib.pyplot`), one new
chart-render test each in `test_decompose.py`/`test_forecast.py` (real synthetic
data through the real mechanism, rendered, checked as a valid non-trivial-size PNG
via Pillow), plus `test_forecast.py`'s `_sample_result()` fixture and its
deterministic-recovery test extended for the two new required fields. `git diff
scripts/analysis/decompose.py` confirmed empty, matching the zero-change claim.

Deliberately out of scope: interactive/HTML charts (matplotlib static PNGs match
this project's markdown-report-centric output model); unit-aware y-axis labels
(`config/indicators.yaml` does carry a `unit` field, but matplotlib's default axis
formatting was already sufficient in every real chart checked, including
GDP_NOMINAL's 13-digit scale); a chart retention/cleanup policy (would contradict
the deliberate never-deleted convention the `.md` reports already use, and isn't
worth building before there's a real reason to).

## 2026-09-04 — lag-scan charts, closing out the charting slice's one deferral

Asked to continue after the decomposition/forecasting charting slice shipped.
That slice had explicitly deferred the correlation pass's lag scans as a
"different, smaller-population output shape" -- re-read `pairs.py`, `correlate.py`,
`report.py`, and `analyze_correlations.py` in full before touching anything (not
relied on memory from earlier this session) to confirm the real current field
names and structure rather than risk a stale assumption.

**Zero changes needed to `correlate.py`** -- `PairResult.lag_profile` (a list of
`LagPoint(lag, r, p, n)`) already carried everything a lag-scan chart needs, the
same zero-change situation `decompose.py` was in for the first charting slice, and
unlike `forecast.py`'s two required field additions there was no discarded
intermediate value to retain here at all. New `scripts/analysis/lag_charts.py`
reuses the shared `charts.py` module exactly as-is (`chart_filename`,
`save_figure`, `add_disclaimer` -- none of it needed touching for a third pass),
following the established bar-chart visual language from the seasonal-effect
chart (discrete x positions, zero line, sign-colored bars) rather than the
forecast pass's line-chart style, since a lag scan is a small number of discrete
shifts (7 points, -3..+3 for all 3 scanned pairs today), not a continuous time
series. Only pairs with `max_lag > 0` (3 of 8: `OIL_PRICE` vs `EXCHANGE_RATE`, vs
`OIL_EXPORTS_VALUE`, vs `OIL_EXPORTS_VOLUME`) get a chart -- `render_all` filters
this, and `report.py`'s `_chart_embed` is only called inside the same
`if result.lag_profile:` guard that already gates the existing lag table.
`report.py` stayed genuinely zero-I/O (only imports `charts.chart_filename`,
never `charts.save_figure`), matching `seasonal_report.py`/`forecast_report.py`'s
precedent exactly. `_pair_section` gained a `run_date` parameter threaded down
from `build_report`, which every existing test already passes as a keyword
argument -- confirmed zero existing tests call `_pair_section` directly, so this
signature change broke nothing.

A small defensive branch worth naming: a `LagPoint` can have `r=None` (fewer than
2 paired observations after the shift, or a constant series) -- `render_pair_chart`
filters those out of the bars entirely (never plots a misleading 0-height bar for
"undefined") and annotates the count of skipped lags directly on the chart. None
of the 3 real scanned pairs hits this in practice (verified via the real run
below), so it's covered by a dedicated test with a directly-constructed
`PairResult`, not real data.

**Verified, not assumed** -- ran the real script after wiring: identical r values
as before (0.063/-0.170/-0.048 for the three lag-scanned pairs' contemporaneous
readings, confirming the change touched nothing about the computation), exactly 3
charts written (matching the 3 pairs with `max_lag > 0`), ~83KB total (~26-31KB
each). Opened the real `OIL_PRICE` vs `OIL_EXPORTS_VALUE` chart before trusting
it: it visually reproduces the exact pattern this project's own `analysis/
README.md` already described in words from the original lag-scan work --
near-zero/negative bars around lag 0, rising to r≈0.75 at lag +3 -- same
"read the live output before committing" discipline used throughout this session.

5 new tests (118/118 total), all in `test_correlate.py` (no new test file, matching
how the first charting slice extended `test_decompose.py`/`test_forecast.py`
in place rather than adding parallel chart-only files): `render_pair_chart`
returns `None` for a pair with no lag scan; writes a real, valid PNG for a real
`correlate_pair()` result; skips undefined lag points without crashing or
mis-plotting them; `render_all` returns paths only for the pairs that actually
got a chart; the report embeds the chart image link only for a pair with a lag
scan, never for one without. `git diff scripts/analysis/correlate.py
scripts/analysis/pairs.py` confirmed empty, matching the zero-change claim.

Deliberately out of scope: everything the first charting slice already scoped out
(interactive/HTML charts, unit-aware y-axis labels, a chart retention/cleanup
policy) applies here too, unchanged.

## 2026-09-14 — model sync, phase 0: a contract between the Excel GDP model and the unified dataset

The analyst's Excel GDP model (`1_Model_GDP_p_a_2025_…_rev_2026-09-14.xlsx`, kept
on Yandex.Disk, not in this repo) had just been brought to BNS facts for 2024-2025
by hand, from 40 BNS dynamic tables plus World Bank, IMF and NBK series. Comparing
what the model needs with what this pipeline already publishes showed 29 indicator
groups: 5 fully covered, 11 only as national totals, 13 absent (everything by
section or by region, natural volumes, World Bank prices, exports by commodity).
This entry is the first of six planned phases: make the part that already matches
flow from the pipeline, and make any later disagreement visible.

**What was added.** `config/model_map.yaml` — one entry per pipeline variable (21
entries, 22 cell targets) naming the workbook cells that should carry its annual
value, the annualisation rule (`last`, `mean`, `december`, `sum`), the unit scale
(the pipeline stores tenge, the model млн ₸) and a tolerance. `scripts/model_sync.py`
reads the workbook twice (formulas and cached values), annualises the unified series
and prints one line per cell and year. The one design rule worth stating: a cell that
holds a formula is a CONTROL — compared, never written, because the model computes it
— and only a cell that holds a number is an INPUT that `--apply` may rewrite. So the
loader can never replace the model's own logic with a pasted value. `--apply` writes
through a private Excel instance (`scripts/lib/excel_apply.ps1`, the same applier used
for the manual update: full recalculation, save-as to `--out`, never in place), puts a
comment on each written cell naming the variable, source and previous value, and
appends the change to the model's own «Журнал_правок» sheet. This step is a local,
Windows-only tool and is deliberately not wired into `update_all.py`.

**Verified, not assumed.** The first real run against the model: 111 checks, 107
already equal, 0 control mismatches, 0 missing, 4 input differences — and all four
were real stale cells, not loader noise: employed persons and the average wage for
2023 on the «Прогнозы ЦГО» sheet still held the old ЦГО estimates (8 930.5 thousand
vs BNS 9 081.92; 349 748 vs 364 295 tenge), and the 2023-2024 annual exchange rate
came from a different averaging than 2025 (456.31/469.21 vs the daily mean
456.79/469.02; 2025 already was the daily mean). Applied through `--apply`: the
model's «Контроль» sheet (GDP, GVA, deflators, 20 sections, 2023-2030) did not change
by a single cell, which confirms the fact-year deflators no longer depend on those
rate cells; the re-run reports 111/111 equal. Two findings recorded in the map's
comments rather than mapped: `SUBSIDIES` is not subsidies on products (980.7 bn ₸ in
2023 against BNS's 339.6 bn; `TAXES_ON_PRODUCTS` does match), and the quarterly
`GDP_NOMINAL` is cumulative within the year, so the annual `GDP_INCOME_METHOD` is the
series to use for nominal GDP.

9 new tests in `tests/test_model_sync.py` (127/127 total): the four annualisation
rules only ever see observations dated inside the requested year and return `None`
rather than a fabricated value for an absent one; an unknown rule is an error, not a
default; scale-then-offset; year-header parsing ignores strings and booleans; a
formula cell can never reach the `diff` status; `build_ops` writes only `diff`
inputs and journals each; and `model_map.yaml` names only variables that exist in
`indicators.yaml`.

Deliberately out of scope, for the later phases: an item dimension (section / region)
in the unified data, which is what 24 of the 29 indicator groups need; new BNS
fetchers for the 40 tables; World Bank and EIA as agencies; exports by commodity from
the trade file already downloaded; a `manual_inputs.yaml` for forecasts that are
assumptions, not facts.

## 2026-09-14 — model sync, phase 1: national accounts by section, component and ownership form

The model's core is a breakdown — GVA by ОКЭД section, by industry division, GDP by
expenditure component, income components by section, the non-observed economy, GVA
by form of ownership — and `macro_long.csv` cannot hold one, because its contract is
one value per (date, variable). So this phase adds a parallel item-level layer with
the same rules rather than bending the existing one: `config/dims.yaml` (16 datasets
from 13 BNS dynamic tables), `scripts/fetchers/bns_dims.py`, `scripts/lib/dims.py`,
`scripts/update_dims.py`, `data/processed/dims/<id>.csv`, `metadata/bns/<id>.json`,
revisions keyed on (date, item), and `data/unified/macro_dims_long.csv` (`macro_long`'s
columns plus `item_code`, `item_name`; 5 682 rows on the first run). `update_all.py`
runs it after the agency updaters and rebuilds the dims file with the rest.

**Why the xlsx export, not the JSON cube.** Every table's JSON cube was downloaded and
inspected first, the way the existing BNS fetchers read theirs. It is not the same
data: 4439 and 4435–4437 carry only regional/national totals there (no sections, no
components), 4453 stops at 2024 while the xlsx has 2025, and 4446/4448 return 404.
The xlsx export is the file the Excel model was hand-loaded from on 2026-09-14, which
also made it possible to test the parsers against ~2 000 already-verified cells (below).
Three sheet layouts cover everything (`periods_across`, `region_blocks`,
`year_subcolumns`); parsers find header rows by content, take only the "YYYY год"
columns (quarterly columns are year-to-date), date annual values 31 December like the
other annual BNS series, and resolve every data label through a dictionary
(`dictionaries/okved_sections.csv`, `dictionaries/expenditure_items.csv`). A label that
matches no entry — the event that must not pass silently when BNS renames or adds a
line — raises `StructuralChangeError` with the unmatched labels listed.

**Three parser defects the first live run caught, all mine.** BNS writes
«Косвенно-измеряемые услуги» with a hyphen (dictionary regex fixed to accept both);
the income tables label quarters "1 квартал 2025 года", which *contains* "2025 год",
so an unanchored year search took Q1 for the annual value — the compensation total
for 2025 came out as 8.8 trn instead of 49.4 trn (regex now anchored at the start of
the cell); and the expenditure volume index publishes no index for net exports,
inventories or valuables (11 items, not 15 — the minimum-items guard was set from the
nominal table). After the fixes: 16/16 datasets ok, 153/153 tests.

**Verified, not assumed** — `model_map.yaml` gained 17 item-level mappings (the model's
own «Факт_БНС» input sheet read through its code column, plus the section totals,
the МКИ sheet, the income sheet with one column block per component, the NOE sheet,
and the ownership sheet over 2010–2025) and `model_sync.py` learned `dims_variable`
entries, explicit `year_columns` for text-headed sheets, and `item_column` scanning.
Against the model as it stands: 2 077 checks, 2 019 equal, 0 input differences,
0 control mismatches, 58 "missing" — all of them ownership cells that BNS leaves
empty (the phenomenon is absent) and the model holds as 0; the loader reports the
absence rather than inventing a zero. Two contract corrections came out of the run and
are recorded as comments in the map: BNS's «Итого по отраслям» in table 4452 includes
the net-taxes row, so it equals the model's income-method GDP (row 30), not the sum of
sections (row 27); and the model's aggregate volume indices are chained in fixed 2023
prices, which sits 0.2 p.p. from BNS's previous-year-price aggregate in 2025 — a known
property, so that control's tolerance is 0.25 rather than 0.15.

27 new tests (153 total): the three parsers on synthetic grids replicating the live
layouts, the structural-change path on an unknown label, dictionary uniqueness and
every canonical name resolving only to its own code, label variants actually seen in
BNS files (hyphenated, unspaced, footnoted), duplicate (date, item) rejection,
item-keyed revisions, the dims long format extending the scalar one, and the
`model_sync` extensions (code-column scanning with aliases, dims loading).

Deliberately out of scope: the regional dimension (phase 2 — the `region` column
exists in both long files but only ever holds `national`); `DATA_CATALOG.md`, which
is generated from `indicators.yaml` and does not yet list the item-level datasets;
quarterly year-to-date values from these tables (skipped, not stored); and the
outlier warnings on small NOE shares, which are warnings by design.

## 2026-09-14 — model sync, phase 2: the regional dimension

The model's production block is 20 section headings each followed by 21 region rows
(the 20 regions of 2022 plus the closed Южно-Казахстанская), and its «Факторы» sheet
carries population, labour force, employment and unemployment by region. Until now
`region` in both unified files only ever held `national`. This phase fills it.

**What was added.** `dictionaries/regions.csv` — 22 codes with one regex each, matched
on a normalised label that folds the spellings BNS actually uses across its tables:
«Акмолинская», «Акмолинская область», «АКМОЛИНСКАЯ ОБЛАСТЬ», «Область Абай3)»,
«З-Казахстанская», «Жетісу»/«Жетысу», «Ұлытау», «г.Алматы»/«г. Алматы»/«Г.АЛМАТЫ»,
with Kazakh letters mapped to Russian shapes, footnote digits dropped and district
rows («Абайский район», «Кокшетау г.а.») matching nothing. `lib/dims.py` gained the
`region` column throughout (processed, revisions keyed on (date, region, item),
unified). `fetchers/bns_dims.py` gained a fourth layout (`group_blocks`, for the
population table's «Все население / Городское / Сельское» blocks with their sex
sub-blocks), region rows for `periods_across` and `year_subcolumns`, all-regions
mode for `region_blocks`, per-dataset `label_overrides`, and `strict: false` for
sheets that also list districts. 17 new datasets in `config/dims.yaml` (34 in all,
24 589 unified rows, 22 regions): ВРП and GVA by section and region (5927), the
regional GVA volume indices (450904) and the ВРП volume index (5926), average
population by region × settlement type × sex (6576), the labour market by region
(102790–102800: labour force, employed, unemployed, employees, self-employed,
unemployment rate), employment by BNS group by region (443430/435/438), employment
by section (5831), and fixed capital investment by region and by section with its
volume indices (5546/5547/5549). `model_map.yaml` gained 21 regional mappings and a
`blocks` form (item -> row range of region rows, names resolved from the sheet);
`model_sync.py` treats an EMPTY input cell as fillable — it was reported as "missing"
before, which hid the 80 empty regional cells of 2024–2025.

**Parser defects the live run caught, all mine again.** BNS wraps column headers
mid-word with a hyphen («Горнодобы-вающая», «промышлен-ность» in 450904), so a
hyphen between two letters is now dropped in normalisation and the dictionary
regexes accept an optional hyphen; the 2010–2018 sheet of 5927 names the ВРП column
«Всего» and carries КИУФП (FISIM) — dataset-level overrides; period rows in 450904
carry footnotes («20211)»), so that dataset's year regex allows one; and the
investment-by-section table has no «%» column for 2003, which the sub-column parser
now detects instead of reading 2004's value as 2003's index.

**Verified, not assumed** — 184/184 tests (14 new: region labels seen in BNS files and
in the model, the group-blocks parser, region rows in both row-wise layouts, the
missing-sub-column case, hyphenated and Latin-lettered labels, region-keyed
revisions). Against the model: 5 143 checks, 4 753 already equal, 105 differences on
input cells, 116 control mismatches, 169 "missing". The 105 were applied through
`--apply` (the model's «Контроль» sheet did not change by a cell): 22 are BNS's
current 2023 regional population — small revisions plus a reclassification of
51 837 people in Алматинская from urban to rural; 41 are the regional unemployment
rate, empty for 2024–2025 in the model, plus Восточно-Казахстанская 2023, which held
the national 4.6 instead of BNS's 3.4; 40 are regional self-employment 2024–2025,
also empty; and 2 are mining volume indices for Astana and Almaty 2023 where BNS
publishes 0 and the model had nothing. Re-run: 4 858 equal, 0 differences. The 169
"missing" are the closed Южно-Казахстанская rows (63 + 33 + 15) and the BNS-empty
ownership cells already known; nothing was invented for them. The 116 control
mismatches are two findings for the model's author, not the loader's: regional
employment and unemployment for 2024–2025 are formulas in the model (labour force
minus an estimated unemployment) and sit up to ±0.2 % from BNS's published regional
figures; and employment by section is derived in the model from the BNS group totals,
while BNS publishes it directly (5831) — differences reach 29 thousand in section S.

Deliberately out of scope: replacing those formulas with facts (the loader never
overwrites a formula; the author decides); the 2010–2017 sheet of 450904 and the
2013–2018 sheet of 5931, parsed but not mapped to the model; forestry and fishing
volume indices by region (458550/458663 — the model has no rows for them);
`DATA_CATALOG.md` still lists scalar indicators only.

## 2026-09-14 — model sync: the author's two employment decisions, as a contract flag

The model's author decided that regional employment and unemployment for 2024–2025
and employment by section are facts, not model logic. Rather than a one-off script,
`model_map.yaml` gained a per-mapping `replace_formulas: true`, and `model_sync.py` a
matching `Check.replace_formula`: with the flag, a formula cell that disagrees with the
pipeline is reported as `diff` and `--apply` may overwrite it; without it the default
holds — formulas are only ever compared. The decision is therefore visible in the
contract, next to the mapping it applies to, with a comment saying who decided and when,
and every replaced cell carries a comment and a journal row saying the formula was
replaced by a fact.

Applied: 116 cells — regional employed and unemployed 2024–2025 (the model had
estimated unemployment as labour force × the NATIONAL rate and employment as the
remainder), and employment by section 2023–2025 from BNS 5831 (the model had derived
sections from group totals; the sums over sections stay formulas, and the industry
subtotal now agrees with 5831 to the unit). «Контроль» unchanged; the only sheet that
reads these cells is labour productivity, which now rests on published figures.
Re-run of those mappings: 183 equal, 0 differences, 0 control mismatches.

## 2026-09-14 — model sync, phase 3: physical output, production indices, grain

**What was added.** Six datasets (40 in all, 39 387 unified rows): industrial output in
physical units by product and region (5814 — the model's physical-output rows under the
industry nodes are labelled exactly as this table labels its products, so
`dictionaries/products.csv` is that list: coal, oil, gas, ores and concentrates,
foods, beverages, textiles, fuels, electricity, heat, water); the industrial production
index by activity (5792, 53 rows — `dictionaries/industry_divisions.csv`, ОКЭД
divisions and groups); the agriculture volume index by ОКЭД activity (8150, codes from
the sheet); and grain harvest, sown area and yield by region (8160/8154/8166). Parser
additions: `product_blocks` (product label row, then the country and producing
regions), `group_blocks` generalised to labels in column A and to skipping crop groups
the dictionary does not name, a `code_col` for tables that carry their own codes, and
legacy `.xls` reading through xlrd — five of these tables are OLE2 files, not zip-based
xlsx, and the first live run failed on all five with "File is not a zip file" until the
format was detected from the file signature rather than the download name.

**Verified, not assumed.** Seven new mappings: the physical-output rows of the ВДС
sheet (31 products), the oil and gas fact rows of «Прогнозы ЦГО», table 2 of «Факт_БНС»
(the raw BNS index behind every lowest-row ИФО of sections A, B, C, read through the
sheet's code column with the model's own numbering for non-ferrous metallurgy and
casting aliased to ОКЭД 24.4/24.5), and the grain harvest row with its 21 region rows.
First run: 168 equal — every 2023 physical value and all 72 raw indices in table 2
matched to the last decimal, which is the strongest test the parsers could get — 57
differences, 0 control mismatches, 9 missing. Applied: 55 empty 2024–2025 physical-
output cells filled, and the 2023 oil and gas fact rows on the ЦГО sheet refined from
the ministry's rounded 89.9 / 59.1 to BNS's 89.977 млн т / 59.458 млрд м³. «Контроль»
unchanged. Re-run: 225 equal, 0 differences. The 9 missing are BNS-confidential or
absent cells (bauxite 2024–2025, asbestos 2025, grain in regions that grow none) —
nothing invented.

Deliberately out of scope: the coal and electricity fact rows of «Прогнозы ЦГО», which
follow the ministries' definitions (2023: 112 vs BNS 116.4 млн т; 112.8 vs 113.6 млрд
кВт·ч) and need a stated conversion rule before they can be mapped; oil production by
field (ministry data, not BNS); crop-level sown area from 466568; the regional
detail of 5814 (loaded, 22 regions, but the model has national rows only).

## 2026-09-15 — model sync, phase 4: world prices from the World Bank and the EIA (two new agencies)

**What.** The GDP model's world-price block («Внешние и внутренние факторы»: 46 annual
commodity prices in rows 65–124, 16 price indices in rows 146–161, the World Bank and EIA
Brent forecasts in rows 5 and 4) was the last fact block still hand-loaded. It now comes
from two new pipeline agencies:

- `wb` — World Bank Commodity Markets. Four item-level datasets in `config/dims.yaml`:
  `WB_COMMODITY_PRICES_ANNUAL` (69 Pink Sheet series, 1960–2025, 4 099 rows),
  `WB_COMMODITY_INDICES_ANNUAL` (16 indices 2010=100, 1 056 rows),
  `WB_COMMODITY_PRICE_FORECASTS` and `WB_COMMODITY_INDEX_FORECASTS` (the CMO forecast
  table's `2026f`/`2027f` columns only: 92 and 32 rows, April 2026 vintage). Plus one scalar
  series beside the IMF's APSP: `OIL_PRICE_BRENT`, monthly Brent from the Pink Sheet
  (800 points, 1960-01 – 2026-08, `scripts/update_wb.py`).
- `eia` — U.S. Short-Term Energy Outlook. `EIA_STEO_PRICES`: Brent and WTI spot, monthly
  history and forecast from `STEO_m.xlsx` (144 rows, 2022-01 – 2027-12; September 2026
  release, last historical month 2026-08; months after it carry `transformation: forecast`).

**How the files are reached — verified, not remembered.** The CMO page links its files on
thedocs.worldbank.org and the document id in the path changes every release: the link the
model had been loaded from (…-0350012021) is the January 2025 vintage and ends in 2024;
the current one (…-0050012026, "Updated on September 02, 2026") ends in 2025. So
`scripts/fetchers/wb.py` reads the page at run time (plain GET, 200, 56 KB) and takes the
links from it, with the last confirmed link as the fallback and the manifest saying which
was used. The forecast table is linked as a PDF; the xlsx sits at the same path (checked
for April 2026). EIA's `xls/2tab.xlsx` and `STEO_a.xlsx` answer 404; the whole monthly
workbook `xls/STEO_m.xlsx` is what exists and is read (sheets `Dates`, `2tab`).

**Codes.** Neither World Bank file carries a mnemonic row any more, so
`dictionaries/wb_commodities.csv` (69, with `name_en` and `unit`) and
`wb_commodity_indices.csv` (16) define the codes, modelled on the Pink Sheet mnemonics,
with one regex per series matching the labels of both the history file and the forecast
table ("Logs, Cameroon" / "Logs, Africa", "Urea" / "Urea, E. Europe", "Non-energy **" /
"Non-Energy"). English labels get their own normaliser (`dims.normalise_label_en`) —
the Russian one folds Latin letters into Cyrillic. The price sheets' units row is
checked against the dictionary (a changed unit stops the dataset); the sub-group rows
of the forecast table are indented into column B/C, which the first run caught as
"8 items instead of 46" and the parser now handles.

**Plumbing.** `update_dims.py` dispatches the fetcher by each dataset's agency
(`AGENCY_FETCHERS`), takes `--only <agency|id>…`, writes a record-level
`transformation`, and sets `country`/`geography` per dataset (`WLD`, "World (benchmark
prices)"; `region` is `world`). `model_sync.py` gained `rel_tolerance` — the wider of the
absolute and relative tolerances applies, because the price rows span $0.34/kg to
$34 000/t and the World Bank publishes rounded values. `lib/unified.py` takes the scalar
`country` from indicators.yaml (KZ unless said otherwise). `update_all.py` runs
`update_wb` before `update_dims`. Tests: 207 → 290 (`tests/test_wb_eia.py`, a relative-
tolerance case, the dataset-registry test now per agency).

**Model run** (`model_map.yaml` +7 mappings: `wb_prices_history`, `wb_price_forecasts`,
`wb_indices_history`, `wb_index_forecasts`, `brent_reference_control`, `brent_wb_forecast`,
`brent_eia_forecast`): 317 checks — 310 ok, 2 diff, 0 control, 5 missing. Applied 2 cells:
US natural gas 2023 (2.50 → 2.54, revised by the World Bank) and the EIA Brent 2026
forecast (91, the overview table's rounded figure, → 90.8575, the mean of the twelve
monthly values). The five "missing" are Barley 2023–2025 and Shrimp 2024–2025, which
the World Bank no longer publishes as history (`..`) — the model's own numbers there
stay, nothing was invented. Re-check: 312 ok, 0 diff. The 2026 column of «Контроль»
moved by 0.003 % (consensus Brent 79.571 → 79.551 through row 3's average) — the model's
designed propagation of a forecast input, unlike the fact-year loads of phases 1–3 which
left «Контроль» untouched. Journal 1 315 → 1 318 rows. Copy on Yandex.Disk replaced
under a hash check (eee49fc8 → dceb4f43); the original file is unchanged (3f5a1228).

**Found by the way — decisions left to the author, not applied.** An informational scan
of 1991–2025 (2 205 cells: 2 114 ok, 76 diff, 15 missing) shows:
1. Row 66 «сырая нефть марки Брент» holds the World Bank *average* crude (Brent/Dubai/WTI)
   for 1991–2020 — every year within 0.3 % of `CRUDE_PETRO`, 2.5–6.2 % below Brent in
   2011–2020 — and Brent only from 2021 (the phase-3-era load). Row 2 links to it. Whether
   the history should become Brent (`--only wb_prices_history` with `years` widened) is
   the author's call; it would move the historical oil deflators.
2. Rubber TSR20 1999–2016 (5–16 %) and Urea 1991–2020 differ from the current Pink Sheet:
   older vintages of series the World Bank has since redefined (the `**` marker).
3. Grains index 2022: model 105.4, World Bank 150.4 — looks like a slip, not a vintage.

**Not done.** The page-scraping step has only been exercised from this machine, not from
GitHub Actions (the fallback link covers a blocked page, but a stale fallback would go
unnoticed until the October 2 CMO — the log warning is the signal). `OIL_PRICE` (IMF
APSP) and the CTOT indices still carry `country: KZ`, predating the field; left as is
rather than silently rewriting an existing series' rows. Nothing committed — the phase-0
through phase-4 work is uncommitted in the working tree by the author's choice.

## 2026-09-15 — model sync, phase 5: exports by commodity group, and the «Экспорт» sheet cut loose from an external workbook

**What.** The last fact block of the GDP model still hand-loaded was the «Экспорт» sheet:
23 commodity groups by value (млн $) and physical volume, 2024–2025 still the January-2025
forecast formulas, and 396 formulas pointing at another workbook (`2355.xlsx` on the
author's Yandex.Disk) for world prices and sector volume indices.

**Pipeline.** Two datasets from the export workbook that already feeds EXPORTS and
OIL_EXPORTS_* (element 446905): `EXPORTS_VALUE_BY_COMMODITY_GROUP` (thousand USD) and
`EXPORTS_VOLUME_BY_COMMODITY_GROUP` (tonnes), monthly January 2019 – June 2026, 3 288 rows
each, `scripts/fetchers/bns_trade.py`, dispatched by a dataset-level `fetcher` key.
Groups are HS prefixes in `dictionaries/hs_export_groups.csv` — the model's grouping
(1001 wheat … chapter 15 fats and oils … chapters 86–89 transport equipment) — each the
sum of its 6-digit lines over the regional blocks, under the same per-month proof that
the regional rows reproduce the national total that OIL_EXPORTS_* uses (the two months
of September 2022 fail by 1.1–1.5 % and are skipped). TOTAL is the national row. The raw
copy is shared with the day's EXPORTS download when it exists. What the 6-digit file
cannot give and is therefore not offered: gas condensate (2709 00 100 0) and the
'основные товары' subset of petroleum products — `CRUDE_OIL` is all of 2709,
`PETROLEUM_PRODUCTS` all of 2710; natural-gas tonnes (published in m³ only).

**Model, step 12 — external links.** All 396 `[1]` formulas now point at this workbook:
rows 30–51 (prices) at the same series on «Внешние и внутренние факторы» (Brent row 2,
gas Europe 67, coal 65, wheat HRW 89, iron ore 116, metals 114–123, and for the rows the
sheet uses as year-on-year multipliers the y/y rows 134/141/142), rows 58–81 (ИФО) at the
same sectors on «ИФО_производ_регионы» (01.1–01.3, 07.1, 07.2, 05, 19, gas row 130, 24.2,
24, 01, 20, 30, GDP row 1399). Every correspondence was established from the rows' cached
2022–2023 values (all equal except BNS's later revisions of 2023 for 07.2 and 24.2 and of
2022 for 24: 100.5 vs 100) and from the formula form — a ratio-of-levels row gets a price
level, a direct-multiplier row a y/y index. Two rows changed source by design: crude oil
and petroleum products now take the Brent reference row 2 (99.8/82.6 $ for 2022–2023
instead of 99.21/82.16 from the old workbook). Rows 26/108 («Прочие») got the 2023
residual pattern for 2024–2025 and rows 2/109 became inputs; `excel_apply.ps1` gained a
`breaklinks` op and the link definition is gone. «Контроль» and every other sheet:
unchanged (the sheet is a satellite — nothing references it).

**Model, step 13 — facts.** Four mappings (`exports_total`, `exports_value_groups`,
`exports_volume_tonnes`, `exports_volume_thousand_tonnes`, `replace_formulas: true` by the
approved phase-5 plan): 126 checks, 116 cells rewritten — the total, 21 value groups and
20 volume rows for 2023–2025 (2023 was an earlier vintage of the same data: total 79 812
→ 79 138.8 млн $, oil 43 403 → 42 320, iron ore +3 %, transport +6 %; the 2024–2025
forecast formulas → BNS). Row identities hold to 0.000 (total = groups + «Прочие»); the
2026–2030 formulas chain on from the 2025 facts and the re-linked prices/ИФО (2026 total
now 94.0 bn $ against 86.5 before). Re-check 126 ok. Not mapped and left as the author's:
rows 10/92 (condensate), 11/93 (petroleum products), 91 (crude tonnes — linked to «Прогнозы
ЦГО», 71.0 Mt for 2024 against BNS 71.04 Mt) and 94 (gas volume). Gold tonnage in the
model (11.27 t for 2023) was not the customs figure (6.77 t) and is now BNS's. Journal
1 318 → 1 485 rows. Copy on Yandex.Disk replaced under a hash check (dceb4f43 →
73562144); the original is unchanged (3f5a1228). Tests 290 → 294.

**Not done.** Imports by group (the model does not use them). The «Экспорт» rows for
2026–2030 still carry the sheet's own price/volume mechanics — that is the author's
forecast, not a pipeline matter. Nothing committed.

## 2026-09-15 — de-duplication: eleven scalar series derived from the item-level layer, one download and one raw copy per source file

**Why.** A scan of all 431 scalar series (pairwise, by period, after normalising dates)
found no two that are literal copies of each other. It did find eleven that are exact —
or unit-scaled — copies of national items the item-level layer already produces from
the same BNS tables, fetched a second time by their own scalar fetcher, in several cases
from a source that had since gone stale. And the same source files were being
downloaded and archived several times a day: the 56–65 MB export workbook under three
indicator ids (EXPORTS, OIL_EXPORTS_VALUE, OIL_EXPORTS_VOLUME), the 22 MB industrial
cube under four, NBK forms once per series (formId 132 twice, 51 five times …) —
2.9 GB of byte-identical raw copies on disk by this date (git stores identical blobs
once, so the repository itself grew less than the working tree, but every clone and
every run paid for the copies).

**What changed.**
- `config/indicators.yaml`: `derived_from: {dataset, item, region, scale}` on IND_PROD,
  IND_PROD_MINING, IND_PROD_MANUFACTURING, IND_PROD_ELECTRICITY (← INDUSTRIAL_PRODUCTION_
  INDEX_BY_ACTIVITY IND/B/C/D), INVESTMENT (← INVESTMENT_BY_REGION TOTAL × 1e6), EXPORTS,
  OIL_EXPORTS_VALUE, OIL_EXPORTS_VOLUME (← EXPORTS_*_BY_COMMODITY_GROUP TOTAL/CRUDE_OIL),
  POPULATION_BNS (← POPULATION_AVG_BY_REGION ALL), EMPLOYED_TOTAL (← EMPLOYED_BY_REGION
  TOTAL × 1000), ELECTRICITY_PRODUCTION (← PRODUCTION_NATURAL_BY_REGION ELECTRICITY × 1e6).
  `scripts/update_derived.py` writes them after `update_dims.py` with the usual
  validation, revision log and metadata (the metadata names the dataset and item).
  Their fetchers (483 lines of `fetchers/bns.py`, including the trade-by-HS parser now
  superseded by `bns_trade.py`) and registrations are gone; the endpoints in
  `sources.yaml` are marked `derived` with the research trail kept.
- Verified before switching: on every common date the derived series equal the old ones
  to the last digit, with three explainable exceptions — IND_PROD_ELECTRICITY 2023
  (105.4 → 105.351, a BNS revision in the live table), POPULATION_BNS 2021 (19 000 987.5
  → 19 000 687, likewise), INVESTMENT (the table publishes million KZT, the cube full
  tenge: differences under 0.5 million on 8–15 trillion). ELECTRICITY_PRODUCTION was
  not a duplicate but a broken series: the Taldau figures for 2016–2020 were a thousand
  times the 2021–2024 ones (94 642 384 000 000 vs 115 078 200 000 "kWh"); the item-level
  table is consistent (million kWh) and differs from the sane years by 0.0002–0.09 %.
  Histories grew: IND_PROD 1990–2025 instead of 2009–2023, INVESTMENT 2003–2025 instead
  of 2016–2022, EMPLOYED_TOTAL 2001–2025, POPULATION_BNS 2009–2025, EXPORTS and the oil
  series 2015–2026 (BNS added 2015–2018 sheets to the workbook this month).
- `lib/raw_store.save_raw_bytes` returns the path that holds the bytes and, when another
  indicator archived byte-identical content the same day, returns that file instead of
  writing a copy (`same_day_twin`); fetchers record it as `raw_file` in their manifests.
  Every agency's `_download` (bns, nbk, minfin, imf; ardfm already had one) caches per
  process, so a file read by several indicators is requested once per run.
  The export workbook is now archived once a day under its old name `bns_exports_<date>`.
- Tests 294 → 299 (`tests/test_derived.py`: derivation, registry consistency — every
  scalar id is either fetched or derived, never both, never neither — raw dedup,
  download cache). Model sync unchanged (the model's POPULATION_BNS, EMPLOYED_TOTAL and
  EXPORTS values are the same numbers).

**Looked at and deliberately kept.** GDP_INCOME_METHOD equals the Q4 (year-to-date)
value of GDP_NOMINAL every year — two BNS measurements of one total, kept because one is
annual from 2000 and the other quarterly. The IMF WEO series that shadow national ones
(population, GDP, unemployment, inflation, debt) are different vintages with forecasts,
not copies. ANNUAL_INFLATION (NBK) and CPI_YOY (BNS) differ by up to 0.7 pp on the same
month — worth a look at the dating convention, not a duplicate. The lifecycle-tagged
frozen series (NBK banking ratios to 2024-04, PASSENGER_TURNOVER, per-10k health ratios)
stay: their successors do not cover the same periods or definitions.

**Not done.** The 2.9 GB of byte-identical raw copies already on disk were not deleted —
the repository's rule is that raw files are never removed, and git keeps them in history
regardless; they simply stop multiplying from here. Removing them from the working tree
is a one-line decision for the author.

## 2026-09-15 — raw store: byte-identical copies removed, one copy per distinct content from now on

**What.** The author asked for the old copies to go. 5 683 raw files (9.9 GB of 11.2 GB)
were byte-identical to another file archived for the same agency — the same workbook
under several indicator ids, the same PDF or form re-downloaded on days when the source
had not changed — and were removed from the working tree; every one of them maps to the
file that still holds its bytes in `data/raw/dedup_2026-09-15.json` (matched through git
blob ids — identical content is one blob — and, for twins added the same day, by byte
comparison), and the dated manifests of the removed files carry `raw_file` pointing at it.
Five legacy-.xls tables that the first phase-3 run had saved under both extensions were
restored by the verification pass (it looked for twins with the same extension), then
removed again once the .xls twins were confirmed byte-identical -- 5 688 files in all; the
check that every removed file has a surviving twin is part of the record. Nothing with distinct content was
touched. `data/raw` is now 1.39 GB.

**Rule going forward.** `lib/raw_store.identical_twin`: a download whose bytes are
already archived for the agency — any indicator, any day — is not written again; the
indicator's dated manifest records the download and names the file. Revised content still
produces a new dated file, and files already archived are never modified or removed by
the store. The MASTER-TASK rule reads as before with one clarification in README: raw data
is never edited and distinct content is never deleted.

**Note.** Git history still contains the removed copies (identical blobs are stored once
by git, so the .git directory was never as large as the working tree); shrinking clones
would need a history rewrite, which was not done.

## 2026-09-15 — model sync, phase 6: every number in the model has a source; the update calendar

**What.** The last phase of the loading plan: no number in the GDP model without a named
source, and a calendar of when each source moves next.

**Coverage.** `scripts/model_coverage.py` walks every literal number in the workbook's year
columns (repeated year headers inside sheets are ignored) and classifies it: claimed by a
`model_map.yaml` mapping, claimed by an entry in the new `config/manual_inputs.yaml`, or
unaccounted. First run on the phase-5 model: 67 075 numbers, 4 153 pipeline, 62 922
unaccounted — almost all of them history before 2023 and the input-output reference
sheets. Now: 66 656 numbers, 4 209 pipeline, 62 447 manual, 0 unaccounted
(`--strict` passes).

**Fourteen more contract mappings** for national totals the scan found unclaimed: the
labour block of «Прогнозы ЦГО» (labour force, employees, self-employed, unemployed, the
rate, the real-wage index) and its grain harvest; the national rows above the regional
blocks on «Факторы» (labour force, unemployed, unemployment rate, self-employed, urban
and rural population); the national fixed-investment volume index on «ИОК»; the section
deflators on «Дефляторы_производ_регионы» (2023 typed, 2024+ computed by the model —
controls within 0.25 pp). 111 checks: 99 ok, 9 applied, 3 controls. The nine are BNS
revisions of 2023 figures the ministries had supplied (labour force 9 378 → 9 534 thousand,
employees, self-employed, unemployed, rate 4.8 → 4.7, real wage index 100.3 → 102.7, grain
harvest 17 708 → 17 097 thousand tonnes) and the 2023 urban/rural population totals, whose
regional blocks had been revised in phase 2 while the totals above them stayed
(12 330 544 → 12 386 757; 7 569 780.5 → 7 513 567.5). Only those nine cells changed; every
other sheet and «Контроль» are byte-for-byte as before. Journal 1 485 → 1 495 rows. Copy on
Yandex.Disk replaced under a hash check (73562144 → b115ea6f).

**manual_inputs.yaml** — 45 entries. Per sheet: the history before 2023 (author's loads
from earlier BNS/NBK/WB/IMF publications, vintage not recorded — said so); the 2023 base
year below the section level on the production sheets (BNS January-2025 publication; the
pipeline has no regional detail below sections); «Прогнозы ЦГО» fact columns and forecasts
(PSER 2025–2029, January 2025; the rows with a BNS series are pipeline-checked); the Brent
agency forecasts (author's collection, January 2025); the inflation corridor and the
«значение для дефлятора» assumption; the budget/private investment split from the express
releases (the author's 14.09 decision); the export rows the 6-digit workbook cannot give;
the price-index constants; the input-output tables of 2023 on Лист2/Лист3 and the
productivity satellite (no formula references them). Five entries are `kind: review` —
literal numbers where a formula or a source would be expected: «Зерна, $/м.т.» = 185 on
«Факторы»; ИФО 2024 of coal (99.2) and of the electricity subsections 35.1–35.3 among
empty/formula cells; the pair 6 310 / 2 580 for «г.Алматы» in three derived sheets. These
are the author's to resolve; nothing was changed.

**Calendar.** The BNS dynamic tables state «Дата последней/следующей актуализации» in their
Метаданные sheet; `bns_dims.fetch` now reads both into `publication_date` and
`next_update_date` of the dataset metadata (28 of 40 tables carry them; the legacy .xls
tables, 4446 and 5546–5549 do not). `config/calendar.yaml` adds the rhythms without a
machine-readable date (CMO 2 October 2026; Pink Sheet and STEO monthly; WEO April/October;
PSER 2027–2029 — not yet received; the express releases; the IO tables) and the refresh
procedure. `scripts/build_calendar.py` writes `project_knowledge/CALENDAR.md` — 68 series
the model reads, next dates, overdue flags, the manual blocks with their refresh rules —
and `update_all.py` rebuilds it daily. Tests 299 → 303.

**Not done.** Extending the fact-year checks into history (the pipeline reaches 1960 for
World Bank prices, 2000–2010 for BNS) would turn most `history` entries into pipeline
coverage — a `years` change in `model_map.yaml`, but the author's call, since the history
would then be rewritten to today's vintages. Nothing committed to main yet.

## 2026-09-15 — two corrections to the de-duplication notes

**ANNUAL_INFLATION vs CPI_YOY — a dating convention, not a discrepancy.** The 0.7 pp
"difference on the same month" reported on 2026-09-15 disappears entirely when the NBK
series is shifted one month back: ANNUAL_INFLATION is event-dated by the day the figure
appeared on the NBK widget (2026-09-02 carries August 2026), CPI_YOY by the reference
month. Shifted, all 8 common points equal CPI_YOY − 100 to the decimal. By content it is
BNS's own index republished by the NBK; it stays as the deliberate independent cross-check
its metadata describes, with a `dating_note` in indicators.yaml so nobody compares the two
on the calendar date again.

**"15 GB of deleted blobs in git history" — wrong, withdrawn.** Git stores one blob per
content, so the byte-identical raw copies removed on 2026-09-15 never occupied extra
space in `.git`: the packed history is 39 MB (1.5 GB of unique blob content, mostly
daily NBK JSON, delta-compressed), and a history rewrite would free 6 MB — 23 blobs whose
content is no longer at HEAD. The large files live in Git LFS (`data/raw/bns/*.xlsx`),
which also de-duplicates by content and which a history rewrite does not shrink on GitHub
at all (LFS objects are only removed with the repository). A rewrite would change every
commit hash, force every clone to be re-cloned and invalidate the hashes quoted in this
log for no gain. Not done, and not recommended.

## 2026-09-15 — ANNUAL_INFLATION retired; CPI_YOY (BNS) is the headline inflation series

The author's decision on the dating finding above: the NBK's release-dated republication of
the BNS index adds nothing to CPI_YOY, so it is retired — the indicator entry, the fetcher
(`fetch_annual_inflation`) and the registration are removed, the sources.yaml endpoint is
marked `retired` with its research notes kept, the processed file and metadata are deleted,
the raw downloads stay. 430 scalar indicators remain. Year-on-year inflation = `CPI_YOY − 100`
for the reference month.

## 2026-09-15 — first CI run of the new pipeline: what it showed, and two source changes

**The run** (workflow_dispatch on cf83162e): pipeline 65 minutes, tests 303/303 on the
runner, commit `99213b13` — the first automated commit since 9 September. The daily runs
of 10–14 September had all died with "No space left on device": the runner could not hold
the working tree with its 11 GB of duplicate raw copies (checkout alone took 70 minutes on
the 14th and the pipeline never finished). After the de-duplication the checkout took 13
seconds, and the store's one-copy rule held on the runner too (every re-downloaded
unchanged file was recognised and not stored again).

**410 datasets ok, 67 stopped as structural changes** — two of them real, and one of the
two fixed here:

1. *NBK open-data forms (65 series: balance of payments, external debt, loans, remittances,
   payments, OTC and KASE turnover, reserves ratios).* The archived pages of 9 and 15
   September are identical except that every row now carries a new technical field
   `row_id`. The fetchers pin a series by requiring "no other classification field set",
   and treated `row_id` as one. `NON_CLASSIFICATION_FIELDS` in `fetchers/nbk.py` now lists
   it beside `report_date` and `amount`; verified offline on the archived pages and live
   on three of the series. Tests 303 → 305.
2. *BNS element 446905 (the export workbook by HS line).* From about 07:50 UTC the element
   serves a 23 KB workbook with only the description sheet and an annual per-region summary
   — no monthly sheets — both from the runner and from Almaty; at 06:13 the same URL had
   given the full 65 MB file (grown by the 2015–2018 sheets), and the import element
   still gives its full 144 MB file. The parser stops loudly on a workbook without year
   sheets (message made explicit), the two commodity-group datasets and the three series
   derived from them keep the last good data (through June 2026). Whether the element is
   being regenerated or has been re-pointed is not known; recorded in sources.yaml, no
   replacement id asserted. Watch the next daily reports.

The remaining "structural changes" of that report are the same two as on 9 September.

## 2026-09-15 — second CI run (a834d5e1 → bf22916c): 460 ok, 17 stops; the last 13 NBK stops explained

The row_id fix brought 52 of the 65 NBK series back. The remaining 13 were four more
changes the API made the same day, each visible by comparing the archived pages with the
previous edition (values identical throughout):
- formId=41 (OTC exchange rates and turnover, 6 series): a new `periodicity` field, "monthly"
  on every row. Rule added to `_fetch_nbk_exact_row`: a field uniform across the whole form
  cannot tell series apart and is not a classification.
- formId=35 (KASE rates and turnover, 4 series): a new `period` field holding a month label
  that only repeats report_date ("apr", "30 jun"). Listed in `FORM_IGNORE_FIELDS`.
- formId=476 (gold bullion sales, 1 series): a new `weight` field, the total weight of the
  pieces sold in the quarter — a second measure, not a dimension. Listed there too.
- formId=412 (remittance transaction counts, 2 series): the all-currency rows, which used to
  have an empty `currency_code`, now say "Total"; pinned in `REMITTANCE_COUNT_MATCH` after
  checking that the 116 common values are unchanged to the last digit.
All 13 fetch live again. Tests 305 → 308. Still stopping: the two Minfin pension series
(since 9 September, unrelated) and the two BNS export datasets (element 446905 still
serving the 22 KB stub at 09:35 UTC).

## 2026-09-15 — the two Minfin pension series: table 27 is dated 1 January only half the year

PENSION_CONTRIBUTIONS_RECEIVED and PENSION_CONTRIBUTIONS_ARREARS had stopped since 9 September
(the first daily run to open the 'as of August 1, 2026' bulletin). Cause: table 27 of the
bulletin is rebuilt twice a year, not with every edition — the editions published from
about February to July carry the figures as of 1 January (the annual series these two
indicators are), the editions from August on carry the figures as of 1 July (half-year
receipts, mid-year arrears); the August edition switched while the 'as of July 1, 2026' one
still showed 1 January, and the title does not say which. The fetcher looked only at the
newest edition and only for «на 1 января». It now opens the editions newest-first (at most
eight, 1.2–1.5 MB each, cached per process) and takes the first whose table 27 is dated
1 January; the manifest lists the mid-year editions it skipped. The 1-July figures are not
stored — a half-year variant would be a separate indicator with its own semantics
(year-to-date receipts), not a silent change of this one. Verified live: both series return
their 2025 and 2026 points from the July-1 edition (2 448 612.9 / 2 548 511.5 and
3 287 315.7 / 4 486 885.8 million KZT). Tests 308 → 311.

## 2026-09-23 — quarterly data: fourteen year-to-date and quarterly siblings of the item-level datasets; GDP_NOMINAL derived from them

**Why.** The item-level layer read only the «YYYY год» columns of the BNS national-accounts
tables; the same xlsx files carry «1 квартал», «1 полугодие» and «9 месяцев» beside them
(as columns in 4439–4441, 4435–4437, 4452–4455 and 5926, as rows inside the region blocks
of 5927 and 5931), and the employment table 5831 carries «I–IV квартал» sub-columns under
every year. The user asked for the quarterly data.

**What.** Fourteen datasets, each the sibling of an annual one (same element, same rows,
same dictionary, id suffixed `_QUARTERLY`, `frequency: quarterly`), 44 328 rows in
`macro_dims_long.csv` (95 764 in all):

| dataset | rows | items × regions | periods |
|---|---|---|---|
| GVA_NOMINAL_BY_SECTION_QUARTERLY (4439) | 1 821 | 30 | 2010 Q1 – 2026 H1 |
| GVA_VOLUME_INDEX_BY_SECTION_QUARTERLY (4440) | 1 821 | 30 | 2010 Q1 – 2026 H1 |
| GVA_DEFLATOR_BY_SECTION_QUARTERLY (4441) | 1 821 | 30 | 2010 Q1 – 2026 H1 |
| GVA_NOMINAL_INDUSTRY_DIVISIONS_QUARTERLY (5931) | 1 961 | 37 | 2013 Q1 – 2026 Q1 |
| GDP_EXPENDITURE_NOMINAL_QUARTERLY (4435) | 1 080 | 15 | 2007 Q1 – 2026 Q1 |
| GDP_EXPENDITURE_VOLUME_INDEX_QUARTERLY (4437) | 847 | 11 | 2007 Q1 – 2026 Q1 |
| GDP_EXPENDITURE_DEFLATOR_QUARTERLY (4436) | 924 | 12 | 2007 Q1 – 2026 Q1 |
| INCOME_COMPENSATION_BY_SECTION_QUARTERLY (4453) | 1 560 | 24 | 2010 Q1 – 2026 Q1 |
| INCOME_OTHER_TAXES_BY_SECTION_QUARTERLY (4452) | 1 625 | 25 | 2010 Q1 – 2026 Q1 |
| INCOME_CFC_BY_SECTION_QUARTERLY (4454) | 1 560 | 24 | 2010 Q1 – 2026 Q1 |
| INCOME_PROFIT_BY_SECTION_QUARTERLY (4455) | 1 567 | 25 | 2010 Q1 – 2026 Q1 |
| GVA_NOMINAL_BY_REGION_SECTION_QUARTERLY (5927) | 25 256 | 25 × 22 | 2010 Q1 – 2026 Q1 |
| GRP_VOLUME_INDEX_BY_REGION_QUARTERLY (5926) | 1 099 | 1 × 22 | 2011 9 months – 2026 Q1 |
| EMPLOYED_BY_SECTION_QUARTERLY (5831) | 1 386 | 21 | 2010 Q1 – 2026 Q2 (discrete) |

Every period of the national-accounts tables is YEAR-TO-DATE (January–March, January–June,
January–September, the year); the values are stored as published, not decumulated. The
employment quarters are discrete (a labour-force-survey quarter), which the data itself
proves: its Q4 differs from the annual figure on all 336 (year, item) pairs, while in every
year-to-date dataset Q4 equals the annual sibling's value on all 10 707 (year, region, item)
pairs. Dating follows `lib/periods.py` and the scalar `GDP_NOMINAL`: the first day of the
last quarter covered (2024-07-01 for January–September 2024, 2024-10-01 for the year).
The flow tables say `cumulation: year_to_date` (the outlier check then compares own-period
contributions, as for the scalar year-to-date series) and carry the same `transformation`
text as `GDP_NOMINAL`; the indices' unit says they are year-to-date periods in % of the same
period of the previous year. 5926's year-to-date columns begin with «9 месяцев 2011 года»
(`years_from: 2011`; 2001–2010 stay annual). 450904 has annual rows only — no sibling.

Parser (`scripts/fetchers/bns_dims.py`): `period_of` reads every label shape seen in the
files («1 квартал 2010г.», «I квартал     2012 года», «1 полугодие 2026г.*», «9 месяцев
2019 года**», «9 месяц 2012г.», «2025 год7)8)», a Cyrillic І), `quarter_of` the bare
«I–IV квартал» sub-column labels (a year whose sub-columns are labelled otherwise stops the
dataset loudly); `_period_columns` / `_rec` date the period; `periods` and `years_from` are
dataset keys. `dims.validate` takes `cumulation`; `update_dims` writes the dataset's
`transformation` into every processed row and the metadata. One download and one raw copy
per file as before: the thirteen files were byte-identical to the 14/16 September copies,
so the run stored fourteen manifests and no new bytes. Validation warnings are seasonal
(agriculture's third-quarter contribution, other taxes in Q4) and one row of 4440/4441
(NET_TAXES) that is published annually only — informational, none failed.

**GDP_NOMINAL.** The scalar was fetched from the JSON cube of the same element 4439. Its 66
quarters equal the xlsx «ВВП» row × 1e6 within the table's rounding to 0.1 million KZT (only
2010 Q2 differed, by 48 795 KZT, where the cube carried unrounded tenge), so it is now the
twelfth derived scalar (`derived_from: GVA_NOMINAL_BY_SECTION_QUARTERLY[GDP] × 1e6`) — one
download instead of two, `fetch_gdp_nominal` retired, `sources.yaml` says `derived`.
`update_derived` now keeps the source dataset's `transformation` (the year-to-date text) in
the processed rows and the metadata, and scales with `Decimal`: in floats 16804418.1 × 1e6 is
16804418100000.002, and that noise had been logged as "revisions" of GDP_NOMINAL (three
quarters) and stored in ELECTRICITY_PRODUCTION (1994 and 2004 since 15 September). The
noise entries dated today were removed from the two revision logs (they were artefacts of
the multiplication, not of the source); the genuine 2010 Q2 entry stays. ELECTRICITY_PRODUCTION
2014 keeps its fractional value (94 643 242 900.00002) because the xlsx cell itself holds
94643.24290000001. `macro_long.csv`/`macro_wide.csv` and `project_knowledge/` rebuilt.

Tests 311 → 338 (`tests/test_dims_quarterly.py`: every label shape, the three layouts under
`periods`, `years_from`, the structural stop on mislabelled sub-columns, the year-to-date
outlier check, and that every quarterly dataset mirrors its annual sibling's configuration).

**Left out.** Discrete quarters for the year-to-date flows (a decumulation transformation,
to be its own derived layer if ever needed, never a silent change of these); 450904 (no
quarterly rows); the model has no quarterly mappings — nothing in `config/model_map.yaml`
changed and the daily run's model check is unaffected.

## 2026-09-23 — discrete quarters: the quarterly national accounts (19 QNA_* datasets), and a second vintage of the 2010–2022 history

**Why.** The year-to-date siblings added earlier today are what the dynamic tables offer;
the user asked for discrete quarters («Найди дискретные кварталы», then «1 вариант» — all
four tables in full).

**Where they are.** Not in the dynamic tables 4439–4441 / 4435–4437 / 4452–4455 / 5926 /
5927 / 5931 and not in Taldau (index 2709379 offers «Год» and «Квартал с накоплением» only —
checked live): the national-accounts «Динамические таблицы» page has a group headed
«Экспериментальная оценка Валового внутреннего продукта» with four workbooks — 283162 «ВВП
методом производства (на квартальной основе)», 283161 «ВВП методом конечного использования
на квартальной основе с сезонной корректировкой», 283160 «ВВП методом доходов (на
квартальной основе)», 471384 «Валовой региональный продукт на квартальной основе». Their
annotation: quarterly national accounts compiled with IMF technical assistance, discrete
quarters benchmarked to the annual accounts (XLPBM, Denton / Cholette-Dagum), seasonal
adjustment by X13-ARIMA-SEATS in JDemetra+ 2.2.4, and — «параллельно с внедрением КНС» — a
recalculation of the annual national accounts 2010–2023 to SNA 2008.

**What is stored.** 19 datasets, 37 341 rows, layout `year_quarters` (a year row over four
quarter sub-columns; `cumulative: true` reads «I квартал | I полугодие | 9 месяцев | год»
or «Январь - Март … год»; `region_col` for the regional blocks; `components` + `component`
for the income account, whose activity rows have no numbers and whose component rows repeat
under each activity):

| element | datasets | rows | periods |
|---|---|---|---|
| 283162 production | QNA_GVA_BY_SECTION, _CONSTANT_2010, _VOLUME_INDEX_BY_SECTION, _VOLUME_INDEX_BY_SECTION_YTD, _DEFLATOR_BY_SECTION_YTD, _SA, _SA_CONSTANT_2010 (26 items) | 1 690 / 1 690 / 1 586 / 1 586 / 1 586 / 1 690 / 1 690 | 2010 Q1 (indices 2011 Q1) – 2026 Q1 |
| 283161 expenditure | QNA_GDP_EXPENDITURE, _CONSTANT_2010, _VOLUME_INDEX, _VOLUME_INDEX_YTD, _DEFLATOR_YTD, _SA, _SA_CONSTANT_2010 (13–16 items) | 1 040 / 910 / 854 / 854 / 854 / 910 / 845 | 2010 Q1 – 2026 Q1 |
| 283160 income | QNA_GDP_INCOME (4 items); QNA_INCOME_COMPENSATION / _OTHER_NET_TAXES / _GROSS_PROFIT _BY_SECTION (24 items each) | 260; 3 × 1 560 | 2010 Q1 – 2026 Q1 |
| 471384 regions | QNA_GVA_BY_REGION_SECTION (24 items × 21 regions) | 14 616 | 2019 Q1 – 2026 Q1 |

Not stored, by the de-duplication rule: the cumulative twins of the current- and
constant-price sheets (283162 1.1/2.1, 283161 1.1/2.1, 283160 1.1/2.1, 471384's second
sheet) — proven to be the running sums of the discrete quarters (283161: 1 040 + 910
points, 283160: 260, 283162: 1 690 constant-price points, all equal) — and the ВДС rows of
the income account, equal to QNA_GVA_BY_SECTION on 1 491 of 1 495 common points (the four
exceptions, I quarter 2026: A/GOODS 6 034 lower, L/SERVICES 311 169 million KZT higher in
the income account — recorded in the datasets' notes). The cumulative twins are nonetheless
re-read on every run (`cumulative_check`): any point that is not the running sum of the
stored quarters is a warning, the discrete value is kept. Today that warning fires once,
and it is real: in 471384 the four quarters of 2025 sum above the file's own «год 2025» —
which equals table 5927 — in five regions (AKM +2.2 %, AKT +20 %, ATY +15 %, ZHM +16 %, ZKO
+16 %; IV quarter 2025 carries the whole difference; the national total agrees). Two
misspelt activity labels in 283160 («Оптования и розничная торговля», «Проффесиональная»)
are mapped by `label_overrides`; the cumulative income twin abbreviates «I кв.» and puts
numbers on the «Производство услуг» group row — both handled. The four files are 1.3 MB
together, one raw copy each (the datasets of one file share it).

**Two vintages — the finding that matters for the model.** Q1+Q2+Q3+Q4 of the discrete
tables equal the dynamic annual tables only for 2023–2025 (283162 vs 4439: 26/26 sections
equal in each of 2023, 2024, 2025, 0/26 in 2010–2016, 5–8/26 in 2017–2022; 283161 vs 4435
and 471384 vs 5927 likewise). For 2010–2022 the quarterly tables carry the SNA-2008
recalculation: GDP 2010 +9.4 %, 2011 +6.5 %, 2012 +5.9 %, 2013 +3.4 %, 2014 +3.1 %, 2015
+1.6 %, 2016 +0.1 %, 2017 −2.6 %, 2018 −2.9 %, 2019 −2.9 %, 2020 −2.0 %, 2021 −1.6 %, 2022
−1.5 % against 4439; the volume index differs too (2020: 98.5 vs 97.5). The dynamic tables
and Taldau (2709379, checked live 2026-09-23: GDP 2010 still 21 815 517 million KZT) have not
been moved to the revised series. Every QNA_* dataset carries this in `vintage` (metadata
`methodology`) and a `transformation` that names the vintage; the annual datasets, the
year-to-date siblings and `config/model_map.yaml` are untouched — the GDP model's 2010–2022
history stays on the published dynamic-table vintage until its author decides otherwise.

Also: `dims.normalise_region_label` folds «город Астана» to the dictionary's «г. Астана»;
`dictionaries/income_components.csv` (4 codes) is new; `expenditure_items.csv` tells GDP by
production (`GDP_PRODUCTION`) from GDP. Tests 338 → 349 (`tests/test_qna.py`,
`tests/test_qna_cumulative_check.py`).

**Left out.** The cumulative twins as data (running sums); the ВДС component of the income
account (four points differ, noted); any use in the model.

## 2026-09-23 — the second vintage in the model: sheet «Факт_КНС» (1 662 values from the QNA_* datasets), option Б

**Why.** The comparison of the two vintages (report https://claude.ai/artifact/Ay5rFQ8Mmc2etvmYy5qefq:
GDP 2010 +9.4 %, 2017–2022 −1.5…−2.9 %, transport −21 % in 2022, a 2022/2023 seam inside table
4439 that breaks nominal × ИФО × deflator = nominal by +1.5 % for GDP and +27 % for transport)
ended with three options; the author chose Б — load the quarterly national accounts' annual
values into the model as a separate block, leave the history sheets and the published vintage
untouched.

**What.** A new sheet «Факт_КНС» (after «Контроль») with five tables, row 1 carrying the years
2010–2025 in C..R as every mapped sheet does: (1) ВДС by section in current prices — the sum of
the four discrete quarters of QNA_GVA_BY_SECTION (26 items, 416 values); (2) ИФО ВДС — the «год»
value of QNA_GVA_VOLUME_INDEX_BY_SECTION_YTD (2011–2025, 390); (3) deflators — likewise (390);
(4) GDP by expenditure, sum of quarters of QNA_GDP_EXPENDITURE (16 components, 256); (5) its
volume index, «год» value (14 components, 210). Codes in column A follow «Факт_БНС» (ВДС, ЧН,
ВВП) plus ПТ/ПУ/ПР for goods/services/industry and short codes for the expenditure components;
blue font marks pipeline data; the header rows 2–4 state the source files (283162 of
17.08.2026, 283161 of 28.07.2026), the vintage difference and that no formula reads the sheet.
Written with scripts/lib/excel_apply.ps1 (39 ops, 11 s) from scratchpad/quarterly/plan_qna.py;
«Журнал_правок» gained 7 rows (1 495 → 1 502). Every other sheet is unchanged cell for cell
(formulas and cached values; «Контроль» included).

Five mappings in `config/model_map.yaml` (`fact_qna_*`, `rows_by_item`, `annual: sum` for the
flows and `annual: last` on the year-to-date index datasets, years 2010–2025 / 2011–2025) make
the sheet part of the daily contract: model_sync on the new copy reports the block as
1 662 ok / 0 diff / 0 missing; the full check is 7 407 ok, 0 diff, 3 control, 183 missing (the
three controls are formula cells that differ from today's pipeline value by more than their
tolerance, one of them in gva_deflator_sections — reported, never overwritten). model_coverage: 68 318 numbers, 5 871 from the
pipeline, 62 447 manual, 0 unaccounted. `default_file` now points at the author's renamed
folder «Модель ВВП по производству».

The revised copy replaced `…_rev_2026-09-14.xlsx` on Yandex.Disk after checking the previous
hash (b115ea6f); new SHA-256 bc2f716e…; the original 15.01.2025 file is untouched (3f5a1228…).

**Left out.** No formula of the model uses the new sheet — how the author wants the structure or
contribution calculations to read it is their call; the history sheets stay on the dynamic-table
vintage until BNS revises those tables (the daily check will show it as revisions).

## 2026-09-23 — the rest of the national-accounts page: 15 tables, 35 datasets, 84 492 rows

**Why.** The user asked whether every table on the BNS national-accounts «Динамические
таблицы» page is in the pipeline. Of 47, 20 were; 6 are derivable from those (structure
shares, regional shares, GRP per capita, GDP by income as a whole, GDP per capita in tenge);
6 are one-off or narrow publications (experimental SUT-based GDP/GRP 2024, the financial
balance-sheet pilot, creative industries, supply-use tables in previous-year prices — offered
to the МОБ project instead). The user said «Добавь» to the remaining 15.

**What.** 35 datasets, 84 492 rows, eight new sheet layouts in `scripts/fetchers/bns_dims.py`
(described in its docstring): `year_sheets` (81477 gross output by region and section, 81478
the production account by region, 2022–2025), `periods_across` with new dictionaries (286855
six annual SNA aggregates 2010–2024; 4445 the oil-and-gas / commodity sector tables — 32 items:
sector aggregates and their product lines, `dictionaries/oil_gas_sectors.csv`; 5923 GRP by
region from 1993 — 1990–1992 are in roubles and skipped — plus its year-to-date quarterly
series 2008 Q1 on; 5932 the non-observed economy's share of GDP and of GRP by region; 75044's
quasi-public GVA share and large-enterprise productivity), `year_quarters` with a cumulative
flag (4449 labour productivity by section, 4450 its index y/y and 2022 = 100, 5934's regional
index 2022 = 100), `year_blocks_items_regions_ytd` (5933/5934 productivity and its index by
region and section since 2010/2011 — 23 581 and 22 237 rows), `year_blocks_regions_items`
(5932 NOE by region and activity), `year_blocks_items_regions` (75044 quasi-public GVA by
region and section, the year read from each block's title), `year_subcolumns` (75044 GVA by
enterprise size, three datasets), `month_rows` / `year_months` / `region_blocks_months` (5941–
5943 the short-term economic indicator: monthly level, year-to-date level, volume index by
country, region and region × activity from January 2021), `sector_columns` (410224 GDP
components by institutional sector S11–S15 and total: output, intermediate consumption, GVA,
compensation, other taxes, consumption of fixed capital, net profit — items «<activity>_<sector>»,
seven datasets). New dictionaries `sna_aggregates`, `production_account`, `oil_gas_sectors`,
`kei_activities` (the indicator's «Связь» stays COMMUNICATIONS, not folded into J);
`regions.csv` learnt «Нур-Султан» (AST) and BNS's misspelt «Карагандиская». Quirks handled
loudly rather than guessed: 5933/5934's current-year block repeats «1 квартал» in all four
sub-columns (the last block may stop early); 81478's sheet «2023 год » has a trailing space
(all «YYYY год» sheets are taken); 5941 puts the year marker in column B for 2025–2026 and
column C before; 5943's column labels carry their own year («ИФО, января 2022г. к …»);
5932's third sheet has one header for all year blocks. Every dataset states in `note` what it
reads. Live run: 35/35 ok; the 15 files are 1.9 MB together, one raw copy each.
`macro_dims_long.csv`: 133 105 → 217 597 rows, 115 datasets. Tests 349 → 359
(`tests/test_na_page_layouts.py`).

**Not taken, and why.** 4450's sub-industry sheets (agriculture, ICT by division) and 5934's
«к уровню 2019» — older base; 4445 «Свод» and 75044 «Доля по КРП» — derived from the sheets
read; 469090/471272 (experimental GDP/GRP 2024 on a SUT basis — text sheets), 466862
(financial assets by sector, one year), 345748 (creative industries 2018–2023), 470989
(supply-use tables in previous-year prices, experimental — for the МОБ model, not this
pipeline). Nothing in `config/model_map.yaml` changed.

## 2026-09-23 — the unified item-level file is gzip-compressed: macro_dims_long.csv.gz (2.2 MB instead of 61 MB)

**Why.** With 115 datasets the unified item-level file reached 217 597 rows and 61 MB; GitHub
warned on the push that it exceeds the recommended 50 MB, and every daily run rewrites it. Git
LFS was rejected (a public repository's LFS quota would be consumed by a 61 MB daily rewrite);
dropping the file from the repository was the alternative, but it is the one place a reader
finds every item-level series at once.

**What.** `lib/dims.UNIFIED_PATH` is `data/unified/macro_dims_long.csv.gz`; `write_long_csv`
and `model_sync.load_unified_dims` go through `dims.open_unified`, which gzips by the file's
name and still reads a plain .csv (tests cover both). The plain file was removed from the
repository; the columns and content are unchanged (2 180 176 bytes compressed, 28× smaller).
`pandas.read_csv` and `csv` over `gzip.open` read it directly; the scalar `macro_long.csv`
(1.8 MB) stays plain. README, config comments and docstrings updated. Tests 359 → 360.

## 2026-09-23 — raw store: an LFS pointer counts as the archived copy (CI stored every BNS workbook again each day)

**Found.** The manual run 35877301328 (54 min, 545/545 ok, no data change) added 76 raw BNS
workbooks, and every scheduled run since 2026-09-16 added 58 — all byte-identical to files
already archived (`cmp` on 4439 for 22 and 23 September: identical). The workflow checks the
repository out with `lfs: false`, so in CI each archived `data/raw/bns/*.xlsx` is a 130-byte
Git LFS pointer; `raw_store.identical_twin` compared bytes, saw a "different" file and archived
the unchanged download again under a time-suffixed name. At HEAD: 790 pointer files for 88
distinct objects (597 MB of content, 702 duplicate pointers). GitHub LFS storage is
content-addressed, so the duplicates cost repository clutter and 2.3 GB of smudged copies in
a local checkout, not LFS quota.

**What.** `raw_store.holds_content` treats a file as holding the download either literally or as
an LFS pointer whose `oid sha256:` equals the download's sha256; `identical_twin` and the
same-day branch of `save_raw_bytes` use it. Revised content still lands as a new file; nothing
archived is touched. Verified on a real workbook against a simulated CI worktree (pointer
stub for the previous day → twin found, nothing written) and against the local archive.
Tests 360 → 362 (`tests/test_raw_store.py`). The 702 duplicate pointers already in the
repository are left in place; removing them is the same operation as the 2026-09-15 dedup
(a record file mapping each removed file to the file that holds its bytes) and is the
author's decision.

## 2026-09-23 — 702 duplicate raw copies removed; every manifest re-pointed (user: «Удали дубликаты»)

**What.** `scripts/dedup_raw.py` removed the 702 byte-identical BNS workbooks that the CI runs of
2026-09-16..23 had archived again (80 distinct contents, 2 326 MB of smudged copies; verified
before removal that each removed pointer's LFS oid equals the surviving file's). Record:
`data/raw/dedup_2026-09-23.json` (removed → kept, 702 entries). Nothing with distinct content
was touched; the raw tree keeps one file per content, the earliest archive of it.

**Found and fixed on the way.** The dedup of 2026-09-15 re-pointed only the manifest named after
a removed file; the manifests of the other indicators that read the same shared workbook (346883
feeds AVG_WAGE_QUARTERLY and AVG_WAGE_AGRICULTURE; 335623 the construction index and output;
5831 the employment tables …) kept naming the removed file. Today's removal would have left 732
such manifests dangling. `dedup_raw.point_manifests` now re-points every manifest in the folder
that names the removed file, and `--repair-manifests` follows the dedup records (across chains)
for manifests left dangling earlier: 732 repaired, 0 dangling among the 10 502 manifests
afterwards. `raw_file` in a manifest is written by the fetchers and read by nobody in the
pipeline, so nothing had failed — the record was simply wrong. Tests 362 → 364
(`tests/test_dedup_raw.py`).

## 2026-09-25 — independent data audit and the fixes it called for (user: «проверь все данные», «исправляй»)

**Audit.** `reports/data_audit_2026-09-25.md`: all 430 indicators and 115 item-level datasets
re-parsed from `data/raw/` with parsers written for the audit (not the pipeline's). Every value
matched its raw file; the problems were dates, gaps, labels and errors inside the sources.

**Fixed in the pipeline.**
- *NBK / ARDFM flows dated one period late.* NBK open data stamps a flow or an average with the day
  after its period (report_date 2020-04-01 = Q1 2020 of the balance of payments). New
  `date_basis: next_period_start` (with `date_basis_evidence`) on 30 indicators — the BOP lines and
  GDP ratios of form 485, OTC rates and volumes (form 41), KASE volumes (form 35), LENDING_RATE,
  PENSION_PAYMENTS, INSURANCE_PREMIUMS_*, GOV_SECURITIES_SECONDARY_NBK_NOTES, and ARDFM's
  BANK_NET_INCOME / ROA / ROE / LIQUID_ASSETS; `periods.apply_date_basis` moves them back once, in
  `update_nbk` / `update_ardfm`, before normalisation. Proof: the four quarters of each year
  2020-2024 now add up to the IMF annual current account to 1 mln USD. Enterprise surveys, stocks
  «as at the 1st» and DEPOSIT_RATE (evidence inconclusive) are unchanged.
- *Point-in-time stocks restated to the period start.* `processed_store.write_processed` now passes
  `observation_type` to `periods.normalise`; the five National Fund portfolio series return to their
  quarter-end dates (2026-06-30, not 2026-04-01).
- *2015 lost from six regional labour tables and EMPLOYED_TOTAL.* The year pattern rejected the
  footnoted header «20152)»; `year_regex` now allows a footnote digit (16 datasets; re-parsed from the
  archived workbooks: only the 2015 column is added, nothing else changes).
- *Minfin.* Month names matched by stem («январь-феврал отчет» had dropped Jan-Feb 2026 from six
  STATE_*_YTD series); `update_minfin.keep_unlisted_history` carries over periods the gov.kz listing no
  longer serves; 49 lost points restored from the 33 archived bulletins (no conflict with any value
  already held), incl. Jan-Feb 2025 for 23 series, Jan-Feb 2026 for six, TAX_ARREARS_TOTAL on 1 January 2024 and
  2025, and the 2021-2022 annual columns of older editions for 18 annual series.
- *Expenditure GDP components 2010-2013.* `gaps_filled_from` fills the Taldau gap in GFCF,
  HOUSEHOLD_CONSUMPTION, NET_EXPORTS, GROSS_ACCUMULATION, TOTAL_CONSUMPTION_EXPENDITURE and the three
  volume indices from table 4439 — only while the two agree on every shared year (15 of 15, to 1e-16).
- *Labels.* IMF WEO years stamped at 31 December like BNS (a date join returned nothing before), and
  every year from the vintage's COUNTRY_UPDATE_DATE on is labelled «IMF WEO estimate/projection» in
  `transformation`; year-to-date series say so in `transformation` (34, was 1); unit strings of CPI,
  GDP_DEFLATOR and three volume indices now say «index, … = 100»; core CPI notes say monthly;
  youth unemployment is ages 15-34; stale `sources.yaml` entries carry `current_source`.

**Source errors are kept as published** and listed in `config/source_issues.yaml` (export tonnage
June 2026, NBK money 2021-12..2022, 2021 non-oil deficit, eurobonds 2022-Q4, …); DATA_CATALOG.md
shows each with a status that flips when a source corrects it. Tests 364 → 382.

## 2026-09-25 — model data, step 1 (what the archive allows): BOP from 2000, bilateral real exchange rates (user: «Сделай пункт 1»)

The network to the sources was closed in this session (stat.gov.kz, nationalbank.kz, kase.kz, gov.kz
answer 403 through the environment's proxy), so only what the archived downloads already hold was added.

- **Balance of payments from 2000-Q1 (was 2020-Q1).** CURRENT_ACCOUNT_BALANCE and the four BOP_* lines
  now read formId=481 for the 80 quarters before formId=324's first (`nbk._bop_history`). 481 was
  rejected earlier because it serves two amounts for some quarters -- but only from report_date
  2023-04-01, inside 324's range. Each download is checked: one amount per early quarter, the
  identity goods + services + primary + secondary = current account in every one of them, and 481
  equal to 324 on every quarter both carry unambiguously; any failure leaves the history out and says
  so in the manifest. The four quarters of every year 2000-2024 add up to the IMF WEO annual current
  account within 0.8 mln USD (test: tests/test_date_basis.py).
- **Six new NBK series from formId=299** (436 indicators): RER_USD, RER_RUB, RER_EUR, RER_CNY --
  bilateral real exchange rates of the tenge -- and REER_EX_OIL, NEER_EX_OIL. Monthly from 1995-01,
  December 2016 = 100, a rise is a real appreciation. Built from the form archived 2026-09-03 (to
  2026-06); the next CI run refreshes them.

**Still needed for QPM / BVAR, blocked on network access:** CPI by group (food / non-food / services /
regulated, Taldau terms not yet identified), monthly PPI, the base rate before 2024-10, the official
exchange rate before 2021-05, M0-M3 and bank rates before 2021-12 (most NBK forms serve a window from
2023-01 by default -- the date parameter still has to be found live), TONIA before 2026-02, the
government yield curve, rates and volumes of new loans, quarterly unemployment before 2023, a monthly
industrial production index.

## 2026-09-25 — model data, step 1 continued (network opened): BNS prices, production, labour

Queries found through Taldau's own endpoints (getSearchPageGridData, GetPeriodList, GetSegmentList)
and checked against BNS's releases before wiring in. 451 indicators.
- **CPI by group**, monthly from 2011-01, month-on-month and year-on-year: CPI_FOOD, CPI_NONFOOD,
  CPI_SERVICES, CPI_UTILITIES, CPI_REGULATED_UTILITIES (+ _YOY). December y/y 2011-2025 equal BNS
  element 1548 in every year (Dec 2022: food 125.3, non-food 119.4, services 114.1).
- **PPI_MONTHLY / PPI_YOY_MONTHLY** from 2011-01 (Dec/Dec 2011-2025 equal element 1626).
- **IND_PROD_MONTHLY_YOY / _MOM** from 2014-01 (October 2025: 107.1 / 99.4 as released).
- **UNEMPLOYMENT** from 2001Q1 (was 2023Q1-2025Q2, stale): element 5830 «Основные индикаторы рынка
  труда»; identical to the old cube on all 10 shared quarters. Its 2014 column is headed «20142)» —
  the same footnote trap as the 2015 labour tables; the validator's duplicate-date check caught it.
- **AVG_WAGE_1T_QUARTERLY** from 2015Q1 (element 5674, form 1-Т) — a different coverage from
  AVG_WAGE_QUARTERLY (2026Q1: 461 486 against 445 068 KZT), so a separate series.

## 2026-09-25 — model data, step 1 continued: KASE as the eighth agency, long NBK histories

Sources found live and checked before wiring in (research notes in the PR); 462 indicators.
- **KASE (new agency, `scripts/fetchers/kase.py`, `update_kase.py`).** kase.kz now has JSON/xls
  surfaces. **TONIA** moved here from the NBK widget: daily by TRADE date from 2001-09-02 (was
  2026-02-24 onward, publication-dated, weekends filled). **GS_YIELD_3M/6M/1Y/2Y/5Y/10Y**: monthly
  averages of KASE's daily Nelson-Siegel zero-coupon curves from 2019-11; the tenors computed from
  the file's parameters equal the curve KASE plots within 0.001 pp.
- **BASE_RATE**: all 91 decisions from 2015-09-02 — the endpoint needs both `from` and `to`; with
  one or none it serves the last 15.
- **EXCHANGE_RATE** from 1999-11 (was 2021-05) and new **EXCHANGE_RATE_EUR / _CNY / _RUB**: the NBK
  archive report (one request, all currencies). The 1 386 accumulated USD points are unchanged; the
  archive also carries 07.05.2021 correctly. Each run now reads the last 45 days and accumulates. The
  report's first rows (1999-10-19..21) are malformed and dropped. The isolated-spike guard now looks
  only at the dollar's last 60 days: over the history it fired on 2015-08-25, which is real.
- **M0-M3, MONETARY_BASE, DEPOSITS_TOTAL** from 1994 (was 2021-12): NBK page records. This also
  **fixes the 2021-12..2022-12 values** that open-data form 51 got wrong (M3 4.5 trn → 28.7 trn); the
  entry is gone from `config/source_issues.yaml`. From 2023 the two sources agree on every month.
- **DEPOSIT_RATE** from 1996-12 (page records) — and one month earlier than before: form 268 stamps
  month m at m+1 like the other flows (42 of 44 months equal after the shift), which the audit had
  flagged as unproven.
- **LOAN_RATE_ISSUED_LEGAL_KZT / _INDIVIDUAL_KZT** from 1997-01 (form 486, `date_basis`); the API
  lacks a few months in 2007-09 and 2014.

## 2026-09-25 — model data, step 2 (external block), part 1: Russia, the United States, world prices

New agencies `cbr`, `eec`, `fred` (one updater, `update_foreign.py`, `scripts/fetchers/foreign.py`);
472 indicators. Every source checked live against known values before wiring in.
- **Russia:** RU_KEY_RATE (Bank of Russia SOAP KeyRateXML, 66 changes from 2013-09-17, dated by
  effective date); RUB_USD (official, daily from 1998); RU_CPI_MOM / RU_CPI_YOY (EEC, monthly from
  2005 — Rosstat is unreachable from the runner; EEC y/y equals the Bank of Russia's table within
  0.05 in 156 of 156 months); RU_GDP_REAL (IMF QNEA, 2021 prices, NSA, from 2014-Q1 — 2011-13 are on
  another base). FRED's Russia series ended in 2021-22 and are not used.
- **United States (FRED, no key):** US_FED_FUNDS, US_TREASURY_2Y, US_TREASURY_10Y (monthly averages),
  US_CPI (SA), US_GDP_REAL (chained 2017 USD, SAAR).
- **World prices:** item-level WB_COMMODITY_PRICES_MONTHLY (71 series) and
  WB_COMMODITY_INDICES_MONTHLY (16) from 1960-01, from the monthly Pink Sheet.

## 2026-09-25 — model data, step 2 (external block), part 2: China, euro area, EAEU, foreign demand

New agencies `nbs`, `ecb`, `derived`; 480 indicators. Checked live against known values.
- **China:** CN_CPI_YOY (IMF CPI, % y/y, from 1994 — FRED's China series stopped in 2023-25);
  CN_GDP_REAL_YOY (NBS, single-quarter y/y, from 1993 — via the new data.stats.gov.cn JSON endpoint,
  the old easyquery API is behind a WAF; the IMF's QNEA volume for China breaks its base in 2026).
- **Euro area (ECB Data Portal):** EA_HICP_YOY (dataflow HICP — ICP ended at 2025-12), EA_GDP_REAL
  (chain-linked 2015, SCA, EA20), EA_DEPOSIT_RATE (69 changes from 1999).
- **EAEU:** BY_CPI_YOY, KG_CPI_YOY from the same EEC file as Russia.
- **FOREIGN_DEMAND_YOY:** real GDP growth of the euro area, China and Russia weighted by Kazakhstan's
  2023-2025 export shares (43.2 / 18.6 / 11.7 %, rescaled; BNS indicator 312101, recomputed from the
  2024-2025 table), quarterly from 2015-Q1. Weights and caveats in `config/foreign_demand.yaml`.

## 2026-09-25 — model data, step 5: the gravity model

New module `scripts/fetchers/gravity.py` (item-level, `config/dims.yaml`; items are ISO3 partner
codes), new agency `wits`, static CEPII tables in `data/reference/`. All checked live.
- **KZ_EXPORTS_BY_PARTNER / KZ_IMPORTS_BY_PARTNER** (BNS 312101, thousand USD, 2020–2025, 233
  partners): each year from its final July edition (the 2021 edition's second sheet gives 2020);
  country rows sum exactly to «Всего» (2025 exports 79.23 bn: China 15.20, Italy 15.64, Russia
  8.25). A partner with a blank cell is a zero flow, stored as 0 (PPML needs the zeros). Russian
  names → ISO3 through the new `dictionaries/partner_countries.csv` (235 names; an unknown name
  stops the dataset).
- **WITS_KZ_EXPORTS/IMPORTS_BY_PARTNER** (UN Comtrade via WITS, 1995–2023): the long history. Equal
  to BNS for EAEU partners but well below it for non-EAEU flows in 2020–2022 (world exports 2021:
  53.1 vs 60.3 bn) — splice to BNS from 2020.
- **KZ_TARIFF_AVERAGES** (MFN and applied, simple and weighted, 1996–2023; applied simple 4.26 %
  in 2023) and **KZ_TARIFF_APPLIED_BY_PARTNER** (2004–2023).
- **WDI_GDP_USD, WDI_GDP_CONST_USD, WDI_POPULATION** (World Bank API, 2000–2025, 213–217
  economies, aggregates dropped).
- **data/reference/cepii_geodist_kaz.csv** (GeoDist: distances, contiguity, language, colonial
  ties) and **cepii_gravity_kaz.csv** (Gravity V202211, 1992–2021: harmonic weighted distance,
  RTA/FTA, WTO/GATT, EU, sibling/dependency links). Static research releases, not refreshed.

## 2026-09-25 — model data, step 3: potential output and the output gap

Production-function inputs; 490 indicators. All checked live against BNS publications.
- **Capital (BNS form 11, Taldau, 2000–2025, billion KZT):** FIXED_ASSETS_GROSS (216 944 in 2025),
  _GROSS_START, _NET (114 878), _COMMISSIONED, _DEPRECIATION, FIXED_ASSETS_WEAR (47.0 %),
  FIXED_ASSETS_RENEWAL. Tangible assets only (term 455728 — the Taldau default adds intangibles:
  222 829). 2025 equals the publication «Основные фонды РК (2025)» to the tenge. **Book values at
  historical cost incl. revaluations (2024: +22.5 %)** — not a volume measure of K; deflate or build
  a perpetual-inventory stock from GFCF before using it in a production function.
- **Item-level (new fetcher `taldau`, `scripts/fetchers/taldau_dims.py`):** FIXED_ASSETS_GROSS/NET/
  WEAR_BY_SECTION (ОКЭД A–T, 2000–2025; mining 2025: 67.7 trn, wear 59.9 %), FIXED_ASSETS_GROSS_BY_ASSET
  (buildings, structures, machinery 98.2 trn, other, biological), EMPLOYED_BY_SECTION_LONG (2001–2019:
  adds 2001–2009 to EMPLOYED_BY_SECTION; equal on 2010–2019 once T and U — folded into S by element
  5831 — are added back). Children are checked to sum to the total. Dictionary okved_sections gains U.
- **Hours:** HOURS_WORKED (million man-hours, 2000–2012 and 2017–2025), HOURS_WORKED_QUARTERLY (from
  2016-Q1), HOURS_PER_EMPLOYEE (1 835 h in 2025). The annual 2013–2016 values exist only on a Taldau
  segment with ~8 % lower coverage (2017: 6 353 summed over quarters vs 6 848) and are NOT spliced in —
  a splice would show +9 % "growth" in 2017.
- **CAPACITY_UTILIZATION_BY_SECTOR** (NBK form 369, 13 sectors + total, 2016-Q2 onward; new fetcher
  `nbk_survey`); TOTAL equals the scalar CAPACITY_UTILIZATION in every quarter.
- **Not added:** a Eurobond country-risk spread. The one free daily price source found (the Deutsche
  Börse web API) authenticates requests with a key scraped from the site's JavaScript — the pipeline
  does not reproduce another site's client authentication.

## 2026-09-25 — model data, steps 4, 6, 7: nowcasting, МОБ/CGE, sovereign rating

497 indicators. Checked live.
- **Nowcasting — monthly state-budget taxes, 2018-01 to 2026-07** (Minfin Statistical Bulletin,
  'табл 3', million KZT, year-to-date): STATE_TAX_REVENUE_YTD, STATE_CIT_YTD, STATE_PIT_YTD,
  STATE_SOCIAL_TAX_YTD, STATE_VAT_YTD, STATE_EXCISE_YTD (+ December 2016-17). The bulletin series
  so far read only the listing's first page (to 2025) and missed the older «Statistical Bulletin»
  titles; now all pages are read (91 editions) and the period of every column is read from its
  header across three layouts (discrete quarters 2020-21 are cumulated). Only 2026-04 is missing
  (no edition). Tax 2024 = 19 700 517 mln KZT, equal to KGD's figure to the thousand. The archive
  keeps each edition's 'табл 3' as JSON rather than the ~70 MB of workbooks.
- **Ratings:** WGI_GE/RQ/RL/CC/VA/PV (Worldwide Governance Indicators, estimate, all economies,
  1996-2024; the codes changed to GOV_WGI_*.EST in the 2025 revision; KAZ 2024: GE 0.15, RL −0.38,
  VA −0.82); EXTERNAL_DEBT_SERVICE_SCHEDULE (NBK form 346: principal and interest due by sector and
  horizon; principal sums to EXTERNAL_DEBT — 182 778 mln USD at 2026-04-01 — enforced; 43.0 bn due
  within 12 months incl. on demand; the API keeps two vintages, older ones are carried forward);
  GG_INTEREST (general government interest, GFS row 24, quarterly). No machine-readable source of
  the rating history itself was found.
- **МОБ / CGE (CAEM):** `scripts/build_io_tables.py` → `data/reference/io/`: symmetric input-output
  tables (68 products, 10 tables incl. A and the Leontief inverse) and supply-use tables (125 × 72)
  for 2021-2024, long gzip CSV. L = (I − A)⁻¹ checked on every build (≤ 4e-15). BNS's A divides by
  output + imports. Run after each December release; not part of the daily run.
- **Not done yet:** household income/expenditure by decile (BNS 18651 gives decile income shares;
  Taldau expenditure by decile has only D1/D10 before 2024).

## 2026-09-25 — income by decile (CGE/CAEM calibration, distribution)

New fetcher `scripts/fetchers/bns_living.py` (every edition of BNS «Основные показатели
дифференциации доходов населения», listing 18651, plus Taldau history); 499 indicators.
- **Item-level, D01–D10:** INCOME_SHARE_BY_DECILE (annual 2011–2025) and _QUARTERLY (2011-Q1 to
  2026-Q1; Taldau lacks 2017-Q1..Q3 and 2021-Q2); INCOME_MEAN_BY_DECILE (mean monthly money income per
  capita, annual 2022–2025; 2025: 44 360 to 265 626 KZT) and _QUARTERLY (2022-Q3 on);
  INCOME_UPPER_BOUND_BY_DECILE (the decile cut-offs) annual and quarterly; HH_EXPENDITURE_BOTTOM_TOP_DECILE
  (money expenditure of D01 and D10 by item, 2001–2024, Taldau 704518 — equal to the 2024 edition's
  table 10 to the tenge).
- Shares add to 100 in every period (enforced). Taldau's annual shares equal the editions on all 30
  common points; its quarterly shares differ in the second decimal on 16 of 122 and miss quarters, so
  they are used only before the first quarterly edition (2022-Q3).
- **Fixed: GINI_COEFFICIENT, DECILE_INCOME_RATIO, POVERTY_DEPTH, POVERTY_SEVERITY held ONE quarter
  each** (the fetcher saw only the edition linked from the section page). Now 15 quarters from the
  editions, and the Gini 57 quarters with Taldau's history from 2011 (equal to the editions on every
  common quarter). New: GINI_COEFFICIENT_ANNUAL (2001–2025; 0.339 in 2001, 0.291 in 2025) and
  DECILE_INCOME_RATIO_ANNUAL (2011–2025).
- Quintiles are not stored separately: each quintile is two adjacent deciles (shares add, bounds are
  the even decile cut-offs).

## 2026-09-26 — sovereign Eurobond spread (country risk premium)

New fetcher `scripts/fetchers/kase_eurobonds.py`; 501 indicators.
- **Source:** KASE's daily settlement-price valuations of every Ministry of Finance Eurobond (free
  files, plain GET): the daily xls from 2024-08, the CMS archive of zips before (2014-2024, three
  layouts, columns found by header). Last valuation of each month. Other free sources were checked
  and rejected (AIX: no trades; LSE: history behind a signed widget; Deutsche Börse: requests need
  headers computed from a key in the site's JavaScript — not reproduced; NBK/IMF/FRED/WB: no series).
- **Item-level:** EUROBOND_PRICE_BY_ISSUE, EUROBOND_YTM_BY_ISSUE (all MinFin Eurobonds, USD and EUR,
  2014-11 on) and EUROBOND_SPREAD_BY_ISSUE (USD bonds over the FRED constant-maturity Treasury curve
  DGS5/7/10/20/30, interpolated at the remaining maturity on the valuation date).
- **Headline:** KZ_EUROBOND_SPREAD (bp) and KZ_EUROBOND_YIELD — the 2044 bond to 2020-10, the 2045 bond
  from 2022-08, **2020-11 to 2022-07 left missing** (only stale/indicative 2044 quotes; listed in
  `config/source_issues.yaml`). 2015-08 377 bp, 2016-01 348, 2020-03 276, 2022-10 312, 2026-09 65.
- **Checks:** YTM reproduces KASE's to 0.01 pp (a mismatch above 0.1 pp stops the run — it would mean a
  wrong coupon/maturity or column); an independent re-computation agrees on all 121 benchmark months
  within 0.9 bp; LSE's last trade in the 2045 bond (27.07.2026) is within 0.3 points of KASE's value.
- Not EMBI: one bond, valued by KASE. Accumulates: the first run back-filled 2014-11..2026-09; daily
  runs fetch only missing months and the last two.

## 2026-09-26 — country risk: short Treasury tenors, and the tenge's side of UIP

507 indicators.
- **Eurobond spreads:** the Treasury curve now has 1/2/3-year points (FRED DGS1/2/3), and a bond in its last
  year gets no spread (EMBI's 12-month rule). The 2020-11..2022-07 gap of KZ_EUROBOND_SPREAD stays: the short
  2024/2025 bonds are quoted in that window but are no better — 12-18 bp in April-June 2022, ninefold
  disagreement in 2022-09 and NEGATIVE spreads (to -112 bp) every month 2023-04..2024-04 while the 2045 bond
  stood at 120-170 bp (`config/source_issues.yaml`).
- **SWAP_1D** (KASE «SWAP-1D (USD)», daily from 2014-06): one-day USD/KZT FX swap rate. No KASE methodology is
  published; in 2024-2026 it tracks TONIA - fed funds, in 2022-12..2023-06 it sat at TONIA + 1 (15-17 %) while
  the differential was 11-12 %.
- **Derived (monthly):** KZT_USD_RATE_DIFF_ON (TONIA - fed funds, from 2001), KZT_USD_RATE_DIFF_1Y and _10Y
  (KASE zero-coupon curve - Treasury constant maturity, from 2019-11), and KZT_CARRY_EXCESS_RETURN — the
  ex-post excess return of tenge over dollars, (TONIA - FF) - 1200 ln(S_m/S_m-1): its mean is the average UIP
  premium (2016-2026: 7.1 % p.a., s.e. 3.1; 2023-2026: 10.9, s.e. 4.6); devaluation months -199 (2014-02) and
  -276 (2015-08). New US_TREASURY_1Y (FRED GS1).
- **Not available openly:** expected depreciation (NBK open data has inflation expectations only), so the
  ex-ante currency premium is not published as a series — it is the differential minus expected depreciation,
  to be estimated in the model.

## 2026-09-26 — first full run of the extended pipeline; BNS energy format change

- `update_all.py` end to end with every change of 2026-09-25/26: 56 min, 663 of 664 updates ok.
- The failure was the source: BNS replaced element 8582 (FINAL_ENERGY_CONSUMPTION) — a json_cube list — with a
  dump of the xlsx ({sheet: rows}). `fetch_final_energy_consumption` now reads both; the new file carries the
  series from 1991 (was 2015), 2015-2025 unchanged (2022 rounded to 41 156.45 from 41 156.454). An unknown shape
  is a StructuralChangeError, not an AttributeError.

## 2026-09-26 — model_data/: model-ready panels (derived)

New top-level `model_data/` (derived by this repository, like `analysis/`): `scripts/build_model_data.py`
reads `data/unified/` and `model_data/spec.yaml` and writes `monthly.csv` (1994-01 on, 40 variables),
`quarterly.csv` (35 variables + production function), `annual.csv` and `VARIABLES.md` (a card per variable).
Chained price and production indices, YTD flows decumulated, stocks moved from "as at the 1st" to end of
month, policy rates as monthly means of the step function, STL (robust) seasonal adjustment where the source
publishes none (BNS quarterly accounts and FRED are used as published), `_yoy`/`_saar` columns.
- **Capital stock:** perpetual inventory at 2010 prices from 2000 (annual GFCF chained with its volume index;
  δ = 8.3 %, the median BNS book depreciation rate outside the 2019-21 revaluations; Harberger start), quarterly
  from 2010 with BNS SA GFCF benchmarked to the annual figures (the 2010-22 quarterly accounts are an older,
  higher vintage). K/Y 1.3 (2010) -> 2.1 (2026).
- **TFP** (Solow residual, α = 0.665 from the QNA labour share): −17 log points 2010-Q1..2026-Q1; −12 to −22 for
  δ between 12 % and 5 % — heavy investment (Tengiz, infrastructure) with little output yet.
- Checks: chained CPI y/y vs BNS CPI_YOY 0.07 pp mean gap (0.35 max, m/m rounding); our STL on real GDP vs
  BNS's own SA: q/q correlation 0.91.
- Found on the way: the scalar EMPLOYED_QUARTERLY holds only 2 quarters (the item-level
  EMPLOYED_BY_SECTION_QUARTERLY has 2010 on and is used here).

## 2026-09-26 — models/: gravity, BVAR, r* (derived)

New top-level `models/` with `scripts/models/{common,gravity,bvar,rstar}.py`; each writes a Russian report,
charts and CSVs. Not part of `update_all.py`.
- **Gravity (PPML), 2000–2025:** WITS flows to 2019, BNS from 2020 — WITS 2020–22 imports are incomplete (2020:
  22 bn USD vs BNS 39 bn); Russia/Belarus 2010 dropped (customs-union gap in WITS: imports 24.0 vs official 31.1
  bn). Partner FE: the EAEU adds nothing over the CIS free-trade area (imports −3 %, 95 % CI −18…+15 %; exports
  −7 %). Year-FE elasticities: GDP 0.78 / 0.96, distance −1.13 / −0.65 (exports / imports). The trade-weighted
  applied tariff does not identify σ (β = +3.3, s.e. 2.3).
- **BVAR, 2011Q2–2026Q1:** 7 variables, external block exogenous, λ = 0.75, μ = 5, crisis-quarter scale s = 5
  (log ML +91 over s = 1). Pass-through 0.11 at 4 quarters, 0.19 at 8 (0.24 / 0.29 without the crisis
  scaling); +1 pp TONIA: prices −0.18 % at 8 quarters, GDP −0.12 % at 4; +10 % Brent: prices +0.7 % at 8.
- **r\* and output gap, 2012Q1–2026Q1:** r* 1.4 % in 2026Q1 (±6 pp state s.d.), real rate 6.3 %, P(r > r*) 80 %;
  trend growth 4.2 %; gap −0.5 % (production function −0.1 %, HP +0.5 %; the three gaps correlate at 0.93+).
  Maximum likelihood without priors: gap persistence 0.14, a_r −0.04, z flat at its initial value.
- Corrected `data/reference/README.md`: CEPII `col_dep_ever` is 0 for every KAZ pair (it said KAZ–RUS = 1).

## 2026-09-26 — project_knowledge/ cut from 6.6 MB to 0.29 MB to fit the Claude Project's context

Nothing removed from the data: full histories stay in `data/unified/`, full metadata in `metadata/`.
- `latest/macro_latest.csv`: was a copy of `macro_wide.csv` (5.5 MB, every series since 1947); now one row
  per series — name, agency, frequency, unit, first date, n, latest value, previous value, year-ago value
  (102 KB).
- `latest/macro_metadata.json` (535 KB) removed; `DATA_DICTIONARY.md` is a table per agency with the first
  sentence of the methodology (359 → 73 KB); `DATA_CATALOG.md` is a summary plus the known source problems
  (86 → 3.5 KB), the per-series list being `macro_latest.csv`.
- `UPDATE_LOG.md`: entries 2026-08-30 .. 09-15 moved to `docs/UPDATE_LOG_ARCHIVE.md` (357 → 48 KB here).
- New `models/{gravity,bvar,rstar}.md`: the model reports, text only.
- `tests/test_project_knowledge.py` fails if the folder passes 600 KB.

## 2026-09-26 — lagging series: bank soundness, Minfin general government, passenger turnover

- **Bank soundness.** NBK form 314 (CAPITAL_ADEQUACY_RATIO, NPL_RATIO, BANK_ROA, BANK_ROE) stops at 2024Q1, and
  ARDFM's successors hold only 2026 (gov.kz keeps just the last three monthly bulletins). New: 8 IMF FSI series
  (IMF.STA/FSIC, KAZ deposit takers, 2008Q1–2025Q4) — FSI_CAPITAL_ADEQUACY, FSI_TIER1_CAPITAL, FSI_NPL_RATIO,
  FSI_ROA, FSI_ROE, FSI_LIQUID_ASSETS, FSI_LIQUID_TO_SHORT_TERM_LIABILITIES, FSI_FX_LOANS_SHARE. Over 18 common
  quarters capital adequacy, ROA and ROE equal form 314 to 0.005 pp, so they continue it; NPL differs by definition
  (5.3 % vs 8.1 % at end-2019) and is kept apart.
- **Dating fix.** That comparison showed BANK_ROA and BANK_ROE one quarter late (form 314's «на 01.04» carries
  Q1): `date_basis: next_period_start` added; they now end at 2024Q1.
- **Minfin GG_* (IMF-methodology general government).** Minfin renamed the file ("General government sector data
  for Q2 2026", and a Russian title for Q1 2026), the fixed title marker missed both, and the series stayed at
  2025Q4. The lookup is now a pattern over all 23 listed editions (2020-03 .. 2026-09); each file holds only its
  own year, so the history is their union: 2019Q4, 2020Q1, 2021Q1–2026Q2 (was 2025Q1–Q4). Dropped as not data:
  pre-filled zeros for unreported quarters, and the Q2 2020 file's columns headed "2019/1", "2019/2" (its first
  column equals the Q1 2020 file's 2020/1). 2020Q2–Q4 are not in any listed file.
- **Passenger turnover.** PASSENGER_TURNOVER_MONTHLY equals Taldau index 2972310 «пассажирооборот расчетный»
  (period «месяц с накоплением»); history from 2021-01 added (68 months, was 4). The annual PASSENGER_TURNOVER
  (index 702177) is published only to 2017 (272.8 bn p-km); 2972310 starts at 106.8 bn in 2021 and breaks again in
  2023 (116.5 → 72.8 bn); 2018–2020 are not published. Not joined; lifecycle note rewritten.
- Tests: tests/test_lagging_series.py (10).

## 2026-09-26 — a failed dataset no longer blocks the daily run

`update_all.py` used to stop the unified rebuild and the commit on any single `error` (2026-09-25: one BNS file
format change held back ~660 healthy series). Every updater logs `error` before writing, so a failed dataset
keeps its previous processed file and unified values; the run now continues, lists the failures at the top of
the update report and raises one GitHub Actions warning per failure (plus the job summary). It still stops when
more than 20 % of datasets fail — an outage or a shared-code bug. Test: `failure_gate` in
tests/test_lagging_series.py.

## 2026-09-26 — debt structure completed for the sovereign-rating models: 515 -> 519 indicators

**Why.** An independent check of the Fitch / Moody's / S&P input sheets (project «Проект
обновление данных в моделях») found that the foreign-currency share of government debt divided
the Government's external debt (row 1.2 of the bulletin's «табл 22 кв») by GOV_DEBT — the
«Total State and State Guaranteed debt» line (sections I + II + III, i.e. including the
National Bank, local executive bodies and guarantees) — and took the 1 October snapshot as the
year's value. A like-for-like denominator, the National Bank row and a general-government
interest figure were missing from the dataset.

**Minfin (4), all from documents the pipeline already reads daily:**
- CENTRAL_GOV_DEBT — section I, row 1 «Долг Правительства Республики Казахстан» (36.82 trillion
  KZT at 2026-07-01; = GOV_DEBT_DOMESTIC + GOV_DEBT_EXTERNAL exactly, but 22 dates from
  2020-01-01 against the snapshot documents' 11).
- CENTRAL_GOV_DEBT_EXTERNAL — row 1.2 in the sheet's tenge column (8.35 trillion), the tenge twin
  of GOV_DEBT_EXTERNAL_USD; kept as its own id for the same coverage reason.
- NBK_DEBT — row 2 «Долг Национального Банка» (2.93 trillion at 2021-01-01, 0 by 2025-07-01,
  blank from 2026-01-01 — the parser skips blanks). Section I is already consolidated
  (I = row 1 + row 2 + row 3 − row 3.1, verified to the cent), so general-government debt on the
  bulletin's own definitions is section I − NBK_DEBT; guarantees (II, III) are contingent.
- STATE_BUDGET_DEBT_SERVICING — «табл 3», functional group 14 «Обслуживание долга» of the STATE
  budget (1.87 / 2.23 / 2.66 trillion for 2023–2025); the excess over the republican-only
  GOV_DEBT_SERVICING (57.5 / 50.3 / 52.6 bn) matches the local budgets' own row 14 in «табл 12»
  to within 1 bn.

**Parser change, shared by every «табл 22 кв» series.** In the 2020-01-01 column the tenge cells
of rows 2, 3, II and III are blank while the USD cells are filled (NBK: 8,968.4 mln USD) — a
blank there is not a zero. `_fetch_debt_structure_row` now converts such a cell at the sheet's
own implied rate for that date (section I row KZT / USD, 381.2 for 2020-01-01 — the II./III.
anchor rows are themselves blank in tenge there) and appends the converted dates to the dataset
note; a cell blank in both currencies is still skipped. LOCAL_GOV_DEBT and STATE_GUARANTEED_DEBT
thereby gain their 2020-01-01 point (21 → 22 dates each); nothing else in those series changes.

**Cross-check against IMF WEO.** General government gross debt (GGXWDG, 24.56% of 2025 GDP =
38.74 trillion KZT) equals section I − NBK_DEBT + II + III at 2026-01-01 (36.44 − 0 + 2.29 +
0.006 = 38.74): the WEO series includes state guarantees but not the National Bank's debt — the
two coincide with I + II + III only in 2025, when NBK_DEBT is already zero.

Tests: full suite 459 passed after rebasing onto main (`tests/test_minfin_debt_structure.py`: section-anchored row lookup, the USD
fallback, the section identity with row 3.1, the «табл 3» annual columns). Data files and the
unified dataset were rebuilt locally for the nine «табл 22 кв» / «табл 3» indicators only;
the scheduled CI run refreshes the rest.

## 2026-09-26 — NBK form downloads archived in canonical form; 101 same-content copies removed

**Why.** The insurance form (formId=132, 13.7 MB, read by INSURANCE_PREMIUMS_GENERAL/LIFE) was archived
again on nearly every run since 2026-08-31, often several times a day: 102 files, 4 distinct contents.
The rows were the same and in the same order; what changed on every call was the per-page `columns`
block — the API labels `residency` "Residency of institutional units" on some pages and "residency"
(null before 09-15) on others, in a new random mix each time — so the byte-level dedup of
`lib/raw_store` never matched. Every other form already had one file per content; `row_id` is stable.

**What.** `fetchers.nbk._fetch_nbk_form_paginated` now archives the canonical form of the pages
(`scripts/lib/nbk_pages.py`): all rows unchanged and none dropped (repeats kept), sorted by
report_date then full row content; envelope fields once, `n_pages`; distinct column entries sorted;
sorted keys. Only page boundaries and the API's row order are not kept. The manifest records
`raw_file`, `raw_format` (`nbk-open-data-form/canonical-v1`), `raw_normalisation`, `rows_archived`.
Checked live: a second same-day run stores no new file. `scripts/dedup_raw.py --nbk-forms` groups the
NBK form files by canonical content (keeping a canonical file where one exists, else the earliest),
removed 101 files / 1 307 MB (insurance 98, the 324 and 481 forms under CURRENT_ACCOUNT_BALANCE one
each, replaced by today's canonical copies) and re-pointed their manifests; a manifest without
`raw_file` is now taken to name the file of its own stem. Record: `data/raw/dedup_2026-09-26.json`
(`nbk_forms_removed`). Five new tests (`tests/test_nbk_pages.py`).

**Also.** The five BoP series (CURRENT_ACCOUNT_BALANCE, BOP_GOODS/SERVICES_BALANCE, BOP_PRIMARY/SECONDARY_INCOME)
read form 324 and, for 2000–2019, form 481 under the same id, so the 481 download overwrote the dated manifest
of the 324 one and was filed as a same-day "revision" (`_HHMMSS`). `_bop_history` now archives 481 under
`<ID>_HISTORY`: two manifests per series per day, no false revision; the series are unchanged (104 quarters).

**WITS.** Every WITS answer (7 series) was archived again on every run although only `header.prepared`, the
time WITS built the answer, differed. `gravity._save_raw` was meant to skip such answers, but
`raw_store.latest_raw_file` returned the dated *manifest* (it sorts after the `.json`), so the check never
matched. `latest_raw_file` now never returns a manifest, and `_save_raw` still writes the day's manifest,
naming the file that holds the data. `dedup_raw --wits` removed 14 copies (record: `wits_removed`). Seven
manifests of 2026-09-25 named files from a second run that day that were never committed; they now name
the file archived that day, with a note, and are listed under `wits_never_committed` (not as removals —
their bytes are unknown). No dangling manifest left. Checked live: two WITS runs, no new file.

The CI run of 2026-09-26 09:45 (old code) added one more insurance copy (`…_094522.json`); removed on
merging main, same record (116 files in all).

**First CI run on the new code (2026-09-26, run 36239472600).** No new insurance or WITS copy. It archived
38 NBK forms for the first time in canonical form (18.4 MB); each held the same data as the form's last
old-format file, so those 38 old copies (18.5 MB) were removed with `dedup_raw --nbk-forms` (same record).
From now on an NBK form or WITS answer is stored again only when its data change.

## 2026-09-26 — National Fund receipts by tax and payment: 519 -> 534 indicators

**Why.** The pipeline had the National Fund's assets, portfolios and the NBK's monthly transfer
flow (from 2024), but not what flows into the Fund by tax. CAEM (`NFRK_R_oil_*`) and the fiscal
blocks of the models need the oil-sector taxes; the CAEM mission file stops in 2023 and has holes.
Sources were surveyed beforehand (`Справочники_МВФ/sources_nf_receipts.md`).

**Minfin (15 series, monthly, year to date, million KZT; source thousand KZT).** Every «Statement
of receipts and application of the National Fund … as of 1 <month>» / «Отчет о поступлениях и
использовании Национального фонда» of activity 7294 on gov.kz (all listing pages; 106 documents,
reports as of 1 Feb 2018 … 1 Jul 2026, all parsed). Series: NF_OIL_CIT_YTD, NF_EXCESS_PROFIT_TAX_YTD,
NF_BONUSES_YTD, NF_MET_YTD, NF_RENT_TAX_EXPORT_YTD, NF_PSA_SHARE_YTD, NF_PSA_ADDITIONAL_PAYMENT_YTD,
their line NF_OIL_DIRECT_TAXES_YTD, NF_OIL_OTHER_RECEIPTS_YTD (fines, damages, other non-tax),
NF_OIL_RECEIPTS_YTD (the two lines added), NF_PRIVATIZATION_YTD (privatization + transfer of
national-company assets to the competitive environment; the sale of bank-loan-portfolio assets is
not in it), NF_INVESTMENT_INCOME_YTD (the receipts line «investment income from the Fund
management» only: the NBK-approved income of the last approved period, a quarter to three quarters
behind the month; December is the full year only in 2018, 2020, 2021 — nine months in 2019 and
2023, 30.3 bn in 2022 — and there is no December 2024 or 2025, the approved annual reports book no
investment income in receipts; their item «Investment income, total», the NBK's full-year result
with the exchange-rate revaluation, is not used), NF_GUARANTEED_TRANSFER_YTD,
NF_TARGETED_TRANSFERS_YTD and NF_TRANSFERS_YTD. The flow series NATIONAL_FUND_TRANSFERS (NBK, from 2024-02) stays; the Minfin
total is year to date by type from 2018 (2025: 5 250 bn against 5 201 bn summed from NBK months).
- Lines are found by EN/RU label (rows moved: budget-loan repayment lines in 2025–2026, investment
  income moved out of receipts in the approved annual reports); a line printed blank is zero.
- The period is read from the sheet heading, not the listing title (25467 says 2020 for 2019;
  26492, listed as 1 December 2018, is a second copy of 1 November). Document 638881 is headed
  «1 March 2024» but its numbers lie between 1 March and 1 May and it was posted on 2024-04-03:
  `DOC_PERIOD_OVERRIDES` makes it 1 April 2024. The approved annual reports for 2018 (26493) and
  2024 (866047) stand in for the missing reports as of 1 January 2019 and 2025. The approved 2023
  report (677412) has lines 21–23 one row up (land sales 53 349 = KGD code 303102 stand as
  privatization): `DOC_LINE_EXCLUSIONS` takes 2023 privatization from the 1 January 2024 report.
- Four identities on every report (2 thousand KZT): seven taxes = direct taxes, four items =
  other oil-sector receipts, first-level lines = «Receipts, total», lines = «Application, total». A
  failing report is left out and named in the note. Two documents are repaired first
  (`NF_DOC_FIXES`, each fix checked against the labels it expects): in 866029 (as of 1 July 2025,
  the re-issue with the half-year income) every value from the second budget-loan line to the
  management expenses sits one row too high — found by the two total identities, the only report
  failing them; moved back, 2025-06 reads guaranteed transfer 2 000 bn (was 1 120), targeted 1 120
  (was 23.7), privatization 0.608 (was 1.0), investment income 2 480.8 (was 0). In 946754 (as of 1
  January 2026) 23 000 000 thousand stands against «transfer to the competitive environment» and
  the bank-asset line is missing; the approved report for 2025 (Decree No. 1328, NBK file 135446,
  p. 4) has 2.5 blank and 2.6 «sale of assets by the organization improving banks' loan
  portfolios» = 23 000 000: 2025-12 privatization is 1.284 bn (was 24.284). All 106 pass.
- The daily run reads a report from `data/raw/minfin/` when its id is archived there with the size
  gov.kz writes into the upload path (`…_original.36864.xls`), and downloads only new or re-uploaded
  ones (checked: 0 of 106 downloaded on the second run).
- Missing months: May 2018, November 2018 (no report as of 1 June / 1 December 2018), April–May
  2026 (not published). Not interpolated.

**History 2002–2017 (the seven taxes).** KGD «Динамика поступлений налогов и платежей в
Национальный фонд», one by-tax workbook per year, loaded once by the new
`scripts/load_nf_receipts_history.py` into `data/reference/nf_receipts_kgd_history.csv` (1 433
rows; workbooks archived as `minfin_nf_receipts_history_kgd_<year>_2026-09-26.*`). Rows by
Russian label; a workbook is kept only if its tax rows add up to «ИТОГО по налоговым
поступлениям» in every month — 2005 fails (misplaced numbers) and there is no 2006 file; 2003–2004
start in August. The fetcher prepends KGD months before 2018-01 only while KGD equals Minfin in
every shared December (2018–2024: 7 of 7 for all seven taxes). Within the year KGD and Minfin
differ now and then by payment timing (CIT: 21 of 79 months equal, largest gap 2.3 bn; rent tax
largest 12.3 bn); the note says so.

**Cross-checks (December, bn KZT).** Against the source note: 2022 CIT 2 266.198, MET 1 582.031,
PSA share 1 477.397; 2023 1 532.974 / 1 282.495 / 1 035.543; 2024 1 265.822 / 680.875 / 1 202.176;
2025 1 300.317 / 899.223 / 1 045.387 — all equal. Against CAEM `nfrk_detail.csv` 2014–2023, all
seven taxes: largest difference 0.000008 bn. CAEM's holes are filled here: PSA share 2014 (357.477),
MET and PSA share 2017 (626.350, 285.893), also EPT 2008/2012 and PSA share 2008–2009. 2002–2004
and 2007–2013 equal CAEM wherever both have a value.

Tests: `tests/test_minfin_nf_receipts.py` (25: synthetic sheets with moved rows and RU labels, the
four identities one by one, blank = zero, investment income only from the receipts line, the
heading → period table incl. the typos, the two document fixes on the archived reports and their
label guard, the period override, the line exclusion, the latest posting winning, a failing report
left out, the archive read, December = KGD's January–December column for 2023 and 2024, the
December overlap rule, the KGD workbook identity). Full suite: 495 passed. Only the 15 new fetchers
were run live; the unified long file gained 2 285 rows, the wide file 15 columns, no existing row
or cell changed (against origin/main dfc74557).

## 2026-09-27 — BNS CPI publication «Индекс потребительских цен и производные показатели» (Т-15-02-М), 2004–2026

**What.** Ten item-level datasets (config/dims.yaml, `fetcher: bns_cpi`), monthly, one per
comparison base: `CPI_DETAIL_{MOM,YTD,YOY,AVG_YOY}` (total, food/non-food/services, the COICOP
divisions, ~250–300 individual goods and services a year, the three core-inflation baskets, and the
total and groups for every region), `RETAIL_PRICES_{MOM,YTD,YOY,AVG_YOY}` (retail price index,
goods, national and regional, from 2022-10) and `CPI_CONTRIBUTION_{MOM,YTD}` (contribution to CPI
growth, p.p., from 2020-01). 91 312 rows in CPI_DETAIL_MOM alone, 643 item codes, 2004-07 … 2026-08.

**Sources.** stat.gov.kz → Экономика → Цены → Электронные таблицы: 19117 (Т-15-02-М, 47 editions
2022-10 … 2026-08; read daily, the latest three editions and any month not yet stored), 166775
«Индекс потребительских цен в РК» (284 editions 1999-05 … 2022-12; the 222 from 2004-07 read — the
earlier ones are html text tables in a pre-COICOP grouping) and 27168 «Вклад отдельных
составляющих…» (36 editions 2020–2022). History loaded once by `scripts/backfill_cpi_publication.py`
(needs `unar` for the rar archives; the archives are not added to data/raw).

**Layouts.** Russian labels 2004–2007; «Kazakh\nRussian» in one cell 2008–2012; both languages on
one line or Kazakh alone 2012–2019 (the Russian label recovered from the clean editions); Kazakh
in column A and Russian in the last column 2019–2022; Russian from 2022-10. Columns are read by
their header text (the dative month and year), not position; the quarterly columns and the fixed
December base are not kept. Fixed: BNS headed the year-on-year column «июню» in July 2024 and
July 2025 and «январю 2025г.» in February 2026 (read as year-on-year, the manifest says so); a
March 2008 row labelled «Продовольственные товары» that is alcohol and tobacco; «Мужская»,
«Женская», «Детская», «Колготки», «Сорочка верхняя» printed twice (clothing / footwear) are
qualified by the heading they sit under; May 2021 of the contribution table is Kazakh-only and
takes its labels from April/June 2021 (46 identical rows).

**Checks.** Equal to the scalar CPI, CPI_YOY, CPI_YTD, CPI_FOOD(_YOY), CPI_NONFOOD(_YOY),
CPI_SERVICES(_YOY) and CORE_CPI_* on all common months (2011-01 … 2026-08; one 0.1 difference,
CPI_FOOD_YOY 2022-06). The two publications agree on all 4 052 values of 2022-10 … 2022-12. The
contribution of «Товары и услуги» equals CPI m/m − 100 within 0.06 every month. Left as published
and reported: retail food YTD, table 4 against table 5, February–June 2026 (0.7–0.8 apart);
housing-and-utilities contribution printed twice with different values in 2024-08 and 2025-04;
retail avg-YoY column of February 2026 (cereals 86.1 against 107.8 y/y).

Tests: `tests/test_bns_cpi.py` (35). Full suite: 530 passed. macro_dims_long.csv.gz grows from
3.1 to 5.3 MB.

## 2026-09-27 — IMF BOP, IIP and GFS, and every WDI series for Kazakhstan

**What.** Twelve item-level datasets (config/dims.yaml):

| Dataset | Source (IMF SDMX 3.0 / World Bank) | Series | Period |
|---|---|---|---|
| `IMF_BOP_QUARTERLY` / `_ANNUAL` | IMF.STA/BOP, BPM6, million USD | 853 / 894 | 1995Q1 – 2026Q1 / 1995 – 2025 |
| `IMF_IIP_QUARTERLY` / `_ANNUAL` | IMF.STA/IIP, positions, million USD | 464 / 462 | 1998Q1 – 2026Q1 / 1997 – 2025 |
| `IMF_GFS_OPERATIONS_KZT` / `_PCT_GDP` | GFS_SOO: revenue, expense, net lending, financing, by subsector | ~1 540 | 1992 – 2023 |
| `IMF_GFS_COFOG_KZT` / `_PCT_GDP` | GFS_COFOG: expenditure by function and subsector | 566 | 1997 – 2023 |
| `IMF_GFS_BALANCE_SHEET_KZT` / `_PCT_GDP` | GFS_BS: financial assets and liabilities by instrument | ~440 | 1992 – 2023 |
| `IMF_QGFS_KZT` | QGFS: cash sources and uses, S13 and S1311B, billion KZT | 96 | 1999Q1 – 2025Q4 |
| `WDI_KAZ` | World Bank WDI, every non-empty series for KAZ | 1 329 | 1960 – 2025 |

New `scripts/fetchers/imf_dims.py` (fetcher `imf_sdmx`): one generic reader for any IMF dataflow —
series key with wildcards, the dimensions that form the item code (`NETCD_T.CAB`, `S13.G1_T`),
English names from the dataflow's own codelists (structure query, references=all), a divisor
(USD → million USD, KZT → billion KZT). Quarterly flows dated at the quarter's first day, positions
at its last day. The IMF data are re-downloaded once a week (`REFRESH_DAYS`; the full set takes
~6 minutes), the stored records returned in between. `gravity.fetch_wdi_country` pages through the
World Bank sources API (source 2, KAZ, 5 pages × 20 000). Raw answers archived gzip-compressed.
GFS 1972–1991 (zeros) dropped.

**Checks.** IMF current account = NBK CURRENT_ACCOUNT_BALANCE in 94 of 104 common quarters;
2023Q1–2025Q2 differ by 14–350 mn USD (NBK revised them, the IMF's BOP not yet — NBK stays the
source for the headline balances). IMF net IIP = NBK IIP_NET on all 22 common quarters (one day
earlier). WDI nominal GDP = WEO nominal GDP 1994–2024 within 0.1 %. GFS general government:
revenue − expense − net investment in nonfinancial assets = net lending every year 2010–2023.
GFS revenue is NOT the WEO revenue series (2023: 27 897 against 26 253 bn KZT — different coverage
of the National Fund's income); both kept.

Tests: `tests/test_imf_dims.py` (14). Full suite: 544 passed. macro_dims_long.csv.gz 5.3 → 7.6 MB.

## 2026-09-27 — history for the fiscal, core-inflation, retail and credit blocks

Asked for: the budget monthly and quarterly before 2025, core inflation before 2023, retail
volume by goods group, credit by type before 2022, and the CPI detail visible in the Project.

**Budget.** The Minfin monthly Statistical Bulletins are online back to January 2019 (90 xlsx,
found by title search; the budget direction's listing shows only the latest ~14). New
`scripts/backfill_minfin_bulletins.py` read them all once (`minfin.BULLETIN_ARCHIVE`); every
bulletin series now keeps that history and the daily run lays the listed editions over it
(`_with_history`). Табл 3's January-to-month column and row labels are found by header text (the
2019-2021 layout had them in other columns, with quarterly columns in between); a «YYYY ж. есеп»
header over quarterly columns is no longer read as an annual figure. Result: STATE_BUDGET_*_YTD
2019-01 … 2026-07 (80 months, was 14), the 20 other bulletin series from 2019, annual state and
local budget from 2016; new quarterly STATE_BUDGET_REVENUE_Q / _EXPENDITURE_Q / _DEFICIT_Q,
2019Q1 … 2026Q2, discrete quarters from the January-to-month figures and the annual report.
Checks: on the 14 months stored before, every value is unchanged; the derived quarters equal the
quarterly columns the 2020-21 bulletins printed (2019Q1-Q3, 2020Q1-Q4) to the unit; the four
quarters add to the annual report; revenue − expenditure − lending − financial assets = deficit
every month except 2021-09 (90 bn apart in the bulletin itself, source_issues). The general
government quarterly cash operations 2008Q1 … 2025Q4 were added this morning (IMF_QGFS_KZT).

**Core inflation.** CORE_CPI_YOY_EX3 / CORE_CPI_MOM_EX3 from 2011-01 (were 2023-01): Taldau 703082,
the same «без фруктов и овощей, бензина и угля» basket under its pre-2023 index. Its Oct-Dec 2022
equal the Т-15-02-М tables to the rounding; twelve chained m/m reproduce y/y within 0.6 in all 132
months. The seven-component basket has no pre-2023 series on Taldau.

**Retail.** RETAIL_TRADE_INDEX_MONTHLY from 2016-01 (Taldau 702041; April 2026: 104.96 there, 105.0 in
the bulletin, which wins); new RETAIL_TRADE_INDEX_FOOD_MONTHLY, _NONFOOD_MONTHLY (y/y) and
RETAIL_TRADE_INDEX_YTD (January-to-month), 2016-01 … 2026-04. October 2025 is missing on Taldau.

**Credit.** New BANK_LOANS_STB_{TOTAL, KZT, FX, SHORT_TERM, LONG_TERM, LEGAL_ENTITIES, INDIVIDUALS,
BUSINESS, HOUSEHOLDS}: NBK «Кредиты экономике от БВУ (исторические данные)», end of month, 1996-01 …
2026-08 (business/households from 2003), dated as the money stock (end of month m = 1st of m+1). The
currency, status and business/household splits add to the total every month; households equal form
445's individuals in all 44 common months. Short-term 2000-08 carries an extra digit (source_issues).
No official time series of subsidised («льготное») lending was found: NBK's open data has only the
state agricultural lenders' portfolio (form 59, quarterly from 2025); Damu and Baiterek publish
annual reports only.

**Project.** `project_knowledge/latest/cpi_detail_latest.csv` (38 KB): the CPI publication's latest
month, per item and region, indices and contributions.

Tests: `tests/test_history_extensions.py` (9).

## 2026-09-27 — supply and use by product and region: production, trade, domestic use

Asked for: production, exports, imports and domestic consumption in physical and value terms,
by industry/product and by region. All new data are item-level datasets
(config/dims.yaml → data/unified/macro_dims_long.csv.gz).

**Trade by commodity and region** (the BNS customs workbooks 446905/446906, monthly 2015-01 …
2026-07, both flows, thousand USD and tonnes). EXPORTS_/IMPORTS_{VALUE,VOLUME}_BY_HS_CHAPTER:
the 96 HS chapters, national. EXPORTS_/IMPORTS_{VALUE,VOLUME}_BY_REGION_HS_SECTION: 21 HS
sections × 20 regions. EXPORTS_/IMPORTS_VOLUME_BY_REGION_PRODUCT: 19 commodities (coal, crude,
petroleum products, ores, cement, steel, ferroalloys, non-ferrous metals, flour, sugar,
sunflower oil, fertilisers) by region. Each file is read once for all its datasets
(fetchers/bns_trade.scan); every group is re-checked against the published national and
regional totals. September 2022: the national rows are 1-4 % below their own regions
(source_issues trade_national_row_2022_09); the Almaty-city import block misses its heading
by ≤0.003 % in four 2023 months (tolerance now 0.01 %). Region = where the trader is registered.

**Resources and use, national, physical units** (BNS publication 19065, archive 72035; 85
editions read by scripts/backfill_resource_use.py). RESOURCE_USE_MONTHLY (the month),
RESOURCE_USE_YTD (January to the month) 2018-03 … 2026-07, RESOURCE_USE_ANNUAL (final, 2021-24):
~270 industrial products, grain and vegetables, socially important foods (315 in all) —
resources, production, imports, use, exports, sales on the home market. Checked: coal
January–July 2026 production 63 029 kt, exports 17 833 kt, wheat exports 4.95 Mt — the
edition's own figures; resources = production + imports in 99 % of rows. BNS revises past
months only inside the cumulative figures (wheat exports January–March 2026: 3.66 Mt first,
~2.6 Mt implied by July), so for totals use the YTD dataset.

**Annual balances.** AGRI_BALANCE (publication 19517, 2017-2025): grain, grain products, meat,
milk, eggs, potatoes, fruit, sugar beet, sunflower seed, vegetable oil — stocks, production,
imports, feed/seed/processing/losses, exports, personal consumption (total and per head),
stocks; grain 2024: production 25.2 Mt, exports 8.25 Mt, feed 3.97 Mt. ENERGY_BALANCE_TJ /
_NATURAL (publication 19275, 2021-2025): the fuel-energy balance, ~40 fuels × ~85 flows (supply,
transformation by plant type, own use, final consumption by 20 sectors); production + imports
+ exports + bunkers + stock change = total primary supply every year (2025: 3.35 million TJ).
No regional energy balance is published after 2020.

**Industry by region, monthly** (Taldau, 2020-01 onward). INDUSTRY_OUTPUT_BY_REGION_MONTHLY
(701592): output in million KZT, 20 regions × ОКЭД sections and divisions (31 items); the
regions add up to the national figure exactly. INDUSTRY_PRODUCTION_PHYSICAL_BY_REGION_MONTHLY
(701608) and INDUSTRY_SHIPMENTS_BY_REGION_MONTHLY (701622, total and to the domestic market):
69 products (BNS's main-products list and further КПВЭД products), unit in item_name.
Re-downloaded weekly (refresh_days). REGIONAL_PRODUCT_BALANCE: derived production − exports +
imports by region for the 19 commodities, with the domestic shipments beside it — a cross-check,
not a statistic (BNS publishes no regional product balance).

**Project.** `latest/resource_use_latest.csv` (78 KB): the resources-and-use table for the
latest January–month against a year earlier.

Tests: `tests/test_supply_use.py`.

## 2026-09-27 — the budget back to 2013, December, gaps, non-oil deficit before 2022

**Pre-2019.** Minfin keeps the same monthly Statistical Bulletin for 2003-2018 as one RAR per year
(«Статистический бюллетень за 2017 год (12 месяцев)»); 2013-2018 are xls/xlsx with the tables of the
current editions. `scripts/backfill_minfin_bulletins.py --yearly 2013-2018` downloads and unpacks them
(7z) and reads табл 3, 4, 8, 10 and 11 (not табл 6 and the higher tables, numbered differently before
2019). STATE_BUDGET_{REVENUE,EXPENDITURE,DEFICIT}_YTD, net lending and financial assets now start in
January 2013 (158 months); the quarterly STATE_BUDGET_*_Q in 2013Q1 (54 quarters); republican
wages/capital/pensions from 2013, local economic-classification lines from late 2014, oil export
duties, property and land tax from 2013. Checked: January-June 2017 revenue 5 010 193.2 as printed;
January-December 2016-2018 equal the annual reports; revenue − expenditure − net lending − financial
assets = deficit in all 70 months 2013-2018. 2008-2012 are PDF (number columns not separable from the
text layer) and are not read.

**December.** The «на 1 января» editions carry January-December but their табл 3 has annual columns
only, and the period was read from табл 3 alone: every December was missing. The period now comes from
any table of the edition, and the January-December column is the year's report column. Where that
edition is not online (2025) the annual report stands in. December now equals the annual report in
every year 2016-2025 (2020 expenditure: the report was later revised by 2.8 bn).

**Gaps.** Rows padded with empty cells (2019-2021 editions) and the class code in another column hid
the economic-classification lines and customs duties; a Kazakh-titled edition (May 2023) was not found
by the title search; the September 2022 - May 2024 editions print subsidies as specific 311 only (equal
to 310 in all 128 table-editions that print both). Republican/local wages, capital, pensions and
subsidies went from 50-71 to 86 months 2019-2026, customs duties from 62 to 87. Still missing, because
the editions are not online: April 2020, December 2025 (except табл 3 lines), April 2026; state
subsidies (табл 6) 2022-09 … 2024-05, where the table printed no subsidies line (source_issues).

**Non-oil deficit.** Minfin prints it from April 2022. In every printed month it equals deficit −
transfers from the National Fund − export duty on crude oil (44 months, to 1 mln KZT), so
STATE_NON_OIL_DEFICIT_YTD now starts in January 2018 by that identity. The annual
STATE_NON_OIL_DEFICIT for 2019-2021 was the financing row copied into the non-oil line by Minfin
(+1.29, +2.81, +2.53 trn); replaced by the identity (−5.51, −8.16, −8.06 trn; source_issues).

Tests: `tests/test_history_extensions.py` (15).

## 2026-09-27 — seven gaps for policy analysis: quasi-fiscal lending, expectations, import prices, NEER, wages, regional budgets, budget 2011-2018

**Why.** The user listed seven things missing for the SVAR and pass-through work (table «Чего нет /
Зачем нужно / Где взять»). All seven are now in the pipeline, 22 new item-level datasets.

**1. Quasi-fiscal lending.** LOANS_BY_CREDITOR_TYPE (NBK formId=445): loans by creditor —
banks, «other public sector» (the development institutions), microfinance, mortgage companies —
× currency × borrower, quarterly 2022-01…2023-07, monthly since. Other-public-sector lending to
business: 1 486 bn KZT (2022-01) → 4 485 bn (2026-08), 12.4% → 18.8% of business loans (banks +
OPS). NATIONAL_FUND_DOMESTIC_OPERATIONS (470): the National Fund's Kazakh bonds (3 378 bn at face)
and equities, FX sales, transfers, monthly from 2024-02. NBK_MONETARY_SURVEY (50): the NBK balance
sheet by line — the API now gives a mnemonic with each row code, and the identities (1 = 1.1 + 1.2 +
1.3, 3 = 1 + 2 …) hold, so it is connected (sources.yaml had declined it for lack of labels);
2.4 = claims on non-bank financial institutions, 5.2 trn. DAMU_SUBSIDISED_LOANS_ANNUAL / _MONTHLY:
sums of the ~120 000 project rows of Damu's monthly subsidy report (region × programme × ОКЭД section
× business size, by approval year since 2010, by month since 2024); region totals equal the file's
summary sheet. Approved loans: 1 186 bn (2020), 1 583 (2021), ~1 000 a year 2022-2024, 366 (2025),
26 (Jan-Aug 2026). DEVELOPMENT_INSTITUTIONS_BALANCE_SHEETS: balance-sheet lines of every IFRS
statement Baiterek (consolidated), DBK, the Kazakhstan Sustainability Fund and the Agrarian Credit
Corporation filed on KASE (fetchers/kase_ifrs.py; 104 xlsx; only columns with assets = liabilities +
equity are kept; header typos resolved by the statement's own date). Baiterek: assets 4 719 bn
(2018) → 19 048 (2025), loans to customers 2 399 → 8 033, finance leases 275 → 2 355, bonds issued
1 440 → 7 500.

**2. Budget 2011-2018** (checkpoint commit of this branch). STATE_TRANSFERS_RECEIVED_YTD (the
bulletin's «Поступления трансфертов» row, equal to the NF transfers in every overlapping month) lets
the non-oil deficit identity run before 2018: STATE_NON_OIL_DEFICIT_YTD from 2013-01 (plus four
2011-2012 months found in xls), annual non-oil deficit from 2013; STATE_BUDGET_*_Q from 2010Q1 using
the quarterly columns the bulletins print (the year carried across merged header cells). 2011-2012
monthly editions are PDF only. Still missing: 2020-01, 2020-04, 2026-04 (editions not online).

**3. Expectations.** INFLATION_EXPECTATIONS_SURVEY: the NBK household survey workbook — every
question's answer shares since 2016-01 (≈30 questions, 247 items) and the medians (perceived,
expected 12 m, expected 5 y from 2025). The long-standing February 2022 outlier (9.6) is explained:
the workbook's Q6 shares for that month are a copy of Q5's — the only such copy in 2016-2026
(source_issues updated, new entry inflation_expectations_survey_2022_02_q6). PROFESSIONAL_FORECASTS_SURVEY:
the analysts' survey chronology since 2022-08, medians by round and target year (Aug 2026: CPI Dec/Dec
2026 10.0, 2027 8.5; base rate 2026 16.0; CPI in 5 years 5.3; neutral rate 9.0). By sector (14 ОКЭД
slots, quarterly since 2005/2016): finished-goods price expectations and actuals, raw-material and
import-price expectations, demand expectations, and PRICE_FACTORS_BY_SECTOR (formId=384, share of
firms citing demand, raw materials, wages, exchange rate … since 2020-Q2). «Other industries» of
forms 362-366/384 is the N.R.S slot of the others.

**4. Import prices.** IMPORT_PRICE_INDEX_BY_HS_SECTION / _EAEU_ / _NON_EAEU_ (Taldau 19073959/60/61):
the 21 HS sections, month vs December of the previous year, 2020-01 on; IMPORT_PRICE_INDEX_YOY_BY_HS_SECTION
bridges 2016-2019 (year on year). July 2026 vs December 2025: all imports 97.2 (EAEU 98.4, rest 96.7);
footwear (XII) 98.0, textiles (XI) 98.8, cars (XVII) 97.3.

**5. Import-weighted NEER.** EXCHANGE_RATES_OFFICIAL_MONTHLY: monthly means of 18 NBK official rates
since 2010, one request per currency (a joint report shifts columns when a currency is missing),
rates printed below 1 KZT dropped (UZS, BYR before 2014), the Belarusian rouble restated for its
2016 redenomination. IMPORTS_BY_PARTNER_COMTRADE: imports by partner, consumer goods (BEC 112, 122,
522, 61, 62, 63) and all goods, 2010-2025. NEER_IMPORT_WEIGHTED: geometric chain with the previous
year's shares (euro members from adoption, dollarised partners to USD, 88-92% of imports covered),
2020 = 100, up = appreciation; NEER_CONSUMER and NEER_TOTAL; weights in NEER_IMPORT_WEIGHTS (2026:
RUB 39.3%, CNY 21.7%, EUR 16.9%, TRY 4.7%). Monthly log changes correlate 0.81 with the NBK NEER.

**6-7. Regional budgets, wage bill.** REGIONAL_BUDGETS_YTD: bulletin tables 12, 12.1-12.20 and 18
for every edition since 2013 (160 months to 2026-07; not online: 2020-04, 2025-12, 2026-04) —
revenues (PIT, social tax, transfers), spending by the 15 functional groups, net lending, balance,
subventions and withdrawals by region, January to the month. The edition's period is its latest
«январь-… отчет» header (some sheets print last year's months first), December editions read the
year's report column, «на 1 января 2023» = January-December 2022. Regions add up to table 12 within
0.5% in every complete edition; three source problems registered (source_issues): Shymkent's February
2020 sheet repeats January; table 12 of February/March 2021 is about half its regions; Abai, Zhetisu
and Ulytau are printed only from the August 2024 edition (2022-09…2024-07 miss them). Subventions
Jan-Jul 2026: 3 246.1 bn, Turkestan 656.4; withdrawal from Almaty city 319.3. SOCIAL_CONTRIBUTIONS_BY_REGION: ГФСС form 5-СО, social contributions
and insured participants by region, monthly since 2016 (Aug 2026: 85.1 bn KZT, 5.254 mn persons;
the rate rose from 3.5% to 5% in 2025 — a level break); seven months have no monthly file
(2016-06, 2016-12, 2022-01…05). PENSION_FUND_FLOWS_YTD (NBK formId=25, since 2023): mandatory
contributions 2 659 bn in 2025, 1 866 bn in Jan-Aug 2026.

**Plumbing.** New fetchers nbk_dims.fetch_classified (any NBK form classified by text fields, with
sum checks), damu, kase_ifrs, nbk_expectations, nbk_fx, comtrade, neer_import (derived), gfss,
minfin_regions; taldau `term_codes` and first-of-month dates for monthly Taldau series;
regions.csv learnt «Абайская», «Жетысуская», «Улытауская»; `backfill_minfin_bulletins.py --dims`;
LFS for data/raw/damu and data/raw/kase xlsx. Slow sources refresh weekly (refresh_days).

Tests: `tests/test_policy_gaps.py` (33); full suite 608 passed.

## 2026-09-27 — history back to 1991 and 1990s peers: GDP, population, WDI from 1960, IMF WEO for all economies, CPI weights, discrete quarterly GDP (user: «Чего в пайплайне нет …», «Что ещё не хватает …»)

**GDP from 1991.** The early sheets of BNS tables 4439-4441 («1990-1997 (ОКОНХ)», «1998-2006 (ОКЭД ГК РК 03-2003)»,
«2007-2009 (ОКЭД ГК РК 03-2007)») are read as GDP_VOLUME_INDEX_AGGREGATES, GDP_DEFLATOR_AGGREGATES and
GDP_PRODUCTION_AGGREGATES (dictionary `gdp_production_aggregates`). `gaps_filled_from` extends GDP_REAL and
GDP_DEFLATOR to 1991 and GDP_INCOME_METHOD to 1993, only while the two sources agree on every shared year
(2000-2009). Real GDP, % of the previous year: 1991 89.0, 1992 94.7, 1993 90.8; deflator 1991 201.5, 1992
1 497.5; nominal GDP 1993 29 423.1 mln KZT. This closes the 1991-1992 gap of the IMF series (from 1993).

**Population from 1991.** POPULATION_AVG_BY_REGION now reads both sheets of table 6576 (1991-2008, 2009-2025);
new POPULATION_BOY_BY_REGION (table 6584, 1 January stocks, dated YYYY-01-01 via `as_at_start_of_year`) and the
derived scalar POPULATION_BOY_BNS. POPULATION_BNS from 1991 (16 404 966.5). Source issues: the 2008 average is the
post-census 1 January 2009 stock (population_avg_2008); the stocks jump by +204 869 at 2009 and +380 751 at 2022
(census steps, not backcast).

**Peers.** WDI panels from 1960 (GDP in USD, constant USD, population) plus GDP growth, CPI inflation, deflator
inflation, GDP per capita PPP, the official exchange rate and net migration for every economy. IMF_WEO_WORLD: the
WEO for 197 countries 1980-2024 (growth, inflation, GDP in USD and PPP per capita, population, current account,
debt, unemployment; outturns only — years from each country's COUNTRY_UPDATE_DATE on are dropped; group codes
dropped).

**CPI weights before 2020.** CPI_WEIGHTS: the 12 COICOP divisions 2005-2019 as BNS reports them to the IMF
(IMF.STA/CPI WGT_PT; 2005 CP01 43.061, 2019 36.976; CP01+CP02 equals BNS's published food share, and the weights
reproduce the year-to-date CPI within 0.02-0.07 points), the 2022 scheme of the BNS brochure, and food / non-food
/ services shares for 2014-2026 (data/reference/bns_cpi_weights.csv). CPI_WEIGHTS_ESTIMATED 2020-2026: division
weights recovered from BNS's contributions to year-to-date CPI (2022 check: CP01 38.74 against 38.75).

**Real GDP for 2026 Q2.** GVA_VOLUME_INDEX_BY_SECTION_DISCRETE derives discrete quarters from the year-to-date
tables: GDP 105.2 in 2026 Q2 (manufacturing 111.1, construction 115.5). Its basis differs from the quarterly
accounts (2025 Q2: 107.0 against 109.0 in QNA), so it is not spliced into QNA_*; BNS's own Q2 is due 28.10.2026.

## 2026-09-27 — X-13ARIMA-SEATS replaces STL for seasonal adjustment

model_data/ and the seasonal-decomposition report now use X-13ARIMA-SEATS, US Census Bureau v1.1 build 62
(the official Linux ASCII build, vendored in tools/x13as/ via git LFS, sha256 72e4735d…; downloaded and
checked on demand when absent), driven by a new scripts/lib/x13.py with a hand-written spec: automatic
ARIMA (automdl), automatic AO/LS/TC outliers, log-vs-level by AICC (or forced by the spec), X-11
decomposition (SEATS optional), and a Kazakhstan calendar — working days under the holiday law (weekend
holidays moved to the next working day, Kurban Ait and Orthodox Christmas not moved, holiday list by year:
Nauryz 21-23 March from 2010, 7 May from 2013, 17 Dec and 1 Dec until 2021, 25 Oct 1995-2008 and from 2022)
plus a Kurban Ait regressor (dates 1990-2035, Kazakhstan observance) — kept only when AICC prefers it.
STL (robust) remains an explicit option and the fallback when no binary is available, recorded in each
variable card. Check: our X-13 on BNS's unadjusted real GDP reproduces BNS's own X13/JDemetra+ adjusted q/q
growth 2010-Q2..2026-Q1 with correlation 0.999 and RMSE 0.13 pp (STL: 0.907 and 1.19 pp). Against STL on the
24 variables we adjust, SA growth correlates 0.91 at the median (0.55 m0, 0.59 tax receipts, 0.67 imports:
hyperinflation-era outliers, the 2022-01 tax break, and a working-day effect in imports with t = 7.3). PPI
shows no identifiable seasonality (M7 2.11, Q 1.02). VARIABLES.md now lists model, calendar effects,
outliers and M7/Q per variable. Seasonal strength in analysis/reports/seasonal_decomposition_2026-09-28.md:
GDP_NOMINAL 0.996, IMPORTS 0.877, EXPORTS 0.463, CPI 0.131 (STL: 0.985, 0.688, 0.204, 0.174).

## 2026-09-27 — utility tariff decisions and CPI tariff jumps (TARIFF_DECISIONS, TARIFF_CHANGE_MONTHS)

**TARIFF_DECISIONS** (new, `scripts/fetchers/krem_tariffs.py`, agency `krem`) is an event dataset of
utility-tariff decisions for inflation modelling: one record per decision and service, dated by the month the
decision takes effect; item_code REGION.SERVICE.KIND.SOURCE_ID. (1) КРЕМ and its regional departments publish
into one gov.kz project, «krem»; the tariff orders are read from their titles (the files are scans): heat,
water, sewerage, electricity transmission and supply, gas distribution, transport and storage; value NaN; the
effective date is stated, or estimated as the month after the order date (or after publication for
Карагандинская and Шымкент). (2) КРЕМ press releases (gov.kz news; the endpoint needs a cookie ticket from
/api/v1/public/_/c/k6) give the stated % change, e.g. ГКП «Семей Водоканал» water −11.78% from 2026-04.
(3) Ministry of Energy electricity generation caps (order 514, order 508-н/қ and amendments, old.adilet.zan.kz):
mean % change across producer groups, e.g. +16.34% from 2023-06 and +26.33% from 2025-02. (4) Wholesale gas caps
by region 2015-2027, e.g. Almaty city 29 873 → 39 044 KZT/1000 m3 from 2025-07 (+30.7%); the 2027-07 period is
marked forecast. Coverage is uneven: departments that put order dates in titles dominate (Карагандинская,
Костанайская), and Атырауская, ВКО, СКО, Туркестанская and Павлодарская are sparse (their order files need OCR).

**TARIFF_CHANGE_MONTHS** (new, derived, `scripts/fetchers/tariff_jumps.py`) lists the months from 2004 on in
which a national CPI utility item (electricity, hot and cold water, heating, sewerage, network gas, LPG,
garbage; BNS slugs chained across the re-bases) moved by at least 3% m/m, or by at least 1.5% with a robust
z-score of at least 5: e.g. ELECTRICITY 2023-08 +6.7, HEATING 2023-11 +16.1, NETWORK_GAS 2025-08 +24.1. It dates
when the CPI registered a change, not when it was decided; national only.

## 2026-09-27 — the quasi-fiscal block before 2022: budget lending by recipient, holdings' balance sheets, NBK surveys from 1997

**RB_QUASIFISCAL_YTD** (new, `fetchers/minfin_quasifiscal.py`): budget loans (LOAN) and acquisitions of
financial assets (EQUITY) of the republican budget from the Statistical Bulletin «табл 8 (расх)», January to
the month, 2013-01 … 2026-07 (2020-04 and 2026-04 not online; 2025-12 from the untitled gov.kz document 964016).
The recipient is read from the programme label, not the codes: the first entity named is the direct
counterparty, the last one before «через» the final recipient. Items: totals; SEC.DI (development institutions
and holdings); 18 final recipients (DBK, IDF, Damu, ACC, Otbasy, Samruk-Kazyna, KTZ, the Problem Loans Fund …);
six families; the three holdings as direct counterparties; the non-quasi-fiscal rest, so the parts add up.
Checks: programmes = section header in every edition; headers = табл 7 (except its errors of 2021-02/03);
LOAN.DI = табл 10 specifics 513+519. Loans to development institutions, bn KZT: 60.0 (2013), 58.9, 68.9,
182.5, 194.1, 146.5, 246.5, 245.2, 284.7, 577.3 (2022, of which IDF 361.7), 410.3 (2023, Samruk 162.6), 274.0,
235.5 (2025). Equity: 433.1 bn in 2014 (Problem Loans Fund 250.0). Not covered: current transfers booked as
spending (2 092.9 bn to the Problem Loans Fund in 2017, Damu subsidies) and bond purchases by the National Fund,
the NBK or UAPF.

**DEVELOPMENT_INSTITUTIONS_BALANCE_SHEETS** extended (`fetchers/kase_ifrs.py`): FPKR, the Problem Loans Fund
(consolidated, 2017-12 … 2021-06, left on the KASE server after its bonds were annulled; equity -716.3 bn and
the reserve for conditional distribution -3 645.1 bn at 2019-12-31), KZAG (KazAgro consolidated, 2012-12 …
2020-09), SKKZ (Samruk-Kazyna consolidated, from 2021-12) and SKKZ_SEP (its separate Minfin Form 1, 2012-12 …
2016-03); KASE fin-data key indicators BTRK.FD_* (from 2015-12) and SKKZ.FD_* (from 2006-12). Discovery moved to
the KASE documents API; .xls statements are read (BRKZ from 2012-12). Docstring corrected: KFUS is the
Kazakhstan Sustainability Fund (2017), not the Problem Loans Fund. Fixed: BTRK.GOV_SUBSIDIES had taken the
asset «субсидии к получению» at 2020-12-31 and 2021-09-30. Aggregation: BTRK + KZAG (to 2020) + FPKR + KFUS
(+ SKKZ_SEP); never add a subsidiary to its parent.

**NBK surveys from 1997** (`fetchers/nbk_records.py`, the JSON «records» behind the NBK monetary-statistics
pages): NBK_SURVEY_HISTORY (CB), BANKS_SURVEY_HISTORY (ODC), BANKING_SYSTEM_SURVEY_HISTORY (BS) monthly from
1998, OFC_SURVEY and FINANCIAL_SECTOR_SURVEY quarterly from 2015. Stocks are dated the first day of the next
period, as form 50 (the year-month of `reporting_date` is the month-end). Enforced: the survey identities,
BS = CB + ODC for claims on NBFIs and the rest of the economy from 2002-11, CB = form 50 on the 44 common dates,
OFC = form 26. Quasi-fiscal lines: NBK claims on NBFIs (KSF, Problem Loans Fund, mostly equity) 146.2 bn at
end-2011, 1 230.1 bn (end-2017), 3 044.0 (end-2019), 5 317.6 (end-2021), 5 137.7 (end-2026-08); banks' claims on
public nonfinancial organisations; OFC claims on them (DBK among the OFCs). **BANKS_GOV_HOLDING_BORROWINGS**
(`fetchers/nbk_balance_groups.py`): banks' borrowings from the government, local executive bodies and the
national managing holding (account group 2030), IFIs (2040) and other banks (2050), monthly from 2010 (G2030
58.4 bn at 2011-01-01, 399.8 at 2015-01-01, 712.0 at 2026-08-01; break 2023-02 when Damu joined group 2030).
Source issues registered: the misdated 2003-04 banks' record, six NBK identity errors, the unpublished NDA line
from 2009, the 2015-06 step in NBK claims on the rest of the economy, the 2023-02 Damu reclassification.

## 2026-09-28 — official exchange rates back to the tenge's introduction (November 1993)

EXCHANGE_RATE, EXCHANGE_RATE_RUB (from 1993-11-18), EXCHANGE_RATE_CNY (from 1996-02-05) and
EXCHANGE_RATE_EUR (from 1999-01-04) now reach back before the NBK daily report, whose first usable
day is 1999-11-17. The history comes from the NBK archive workbook «Архив официальных курсов валют
с 1993 по 1999» (nationalbank.kz/file/download/22756): effective-date rows turned into the rate in
force on each weekday, the series' existing definition. The archive is re-read on every run and must
equal the report on all 33 weekdays of 1999-11-17..12-31 (0 differences), or the fetcher stops. USD at
year-end: 6.31 (1993), 54.26, 63.95, 73.30, 75.55, 83.80 (1998), 138.20 (1999), all equal to IMF IFS;
the float of April 1999 runs 87.50 (2 April) -> 100.00 (5 April) -> 118.00 (7 April). Monthly means
match the NBK's published averages within 0.05 except 1994-01, 1997-01 and 1998-01. The rouble is in
new (post-1998) roubles throughout: the archive's quote per 1000 roubles before 1998 is one new rouble
(13.00 on both sides of 1 January 1998). No euro before 1999: the archive's ECU and Deutsche mark are
not spliced. Rates were set once or twice a week before April 1999, so the early daily series is a
step function. Tests: tests/test_fx_history.py (14).

## 2026-09-28 — CIS Stat: the CIS countries since 1991, Kazakhstan migration before 2000

New fetcher `scripts/fetchers/cisstat.py` (agency `cisstat`) reads the JSON service of the CIS Stat
database «Статистика СНГ» (new.cisstat.org/consstat, no key) into four item-level datasets whose
`region` is the reporting country's ISO3 code: CIS_GDP_VOLUME_INDEX (fact 714662, real GDP % of the
previous year, 11 countries 1991-2025), CIS_CPI (fact 43370, December on December and annual average
as separate items, by consumer group), CIS_POPULATION (facts 44176/44177, 1 January and annual
average) and CIS_MIGRATION (facts 4650866/4679599 by flow, 44243/44245 by partner country from 2016;
net = arrivals - departures). Kazakhstan's GDP index equals BNS GDP_REAL in every year 1991-2025
(1991 89.0, 1992 94.7, 1993 90.8) and its Dec/Dec CPI equals BNS CPI_YOY in 2011-2025; the 1990s CPI
(1994: average 1 877%, Dec/Dec 1 158%) differs from the IMF's (1 402% / 855%). MIGRATION_ARRIVALS and
MIGRATION_DEPARTURES now start in 1991 (1994: 70 389 arrived, 477 068 left) via `gaps_filled_from`
CIS_MIGRATION; the sources agree on 2000-2025 except 2008 (CIS Stat 46 404 / 45 287, BNS 46 113 /
44 813), which `fill_gaps` now skips through the new `known_differences` key, keeping BNS's value.
Hard checks: header columns, every country/flow/group/base/sex/area label mapped, numeric values, no
conflicting duplicates, Kazakhstan present 1991-1999, and for Kazakhstan the partner sums and the two
migration facts' totals. Tests: tests/test_cisstat.py (19, no network).

## 2026-09-28 — national CPI back to 1991

CPI and CPI_YTD now start in January 1991 and CPI_YOY in January 1994 (BNS published no
year-on-year index for 1991-1993); before, all three started with Taldau in January 2011. The
240 (204) earlier months are BNS's own printed figures from three stat.gov.kz sources — «Цены в
Казахстане за 1991-2021 годы» (element 17216, docx: Dec/Dec 1991-2021, m/m 1992-2021), «Цены в
Казахстане в 1991-2000 гг.» (element 21933, pdf: m/m, since December and, from 1994, y/y) and the
140 monthly editions of publication 166775 (May 1999 – December 2010) — loaded by
`scripts/load_cpi_history.py` into `data/reference/bns_cpi_history.csv`. Every month two sources
print is the same number in both (228 of 240 m/m months have a second source; the editions equal
CPI_DETAIL on all 234 values 2004-07…2010-12), and the three measures satisfy the CPI identities
within rounding (chain of m/m = since-December; y/y = product of 12 m/m = ytd(t)/ytd(t−12)·Dec/Dec).
One printed inconsistency is kept as published: February 1993 m/m 131.9 where the since-December
figures imply 131.7. The fetcher prepends only months before 2011 and stops if the file differs
from Taldau on any of the 132 m/m months and 11 Decembers of 2011-2021 the docx repeats (all equal).
December/December: 1991 247.1, 1992 3060.8, 1993 2265.0, 1994 1258.3, 1995 160.3, 1996 128.7,
1997 111.2, 1998 101.9, 1999 117.8, 2000 109.8. Tests: tests/test_cpi_history.py (25).
The analysis and model layers keep their CPI sample from 2011: `model_data/spec.yaml` `cpi` has
`from: "2011-01-01"` (now applied before chaining, so the level is still 100 in 2011-01), and the CPI
targets of `scripts/analysis/seasonal_targets.py` / `forecast_targets.py` carry `sample_start`
(new, passed to `timeseries.prepare_level`). Move the start to 1996 only after checking the X-13
diagnostics; 1991-1995 hold m/m values up to 312.3 (source issue cpi_1991_1995_hyperinflation).
model_data's `usdkzt` now starts in 1994-01 (the NBK archive); 1999-11 is 139.63, the NBK's
published average, instead of 138.80 from the report's last 11 weekdays.

## 2026-09-28 — CPI groups (food, non-food, paid services) back to 1991 (user: «Сделай все три пункта»)

CPI_FOOD, CPI_NONFOOD and CPI_SERVICES (m/m) now start in January 1991 and their _YOY in January
1994, like the headline; before, all six started with Taldau in January 2011. The 240 (204) earlier
months come from the same three BNS publications, now read per group: «Цены в Казахстане за
1991-2021 годы» (element 17216, docx: tables 1.4-1.6 m/m 1992-2021 and the group columns of table
1.1 Dec/Dec), «Цены в Казахстане в 1991-2000 гг.» (element 21933, pdf columns 2-4) and the 140
monthly editions of publication 166775 (1999-05…2010-12; html rows «Продукты питания, напитки и
табачные изделия» / «Непродовольственные товары» / «Платные услуги», xls through the CPI_DETAIL
parser). `data/reference/bns_cpi_history.csv` gained an `item` column (TOTAL for the 838 headline
rows, values unchanged; 3 352 rows). Per group 228 of 240 m/m months have a second source, and
every month two sources print agrees except food June 2004: the docx and the edition's own m/m
table print 100.0, its summary row «Продукты питания, напитки и табачные изделия» 99.9 — kept as
100.0 and listed in the loader's PRINTED_DIFFERENCES (source issue cpi_food_2004_06_mom_two_prints).
The xls editions equal CPI_DETAIL on all 936 values 2004-07…2010-12. The identities hold within
rounding for every group with no slack (chain of m/m vs since-December at most 0.38 pp from 1995,
y/y vs 12 m/m at most 0.40 pp from 1996). The fetcher stops if the file differs from Taldau on any
of the 132 m/m months or 11 Decembers of 2011-2021 per group (all equal); no stored 2011-2026 value
changed. December/December, food: 1992 2108.3, 1993 2297.1, 1994 1155.7, 1995 158.7, 1999 120.6;
non-food: 1992 3897.8, 1993 1795.6, 1994 1159.9, 1995 133.5, 1999 119.8; paid services: 1992
3019.7, 1993 4143.4, 1994 2522.6, 1995 258.0, 1996 239.3, 1999 109.9. model_data keeps cpi_food /
cpi_nonfood / cpi_services from 2011 (`from: "2011-01-01"` in spec.yaml; the panels are unchanged).
CPI_UTILITIES and CPI_REGULATED_UTILITIES still start in 2011. Tests: tests/test_cpi_history.py (54).

The official quarterly accounts for 2026 Q2 (BNS, element 283161, due 28.10.2026) are picked up by the
daily update_all run; a check is scheduled for 29.10.2026 to compare them with the discrete estimate
(GVA_VOLUME_INDEX_BY_SECTION_DISCRETE: GDP 105.2) and rebuild model_data.

## 2026-09-28 — partner-currency rates back to 1993, import-weighted NEER from 1995

EXCHANGE_RATES_OFFICIAL_MONTHLY (18 currencies, KZT per one current unit, weekday means) now starts in
1993-11 instead of 2010-01. 1999-11..2009-12 come from the NBK daily report (read once in 10-year windows,
first usable day 1999-11-17, malformed October 1999 rows dropped); before the report, the NBK archive
«Архив официальных курсов валют с 1993 по 1999» (rate in force on each weekday) for the 11 currencies it
carries, equal to the report on every common weekday of 1999-11-17..12-31 for USD, EUR, CNY, RUB, GBP, CHF,
JPY and KGS (enforced). Printed figures below 1.0 are dropped in both sources, so TRY runs 1994-05..1996-02
then from 2005, UZS and BYN have 1990s fragments then start in 2014-02; KRW from 2000-05, AED 2001-07, PLN
2004-09, CZK 2009-03, EUR 1999-01, CNY 1996-02; INR, TJS and AZN still from 2011-2014. Redenominations are
listed in nbk_fx.REDENOMINATIONS and checked against the data: RUB 1998 (archive already per new rouble,
13.00 on both sides), TRY 2005 (TRL x10^6), BYN 2000 and 2016 (BYB x10^7; BYR x10^4 up to Friday 1 July 2016
inclusive -- the report's rate in force that day is still per 100 BYR, first BYN quote 2 July, step x10 162),
UZS 1994 (archive per 1000 coupons = one sum); any other step above x8 within a month stops the fetcher.
This corrects BYN 2016-07 (163.00 -> 171.00; NEER 2016-07 by -0.1, recorded in the revisions files); every
other stored month since 2010 is unchanged. USD/EUR/CNY/RUB equal the monthly means of the daily
EXCHANGE_RATE* series in every month. Monthly USD 1999-12 138.22, 2005-01 130.10, 2009-12 148.70; RUB 5.12,
4.66, 4.97; EUR 143.15, 171.38, 217.64; TRY 2005-01 96.07, 2009-12 98.70. IMPORTS_BY_PARTNER_COMTRADE now
starts in 1995 (Kazakhstan's first Comtrade year), so NEER_IMPORT_WEIGHTED starts in 1995-12 (NEER_TOTAL,
2020 = 100: 93.9; 1998-09 158.8 after the rouble crash, 1999-03 266.4, 1999-06 179.1 after the float) and
NEER_IMPORT_WEIGHTS in 1996; its monthly changes correlate 0.84 with the NBK's own NEER in 1996-2009. Before
1999 the euro-area partners have no rate (coverage 59-77%; 80-92% from 2000); CONSUMER 2000 is a partial
Comtrade conversion (36 mln USD) and is replaced by the 1999 structure; 1995-1999 CONSUMER includes passenger
cars (H0 conversion). Three archive typos (CHF 17.04.1995, 09.11.1998; KGS 09.08.1999) are kept as printed and
registered in source_issues. Tests: tests/test_fx_monthly_history.py (15).

## 2026-09-28 — weekend rows removed from the daily official USD rate (user: «Почисти записи за выходные в дневном ряде USD»)

EXCHANGE_RATE held four weekend rows (2026-08-22/23 at 456.88 and 2026-08-29/30 at 464.77, Friday's
rate repeated) written by an earlier fetcher; the fetch kept them because only the fresh report rows
were filtered to weekdays, not the stored history they were merged with. `nbk._fetch_official_rate`
now keeps weekdays only after the merge, for all four official-rate series (EUR, CNY and RUB had no
weekend rows). The August 2026 mean of the daily series moves from 463.96 to 464.55, equal to
EXCHANGE_RATES_OFFICIAL_MONTHLY USD (464.551429); model_data usdkzt 2026-08 likewise (usdkzt_yoy
-13.91 -> -13.80). Test: tests/test_fx_history.py::test_fetcher_drops_weekend_rows_already_stored.

## 2026-10-08 — the daily run's push now survives a GitHub outage (user: «почему прогон сломался?»)

The 2026-10-07 run collected everything (12:11-15:09 UTC, a commit of 1,740 files) and then lost it:
`git push` stopped in git-lfs's pre-push lock check ("Fatal error: Unable to verify locks"), which fell
into GitHub's 15:06-15:16 UTC outage of git operations and Actions (githubstatus.com). The runner image
and git were the same as in the green 2026-10-06 run. The repository never uses LFS file locking, so
`update.yml` now sets `lfs.locksverify false` (git-lfs then sends only the objects/batch upload request;
checked with GIT_TRACE), and retries pull --rebase + push after pauses of 1, 3, 10 and 20 minutes
(5 attempts over ~34 minutes). A rebase conflict still fails at once. The step was run against a local
remote for four cases: push failing twice then succeeding, a conflict, push failing every time, no
changes. The next run refetches every source; only the raw snapshots dated 2026-10-07 are lost, and
that day's logs/ and reports/ are in the run's diagnostics artifact until 2027-01-05.

## 2026-10-13 — the daily run unblocked; NBK form 324 found stale since 2023 (user: «проверь пайплайн, прогон сегодня не прошел»)

The 2026-10-13 run fetched everything and then withheld it: one test failed,
test_quarterly_current_account_sums_to_the_imf_calendar_year, 2023: four NBK quarters -9 315.5 mln USD
against the IMF's -8 284.3. The October 2026 WEO (country update 24.09.2026) had revised Kazakhstan's
2023-2025 current account; the NBK revised it too, in its workbook «Платежный баланс Республики Казахстан
за период с 2000 года по 1 полугодие 2026 года» (30.09.2026: 2023 -8 284.4, 2024 -6 819.4, 2025
-13 093.5), but its open-data formId=324, which feeds CURRENT_ACCOUNT_BALANCE and the four
BOP_* current-account lines, has not changed since 2026-09-26 and still differs from the workbook in every
quarter from 2023-Q1 (2026-Q1: -2 008.0 vs -796.1); it also lacks 2025-Q3 (-3 688.6) and 2026-Q2
(+3 171.0). 2000-2022 are equal in all three sources. The test now checks exact equality only on the
years before the IMF's last three actual years (2000-2022 today, 23 years; it still fails all 23 under
the source's own unshifted dating), since the two publications take revisions up at different times
(the WEO's 2024, -6 763.9, matches neither NBK vintage). The stale vintage is registered in
config/source_issues.yaml (nbk_bop_form_324_stale_2023_2026) and shows in DATA_CATALOG. No number was
changed. The run's failure was reproduced locally with the refetched IMF series, and the new test passes on it.

## 2026-10-16 — balance of payments from NBK form 481, with 324 filling in (user: «почему упал прогон»)

The runs of 2026-10-15 and 10-16 fetched everything and committed nothing: CURRENT_ACCOUNT_BALANCE
came out with 25-26 quarters instead of 104, so test_quarterly_current_account_sums_to_the_imf_calendar_year
(no quarters for 2000) and test_imf_current_account_is_nbks (25 < 100 shared quarters) failed. The NBK
had refreshed both of its balance-of-payments forms, unevenly. formId=481 (2000 on) now carries its
revision of 30.09.2026 in full: on 2026-10-16 all five current-account lines, 106 quarters 2000-Q1 to
2026-Q2, one amount each, every one equal to the NBK's workbook «Платежный баланс Республики Казахстан за
период с 2000 года по 1 полугодие 2026 года». formId=324 (2020 on) took the revision from 2024 and
added 2025-Q3 and 2026-Q2, but still carries the unrevised 2023 (current account Q1 -1 632.7 against
-1 405.2). The fetcher spliced 481 in only for the quarters before 2020 and only while 481 equalled 324
on every shared quarter, so the 2023 disagreement dropped 2000-2019 from all five series.

481 had been the more complete form all along (2025-Q3 was in it on 2026-09-26 and reached 324 on
2026-10-16; 2026-Q2 reached 481 on 10-14, 324 on 10-16), and the two-amounts-per-quarter defect that
once disqualified it is gone from the 2026-10-16 download. nbk._bop_merge now takes 481's amount for
every quarter where it has exactly one and 324's otherwise (where the two agree to 1e-6, 324's
value, which prints a seventh decimal, so only genuinely revised quarters enter the revisions files);
it raises, keeping the stored series, when
481 is empty, disagrees with 324 on the first four quarters both carry (2020: a wrong row, not a
revision), gives two amounts where 324 has none, or breaks goods + services + primary + secondary =
current account. The manifest note names the quarters where 324 differs. test_imf_current_account_is_nbks
no longer requires the last two shared quarters to agree: the IMF's quarterly BOP has the NBK's 2023
revision but not its 2024-2026 one (2026-Q1 -2 008.0 against -796.1); differences must now lie in the
last three years and NBK must reach the IMF's latest quarter. config/source_issues.yaml drops
nbk_bop_form_324_stale_2023_2026 (the series no longer uses 324's 2023). Run locally on the day's
download: all five series 106 quarters 2000-Q1 to 2026-Q2, identity holding in all 106, current
account 2023 -8 284.4, 2024 -6 819.4, 2025 -13 093.5, 2026-H1 +2 374.9 (equal to the NBK workbook);
the revisions files record 2023-Q1..2026-Q1 only; 830 tests pass on that data and on main's.

## 2026-10-19 — the IIP comparison with the IMF allows the revision window (user: «почему упал прогнон»)

The runs of 2026-10-18 and 10-19 committed nothing: test_imf_net_iip_is_nbks_one_day_earlier
failed. The IMF's quarterly IIP for Kazakhstan was updated on 2026-10-18: it now runs to end-2026-Q2
and revises net IIP from end-2024-Q1 on (-12 to -36 mln USD through end-2025-Q3; end-2025 -35 639.2
against the NBK's -34 458.7, end-2026-Q1 -39 373.9 against -38 741.7). NBK open-data formId=309, the
source of IIP_NET/IIP_ASSETS/IIP_LIABILITIES, had not changed: it still ends with the 1 April 2026
position and carries none of the revision. The test demanded equality on every
shared quarter. Like the two current-account comparisons fixed on 2026-10-13 and 10-16, it now
demands it on the settled quarters, those before the last three years of the shared range (8
quarters 2021-2022 today; the NBK series starts in 2021), and tolerates differences inside them.
The old test fails on the refreshed IMF series exactly as in CI; the new one passes on it and on
main's data. NBK's own workbook of 30.09.2026
(nationalbank.kz/file/download/136322) has the IMF's figures (end-2025 -35 639.21, end-2026-Q1
-39 373.94); forms 309, 320 and 321 all still end at 1 April 2026 without the revision, so
config/source_issues.yaml registers nbk_iip_forms_stale_2024_2026 (IIP_NET, IIP_ASSETS, IIP_LIABILITIES).

## 2026-10-19 — comparisons between publications no longer block the daily commit (user: «ок, 2»)

Five daily runs between 2026-10-13 and 10-19 committed nothing for the same reason: a test comparing
two publications failed because one had taken up the NBK's revision of 30.09.2026 and the other had
not yet (the WEO against NBK form 324, form 481 against 324, the IMF's quarterly IIP against NBK form
309). Each was a true statement about the sources, not a fault in the pipeline, yet it withheld
every series for the day. Tests that compare two publications revising on their own schedules are now
marked `cross_source` (tests/conftest.py registers the marker): the current account against the WEO
and against the IMF's quarterly BOP, net IIP against the IMF, WDI GDP against the WEO, NBK ROA/ROE and
capital adequacy against the IMF FSIs and the FSIs' coverage, the BNS CPI publication against the
Taldau series, and loans to business by creditor against form 445's series. The STB loan test was
split: its components-add-up-to-the-total part still blocks; the match with form 445's household
loans is cross-source. update_all.run_tests runs the two groups apart (pytest -m "not cross_source",
then -m cross_source): only the first decides the commit; each failure of the second is a GitHub
Actions warning, a job-summary line and a section of the update report («Cross-source checks failed:
N»), with pytest's message in full (COLUMNS=400). Checked on the real data with one settled IIP
quarter set wrong: 816 blocking tests pass, the IIP comparison fails and is reported as
`AssertionError: ['2021-04-01']`. 17 of 833 test cases are cross-source.

## 2026-10-20 — the resource-use check pinned on a final print (user: «прогон опять упал»)

The 2026-10-20 run committed nothing: test_resource_use_data_matches_the_publication (blocking: it
checks the parse of one BNS publication, not a comparison of two) expected coal exports January–July
2026 of 17 833.073 kt and found 17 771.911. BNS published the January–August 2026 edition of
«Ресурсы и использование…» (bns_resource_use_202608_2026-10-20.xlsx); like every monthly edition it
carries the cumulative figures for t, t-1 and t-12, and its «январь-июль 2026г.» column revises
January–July: coal exports -61.2 kt, coal resources 63 474.693 -> 63 475.592, wheat exports
4 947 050.527 -> 4 947 361.027 t. RESOURCE_USE_YTD keeps the latest print by design, so the data was
right and the test's assumption was not. It now pins January–July 2025 (coal production 63 330.303,
coal exports 16 428.615 kt, wheat exports 4 384 954.666 t), printed for the last time in the
«январь-июль 2025г.» column of the January–July 2026 edition and absent from the August one. The old
test fails on the refreshed dataset exactly as in CI; the new one passes on it and on main's data.

## 2026-10-29 — quarterly national accounts for 2026 Q2: not yet published; BNS withdrew its production release (scheduled check from «Сделай все три пункта», point 3)

The expenditure QNA (element 283161, the source of model_data's gdp, gdp_sa, gdp_nsa) was due on 28.10.2026;
on 29.10.2026 09:30 UTC its file is still the one of 28.07.2026, ending at 2026 Q1. The production QNA (283162)
carried 2026 Q1-Q2 from 16-17.10.2026 and was replaced on 20.10.2026 by a file ending at 2025 Q4, so the run of
2026-10-21 dropped 2026 from the seven QNA_GVA_* datasets (1 716 -> 1 664 records each for the level tables).
The withdrawn release had GDP Q2 2026 at 113.8 % of Q2 2025 in 2010 prices, H1 109.5 %, seasonally adjusted
Q2/Q1 +7.6 %; BNS's cumulative table 4439/4440 has GDP Q1 103.0 %, H1 104.1 %, Q2 alone 105.2 %
(GVA_VOLUME_INDEX_BY_SECTION_DISCRETE). Nominal Q2 growth agrees (+18.9 % QNA, +20.1 % table 4439); the
release's implied deflator, about 104.5 %, does not fit CPI 110.4 % or industrial producer prices 111-117 % y/y,
so the 13.8 % was most likely a deflation error, and the withdrawal is consistent with that. The income QNA
(283160, nominal only) keeps Q2 2026 from 16.10.2026: GDP 43 553.8 bn KZT, in line with the 2025 gap between the
QNA quarters and table 4439's. Registered as source issue qna_production_2026_withdrawn (caveat); the
GVA_VOLUME_INDEX_BY_SECTION_DISCRETE note now states the QNA's status. No data or model_data change: the
expenditure QNA has no Q2 to add. The check is re-armed.

## 2026-11-06 — quarterly national accounts for 2026 Q2 (expenditure, published 04.11.2026); «2025*» parse fix (scheduled check from «Сделай все три пункта», point 3)

BNS published element 283161 (GDP by expenditure, SA) with 2026 Q2 on 04.11.2026, a week after the 28.10 date.
The new file heads 2025 «2025*» (preliminary); YEAR_CELL did not read the asterisk, so the daily run of
2026-11-04 silently dropped all four 2025 quarters from the five non-SA QNA_GDP_EXPENDITURE* tables (2024 Q4 ->
2026 Q1, logged only as 457-day gap warnings). YEAR_CELL now accepts trailing asterisks, and
bns_dims.year_period_columns raises when the year cells are not consecutive, so an unreadable year can no longer
vanish (tests/test_qna.py, both fail without the fix). Reloaded: 66 quarters 2010 Q1 - 2026 Q2 again.

GDP, % of the same quarter a year earlier (QNA vs table 4439/4440 basis, GVA_VOLUME_INDEX_BY_SECTION_DISCRETE):
Q1 2026 101.4 (revised from 104.1) vs 103.0; Q2 108.2 vs 105.2; H1 105.1 vs 104.1. Seasonally adjusted, 2010
prices: Q1 -1.2 % q/q, Q2 +6.5 %. Nominal Q2 +17.0 %, implied Q2 deflator 108.2 % (CPI 110.4 %). The QNA moves
growth from Q1 into Q2 against the operational tables; over the half-year they differ by 1 pp. Q2 by component:
final consumption 99.9 (households 100.1), gross fixed capital formation 103.9, exports 106.0, imports 95.4 --
the quarter's growth is net exports. The production QNA (283162) still ends at 2025 Q4
(qna_production_2026_withdrawn stays). model_data rebuilt (first time since 2026-09-28): gdp/gdp_sa through
2026 Q2.

## 2026-11-07 — four datasets failing since mid-October fixed; natural-capital workflow limited to main

Four item-level datasets had kept their previous data in every daily run since mid-October (the run passes, the
dataset is reported as a structural change):

- **GRAIN_SOWN_AREA_BY_REGION** (since 22.10). On 21.10.2026 BNS reshuffled the crop tables of «Сельское, лесное
  и рыбное хозяйство → Динамические таблицы»: element 8154 is now «Валовый сбор основных с/х культур» (it was the
  sown area), 8159 «Уточненная посевная площадь», 8158 «Урожайность»; each workbook has one sheet per crop
  («зерновых и бобовых культур», «масличные», «овощей» …). The old harvest and yield elements 8160 and 8166 are no
  longer on the page but still serve their September files, so GRAIN_HARVEST_BY_REGION and GRAIN_YIELD_BY_REGION
  did not fail, they were reading files BNS no longer lists. All three now read 8154/8159/8158, sheet «зерновых и
  бобовых культур». The yield sheet has no «Всего» row over the first block, so group_blocks takes a new
  `initial_group` (TOTAL there). The values are identical to the stored ones (702 / 706 / 701 points, 2004-2025);
  only the source changes.
- **WB_COMMODITY_PRICE_FORECASTS, WB_COMMODITY_INDEX_FORECASTS** (since 28.10). The October 2026 CMO renamed the
  sheet 'Forecast' to 'Forecast vs CMO' (new `sheet_aliases`), added footnote numbers after some labels («Energy 2»,
  stripped in parse_forecasts) and spells out «United States» (dictionary regexes). Its third 'f' block holds the
  April forecasts; the parser already takes the first 'f' column per year. The April 2026 forecasts are replaced by
  October's and 2028 is added: Brent 91 / 79 / 70 $/bbl for 2026 / 2027 / 2028 (April: 86 / 70); the total index
  121.1 / 112.6 / 102.7 (April 113.7 / 99.8). 46 prices and 16 indices, as before.
- **LOANS_BY_CREDITOR_TYPE** (since 17.10). Form 445 renamed «other public sector» to «Other public sector
  entities» over the whole history; the 104 stored OPS values are unchanged. Both names map to OPS; four new
  values for 2026-09.

Tests: tests/test_dims.py (initial_group, the grain element ids), tests/test_wb_eia.py (October 2026 layout,
pick_sheet, «United States» labels), tests/test_policy_gaps.py (both creditor names).

.github/workflows/natural-capital.yml: the push trigger is limited to main. On 2026-11-07 a push of
claude/confident-dijkstra-kk47n5 (a fast-forward to main, so carrying the fetcher's changes) started a run that
committed its reports to that branch, which then diverged from main (PR #26).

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

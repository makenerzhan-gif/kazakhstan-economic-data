# JODI-Oil World Database, Kazakhstan subset

`jodi_kz_ktons.csv` -- Kazakhstan (REF_AREA KZ), thousand tonnes (KTONS), the product/flow pairs listed in
`scripts/fetchers/jodi.py::WANTED`: crude oil and NGL production, crude exports, refinery gross output (all products,
gasoline, gas/diesel oil, jet kerosene, residual fuel oil). Columns: kind (primary/secondary), product, flow, period
(YYYY-MM), value (as JODI prints it: `-` no data, `x` confidential, `N/A`), assessment (ASSESSMENT_CODE, stored, not
interpreted). 2002-01 .. 2026-09 (2026-09 is empty on 2026-12-03; the last month with values is 2026-08).

History loaded on 2026-12-03 from the all-years archives
`https://www.jodidata.org/_resources/files/downloads/oil-data/world_primary_csv.zip` and `world_secondary_csv.zip`
(`jodi.load_world_csv`). Every run downloads the current year's two annual files (and last year's until March) and
replaces the rows of the periods they cover; if JODI cannot be reached the stored rows stand.

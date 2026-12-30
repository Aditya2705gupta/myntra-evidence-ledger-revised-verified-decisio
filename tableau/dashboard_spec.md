# Tableau dashboard spec: Evidence Ledger console

Aditya publishes this on Tableau Public. Until then the README shows the static charts in `report/figures/`.

- **Data source:** `data/exceptions.csv` (synthetic) joined to `data/evidence_signals.csv` on `case_id`
  (one-to-many). `data/live/reviews.csv` as a second source. Calculated fields:
  - `Adverse W` = `{FIXED [Case Id]: SUM(IF [Present] AND [Supports]="adverse" THEN [Weight] END)}`
  - `Customer W` = same for "customer"; `Adverse N`, `Customer N` = counts of present signals per side
  - `Evidence State` = IF [Tamper Flag] THEN "suspected" ELSEIF [Adverse W]>=2 AND [Customer W]>=2 THEN
    "conflicting" ELSEIF [Adverse W]>=[Threshold] AND [Adverse N]>=2 AND [Customer W]<2 THEN "verified_adverse"
    ELSEIF [Customer W]>=[Threshold] AND [Customer N]>=2 AND [Adverse W]<2 THEN "verified_customer" ELSE "incomplete" END
  - `Threshold` = integer parameter 3 to 6, default 3
- **Sheets:**
  1. KPI: % of adverse decisions not verified (text, filter today_decision = adverse).
  2. Evidence mix: stacked bar, rows exception_type, columns COUNTD(case_id), colour Evidence State.
  3. Weekly flag: line, columns WEEK(opened_on), rows % not verified, filter exception_type = wrong_product, colour fc.
  4. Drilldown: table, rows dimension selected by a parameter (fc, courier, hub, city, category, seller), columns cases
     and % unverified adverse; hide rows under 100 cases from ranking.
  5. Ageing: box plot of resolution_days by Evidence State.
  6. Reviews: bar, rows app, columns % of 1-2 star reviews naming pickup, QC or wrong item.
- **Dashboard layout:** KPI across the top with the synthetic-data note; evidence mix and weekly flag side by side;
  drilldown full width; ageing and reviews at the bottom. Filters: exception type, Threshold, FC.
- **Click steps:** connect both CSVs, add the join, create the parameters and calculated fields above, build sheets 1-6,
  drag into a 1200 x 900 dashboard, add the filters as "apply to all worksheets", publish to Tableau Public.
- **Published link:** paste here after publishing.

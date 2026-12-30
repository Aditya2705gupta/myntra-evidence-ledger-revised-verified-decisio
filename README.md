# Stop closing Myntra returns against shoppers on evidence nobody checked

An independent project on **Myntra**, built from public information by Aditya Gupta, B.Tech, NSUT.
It is not affiliated with or endorsed by Myntra.

**Live prototype:** https://myntra-evidence-ledger.vercel.app  |  **Report:** [report/report.pdf](report/report.pdf)

> **Data categories.** The 6,000 exception cases and their evidence signals are **synthetic** (`data_category =
> 'synthetic'` on every row). App Store reviews are **live** public data. Complaint counts are a **customer-reported
> pilot**. Industry figures are **public benchmarks**, never Myntra performance. Everything else is an
> **assumption**, listed below. Every "with the ledger" figure is a synthetic scenario.

## Problem

Three post-purchase exceptions can end against the shopper on one record nobody checked:

- a **return pickup marked failed** ("customer not available") when nobody came, or the item was collected but the
  status never synced
- a **doorstep QC rejection** with no photo or specific reason the shopper can see (cannot verify from outside;
  the app may show it)
- a **wrong-item claim closed** as "correct item delivered" despite the shopper's photos

Public evidence, all customer-reported and not directly observed in the app:

- Threads, 7 Dec 2026: a red "Return Pickup Failed" alert, "automatically re-attempt soon", Track Item and Cancel
  Return, no call, 10 days waiting. https://www.threads.com/@rashmi.thukral11/post/DgpB69Zks_j
- Instagram, 27 Dec 2026: pickup expected 23 Dec, not done by 27 Dec, no call. https://www.instagram.com/p/DhdL3IMg-ke/
- LinkedIn, 3 Dec 2026: pickup failed after the window, auto-cancelled, return option closed.
  https://www.linkedin.com/posts/himanshu-aggarwal-942405185_myntra-customerexperience-supplychain-share-7534157649248964609-972P/
- Threads, 23 Dec 2026: return declined for condition, window closed.
  https://www.threads.com/@s0nali_s/post/DhTUPiPEyjx
- Trustpilot: "Despite sharing photos and packaging proof, Myntra closed the investigation claiming correct
  delivery." https://www.trustpilot.com/review/www.myntra.com

A pilot of **72** dated, deduplicated complaints (wrong product 33, QC 20, pickup 19; 61 from Sep to Dec 2026),
collected by Muse, is self-selected. It shows these failures exist. It says nothing about how often they happen.
A protocol to reach 200 to 500 complaints is documented but **not yet completed**.

## The customer

A shopper who raised a return inside the window. Their journey (from public posts and help pages, not a phone
walk-through):

1. Raises the return, picks a pickup slot.
2. The slot passes. The app says the pickup failed and will re-attempt.
3. Nobody calls. They chase support; each contact restarts the story.
4. The window closes or the case is marked resolved. The money is stuck and no record was ever shown to them.

Where it hurts: step 2 is a verdict without evidence, and step 4 is irreversible. In the synthetic data a wrong
adverse pickup decision brings **3.55** contacts per case against **1.78** for a correct one, and **53.6%** of wrong
pickup decisions let the return window expire.

## Findings

All from `sql/queries.sql` and `analysis.py` on the synthetic sample unless marked live.

1. **56% of today's adverse decisions (2,836 of 5,061) stood on incomplete, conflicting or suspect evidence**
   under an illustrative "follow the system-of-record" rule. 406 of them went against the shopper even though two
   or more records agreed with the shopper.
2. **Conflicting cases are where the wrong decisions sit**: 1,304 of 1,519 adverse decisions on conflicting
   evidence were wrong (85.8%), against 12.0% on verified evidence.
3. **With the ledger, wrong adverse decisions fall from 2,308 to 497** (78% fewer, synthetic scenario, 90%
   investigation accuracy assumed). Cost: **47.6 investigations per 100 exceptions** (700 retries or
   re-inspections, 2,156 human reviews). Guardrail: fraud cases passed rise from **7 to 42**.
4. **One FC's missing signal shows up the same week.** A planted packing-weight outage at FC-DEL-2 (9 to 30 Nov)
   lifts its wrong-product "no conclusive evidence" share to 83.1% against a trailing average of 59.3%, flagged in
   its first week. The Myntra CE intern JD says brand return spikes are usually noticed only in monthly reviews;
   a weekly evidence flag is the same idea for disputes.
5. **QC overturn rates need a volume floor.** Ethnic sets lead at 36.9% (95% interval 28.2 to 46.5%) on 103
   appeals; 5 of 7 categories have under 100 appeals, so their ranks are not findings yet.
6. **Live reviews (App Store India, fetched 30 Dec 2026):** of 1 and 2 star reviews, 10.2% name a pickup, QC or
   wrong-item problem for Myntra (49 low-star reviews, 23 to 28 Dec), 21.4% for AJIO and 25.6% for Nykaa Fashion
   (windows of about six months). Different windows and a keyword rule: this is a mention rate, not incidence.

![Evidence behind adverse decisions](report/figures/adverse_by_evidence.png)
![Today vs the ledger](report/figures/today_vs_ledger.png)

## Recommendation

1. **Adopt the rule for the three exceptions:** no irreversible adverse decision until two records agree.
   Incomplete = retry or re-inspect with the window protected; conflicting = freeze and human review; suspected =
   more checks and a second reviewer, no penalty on suspicion. Owner: CE Post-Purchase with returns operations.
   Expected impact: in the synthetic scenario, 78% fewer wrong adverse decisions at 47.6 investigations per 100.
   Test: shadow mode for 4 weeks (compute the state, change nothing), then an A/B by pincode cluster.
2. **Show the shopper an evidence receipt** on the order page: records present, missing or conflicting, the next
   step with a date, and the window status. Owner: post-purchase product. Test: repeat contacts and reopen rate
   against control, with CSAT and its response rate.
3. **Run a weekly evidence-completeness flag per FC, courier and hub**, with a 30-case minimum and Wilson
   intervals. Owner: CE analytics. Test: did flagged weeks match a real signal outage?
4. **Before any of this, verify internally** which signals are actually collected and joinable (packing weight,
   packing video, OTP, GPS, QC photo). The rule assumes nothing is collected until confirmed.

## Product thinking

- **Why this first:** these three exceptions are the post-purchase charter's own list (wrong product, slow
  resolutions, returns disputes), and the failure is irreversible for the shopper.
- **Success metric:** share of disputed exceptions resolved correctly within the window (QA audit sample).
  Also median and p90 days to resolve, with the open share shown beside them.
- **Guardrails:** verified fraud losses, false positives, investigations per 100 exceptions, rider and seller
  workload, abandonment. **Fewer contacts is not success** unless resolution, CSAT or reopen rate also improves.
- **Smallest version:** the state computed in shadow mode plus the "window protected" line on the order page.
  The full receipt comes after the signals are confirmed.
- **Trade-off:** a stricter threshold (weight 6) cuts wrong decisions to 340 but needs 80.6 investigations per
  100. I chose weight 3 with two agreeing records: most of the gain at 47.6 per 100.

## SQL queries

| Query | Purpose | Rows |
|---|---|---|
| `evidence_state_mix` | Evidence state per exception type, with share (window function) | 15 |
| `adverse_by_evidence` | Today's adverse decisions by the evidence they stood on; the headline | 5 |
| `ledger_cube` | Grouped cases the page re-scores at any threshold | 466 |
| `drilldown` | Unverified adverse rate by FC, courier, hub, city, category, seller; Wilson interval, 100-case floor | 288 |
| `weekly_trend` | Weekly no-conclusive-evidence share per FC, LAG, trailing 4-week average, running total, flag | 108 |
| `ageing` | Median and p90 days to resolve by evidence state, open share | 5 |
| `qc_overturn` | QC appeals overturned by category, Wilson interval, floor, RANK | 7 |
| `contacts_and_expiry` | Repeat contacts, first-contact resolution, window expiry by outcome | 9 |
| `sample_receipts` | The three cases shown in the customer view, with their signals | 15 |
| `review_mentions` | Live: 1-2 star reviews naming each exception, per app | 3 |

## Metric dictionary

| Metric | Numerator | Denominator | Source and category | Limitation |
|---|---|---|---|---|
| Adverse on unverified evidence | today's adverse decisions not in `verified_adverse` | today's adverse decisions | `adverse_by_evidence`, synthetic | today's rule is an assumption |
| Wrong adverse decisions | adverse decisions where the synthetic true cause says the shopper was right | count | `ledger_cube` + `ledger.py`, synthetic | true cause is unknowable in real data; use a QA audit sample |
| Investigations per 100 | cases not verified either way | exceptions × 100 | `ledger_cube`, synthetic | assumes every investigation is one unit of work |
| Fraud cases passed | fraud true causes not decided adverse | count | `ledger_cube`, synthetic | review accuracy is an assumption (80 to 95% shown) |
| Window expired unresolved | cases with the window expired while unresolved | count | `contacts_and_expiry`, synthetic | expiry rates are assumptions |
| Median / p90 days | days to resolution, resolved cases | resolved cases; open share shown | `ageing`, synthetic | open cases excluded from percentiles |
| QC overturn rate | appeals overturned | appeals | `qc_overturn`, synthetic | under 100 appeals flagged |
| Review mention rate | 1-2 star reviews matching the keyword rule | 1-2 star reviews | `review_mentions`, live | keyword rule, different windows per app |

## Claim validation

| Claim | Source | Category | Verdict |
|---|---|---|---|
| Brand return spikes usually noticed only in monthly reviews | Myntra CE intern JD (official PDF) | verified Myntra | Keep, quoted; internal CE, not the seller portal's weekly alerts |
| Pickups collected but status not updated | dated complaints in the pilot | customer-reported | Keep as reported; no rate |
| QC photo or reason not shown to shopper | complaints, no public doc | customer-reported | Cannot verify; the app may show it |
| Wrong-item claims rejected despite photos | dated complaints in the pilot | customer-reported | Keep, qualified |
| In-app photo proves the wrong item | assumption | assumption | Removed: one signal only |
| "No evidence, no penalty" | earlier slogan | none | Replaced by the revised principle |
| India fashion returns 20-25%; 37% of deliveries need another attempt | Unicommerce; Ken Research | public benchmark | Context only, not Myntra |
| Ledger cuts wrong decisions 78% | this project | synthetic | Synthetic scenario only |

Full table: `data/claims.csv`.

## Walkthrough

1. Customer view opens on the return pickup receipt. Tap **Add evidence**: your photo appears as one low-reliability
   signal and the state stays **Evidence incomplete**.
2. Tap **Confirm new pickup**: a new slot, window shown as **Protected**.
3. Open **QC check**, tap **Book re-inspection**. Open **Wrong item**: records conflict, a person decides.
4. Tap **Today's screen** to see the same case as a closed status with no evidence (illustrative).
5. Flip to the **Myntra team view**. Move **Evidence needed to verify** and **Investigation accuracy**: the KPI tiles
   and evidence mix recompute. Change **Break down by** and pick an FC in the weekly chart (FC-DEL-2 shows the flag).
6. **Check the numbers** links every panel to its SQL lines and CSV.

## Tested with

`tests/test_ledger.py` (pytest, all passing):

1. **All signals agree** (scan + statement for the shopper): verified, zero investigations.
2. **Only a low-reliability disposition code against the shopper**: incomplete, never adverse. One strong record
   with its counter-signal missing also stays incomplete.
3. **Scan says collected, disposition says not available**: conflicting.

Also: a tamper flag routes to suspected; raising the threshold never lowers workload; with perfect investigations
every remaining wrong decision comes from a verified state; SQL and Python give identical state counts on Neon;
`tests/test_consistency.py` checks the README headline numbers against the code and the page's SQL line links.

## How I used AI and how I checked it

Claude wrote most of the code, SQL and copy from the brief. I checked: every number here against `analysis.py`
output; the SQL state counts against the Python rule (a test); the page's slider maths against `ledger.py` at the
default settings (same 56%, 2,308 and 497). The review labels in `data/ai_outputs.json` were written by Claude
reading each review; the keyword rule agrees with them on 46 of 53 Myntra reviews and finds 8 of 15 in-scope ones
with no false alarms, so the live mention rates are a floor.

**One correction:** the first version called a case "verified" when one strong record (a dispatch scan) reached
the threshold and the counter-signal was simply missing. That made the planted FC-DEL-2 outage look like *more*
verified decisions, the opposite of the truth. I changed the rule so verified needs at least two agreeing records;
the outage is now flagged in its first week.

## Decisions

- **Data track, three exceptions only**, as the revised brief says. Exchange, refund reconciliation and
  delivered-not-received are future extensions.
- **No ML.** The decision is a rule; a rule can be audited and explained to a shopper.
- **Customer mock is the myntra.com order page**, not a phone: the web account is the surface directly observed
  (30 Dec 2026). The app's exception screens were not observed, so "Today's screen" is labelled illustrative.
- **Synthetic exception mix follows the pilot shares** (33:20:19) as a shape only.
- **Weights:** high 3, medium 2, low 1, per the brief's reliability order; conflict when both sides reach 2;
  verified at 3 from two or more records. Threshold and review accuracy are sliders because they are choices.
- **Volume floor 100 cases** (sensitivity: 133 cells clear 50, 114 clear 100, 74 clear 200).
- **Cost grid, not a forecast:** at ₹60 to ₹200 per investigation and ₹300 to ₹1,000 per wrong decision, the net
  change per 1,000 exceptions runs from ₹273,340 saved to ₹4,630 more cost (`analysis.py`).
- Couriers, sellers and hubs are masked codes; no rider phone or exact location appears anywhere.

## Limitations

- The exception cases, signals, true causes and today's rule are synthetic assumptions. Real numbers will differ,
  and the true cause is not known in real data: a QA audit sample would stand in for it.
- The complaint base is a self-selected pilot of 72; no incidence can be drawn from it.
- No phone walk-through: the journey comes from public posts, help pages and a web account audit. App exception
  screens were not observed; absence of public information is not proof of absence.
- Which signals Myntra collects and can join (packing weight, video, OTP, GPS, QC photo) must be verified internally.
- Live reviews: Myntra's 500 most recent cover only six days and are mostly 5 star; AJIO's and Nykaa Fashion's cover
  about six months. The keyword rule misses about half of in-scope complaints.

## Reproduce

Needs a Postgres connection string in `.env` as `DATABASE_URL` (a free Neon database works).

```bash
pip install -r requirements.txt
python generate_dataset.py && python helpers.py && python analysis.py
python -m pytest -q
```

`python scraper/scrape.py` refreshes the live reviews (weekly job in `.github/workflows/refresh.yml`). Tableau
spec: `tableau/dashboard_spec.md`.

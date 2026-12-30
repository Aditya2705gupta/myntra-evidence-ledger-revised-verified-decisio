# PLAN: Evidence Ledger for Myntra post-purchase exceptions

## Who uses it
A Business Analyst in Myntra Customer Experience, Post-Purchase charter (the intern JD's charter: wrong product,
slow resolutions, returns disputes, journey mapping, data sizing, impact tracking). They review it weekly with the
CE ops lead. The customer sees one piece of it: an evidence receipt on the order page.

## The one question
**How many adverse decisions in disputed exceptions (pickup marked failed, QC rejection, wrong-product claim
closed as "correct item") are taken while the evidence is incomplete or conflicting, and what would a rule of
"no irreversible adverse decision without verification" change, at what review workload?**

Scope: three exceptions only (failed or disputed return pickup, disputed QC rejection, wrong-product claim).
Exchange, refund reconciliation and delivered-not-received are future extensions.

## Data model
| Table | Rows | Category | What |
|---|---|---|---|
| `exceptions` | ~6,000 | synthetic | one disputed exception: type, opened date, FC, courier, city, category, masked seller, hub, today's decision, hidden true cause, window expired, contacts, resolution days, QC appeal and overturn |
| `evidence_signals` | ~30,000 | synthetic | one signal per case: name, reliability weight, present or missing, which side it supports |
| `claims` | ~15 | assumptions and sources | the claim-validation table from the brief: source, category, strength, verdict |
| `live/reviews` | 1,500 | live (App Store India) | Myntra, AJIO, Nykaa Fashion reviews, rating, text, version, date, `fetched_at` |

Every synthetic row carries `data_category = 'synthetic'`. Exception mix follows the pilot complaint shares
(wrong product 33, QC 20, pickup 19 of n=72); that is a shape, not an incidence.

## Evidence-state rule (the core logic, same in SQL, Python and the page)
Each present signal adds its reliability weight (high 3, medium 2, low 1) to the side it supports.
- **suspected manipulation**: a tamper flag (reused photo, label mismatch) → no penalty on suspicion, second reviewer
- **conflicting**: both sides have weight >= 2 → freeze the adverse outcome, human review
- **verified**: one side reaches the threshold T (default 3) and the other side < 2 → proceed
- **incomplete**: anything else → retry or re-inspect, protect the return window, no irreversible decision

Today's decision (illustrative assumption, not observed): adverse when the system-of-record signal (disposition
code, QC checklist, dispatch scan) says so, or when it is missing and nothing strong says otherwise.

## Analysis
- SQL (10 named queries): evidence-state mix, adverse decisions by evidence state (headline), drilldown by FC /
  courier / city / category / seller with Wilson intervals and a volume floor, weekly trend with LAG, ageing
  median/p90, QC overturn by category with Wilson intervals, repeat contacts and window expiry, the cube the page
  recomputes from, sample receipts for the customer view, live review exception mentions per app.
- Python (`analysis.py`): data-quality checks, Pareto of conflicting/incomplete cases, the policy simulation
  (`simulate`), threshold and review-accuracy sensitivity, cost sensitivity, the rule classifier checked against
  the hand labels in `data/ai_outputs.json`, charts. No ML: the decision is a rule, and a rule is auditable.

## Prototype screen
Top: Today/Fix flowchart. Customer view: a myntra.com order-details page in a browser window (the web account is
the surface that was directly observed on 30 Dec 2026), with three exception cases. Each shows an evidence
receipt: what happened, signals present / missing / conflicting, reliability, next step with proposed date,
window protection, "Add evidence" and "Ask for a human review". A "Today's screen (illustrative)" toggle shows the
current-style status for comparison. Team view: KPIs, evidence-state mix, the ledger-vs-today simulation with two
sliders (evidence needed T, review accuracy), a drilldown table, weekly trend, live review panel, "Check the numbers".

## Three test scenarios that differ from the main data
1. **All signals present and agreeing** (a clean pickup with a matched scan): the ledger must not add any review.
2. **Only a low-reliability disposition code against the customer**: must be incomplete, never adverse.
3. **Strong scan says collected, disposition says customer unavailable**: must be conflicting and frozen.
Plus: a tamper flag must route to suspected even with strong adverse signals; and raising T must never lower
the review workload.

## Headline number
Share of today's adverse decisions taken on incomplete or conflicting evidence in the synthetic sample, and the
change in wrong adverse decisions under the ledger (synthetic scenario), with investigations per 100 exceptions
as the cost. Filled in from `analysis.py` output.

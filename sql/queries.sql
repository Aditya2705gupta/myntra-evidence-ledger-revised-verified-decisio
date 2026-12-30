-- Every query starts with "-- name: <query_name>". helpers.py runs them by name.
-- Postgres (Neon). helpers.py sets the search_path to this project's schema, so use bare table names.
-- exceptions and evidence_signals are SYNTHETIC (data_category = 'synthetic'); reviews is live App Store data.
-- Evidence state, same rule as ledger.py and app/index.html: each present signal adds its weight (high 3,
-- medium 2, low 1) to the side it supports. Tamper flag = suspected; both sides >= 2 = conflicting;
-- one side >= 3 from at least two agreeing signals, with the other side < 2 = verified; anything else = incomplete.

-- name: evidence_state_mix
WITH w AS (
  SELECT case_id,
         COALESCE(SUM(weight) FILTER (WHERE present AND supports = 'adverse'), 0)  AS adverse_w,
         COALESCE(SUM(weight) FILTER (WHERE present AND supports = 'customer'), 0) AS customer_w,
         COUNT(*) FILTER (WHERE present AND supports = 'adverse')  AS adverse_n,
         COUNT(*) FILTER (WHERE present AND supports = 'customer') AS customer_n
  FROM evidence_signals GROUP BY case_id
), c AS (
  SELECT e.exception_type,
         CASE WHEN e.tamper_flag THEN 'suspected'
              WHEN adverse_w >= 2 AND customer_w >= 2 THEN 'conflicting'
              WHEN adverse_w >= 3 AND adverse_n >= 2 AND customer_w < 2 THEN 'verified_adverse'
              WHEN customer_w >= 3 AND customer_n >= 2 AND adverse_w < 2 THEN 'verified_customer'
              ELSE 'incomplete' END AS evidence_state
  FROM exceptions e JOIN w USING (case_id)
)
SELECT exception_type, evidence_state, COUNT(*) AS cases,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY exception_type), 1) AS pct_of_type
FROM c
GROUP BY exception_type, evidence_state
ORDER BY exception_type, evidence_state;

-- name: adverse_by_evidence
-- Today's adverse decisions (pickup counted as customer-caused, QC rejection upheld, wrong-product claim closed
-- as "correct item"), split by the evidence they stood on. wrong = the synthetic true cause says the customer was right.
WITH w AS (
  SELECT case_id,
         COALESCE(SUM(weight) FILTER (WHERE present AND supports = 'adverse'), 0)  AS adverse_w,
         COALESCE(SUM(weight) FILTER (WHERE present AND supports = 'customer'), 0) AS customer_w,
         COUNT(*) FILTER (WHERE present AND supports = 'adverse')  AS adverse_n,
         COUNT(*) FILTER (WHERE present AND supports = 'customer') AS customer_n
  FROM evidence_signals GROUP BY case_id
), c AS (
  SELECT e.*,
         CASE WHEN e.tamper_flag THEN 'suspected'
              WHEN adverse_w >= 2 AND customer_w >= 2 THEN 'conflicting'
              WHEN adverse_w >= 3 AND adverse_n >= 2 AND customer_w < 2 THEN 'verified_adverse'
              WHEN customer_w >= 3 AND customer_n >= 2 AND adverse_w < 2 THEN 'verified_customer'
              ELSE 'incomplete' END AS evidence_state
  FROM exceptions e JOIN w USING (case_id)
)
SELECT evidence_state,
       COUNT(*)                                          AS adverse_decisions,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct_of_adverse,
       COUNT(*) FILTER (WHERE customer_right)            AS wrong_adverse,
       ROUND(100.0 * AVG(customer_right::int), 1)        AS pct_wrong
FROM c
WHERE today_decision = 'adverse'
GROUP BY evidence_state
ORDER BY adverse_decisions DESC;

-- name: ledger_cube
-- Grouped cases for the page's sliders: it re-applies the rule at any threshold without the raw rows.
WITH w AS (
  SELECT case_id,
         COALESCE(SUM(weight) FILTER (WHERE present AND supports = 'adverse'), 0)  AS adverse_w,
         COALESCE(SUM(weight) FILTER (WHERE present AND supports = 'customer'), 0) AS customer_w,
         COUNT(*) FILTER (WHERE present AND supports = 'adverse')  AS adverse_n,
         COUNT(*) FILTER (WHERE present AND supports = 'customer') AS customer_n
  FROM evidence_signals GROUP BY case_id
)
SELECT e.exception_type, w.adverse_w, w.customer_w, w.adverse_n >= 2 AS adverse_2plus, w.customer_n >= 2 AS customer_2plus, e.tamper_flag AS tamper, e.customer_right,
       e.true_cause IN ('customer_fraud', 'customer_swap') AS fraud,
       e.today_decision = 'adverse' AS today_adverse, e.window_expired, COUNT(*) AS n
FROM exceptions e JOIN w USING (case_id)
GROUP BY 1, 2, 3, 4, 5, 6, 7, 8, 9, 10
ORDER BY 1, 2, 3;

-- name: drilldown
-- Unverified adverse decisions per FC, courier, hub, city, category and seller, with a 95% Wilson interval.
-- below_floor: fewer than 100 cases, so the rate is shown but not ranked (proposed floor; 50/200 in analysis.py).
WITH w AS (
  SELECT case_id,
         COALESCE(SUM(weight) FILTER (WHERE present AND supports = 'adverse'), 0)  AS adverse_w,
         COALESCE(SUM(weight) FILTER (WHERE present AND supports = 'customer'), 0) AS customer_w,
         COUNT(*) FILTER (WHERE present AND supports = 'adverse')  AS adverse_n,
         COUNT(*) FILTER (WHERE present AND supports = 'customer') AS customer_n
  FROM evidence_signals GROUP BY case_id
), c AS (
  SELECT e.*, (e.today_decision = 'adverse' AND (e.tamper_flag OR NOT (adverse_w >= 3 AND adverse_n >= 2 AND customer_w < 2)))::int AS unverified_adverse,
         (NOT e.tamper_flag AND adverse_w >= 2 AND customer_w >= 2)::int AS conflicting
  FROM exceptions e JOIN w USING (case_id)
), long AS (
  SELECT 'fc' AS dimension, fc AS value, exception_type, unverified_adverse, conflicting FROM c
  UNION ALL SELECT 'courier', courier, exception_type, unverified_adverse, conflicting FROM c
  UNION ALL SELECT 'hub', hub, exception_type, unverified_adverse, conflicting FROM c
  UNION ALL SELECT 'city', city, exception_type, unverified_adverse, conflicting FROM c
  UNION ALL SELECT 'category', category, exception_type, unverified_adverse, conflicting FROM c
  UNION ALL SELECT 'seller', seller, exception_type, unverified_adverse, conflicting FROM c
), agg AS (
  SELECT dimension, value, exception_type, COUNT(*) AS cases, SUM(unverified_adverse) AS unverified_adverse,
         SUM(conflicting) AS conflicting, AVG(unverified_adverse::float) AS p
  FROM long GROUP BY dimension, value, exception_type
)
SELECT dimension, value, exception_type, cases, unverified_adverse, conflicting,
       ROUND(100 * p::numeric, 1) AS pct_unverified_adverse,
       ROUND(100 * ((p + 1.92 / cases - 1.96 * sqrt(p * (1 - p) / cases + 0.9604 / cases ^ 2)) / (1 + 3.8416 / cases))::numeric, 1) AS wilson_low,
       ROUND(100 * ((p + 1.92 / cases + 1.96 * sqrt(p * (1 - p) / cases + 0.9604 / cases ^ 2)) / (1 + 3.8416 / cases))::numeric, 1) AS wilson_high,
       cases < 100 AS below_floor
FROM agg
ORDER BY dimension, exception_type, cases DESC;

-- name: weekly_trend
-- Weekly share of wrong-product cases with no conclusive evidence, per FC, against its own trailing 4-week
-- average. A jump of 15 points or more on at least 30 cases is flagged the same week instead of at a monthly review.
WITH w AS (
  SELECT case_id,
         COALESCE(SUM(weight) FILTER (WHERE present AND supports = 'adverse'), 0)  AS adverse_w,
         COALESCE(SUM(weight) FILTER (WHERE present AND supports = 'customer'), 0) AS customer_w,
         COUNT(*) FILTER (WHERE present AND supports = 'adverse')  AS adverse_n,
         COUNT(*) FILTER (WHERE present AND supports = 'customer') AS customer_n
  FROM evidence_signals GROUP BY case_id
), weekly AS (
  SELECT date_trunc('week', e.opened_on::date)::date AS week, e.fc, COUNT(*) AS cases,
         AVG((e.tamper_flag OR NOT ((adverse_w >= 3 AND adverse_n >= 2 AND customer_w < 2) OR (customer_w >= 3 AND customer_n >= 2 AND adverse_w < 2)))::int) AS unresolved_share
  FROM exceptions e JOIN w USING (case_id)
  WHERE e.exception_type = 'wrong_product'
  GROUP BY 1, 2
), t4 AS (
  SELECT week, fc, cases, ROUND(100 * unresolved_share::numeric, 1) AS pct_no_conclusive_evidence,
         ROUND(100 * (unresolved_share - LAG(unresolved_share) OVER (PARTITION BY fc ORDER BY week))::numeric, 1) AS change_vs_last_week,
         ROUND(100 * AVG(unresolved_share) OVER (PARTITION BY fc ORDER BY week ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING)::numeric, 1) AS trailing_4wk_avg,
         SUM(cases) OVER (PARTITION BY fc ORDER BY week) AS running_cases
  FROM weekly
)
SELECT *, COALESCE(cases >= 30 AND pct_no_conclusive_evidence - trailing_4wk_avg >= 15, false) AS flagged
FROM t4
ORDER BY fc, week;

-- name: ageing
-- Days from opening to resolution today, by evidence state. Open cases are excluded from the percentiles and
-- reported as open_pct, so a short median cannot hide a long open tail.
WITH w AS (
  SELECT case_id,
         COALESCE(SUM(weight) FILTER (WHERE present AND supports = 'adverse'), 0)  AS adverse_w,
         COALESCE(SUM(weight) FILTER (WHERE present AND supports = 'customer'), 0) AS customer_w,
         COUNT(*) FILTER (WHERE present AND supports = 'adverse')  AS adverse_n,
         COUNT(*) FILTER (WHERE present AND supports = 'customer') AS customer_n
  FROM evidence_signals GROUP BY case_id
), c AS (
  SELECT e.*,
         CASE WHEN e.tamper_flag THEN 'suspected'
              WHEN adverse_w >= 2 AND customer_w >= 2 THEN 'conflicting'
              WHEN adverse_w >= 3 AND adverse_n >= 2 AND customer_w < 2 THEN 'verified_adverse'
              WHEN customer_w >= 3 AND customer_n >= 2 AND adverse_w < 2 THEN 'verified_customer'
              ELSE 'incomplete' END AS evidence_state
  FROM exceptions e JOIN w USING (case_id)
)
SELECT evidence_state, COUNT(*) AS cases,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY resolution_days) AS median_days,
       percentile_cont(0.9) WITHIN GROUP (ORDER BY resolution_days) AS p90_days,
       ROUND(100.0 * AVG((resolution_days IS NULL)::int), 1) AS open_pct
FROM c
GROUP BY evidence_state
ORDER BY median_days DESC;

-- name: qc_overturn
-- QC rejections appealed through support and overturned, per category, with a 95% Wilson interval.
-- Categories under 100 appeals are flagged: a high rate on a few appeals is not a finding yet.
WITH a AS (
  SELECT category, COUNT(*) AS qc_rejections, COUNT(*) FILTER (WHERE qc_appealed) AS appeals,
         COUNT(*) FILTER (WHERE qc_overturned) AS overturned
  FROM exceptions WHERE exception_type = 'qc_rejection'
  GROUP BY category
), p AS (SELECT *, overturned::float / NULLIF(appeals, 0) AS p FROM a)
SELECT category, qc_rejections, appeals, overturned, ROUND(100 * p::numeric, 1) AS pct_overturned,
       ROUND(100 * ((p + 1.92 / appeals - 1.96 * sqrt(p * (1 - p) / appeals + 0.9604 / appeals ^ 2)) / (1 + 3.8416 / appeals))::numeric, 1) AS wilson_low,
       ROUND(100 * ((p + 1.92 / appeals + 1.96 * sqrt(p * (1 - p) / appeals + 0.9604 / appeals ^ 2)) / (1 + 3.8416 / appeals))::numeric, 1) AS wilson_high,
       appeals < 100 AS below_floor,
       RANK() OVER (ORDER BY p DESC) AS overturn_rank
FROM p
ORDER BY p DESC;

-- name: contacts_and_expiry
-- Repeat contacts, first-contact resolution and return windows that expired while the case was unresolved,
-- by today's decision and whether it was right. Fewer contacts only counts as success if resolution improves.
SELECT exception_type,
       CASE WHEN today_decision = 'favourable' THEN 'favourable'
            WHEN customer_right THEN 'adverse, customer was right' ELSE 'adverse, correct' END AS outcome,
       COUNT(*) AS cases,
       ROUND(AVG(contacts), 2) AS contacts_per_case,
       ROUND(100.0 * AVG((contacts >= 2)::int), 1) AS repeat_contact_pct,
       ROUND(100.0 * AVG((contacts = 1 AND resolution_days IS NOT NULL)::int), 1) AS fcr_pct,
       ROUND(100.0 * AVG(window_expired::int), 1) AS window_expired_pct
FROM exceptions
GROUP BY 1, 2
ORDER BY 1, 2;

-- name: sample_receipts
-- One case per exception type for the customer view: pickup and QC with incomplete evidence, wrong product
-- with conflicting evidence, all decided adverse today. Signals listed strongest first.
WITH w AS (
  SELECT case_id,
         COALESCE(SUM(weight) FILTER (WHERE present AND supports = 'adverse'), 0)  AS adverse_w,
         COALESCE(SUM(weight) FILTER (WHERE present AND supports = 'customer'), 0) AS customer_w,
         COUNT(*) FILTER (WHERE present AND supports = 'adverse')  AS adverse_n,
         COUNT(*) FILTER (WHERE present AND supports = 'customer') AS customer_n
  FROM evidence_signals GROUP BY case_id
), pick AS (
  SELECT e.case_id, e.exception_type, e.opened_on, adverse_w, customer_w,
         ROW_NUMBER() OVER (PARTITION BY e.exception_type ORDER BY e.case_id) AS rn
  FROM exceptions e JOIN w USING (case_id)
  WHERE e.today_decision = 'adverse' AND NOT e.tamper_flag
    AND CASE e.exception_type
          WHEN 'wrong_product' THEN adverse_w = 3 AND customer_w = 3
          WHEN 'pickup_failed' THEN adverse_w = 1 AND customer_w = 1
          ELSE adverse_w = 2 AND customer_w = 1 END
)
SELECT p.case_id, p.exception_type, p.opened_on, p.adverse_w, p.customer_w,
       s.signal, s.reliability, s.weight, s.present, s.supports
FROM pick p JOIN evidence_signals s USING (case_id)
WHERE p.rn = 1
ORDER BY p.exception_type, s.weight DESC, s.signal;

-- name: review_mentions
-- Live App Store India reviews: how many 1-2 star reviews name each of the three exceptions, per app.
-- A keyword rule, checked against hand labels in analysis.py; mentions are not incidence.
WITH r AS (
  SELECT app, rating, reviewed_at, fetched_at,
         text ~* 'pick ?up|picked' AS pickup,
         text ~* '\yqc\y|quality check|reject|declin|refused|non.?returnable|tag (was )?(cut|removed|missing)' AS qc,
         text ~* 'wrong (item|product|size|colou?r|bag)|different (product|item|brand)|(used|old|fake|torn|damaged) (product|item|t-shirt|copy)|fake|empty (box|packet)|galat|someone else' AS wrong_product
  FROM reviews
)
SELECT app, COUNT(*) AS reviews, MIN(reviewed_at) AS first_day, MAX(reviewed_at) AS last_day,
       ROUND(AVG(rating), 2) AS avg_rating,
       COUNT(*) FILTER (WHERE rating <= 2) AS low_star,
       COUNT(*) FILTER (WHERE rating <= 2 AND pickup) AS pickup,
       COUNT(*) FILTER (WHERE rating <= 2 AND qc) AS qc,
       COUNT(*) FILTER (WHERE rating <= 2 AND wrong_product) AS wrong_product,
       ROUND(100.0 * COUNT(*) FILTER (WHERE rating <= 2 AND (pickup OR qc OR wrong_product))
             / NULLIF(COUNT(*) FILTER (WHERE rating <= 2), 0), 1) AS pct_low_star_naming_one,
       MAX(fetched_at) AS fetched_at
FROM r
GROUP BY app
ORDER BY app;

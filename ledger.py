"""The evidence-state rule and the policy simulation. Same rule as the SQL (sql/queries.sql) and the page (app/index.html).

Principle: no conclusive evidence, no irreversible adverse decision without verification.
Each present signal adds its weight (high 3, medium 2, low 1) to the side it supports: customer or adverse.
Verified needs the threshold weight from at least two agreeing signals ("signals agree"): one strong record alone,
with its counter-signal missing, stays incomplete. Missing evidence proves nobody right.
"""
CONFLICT_FLOOR = 2  # both sides at least this strong = conflicting


def evidence_state(adverse_w: float, customer_w: float, tamper: bool, threshold: float = 3,
                   adverse_2plus: bool = True, customer_2plus: bool = True) -> str:
    if tamper:
        return "suspected"
    if adverse_w >= CONFLICT_FLOOR and customer_w >= CONFLICT_FLOOR:
        return "conflicting"
    if adverse_w >= threshold and adverse_2plus and customer_w < CONFLICT_FLOOR:
        return "verified_adverse"
    if customer_w >= threshold and customer_2plus and adverse_w < CONFLICT_FLOOR:
        return "verified_customer"
    return "incomplete"


def simulate(cube, threshold: float = 3, review_accuracy: float = 0.9) -> dict:
    """Today vs the ledger on grouped cases.

    cube: rows with adverse_w, customer_w, adverse_2plus, customer_2plus, tamper, customer_right, fraud, today_adverse, window_expired, n.
    Ledger: verified states decide directly; every other state goes to an investigation (retry, re-inspection,
    hub check or human review) with the return window protected, which reaches the right answer with probability
    review_accuracy (an assumption). Returns expected counts, so fractions are fine."""
    t = {k: 0.0 for k in ("n", "today_adverse", "today_adverse_unverified", "today_wrong", "today_fraud_passed",
                          "today_expired", "ledger_wrong", "ledger_fraud_passed", "investigations", "ledger_expired")}
    for r in cube:
        n, right = r["n"], r["customer_right"]
        state = evidence_state(r["adverse_w"], r["customer_w"], r["tamper"], threshold, r["adverse_2plus"], r["customer_2plus"])
        t["n"] += n
        if r["today_adverse"]:
            t["today_adverse"] += n
            t["today_adverse_unverified"] += n * (state != "verified_adverse")
            t["today_wrong"] += n * right
        t["today_fraud_passed"] += n * (r["fraud"] and not r["today_adverse"])
        t["today_expired"] += n * r["window_expired"]
        if state == "verified_adverse":
            t["ledger_wrong"] += n * right
        elif state == "verified_customer":
            t["ledger_fraud_passed"] += n * r["fraud"]
        else:
            t["investigations"] += n
            t["ledger_wrong"] += n * right * (1 - review_accuracy)
            t["ledger_fraud_passed"] += n * r["fraud"] * (1 - review_accuracy)
        # the window is protected while a case is unverified; expiry stays only where a verified decision stood
        t["ledger_expired"] += n * r["window_expired"] * (state == "verified_adverse")
    return t

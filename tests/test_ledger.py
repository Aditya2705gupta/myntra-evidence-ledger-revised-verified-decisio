"""The evidence-state rule: the three PLAN.md scenarios, the guardrails, and SQL = Python on Neon."""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from analysis import cases, cube, data_quality, mentions, rule_check  # noqa: E402
from ledger import evidence_state, simulate  # noqa: E402


def test_clean_pickup_with_matched_scan_needs_no_review():
    # scan (3) + statement (1) for the customer, nothing against: verified, no investigation
    assert evidence_state(0, 4, False) == "verified_customer"
    row = dict(adverse_w=0, customer_w=4, adverse_2plus=False, customer_2plus=True, tamper=False, customer_right=True,
               fraud=False, today_adverse=False, window_expired=False, n=1)
    assert simulate([row])["investigations"] == 0


def test_disposition_code_alone_is_never_adverse():
    # only a low-reliability disposition code against the customer
    assert evidence_state(1, 0, False, adverse_2plus=False) == "incomplete"
    # one strong record with its counter-signal missing also stays incomplete: missing evidence proves nobody right
    assert evidence_state(3, 1, False, adverse_2plus=False) == "incomplete"


def test_scan_collected_vs_disposition_unavailable_is_conflicting():
    # scan (3) says collected, disposition (1) + call log (2) say customer unavailable
    assert evidence_state(3, 3, False) == "conflicting"


def test_tamper_flag_routes_to_suspected_even_with_strong_evidence():
    assert evidence_state(8, 0, True) == "suspected"


def test_raising_the_threshold_never_lowers_workload():
    c = cube(cases())
    work = [simulate(c, t)["investigations"] for t in (3, 4, 5, 6)]
    assert work == sorted(work)


def test_ledger_never_decides_adverse_on_unverified_evidence():
    e = cases()
    assert set(e.state) <= {"verified_adverse", "verified_customer", "incomplete", "conflicting", "suspected"}
    s = simulate(cube(e), review_accuracy=1.0)
    # with perfect investigations, every remaining wrong adverse decision comes from a verified state
    verified_wrong = ((e.state == "verified_adverse") & e.customer_right).sum()
    assert s["ledger_wrong"] == verified_wrong


def test_data_quality():
    q = data_quality(cases())
    assert q["duplicate_case_ids"] == q["cases_without_signals"] == q["non_synthetic_rows"] == q["missing_signal_with_side"] == 0


def test_review_rule():
    assert mentions("Pickup marked failed but nobody visited") == {"pickup"}
    assert mentions("Galat product aaya") == {"wrong_product"}
    assert rule_check()["reviews"]["false_alarms"] <= 2


@pytest.mark.skipif(not os.environ.get("DATABASE_URL") and not (ROOT / ".env").exists(), reason="needs DATABASE_URL (Neon)")
def test_sql_and_python_agree_on_evidence_states():
    from generate_dataset import generate
    from helpers import load, run
    generate()
    load()
    sql = run("evidence_state_mix").set_index(["exception_type", "evidence_state"])["cases"].to_dict()
    py = cases().groupby(["exception_type", "state"]).size().to_dict()
    assert sql == py

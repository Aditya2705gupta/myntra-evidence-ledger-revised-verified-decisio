"""Python half of the analysis: data quality, Pareto, sensitivity, the review keyword rule check and charts.
Works from data/*.csv (no database), so tests can compare it with the SQL on Neon.
Run: .venv/bin/python analysis.py   (prints every number the README and report use, writes report/figures/)"""
import json
import re
from pathlib import Path

import pandas as pd

from ledger import evidence_state, simulate

ROOT = Path(__file__).parent
FRAUD = ("customer_fraud", "customer_swap")
# Same keyword rule as review_mentions in sql/queries.sql (Postgres \y = Python \b).
PATTERNS = {
    "pickup": r"pick ?up|picked",
    "qc": r"\bqc\b|quality check|reject|declin|refused|non.?returnable|tag (was )?(cut|removed|missing)",
    "wrong_product": r"wrong (item|product|size|colou?r|bag)|different (product|item|brand)|(used|old|fake|torn|damaged) (product|item|t-shirt|copy)|fake|empty (box|packet)|galat|someone else",
}


def cases() -> pd.DataFrame:
    e = pd.read_csv(ROOT / "data" / "exceptions.csv")
    s = pd.read_csv(ROOT / "data" / "evidence_signals.csv")
    p = s[s.present & s.supports.notna()]
    w = p.pivot_table(index="case_id", columns="supports", values="weight", aggfunc=["sum", "count"], fill_value=0)
    w.columns = [f"{side}_{'w' if agg == 'sum' else 'n'}" for agg, side in w.columns]
    e = e.join(w, on="case_id").fillna({"adverse_w": 0, "customer_w": 0, "adverse_n": 0, "customer_n": 0})
    e["fraud"] = e.true_cause.isin(FRAUD)
    e["state"] = [evidence_state(a, c, t, 3, an >= 2, cn >= 2)
                  for a, c, t, an, cn in zip(e.adverse_w, e.customer_w, e.tamper_flag, e.adverse_n, e.customer_n)]
    return e


def cube(e: pd.DataFrame) -> list[dict]:
    return [dict(adverse_w=r.adverse_w, customer_w=r.customer_w, adverse_2plus=r.adverse_n >= 2,
                 customer_2plus=r.customer_n >= 2, tamper=r.tamper_flag, customer_right=r.customer_right,
                 fraud=r.fraud, today_adverse=r.today_decision == "adverse", window_expired=r.window_expired, n=1)
            for r in e.itertuples()]


def data_quality(e: pd.DataFrame) -> dict:
    s = pd.read_csv(ROOT / "data" / "evidence_signals.csv")
    return {
        "cases": len(e), "duplicate_case_ids": int(e.case_id.duplicated().sum()),
        "cases_without_signals": int((~e.case_id.isin(s.case_id)).sum()),
        "non_synthetic_rows": int((e.data_category != "synthetic").sum() + (s.data_category != "synthetic").sum()),
        "missing_signal_with_side": int((~s.present & s.supports.notna()).sum()),
        "open_cases": int(e.resolution_days.isna().sum()),
    }


def pareto(e: pd.DataFrame, by: str) -> dict:
    """How few values of `by` hold 80% of today's adverse decisions on unverified evidence."""
    u = e[(e.today_decision == "adverse") & (e.state != "verified_adverse")]
    share = u[by].value_counts(normalize=True).cumsum()
    k = int((share < 0.8).sum()) + 1
    return {"values": int(e[by].nunique()), "values_for_80pct": k, "top": share.index[0],
            "top_share_pct": round(100 * (share.iloc[0]), 1)}


def sensitivity(c: list[dict]) -> pd.DataFrame:
    rows = []
    for t in (3, 4, 5, 6):
        for r in (0.8, 0.9, 0.95):
            s = simulate(c, t, r)
            rows.append({"threshold": t, "review_accuracy": r, "ledger_wrong": round(s["ledger_wrong"]),
                         "investigations_per_100": round(100 * s["investigations"] / s["n"], 1),
                         "fraud_passed": round(s["ledger_fraud_passed"])})
    return pd.DataFrame(rows)


def cost_sensitivity(s: dict) -> pd.DataFrame:
    """Net cost change per 1,000 exceptions. Both unit costs are assumptions, shown as a grid, not a forecast."""
    rows = []
    for inv in (60, 120, 200):            # ₹ per investigation (retry, re-inspection or review), assumption
        for wrong in (300, 600, 1000):    # ₹ per wrong adverse decision (contacts, goodwill, escalation), assumption
            delta = (s["investigations"] * inv - (s["today_wrong"] - s["ledger_wrong"]) * wrong) / s["n"] * 1000
            rows.append({"cost_per_investigation": inv, "cost_per_wrong_adverse": wrong, "net_change_per_1000": round(delta)})
    return pd.DataFrame(rows)


def floor_sensitivity() -> dict:
    """How many FC/courier/hub/city/category/seller cells clear a volume floor of 50, 100 or 200 cases."""
    e = cases()
    out = {}
    for floor in (50, 100, 200):
        n = sum(int((e.groupby([d, "exception_type"]).size() >= floor).sum())
                for d in ("fc", "courier", "hub", "city", "category", "seller"))
        out[floor] = n
    return out


def mentions(text: str) -> set[str]:
    return {k for k, p in PATTERNS.items() if re.search(p, text, re.I)}


def rule_check() -> dict:
    """The keyword rule against labels written by reading each review (data/ai_outputs.json).
    In scope = pickup, QC or wrong product; the hand labels' matching classes are return_pickup_failed and
    wrong_or_not_as_shown."""
    d = json.loads((ROOT / "data" / "ai_outputs.json").read_text())
    scope = {"return_pickup_failed", "wrong_or_not_as_shown"}

    def score(items, text_key, label_key):
        hits = [(bool(mentions(x[text_key])), x[label_key] in scope) for x in items]
        tp = sum(a and b for a, b in hits)
        return {"n": len(hits), "agree": sum(a == b for a, b in hits), "in_scope": sum(b for _, b in hits),
                "found": tp, "false_alarms": sum(a and not b for a, b in hits)}

    return {"reviews": score(d["outputs"], "input", "label"), "test_set": score(d["test_set"], "input", "expected_label")}


def charts(e: pd.DataFrame, s: dict) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    out = ROOT / "report" / "figures"
    out.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "sans-serif", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    order = ["verified_adverse", "verified_customer", "incomplete", "conflicting", "suspected"]
    colours = {"verified_adverse": "#0d7a24", "verified_customer": "#5cc08f", "incomplete": "#e9af08",
               "conflicting": "#b3112e", "suspected": "#5f6f7d"}
    names = {"pickup_failed": "Pickup failed", "qc_rejection": "QC rejection", "wrong_product": "Wrong product"}
    a = e[e.today_decision == "adverse"]
    mix = pd.crosstab(a.exception_type, a.state, normalize="index").reindex(columns=order, fill_value=0) * 100
    fig, ax = plt.subplots(figsize=(7, 2.6))
    left = [0] * len(mix)
    for st in order:
        ax.barh([names[i] for i in mix.index], mix[st], left=left, color=colours[st], label=st.replace("_", " "))
        left = [x + y for x, y in zip(left, mix[st])]
    ax.set_xlabel("% of today's adverse decisions, by the evidence they stood on (synthetic)")
    ax.legend(ncol=5, fontsize=8, frameon=False, loc="upper center", bbox_to_anchor=(.5, 1.25))
    fig.tight_layout(); fig.savefig(out / "adverse_by_evidence.png", dpi=180); plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 2.4))
    labels = ["Wrong adverse decisions", "Fraud cases passed", "Windows expired unresolved"]
    today = [s["today_wrong"], s["today_fraud_passed"], s["today_expired"]]
    ledger = [s["ledger_wrong"], s["ledger_fraud_passed"], s["ledger_expired"]]
    y = range(len(labels))
    ax.barh([i + .2 for i in y], today, height=.38, color="#a4b0bc", label="Today (illustrative rule)")
    ax.barh([i - .2 for i in y], ledger, height=.38, color="#ff3f6c", label="Evidence Ledger")
    for i, (t, l) in enumerate(zip(today, ledger)):
        ax.text(t + 20, i + .2, f"{t:,.0f}", va="center", fontsize=8)
        ax.text(l + 20, i - .2, f"{l:,.0f}", va="center", fontsize=8)
    ax.set_yticks(list(y), labels); ax.invert_yaxis()
    ax.set_xlabel(f"Cases out of {s['n']:,.0f} synthetic exceptions")
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    fig.tight_layout(); fig.savefig(out / "today_vs_ledger.png", dpi=180); plt.close(fig)


def main() -> None:
    pd.set_option("display.width", 200)
    e = cases()
    c = cube(e)
    s = simulate(c)
    print("data quality:", data_quality(e))
    print("state mix %:", (e.state.value_counts(normalize=True) * 100).round(1).to_dict())
    print("simulation T=3 R=0.9:", {k: round(v, 1) for k, v in s.items()})
    print(f"headline: {s['today_adverse_unverified']:.0f} of {s['today_adverse']:.0f} adverse decisions unverified "
          f"= {100 * s['today_adverse_unverified'] / s['today_adverse']:.1f}%; wrong {s['today_wrong']:.0f} -> {s['ledger_wrong']:.0f} "
          f"({100 * (1 - s['ledger_wrong'] / s['today_wrong']):.0f}% fewer); investigations per 100 = {100 * s['investigations'] / s['n']:.1f}")
    print("investigations split: retries/re-inspections (incomplete)", int((e.state == "incomplete").sum()),
          "| human reviews (conflicting+suspected)", int(e.state.isin(["conflicting", "suspected"]).sum()))
    for by in ("seller", "hub", "fc"):
        print(f"pareto {by}:", pareto(e, by))
    print("sensitivity:\n", sensitivity(c).to_string(index=False))
    print("cost sensitivity (₹ per 1,000 exceptions, + = costs more):\n", cost_sensitivity(s).to_string(index=False))
    print("floor sensitivity (cells clearing floor):", floor_sensitivity())
    print("rule check:", rule_check())
    charts(e, s)
    print("wrote report/figures/")


if __name__ == "__main__":
    main()

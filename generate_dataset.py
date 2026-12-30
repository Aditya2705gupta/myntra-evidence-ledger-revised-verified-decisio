"""Synthetic disputed post-purchase exceptions for the Evidence Ledger. Fixed seed, so it reproduces exactly.

SYNTHETIC: every row carries data_category = 'synthetic'. Nothing here is Myntra's real performance.
Shapes taken from the brief, not invented as facts:
- exception mix follows the pilot complaint dataset shares (wrong product 33, QC 20, pickup 19 of n=72), which is
  a self-selected sample, so it fixes a shape, not an incidence
- signals and their reliability follow the brief's evidence framework (matched scan high, call/message
  medium-high, GPS medium, disposition code alone low-medium, customer statement low)
- "today's decision" is an illustrative assumption of how a system-of-record rule decides; it was not observed
Everything else (true causes, signal capture rates, the FC-DEL-2 packing-weight outage) is an assumption, named
in ASSUMPTIONS so the README and report can list it.

Writes data/exceptions.csv, data/evidence_signals.csv and data/claims.csv.
"""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 42
N_CASES = 6000
DATA = Path(__file__).parent / "data"
START, END = date(2026, 9, 1), date(2026, 12, 28)

TYPE_WEIGHTS = {"wrong_product": 33, "qc_rejection": 20, "pickup_failed": 19}  # pilot complaint shares (brief)
FCS = ["FC-BLR-1", "FC-DEL-2", "FC-MUM-1", "FC-HYD-1", "FC-KOL-1", "FC-PUN-1"]
CITIES = {"Bengaluru": "FC-BLR-1", "Delhi NCR": "FC-DEL-2", "Jaipur": "FC-DEL-2", "Lucknow": "FC-DEL-2",
          "Mumbai": "FC-MUM-1", "Hyderabad": "FC-HYD-1", "Kolkata": "FC-KOL-1", "Pune": "FC-PUN-1"}
CITY_WEIGHTS = [20, 22, 6, 6, 18, 12, 8, 8]
COURIERS = ["Courier A", "Courier B", "Courier C", "Courier D", "Courier E"]
GPS_CAPTURE = {"Courier A": .9, "Courier B": .8, "Courier C": .45, "Courier D": .7, "Courier E": .6}
HUBS = [f"Hub {i:02d}" for i in range(1, 11)]
QC_PHOTO_CAPTURE = {h: c for h, c in zip(HUBS, [.9, .85, .4, .8, .75, .9, .5, .85, .7, .8])}
CATEGORIES = ["Tops", "Dresses", "Jeans", "Kurtas", "Ethnic sets", "Footwear", "Bags"]
MIS_INSPECT = {"Tops": .2, "Dresses": .25, "Jeans": .2, "Kurtas": .3, "Ethnic sets": .42, "Footwear": .38, "Bags": .22}
PACK_WEIGHT_CAPTURE = {"FC-BLR-1": .85, "FC-DEL-2": .7, "FC-MUM-1": .8, "FC-HYD-1": .55, "FC-KOL-1": .5, "FC-PUN-1": .75}
OUTAGE = ("FC-DEL-2", date(2026, 11, 9), date(2026, 11, 30))  # planted: packing-weight capture fails at one FC

# True causes per type, and whether the customer is in the right (an adverse decision would be wrong).
CAUSES = {
    "pickup_failed": {"customer_unavailable": .45, "rider_no_visit": .30, "collected_not_synced": .15,
                      "customer_fraud": .05, "rider_false_attempt": .05},
    "qc_rejection": {"item_used_or_tag_removed": .50, "mis_inspection": None, "barcode_error": .12, "customer_swap": .10},
    "wrong_product": {"wrong_item_dispatched": .55, "correct_item_customer_mistaken": .25, "customer_fraud": .10,
                      "transit_swap": .10},
}
CUSTOMER_RIGHT = {"rider_no_visit", "collected_not_synced", "rider_false_attempt", "mis_inspection", "barcode_error",
                  "wrong_item_dispatched", "transit_swap"}
FRAUD = {"customer_fraud", "customer_swap"}
WEIGHT = {"high": 3, "medium": 2, "low": 1, "meta": 0}

ASSUMPTIONS = [
    "Exception mix follows the pilot complaint shares 33:20:19 (shape only, not incidence).",
    "True-cause shares per exception type (e.g. pickup: 45% customer unavailable, 30% rider no visit, 15% collected but not synced).",
    "Signal capture rates vary by courier (GPS), hub (QC photo) and FC (packing weight).",
    "FC-DEL-2 packing-weight capture fails from 9 to 30 Nov 2026 (planted, to test detection).",
    "Today's decision follows the system-of-record signal: disposition code, QC checklist, dispatch scan.",
    "Repeat contacts, resolution days and window expiry are higher when an adverse decision is wrong.",
]

CLAIMS = [  # the claim-validation table from the brief (Muse validation report, 30 Dec 2026)
    ("Seller weekly alert and style table exist", "BusinessWaala seller guides, Dec 2026", "public secondary", "Medium", "Keep, qualified"),
    ("Pickups collected but status not updated", "Dated complaints in pilot n=72", "customer-reported", "Medium existence, weak rate", "Keep as reported"),
    ("QC photo or specific reason not shown to customer", "Complaints; no public doc", "customer-reported", "Weak-medium", "Qualify: cannot verify"),
    ("Wrong-product claims rejected despite photos", "Dated complaints in pilot n=72", "customer-reported", "Medium existence", "Keep, qualified"),
    ("No evidence, no penalty", "Slogan in earlier idea", "none", "None", "Removed; replaced by the revised principle"),
    ("In-app photo proves the wrong item", "Assumption", "assumption", "Weak", "Removed; photo is one signal"),
    ("India fashion returns 20-25%", "Unicommerce benchmark", "public benchmark", "Medium industry", "Keep, labelled, not Myntra"),
    ("37% of deliveries need another attempt", "Ken Research survey, Dec 2026", "public benchmark", "Medium, delivery-wide", "Context only"),
    ("Exception share 2/5/10% of returns", "Scenario", "assumption", "None direct", "Scenarios only"),
    ("Brand return spikes noticed only in monthly reviews", "Myntra CE intern JD (official PDF)", "verified Myntra", "Strong", "Keep, quote JD; internal CE, not seller portal"),
    ("Ledger cuts wrong decisions by X%", "This project's synthetic data", "synthetic", "Assumption", "Say: in a synthetic scenario"),
    ("Complaint base 200-500", "Not yet collected", "customer-reported", "Pilot n=72 only", "Disclose pilot; protocol documented"),
]


def _pick(rng, weights: dict):
    return rng.choices(list(weights), weights=list(weights.values()))[0]


def _side(rng, p_customer: float) -> str:
    return "customer" if rng.random() < p_customer else "adverse"


def _signals(rng, etype, cause, c):
    """[(signal, reliability, present, supports)] for one case. supports is '' for missing or metadata signals."""
    out = []

    def add(name, rel, p_present, p_customer=None):
        present = rng.random() < p_present
        sup = "" if not present or p_customer is None else _side(rng, p_customer)
        out.append((name, rel, present, sup))

    if etype == "pickup_failed":
        right = cause in CUSTOMER_RIGHT
        add("item_scan", "high", .8 if cause == "collected_not_synced" else 0, 1)  # a scan exists only if collected
        add("call_log", "medium", .85, {"customer_unavailable": .06, "customer_fraud": .3}.get(cause, .7))
        add("gps_ping", "medium", GPS_CAPTURE[c["courier"]],
            {"customer_unavailable": .06, "customer_fraud": .15, "collected_not_synced": .4}.get(cause, .8))
        add("disposition_code", "low", .97, {"collected_not_synced": .4, "rider_no_visit": .15}.get(cause, 0))
        add("customer_statement", "low", .9 if right or cause in FRAUD else .6, 1)
    elif etype == "qc_rejection":
        add("qc_checklist", "medium", .95, .05)
        add("qc_photo", "medium", QC_PHOTO_CAPTURE[c["hub"]],
            {"item_used_or_tag_removed": .06, "customer_swap": .1, "mis_inspection": .7}.get(cause, .5))
        add("tag_identity", "high", .75, {"item_used_or_tag_removed": .06, "customer_swap": .05}.get(cause, .8))
        add("inspector_node", "meta", .98)
        add("customer_photo", "low", .6, 1)
    else:
        pw = PACK_WEIGHT_CAPTURE[c["fc"]]
        if c["fc"] == OUTAGE[0] and OUTAGE[1] <= c["opened_on"] <= OUTAGE[2]:
            pw = .05
        add("dispatch_scan", "high", .9, {"wrong_item_dispatched": .3}.get(cause, .03))
        add("packing_weight", "medium", pw, {"wrong_item_dispatched": .75, "transit_swap": .8}.get(cause, .05))
        add("awb_label", "meta", .95)
        add("hub_inspection", "high", .45, {"wrong_item_dispatched": .9, "transit_swap": .7}.get(cause, .05))
        add("customer_photo", "low", .85, 1)
    return out


def _today_adverse(etype, sig, qc_overturned):
    """Illustrative current rule: follow the system-of-record signal; a missing record counts against the customer."""
    s = {name: (present, sup) for name, _, present, sup in sig}
    if etype == "pickup_failed":
        if s["item_scan"][0]:
            return False
        return not (s["disposition_code"][0] and s["disposition_code"][1] == "customer")
    if etype == "qc_rejection":
        return not qc_overturned
    return not (s["dispatch_scan"][0] and s["dispatch_scan"][1] == "customer")


def _geom(rng, mean):  # contacts >= 1 with the given mean
    n = 1
    while rng.random() > 1 / mean:
        n += 1
    return n


def generate(rows: int = N_CASES) -> Path:
    rng = random.Random(SEED)
    DATA.mkdir(exist_ok=True)
    days = (END - START).days + 1
    # festive season (Oct-Nov) carries more volume
    day_w = [1.6 if date(2026, 10, 1) <= START + timedelta(d) <= date(2026, 11, 20) else 1.0 for d in range(days)]
    sellers = [f"S-{i:03d}" for i in range(1, 61)]
    seller_w = [rng.paretovariate(1.3) for _ in sellers]
    cases, signals = [], []
    for i in range(1, rows + 1):
        etype = _pick(rng, TYPE_WEIGHTS)
        city = rng.choices(list(CITIES), weights=CITY_WEIGHTS)[0]
        c = {"opened_on": START + timedelta(rng.choices(range(days), weights=day_w)[0]), "city": city,
             "fc": CITIES[city], "courier": rng.choice(COURIERS), "hub": rng.choice(HUBS),
             "category": rng.choice(CATEGORIES), "seller": rng.choices(sellers, weights=seller_w)[0]}
        causes = dict(CAUSES[etype])
        if etype == "qc_rejection":
            causes["mis_inspection"] = MIS_INSPECT[c["category"]]
        cause = _pick(rng, causes)
        right = cause in CUSTOMER_RIGHT
        sig = _signals(rng, etype, cause, c)
        tamper = rng.random() < (.35 if cause in FRAUD or cause == "rider_false_attempt" else .005)
        appealed = etype == "qc_rejection" and rng.random() < (.6 if right else .25)
        overturned = appealed and rng.random() < (.45 if right else .05)
        adverse = _today_adverse(etype, sig, overturned)
        wrong = adverse and right
        expiry_p = {"pickup_failed": .55, "qc_rejection": .3, "wrong_product": .25}[etype] if wrong else .02
        still_open = rng.random() < (.35 if wrong else .05)
        res_days = "" if still_open else (rng.randint(8, 26) if wrong else rng.randint(1, 6) if adverse else rng.randint(2, 8))
        cases.append({
            "case_id": f"EX{i:05d}", "exception_type": etype, "opened_on": c["opened_on"].isoformat(),
            "fc": c["fc"], "courier": c["courier"], "hub": c["hub"], "city": city, "category": c["category"],
            "seller": c["seller"], "true_cause": cause, "customer_right": right, "tamper_flag": tamper,
            "today_decision": "adverse" if adverse else "favourable", "window_expired": rng.random() < expiry_p,
            "contacts": _geom(rng, 3.4 if wrong else 1.8 if adverse else 1.3), "resolution_days": res_days,
            "qc_appealed": appealed, "qc_overturned": overturned, "data_category": "synthetic",
        })
        for name, rel, present, sup in sig:
            signals.append({"case_id": f"EX{i:05d}", "signal": name, "reliability": rel, "weight": WEIGHT[rel],
                            "present": present, "supports": sup, "data_category": "synthetic"})

    for name, rows_ in (("exceptions", cases), ("evidence_signals", signals)):
        with (DATA / f"{name}.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows_[0]))
            w.writeheader()
            w.writerows(rows_)
    with (DATA / "claims.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["claim", "source", "data_category", "strength", "verdict"])
        w.writerows(CLAIMS)
    return DATA / "exceptions.csv"


if __name__ == "__main__":
    print(f"wrote {generate()}")

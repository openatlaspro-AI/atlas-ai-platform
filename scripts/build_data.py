"""Generate the synthetic freight slice: a DuckDB ops warehouse + policy docs.

Deterministic (seeded). Small enough to commit. Run:
    python scripts/build_data.py
"""

from __future__ import annotations

import random
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
WAREHOUSE = ROOT / "data" / "freight.duckdb"
DOCS = ROOT / "data" / "policy_docs"

CARRIERS = [
    "Maple Freight", "Great Lakes Logistics", "Northstar Carriers",
    "BorderLine Transport", "Apex Haulage", "Cedar Valley Trucking",
]
LANES = [
    ("Toronto", "Detroit"), ("Toronto", "Montreal"), ("Vancouver", "Seattle"),
    ("Calgary", "Denver"), ("Montreal", "Boston"), ("Detroit", "Chicago"),
]
EQUIPMENT = ["dry_van", "reefer", "flatbed"]


def build_warehouse() -> None:
    rng = random.Random(42)
    WAREHOUSE.parent.mkdir(parents=True, exist_ok=True)
    if WAREHOUSE.exists():
        WAREHOUSE.unlink()
    con = duckdb.connect(str(WAREHOUSE))
    con.execute(
        """
        CREATE TABLE shipments (
            shipment_id INTEGER,
            carrier VARCHAR,
            origin VARCHAR,
            destination VARCHAR,
            equipment VARCHAR,
            ship_date DATE,
            transit_hours DOUBLE,
            on_time BOOLEAN,
            cost_usd DOUBLE,
            distance_miles INTEGER
        )
        """
    )
    # Give each carrier a baseline reliability so queries have a real answer.
    reliability = {c: rng.uniform(0.7, 0.97) for c in CARRIERS}
    rows = []
    sid = 1
    for _ in range(1200):
        carrier = rng.choice(CARRIERS)
        origin, dest = rng.choice(LANES)
        equip = rng.choice(EQUIPMENT)
        on_time = rng.random() < reliability[carrier]
        dist = rng.randint(220, 2600)
        transit = dist / rng.uniform(38, 55) + (0 if on_time else rng.uniform(4, 18))
        cost = dist * rng.uniform(1.8, 3.1) + (250 if equip == "reefer" else 0)
        month = rng.randint(1, 6)
        day = rng.randint(1, 28)
        rows.append(
            (sid, carrier, origin, dest, equip, f"2026-{month:02d}-{day:02d}",
             round(transit, 1), on_time, round(cost, 2), dist)
        )
        sid += 1
    con.executemany(
        "INSERT INTO shipments VALUES (?,?,?,?,?,?,?,?,?,?)", rows
    )
    con.close()
    print(f"warehouse: {WAREHOUSE} ({len(rows)} shipments)")


POLICY_DOCS = {
    "detention_policy.md": (
        "# Detention and Demurrage Policy\n\n"
        "Carriers are allowed two free hours for loading and unloading at any "
        "facility. Detention is billed at 65 USD per hour after the free window. "
        "Demurrage on rail intermodal moves accrues after 48 hours of free time. "
        "Detention claims must be filed within 7 days with gate-in and gate-out "
        "timestamps."
    ),
    "on_time_definition.md": (
        "# On-Time Delivery Definition\n\n"
        "A shipment is considered on-time if it is delivered within a 2-hour "
        "window of the scheduled appointment. Early arrivals beyond 2 hours are "
        "counted as not on-time because they disrupt dock scheduling. On-time "
        "rate is reported per carrier per lane and reviewed quarterly."
    ),
    "carrier_scorecard.md": (
        "# Carrier Scorecard Methodology\n\n"
        "Carriers are scored monthly on on-time rate, claims ratio, tender "
        "acceptance, and billing accuracy. A carrier below an 85 percent on-time "
        "rate on a core lane for two consecutive months is placed on a corrective "
        "action plan. Preferred carrier status requires a 92 percent on-time rate."
    ),
    "lane_assignment.md": (
        "# Lane Assignment and Routing Guide\n\n"
        "Primary carriers are assigned per lane based on cost and reliability. "
        "The Toronto to Detroit lane is a cross-border lane requiring customs "
        "documentation and a bonded carrier. Backup carriers are tendered only "
        "when the primary rejects or fails to cover within 30 minutes."
    ),
    "reefer_handling.md": (
        "# Refrigerated (Reefer) Handling Standards\n\n"
        "Reefer shipments must maintain continuous temperature logging. Set "
        "points are confirmed at pickup and any temperature excursion beyond 3 "
        "degrees triggers a quality hold. Reefer freight carries a surcharge "
        "and requires pre-cooling of the trailer before loading."
    ),
    "cross_border.md": (
        "# Cross-Border (US-Canada) Compliance\n\n"
        "Cross-border lanes such as Toronto to Detroit require a customs broker, "
        "a PARS or PAPS barcode, and ACE or ACI electronic manifests filed before "
        "arrival. Only bonded carriers may move in-bond freight. Delays at the "
        "border do not count against carrier on-time rate if documented."
    ),
    "claims_policy.md": (
        "# Freight Claims Policy\n\n"
        "Damage or loss claims must be filed within 9 months of delivery under "
        "Carmack. Concealed damage must be reported within 5 business days. The "
        "claims ratio is claims paid divided by freight charges and feeds the "
        "carrier scorecard."
    ),
    "tender_acceptance.md": (
        "# Tender Acceptance Policy\n\n"
        "Tender acceptance rate measures how often a carrier accepts offered "
        "loads on its primary lanes. A rate below 90 percent reduces a carrier's "
        "share of award volume in the next bid cycle."
    ),
    "fuel_surcharge.md": (
        "# Fuel Surcharge Schedule\n\n"
        "The fuel surcharge is indexed weekly to the national diesel average and "
        "applied per mile. It is recalculated every Monday and is shown as a "
        "separate line item on the invoice."
    ),
    "appointment_scheduling.md": (
        "# Appointment Scheduling\n\n"
        "Drop and live appointments are booked through the dock scheduling "
        "portal. Missed appointments require rebooking and may incur a "
        "redelivery fee. Appointment windows are two hours wide."
    ),
    "hazmat_policy.md": (
        "# Hazmat Transport Policy\n\n"
        "Hazardous materials require certified drivers, placarding, and proper "
        "shipping papers. Hazmat freight is excluded from standard reefer and "
        "flatbed pools and is tendered only to qualified carriers."
    ),
    "backhaul_policy.md": (
        "# Backhaul and Continuous Move Policy\n\n"
        "Backhaul lanes are priced at a discount to reposition equipment. "
        "Continuous moves that chain an outbound and a return load earn a "
        "preferred rate and reduce empty miles."
    ),
    "weekend_operations.md": (
        "# Weekend and Holiday Operations\n\n"
        "Weekend deliveries require advance notice and may carry an accessorial "
        "charge. Holiday embargoes are published quarterly and carriers must plan "
        "transit around closed receiving facilities."
    ),
    "billing_accuracy.md": (
        "# Billing Accuracy Standards\n\n"
        "Invoices must match the rate confirmation. Discrepancies above 25 USD "
        "are disputed and tracked. Repeated billing errors lower the billing "
        "accuracy component of the carrier scorecard."
    ),
    "safety_rating.md": (
        "# Carrier Safety Rating Requirements\n\n"
        "Carriers must maintain a satisfactory FMCSA safety rating and current "
        "insurance. A conditional or unsatisfactory rating suspends the carrier "
        "from new tenders until resolved."
    ),
    "intermodal_policy.md": (
        "# Intermodal Routing Policy\n\n"
        "Intermodal moves are preferred on long-haul lanes over 700 miles when "
        "transit time allows. Ramp cutoff times must be met or the load defaults "
        "to over-the-road at a higher cost."
    ),
    "capacity_bidding.md": (
        "# Annual Capacity Bid Process\n\n"
        "Lane volumes are awarded annually through a bid. Carriers submit rates "
        "per lane and are awarded primary or backup status based on price, "
        "on-time rate, and tender acceptance from the prior year."
    ),
    "accessorials.md": (
        "# Accessorial Charges Glossary\n\n"
        "Common accessorials include detention, layover, lumper fees, residential "
        "delivery, liftgate, and reconsignment. All accessorials must be "
        "pre-approved or supported by documentation to be paid."
    ),
    "lead_time_policy.md": (
        "# Order Lead Time Policy\n\n"
        "Standard tenders require 24 hours of lead time. Expedited and team-driver "
        "loads bypass standard lead time but carry premium rates and are used only "
        "for critical or late orders."
    ),
    "performance_review.md": (
        "# Quarterly Carrier Performance Review\n\n"
        "Each quarter, carrier on-time rate, claims, tender acceptance, and cost "
        "per mile are reviewed per lane. Underperformers on core lanes such as "
        "Toronto to Detroit are given improvement targets before the next bid."
    ),
}


def build_docs() -> None:
    DOCS.mkdir(parents=True, exist_ok=True)
    for name, body in POLICY_DOCS.items():
        (DOCS / name).write_text(body + "\n")
    print(f"docs: {DOCS} ({len(POLICY_DOCS)} policy markdown files)")


if __name__ == "__main__":
    build_warehouse()
    build_docs()

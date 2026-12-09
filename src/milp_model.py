"""
Group 19 - Team 3
Marinos: Python MILP implementation

Input:
    data/processed_data.xlsx

Install:
    pip install pandas openpyxl pulp

Run:
    python src/milp_model.py

The model implements the 302 core constraints in Team 2:
    DS  = 135 demand satisfaction
    FB  = 25 flow balance
    CAP = 5 warehouse capacity
    BUD = 1 budget
    CNT = 1 maximum open warehouses
    COV = 135 late-delivery accounting

The optional 675 CAP-opt inequalities are intentionally omitted so the
model matches the 302-constraint specification exactly.
"""

from pathlib import Path
import pandas as pd
import pulp


# ---------------------------------------------------------------------
# 1. FILES AND MODEL PARAMETERS
# ---------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_FILE = BASE_DIR / "data" / "processed_data.xlsx"
OUTPUT_FILE = BASE_DIR / "results" / "MILP_Results_Marinos.xlsx"
OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

# Confirmed project values
LATE_PENALTY = 50.0       # lambda: EGP per late kit
UNMET_PENALTY = 200.0     # p: EGP per unmet kit
TRANSPORT_RATE = 0.02     # kappa: EGP per kit per km
MAX_TRAVEL_TIME = 180.0   # minutes

# Which arcs get the scenario travel-time multiplier?
#   "global" : every arc (this file's original behaviour)
#   "team2"  : S3 = zone in affected list or warehouse W5; S4/S5 = affected zones only
#   "either" : any arc whose warehouse OR zone is in the scenario's affected list (Neda)
ARC_RULE = "global"

# These values are also loaded from Neda's Parameters sheet where available.
# The confirmed values above are kept explicit here for transparency.


# ---------------------------------------------------------------------
# 2. LOAD NEDA'S PREPARED DATA
# ---------------------------------------------------------------------

if not DATA_FILE.exists():
    raise FileNotFoundError(
        f"Cannot find {DATA_FILE}. Put it in the same folder as this script."
    )

zones_df = pd.read_excel(DATA_FILE, sheet_name="Zones")
warehouses_df = pd.read_excel(DATA_FILE, sheet_name="Warehouses")
scenarios_df = pd.read_excel(DATA_FILE, sheet_name="Scenarios")
demand_df = pd.read_excel(DATA_FILE, sheet_name="Demand_by_Scenario")
distance_df = pd.read_excel(DATA_FILE, sheet_name="Distance_km")
base_time_df = pd.read_excel(DATA_FILE, sheet_name="Travel_Time_S1")
parameters_df = pd.read_excel(DATA_FILE, sheet_name="Parameters")

W = warehouses_df["node_id"].astype(str).tolist()
D = zones_df["zone_id"].astype(str).tolist()
S = scenarios_df["scenario_id"].astype(str).tolist()

# Warehouse parameters
open_cost = warehouses_df.set_index("node_id")["opening_cost_EGP"].to_dict()
store_cost = warehouses_df.set_index("node_id")[
    "storage_cost_EGP_per_kit_per_month"
].to_dict()
capacity = warehouses_df.set_index("node_id")["capacity_kits"].to_dict()

# Scenario parameters
probability = scenarios_df.set_index("scenario_id")["probability"].to_dict()
demand_multiplier = scenarios_df.set_index("scenario_id")[
    "demand_multiplier"
].to_dict()
time_multiplier = scenarios_df.set_index("scenario_id")[
    "travel_time_multiplier"
].to_dict()

# Demand by zone and scenario
demand_table = demand_df.set_index("zone_id")
demand = {
    (d, s): float(demand_table.loc[d, s])
    for d in D for s in S
}

# Distance matrix: warehouse rows and zone columns (W -> D)
distance_table = distance_df.set_index("ID")
distance = {
    (w, d): float(distance_table.loc[w, d])
    for w in W for d in D
}

# S1 is the base travel-time matrix.
# Scenario travel time = base travel time * scenario travel multiplier
# (applied to the arcs selected by ARC_RULE), then on-time is re-checked.
base_time_table = base_time_df.set_index("ID")

affected_zones, affected_whs = {}, {}
for _, row in scenarios_df.iterrows():
    nodes = [n.strip() for n in str(row["affected_nodes"]).split(",")]
    if nodes == ["ALL"]:
        nodes = []
    affected_zones[row["scenario_id"]] = {n for n in nodes if n.startswith("D")}
    affected_whs[row["scenario_id"]] = {n for n in nodes if n.startswith("W")}


def is_slow_arc(w, d, s):
    if float(time_multiplier[s]) == 1.0:
        return False
    if ARC_RULE == "global":
        return True
    if ARC_RULE == "either" or s == "S3":
        return d in affected_zones[s] or w in affected_whs[s]
    if ARC_RULE == "team2":
        return d in affected_zones[s]
    raise ValueError(f"Unknown ARC_RULE: {ARC_RULE}")


travel_time = {
    (w, d, s): (
        float(base_time_table.loc[w, d])
        * (float(time_multiplier[s]) if is_slow_arc(w, d, s) else 1.0)
    )
    for w in W for d in D for s in S
}

# On-time indicator: 1 if travel time <= 180 minutes, otherwise 0.
on_time = {
    (w, d, s): int(travel_time[(w, d, s)] <= MAX_TRAVEL_TIME)
    for w in W for d in D for s in S
}

# Global parameters from the prepared file
parameter_values = parameters_df.set_index("parameter")["value"].to_dict()

BUDGET = float(parameter_values["facility_budget_EGP"])
HORIZON = float(parameter_values["planning_horizon_months"])
MAX_OPEN = int(parameter_values["max_warehouses_open"])


# ---------------------------------------------------------------------
# 3. DATA VALIDATION
# ---------------------------------------------------------------------

assert len(W) == 5, f"Expected 5 warehouses, found {len(W)}"
assert len(D) == 27, f"Expected 27 demand zones, found {len(D)}"
assert len(S) == 5, f"Expected 5 scenarios, found {len(S)}"
assert abs(sum(probability.values()) - 1.0) <= 1e-9, \
    "Scenario probabilities must sum to 1."

baseline_total = sum(demand[(d, "S1")] for d in D)
expected_total = sum(
    probability[s] * sum(demand[(d, s)] for d in D)
    for s in S
)

# Expected values from processed_data.xlsx; these checks catch accidental
# row/column direction errors or a wrong demand sheet.
assert abs(baseline_total - 10_517_408) < 1, \
    f"Unexpected S1 baseline demand: {baseline_total:,.2f}"

assert abs(expected_total - 11_322_160.79) < 1, \
    f"Unexpected probability-weighted demand: {expected_total:,.2f}"


# ---------------------------------------------------------------------
# 4. BUILD THE MILP MODEL
# ---------------------------------------------------------------------

model = pulp.LpProblem(
    "Disaster_Relief_Prepositioning",
    pulp.LpMinimize
)

# First-stage variables: chosen before the scenario is known
open_wh = {
    w: pulp.LpVariable(f"open_{w}", cat=pulp.LpBinary)
    for w in W
}
stock = {
    w: pulp.LpVariable(f"stock_{w}", lowBound=0, cat=pulp.LpContinuous)
    for w in W
}

# Second-stage variables: one set for each scenario
ship = {
    (w, d, s): pulp.LpVariable(
        f"ship_{w}_{d}_{s}", lowBound=0, cat=pulp.LpContinuous
    )
    for w in W for d in D for s in S
}
unmet = {
    (d, s): pulp.LpVariable(
        f"unmet_{d}_{s}", lowBound=0, cat=pulp.LpContinuous
    )
    for d in D for s in S
}
late = {
    (d, s): pulp.LpVariable(
        f"late_{d}_{s}", lowBound=0, cat=pulp.LpContinuous
    )
    for d in D for s in S
}
leftover = {
    (w, s): pulp.LpVariable(
        f"leftover_{w}_{s}", lowBound=0, cat=pulp.LpContinuous
    )
    for w in W for s in S
}


# ---------------------------------------------------------------------
# 5. OBJECTIVE FUNCTION: MINIMIZE EXPECTED TOTAL COST
# ---------------------------------------------------------------------

opening_cost_term = pulp.lpSum(
    open_cost[w] * open_wh[w] for w in W
)

storage_cost_term = pulp.lpSum(
    HORIZON * store_cost[w] * stock[w] for w in W
)

expected_transport_cost = pulp.lpSum(
    probability[s] * TRANSPORT_RATE * distance[(w, d)]
    * ship[(w, d, s)]
    for w in W for d in D for s in S
)

expected_unmet_penalty = pulp.lpSum(
    probability[s] * UNMET_PENALTY * unmet[(d, s)]
    for d in D for s in S
)

expected_late_penalty = pulp.lpSum(
    probability[s] * LATE_PENALTY * late[(d, s)]
    for d in D for s in S
)

model += (
    opening_cost_term
    + storage_cost_term
    + expected_transport_cost
    + expected_unmet_penalty
    + expected_late_penalty
), "Expected_Total_Cost"


# ---------------------------------------------------------------------
# 6. CONSTRAINTS
# ---------------------------------------------------------------------

# DS: Demand Satisfaction (27 zones * 5 scenarios = 135)
# Deliveries + unmet demand = total demand
for d in D:
    for s in S:
        model += (
            pulp.lpSum(ship[(w, d, s)] for w in W)
            + unmet[(d, s)]
            == demand[(d, s)]
        ), f"DS_{d}_{s}"


# FB: Flow Balance (5 warehouses * 5 scenarios = 25)
# Initial stock = shipped kits + leftover stock
for w in W:
    for s in S:
        model += (
            stock[w]
            == pulp.lpSum(ship[(w, d, s)] for d in D)
            + leftover[(w, s)]
        ), f"FB_{w}_{s}"


# CAP: Warehouse Capacity (5)
# Stock can only be placed in an open warehouse and cannot exceed capacity
for w in W:
    model += (
        stock[w] <= capacity[w] * open_wh[w]
    ), f"CAP_{w}"


# BUD: Facility Budget (1)
# Budget covers opening + 12-month storage only
model += (
    pulp.lpSum(open_cost[w] * open_wh[w] for w in W)
    + HORIZON * pulp.lpSum(store_cost[w] * stock[w] for w in W)
    <= BUDGET
), "BUD"


# CNT: Maximum Number of Open Warehouses (1)
model += (
    pulp.lpSum(open_wh[w] for w in W) <= MAX_OPEN
), "CNT"


# COV: Late Delivery Accounting (27 zones * 5 scenarios = 135)
# Late kits are shipments on arcs whose scenario travel time exceeds 180 min.
for d in D:
    for s in S:
        model += (
            late[(d, s)]
            == pulp.lpSum(
                (1 - on_time[(w, d, s)]) * ship[(w, d, s)]
                for w in W
            )
        ), f"COV_{d}_{s}"


# ---------------------------------------------------------------------
# 7. SOLVE
# ---------------------------------------------------------------------

solver = pulp.PULP_CBC_CMD(msg=True)
model.solve(solver)

status = pulp.LpStatus[model.status]
print("\nSolver status:", status)

if status != "Optimal":
    raise RuntimeError(
        f"The model did not reach an optimal solution. Status: {status}"
    )


# ---------------------------------------------------------------------
# 8. DISPLAY RESULTS
# ---------------------------------------------------------------------

print("\n========== OPTIMAL SOLUTION ==========")
print(f"Minimum expected cost: EGP {pulp.value(model.objective):,.2f}")

warehouse_results = []
for w in W:
    warehouse_results.append({
        "Warehouse": w,
        "Open": int(round(pulp.value(open_wh[w]))),
        "Stock_kits": pulp.value(stock[w]),
        "Capacity_kits": capacity[w],
        "Opening_cost_EGP": open_cost[w],
        "Storage_cost_per_kit_month_EGP": store_cost[w],
    })

warehouse_results_df = pd.DataFrame(warehouse_results)
print("\nWarehouse decisions:")
print(warehouse_results_df.to_string(index=False))

scenario_results = []
for s in S:
    total_demand = sum(demand[(d, s)] for d in D)
    total_shipped = sum(pulp.value(ship[(w, d, s)]) for w in W for d in D)
    total_unmet = sum(pulp.value(unmet[(d, s)]) for d in D)
    total_late = sum(pulp.value(late[(d, s)]) for d in D)
    scenario_results.append({
        "Scenario": s,
        "Probability": probability[s],
        "Demand_kits": total_demand,
        "Shipped_kits": total_shipped,
        "Unmet_kits": total_unmet,
        "Late_kits": total_late,
    })

scenario_results_df = pd.DataFrame(scenario_results)
print("\nScenario results:")
print(scenario_results_df.to_string(index=False))


# Detailed shipment results
shipment_results = []
for w in W:
    for d in D:
        for s in S:
            quantity = pulp.value(ship[(w, d, s)])
            if quantity is not None and quantity > 1e-6:
                shipment_results.append({
                    "Scenario": s,
                    "Warehouse": w,
                    "Zone": d,
                    "Shipped_kits": quantity,
                    "Distance_km": distance[(w, d)],
                    "Travel_time_min": travel_time[(w, d, s)],
                    "On_time": bool(on_time[(w, d, s)]),
                    "Late_kits": (
                        quantity if not on_time[(w, d, s)] else 0.0
                    ),
                })

shipment_results_df = pd.DataFrame(shipment_results)


# Zone-level unmet and late results
zone_results = []
for d in D:
    for s in S:
        zone_results.append({
            "Scenario": s,
            "Zone": d,
            "Demand_kits": demand[(d, s)],
            "Unmet_kits": pulp.value(unmet[(d, s)]),
            "Late_kits": pulp.value(late[(d, s)]),
        })

zone_results_df = pd.DataFrame(zone_results)


# ---------------------------------------------------------------------
# 9. FINAL CHECKS AND EXPORT
# ---------------------------------------------------------------------

# Numerical tolerances: CBC writes solution values with limited precision, and
# the numbers here are in the hundreds of thousands (kits) / billions (EGP).
TOL_KITS = 0.5          # half a kit is negligible for continuous kits
TOL_EGP = 1.0           # one EGP on the budget check

# Check budget
used_budget = (
    sum(open_cost[w] * pulp.value(open_wh[w]) for w in W)
    + HORIZON * sum(store_cost[w] * pulp.value(stock[w]) for w in W)
)
assert used_budget <= BUDGET + TOL_EGP, \
    f"Budget constraint violated: used {used_budget:,.2f} > {BUDGET:,.2f}"

# Check warehouse count
opened_count = sum(round(pulp.value(open_wh[w])) for w in W)
assert opened_count <= MAX_OPEN, "Maximum open warehouses constraint violated."

# Check flow balance (FB) for every warehouse and scenario
for s in S:
    for w in W:
        shipped_from_w = sum(pulp.value(ship[(w, d, s)]) for d in D)
        difference = (
            pulp.value(stock[w]) - shipped_from_w - pulp.value(leftover[(w, s)])
        )
        assert abs(difference) <= TOL_KITS, (
            f"Flow balance failed for {w}, {s}: difference = {difference:.6f} kits"
        )

# Check demand satisfaction (DS) for every zone and scenario
for s in S:
    for d in D:
        shipped_to_d = sum(pulp.value(ship[(w, d, s)]) for w in W)
        diff_ds = demand[(d, s)] - shipped_to_d - pulp.value(unmet[(d, s)])
        assert abs(diff_ds) <= TOL_KITS, (
            f"Demand satisfaction failed for {d}, {s}: difference = {diff_ds:.6f} kits"
        )

# Check capacity (CAP)
for w in W:
    assert pulp.value(stock[w]) <= capacity[w] * round(pulp.value(open_wh[w])) + TOL_KITS, \
        f"Capacity failed for {w}."

# Cost breakdown O1-O5 (needed by Team 4)
O1 = sum(open_cost[w] * round(pulp.value(open_wh[w])) for w in W)
O2 = HORIZON * sum(store_cost[w] * pulp.value(stock[w]) for w in W)
O3 = sum(probability[s] * TRANSPORT_RATE * distance[(w, d)] * pulp.value(ship[(w, d, s)])
         for w in W for d in D for s in S)
O4 = sum(probability[s] * UNMET_PENALTY * pulp.value(unmet[(d, s)]) for d in D for s in S)
O5 = sum(probability[s] * LATE_PENALTY * pulp.value(late[(d, s)]) for d in D for s in S)
cost_df = pd.DataFrame({
    "Term": ["O1_opening", "O2_storage", "O3_transport", "O4_unmet", "O5_late", "Z_total"],
    "EGP": [O1, O2, O3, O4, O5, O1 + O2 + O3 + O4 + O5],
})
print("\nCost breakdown:")
print(cost_df.to_string(index=False))
_z_diff = abs((O1 + O2 + O3 + O4 + O5) - pulp.value(model.objective))
assert _z_diff <= 1e-6 * abs(pulp.value(model.objective)), \
    f"Cost breakdown does not match the objective (diff = {_z_diff:,.2f} EGP)."

with pd.ExcelWriter(OUTPUT_FILE, engine="openpyxl") as writer:
    warehouse_results_df.to_excel(
        writer, sheet_name="Warehouse_Decisions", index=False
    )
    scenario_results_df.to_excel(
        writer, sheet_name="Scenario_Summary", index=False
    )
    shipment_results_df.to_excel(
        writer, sheet_name="Shipments", index=False
    )
    zone_results_df.to_excel(
        writer, sheet_name="Zone_Results", index=False
    )
    cost_df.to_excel(
        writer, sheet_name="Cost_Breakdown", index=False
    )

print("\nAll validation checks passed.")
print(f"Results saved to: {OUTPUT_FILE.resolve()}")
print(f"Number of variables: {len(model.variables())}")
print(f"Number of constraints: {len(model.constraints)}")
print(f"Arc rule used: {ARC_RULE}")

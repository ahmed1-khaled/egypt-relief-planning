"""
Group 19 - Team 3 (Fahd): verify the MILP results and build the result tables.

Input  : MILP_Results_Marinos.xlsx   (written by marinos_milp_fixed1.py)
Output : Results_Tables_Fahd.xlsx    (clean tables for Team 4 / the report)

The script does NOT re-solve the model. It re-checks the saved solution against
the constraints of Team 2's MILP and recomputes the objective from the saved
tables, so a wrong file or a wrong run is caught.

Run:
    python src/verify_and_tables.py
Optional (if the model was run with other parameters):
    python src/verify_and_tables.py --unmet 200 --late 50 --rate 0.02 --max-open 5
"""

import argparse
import sys
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------------------
# 1. Settings (must match the values used when the model was run)
# ---------------------------------------------------------------------------
parser = argparse.ArgumentParser()
parser.add_argument("--results", default=str(BASE_DIR / "results" / "MILP_Results_Marinos.xlsx"))
parser.add_argument("--out", default=str(BASE_DIR / "results" / "Results_Tables_Fahd.xlsx"))
parser.add_argument("--unmet", type=float, default=200.0)     # p
parser.add_argument("--late", type=float, default=50.0)       # lambda
parser.add_argument("--rate", type=float, default=0.02)       # kappa
parser.add_argument("--budget", type=float, default=100_000_000.0)
parser.add_argument("--horizon", type=float, default=12.0)
parser.add_argument("--max-open", type=int, default=5)
args = parser.parse_args()

TOL_KITS = 0.5     # half a kit: kits are continuous, solver output is rounded
TOL_EGP = 1.0

path = Path(args.results)
if not path.exists():
    sys.exit(f"Cannot find {path}. Run the model first and keep both files together.")

# ---------------------------------------------------------------------------
# 2. Load the saved results
# ---------------------------------------------------------------------------
wh = pd.read_excel(path, sheet_name="Warehouse_Decisions")
sc = pd.read_excel(path, sheet_name="Scenario_Summary")
ship = pd.read_excel(path, sheet_name="Shipments")
zone = pd.read_excel(path, sheet_name="Zone_Results")
cost = pd.read_excel(path, sheet_name="Cost_Breakdown")

prob = sc.set_index("Scenario")["Probability"].to_dict()
scenarios = list(sc["Scenario"])

# ---------------------------------------------------------------------------
# 3. Checks
# ---------------------------------------------------------------------------
checks = []


def check(name, ok, detail=""):
    checks.append((name, bool(ok), detail))


# probabilities
check("Scenario probabilities sum to 1", abs(sum(prob.values()) - 1) < 1e-9,
      f"sum = {sum(prob.values())}")

# CAP: 0 <= stock <= capacity * open ; open is 0/1
check("Open variables are 0/1", wh["Open"].isin([0, 1]).all())
check("CAP: stock <= capacity * open",
      (wh["Stock_kits"] <= wh["Capacity_kits"] * wh["Open"] + TOL_KITS).all()
      and (wh["Stock_kits"] >= -TOL_KITS).all())

# CNT
check(f"CNT: open warehouses <= {args.max_open}", wh["Open"].sum() <= args.max_open,
      f"open = {int(wh['Open'].sum())}")

# BUD
O1 = (wh["Opening_cost_EGP"] * wh["Open"]).sum()
O2 = args.horizon * (wh["Storage_cost_per_kit_month_EGP"] * wh["Stock_kits"]).sum()
check("BUD: opening + storage <= budget", O1 + O2 <= args.budget + TOL_EGP,
      f"used {O1 + O2:,.2f} of {args.budget:,.0f} (slack {args.budget - O1 - O2:,.2f})")

# DS per zone and scenario: demand = shipped + unmet
shipped_to_zone = ship.groupby(["Scenario", "Zone"])["Shipped_kits"].sum()
z = zone.set_index(["Scenario", "Zone"]).copy()
z["Shipped_kits"] = shipped_to_zone.reindex(z.index).fillna(0.0)
z["DS_gap"] = z["Demand_kits"] - z["Shipped_kits"] - z["Unmet_kits"]
check("DS: demand = shipped + unmet (all 135 zone/scenario pairs)",
      len(z) == 135 and (z["DS_gap"].abs() <= TOL_KITS).all(),
      f"max gap = {z['DS_gap'].abs().max():.6f} kits, rows = {len(z)}")

# FB: shipped from warehouse w in scenario s <= stock_w
out_ws = ship.groupby(["Scenario", "Warehouse"])["Shipped_kits"].sum().reset_index()
out_ws = out_ws.merge(wh[["Warehouse", "Stock_kits"]], on="Warehouse")
out_ws["Leftover_kits"] = out_ws["Stock_kits"] - out_ws["Shipped_kits"]
check("FB: shipped from each warehouse <= its stock (leftover >= 0)",
      (out_ws["Leftover_kits"] >= -TOL_KITS).all(),
      f"min leftover = {out_ws['Leftover_kits'].min():.6f} kits")
closed = set(wh.loc[wh["Open"] == 0, "Warehouse"])
check("No shipments from closed warehouses", not set(ship["Warehouse"]) & closed)

# COV: late kits = kits shipped on arcs with On_time = False
late_calc = ship.loc[~ship["On_time"].astype(bool)].groupby(["Scenario", "Zone"])["Shipped_kits"].sum()
z["Late_calc"] = late_calc.reindex(z.index).fillna(0.0)
check("COV: late kits = kits on arcs with travel time > 180 min",
      ((z["Late_calc"] - z["Late_kits"]).abs() <= TOL_KITS).all(),
      f"max gap = {(z['Late_calc'] - z['Late_kits']).abs().max():.6f} kits")
check("Late kits <= shipped kits", (z["Late_kits"] <= z["Shipped_kits"] + TOL_KITS).all())

# Scenario summary agrees with the zone table
agg = z.reset_index().groupby("Scenario")[["Demand_kits", "Unmet_kits", "Late_kits", "Shipped_kits"]].sum()
sc_i = sc.set_index("Scenario")
check("Scenario_Summary agrees with Zone_Results",
      all(abs(agg.loc[s, c] - sc_i.loc[s, sc_col]) <= 1.0
          for s in scenarios
          for c, sc_col in [("Demand_kits", "Demand_kits"), ("Unmet_kits", "Unmet_kits"),
                            ("Late_kits", "Late_kits"), ("Shipped_kits", "Shipped_kits")]))

# Objective recomputed from the saved tables
s_df = ship.copy()
s_df["w"] = s_df["Scenario"].map(prob)
O3 = (s_df["w"] * args.rate * s_df["Distance_km"] * s_df["Shipped_kits"]).sum()
zr = z.reset_index()
zr["w"] = zr["Scenario"].map(prob)
O4 = (zr["w"] * args.unmet * zr["Unmet_kits"]).sum()
O5 = (zr["w"] * args.late * zr["Late_kits"]).sum()
Z_calc = O1 + O2 + O3 + O4 + O5
Z_saved = cost.set_index("Term").loc["Z_total", "EGP"]
check("Objective Z recomputed from tables = Z saved by the model",
      abs(Z_calc - Z_saved) <= 1e-6 * abs(Z_saved),
      f"recomputed {Z_calc:,.2f} vs saved {Z_saved:,.2f}")

# Sanity: demand totals
d_s1 = agg.loc["S1", "Demand_kits"] if "S1" in agg.index else float("nan")
check("S1 baseline demand = 10,517,408 kits", abs(d_s1 - 10_517_408) < 1, f"{d_s1:,.2f}")
exp_demand = sum(prob[s] * agg.loc[s, "Demand_kits"] for s in scenarios)
check("Probability-weighted demand = 11,322,160.79 kits",
      abs(exp_demand - 11_322_160.79) < 1, f"{exp_demand:,.2f}")

# Print report
print("=" * 70)
print("VERIFICATION REPORT")
print("=" * 70)
for name, ok, detail in checks:
    print(("PASS  " if ok else "FAIL  ") + name + (f"   [{detail}]" if detail else ""))
n_fail = sum(1 for _, ok, _ in checks if not ok)
print("-" * 70)
print(f"{len(checks) - n_fail}/{len(checks)} checks passed")

# ---------------------------------------------------------------------------
# 4. Result tables for Team 4 / report
# ---------------------------------------------------------------------------
# T1 warehouses
t1 = wh[["Warehouse", "Open", "Stock_kits", "Capacity_kits"]].copy()
t1["Utilization_pct"] = 100 * t1["Stock_kits"] / t1["Capacity_kits"]
t1["Opening_cost_paid_EGP"] = wh["Opening_cost_EGP"] * wh["Open"]
t1["Storage_cost_12m_EGP"] = args.horizon * wh["Storage_cost_per_kit_month_EGP"] * wh["Stock_kits"]

# T2 cost split
t2 = cost.copy()
t2["Share_of_Z_pct"] = 100 * t2["EGP"] / Z_saved

# T3 scenarios
t3 = sc.copy()
t3["Served_pct"] = 100 * t3["Shipped_kits"] / t3["Demand_kits"]
t3["Unmet_pct"] = 100 * t3["Unmet_kits"] / t3["Demand_kits"]
t3["Late_pct_of_shipped"] = 100 * t3["Late_kits"] / t3["Shipped_kits"]

# T4 zones x scenarios (served %)
zr["Served_pct"] = 100 * (1 - zr["Unmet_kits"] / zr["Demand_kits"])
t4 = zr.pivot(index="Zone", columns="Scenario", values="Served_pct").round(2)
t4["Avg_served_pct"] = sum(prob[s] * t4[s] for s in scenarios)

# T5 zones with no service at all in S1
t5 = zr[(zr["Scenario"] == scenarios[0]) & (zr["Shipped_kits"] <= TOL_KITS)][
    ["Zone", "Demand_kits"]].sort_values("Demand_kits", ascending=False)

# T6 kits shipped per warehouse and scenario
t6 = ship.pivot_table(index="Warehouse", columns="Scenario", values="Shipped_kits",
                      aggfunc="sum", fill_value=0.0)

# T7 verification report
t7 = pd.DataFrame(checks, columns=["Check", "Passed", "Detail"])

with pd.ExcelWriter(args.out, engine="openpyxl") as xw:
    t1.to_excel(xw, sheet_name="T1_Warehouses", index=False)
    t2.to_excel(xw, sheet_name="T2_Cost_Split", index=False)
    t3.to_excel(xw, sheet_name="T3_Scenarios", index=False)
    t4.reset_index().to_excel(xw, sheet_name="T4_Served_by_Zone", index=False)
    t5.to_excel(xw, sheet_name="T5_Unserved_Zones_S1", index=False)
    t6.reset_index().to_excel(xw, sheet_name="T6_Shipped_by_WH", index=False)
    t7.to_excel(xw, sheet_name="T7_Verification", index=False)

print(f"\nTables saved to: {Path(args.out).resolve()}")
sys.exit(1 if n_fail else 0)

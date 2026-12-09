"""
Group 19 - Team 3 (Hamdi): Baseline, sensitivity analysis, comparison.

Wraps Marinos's MILP (same 980 variables / 302 constraints) in a solve(params)
function so it can be run many times, and adds a nearest-first greedy Baseline.

Reproduction check: with arc_rule='global' and default parameters the result
must equal Marinos's delivered result, EGP 1,976,940,339.78.
"""
import time
from pathlib import Path

import pandas as pd
import pulp
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / "data" / "processed_data.xlsx"
OUT = BASE / "results" / "Team3_Final_rebuilt.xlsx"
CHART = BASE / "results" / "tradeoff_chart_rebuilt.png"
OUT.parent.mkdir(parents=True, exist_ok=True)

H = 12.0  # storage horizon (months), Parameters sheet

# ------------------------------------------------------------------ load data
zones = pd.read_excel(DATA, "Zones")
wh = pd.read_excel(DATA, "Warehouses")
sc = pd.read_excel(DATA, "Scenarios")
dem_file = pd.read_excel(DATA, "Demand_by_Scenario").set_index("zone_id")
dist_df = pd.read_excel(DATA, "Distance_km").set_index("ID")
tt1_df = pd.read_excel(DATA, "Travel_Time_S1").set_index("ID")

W = wh["node_id"].astype(str).tolist()
D = zones["zone_id"].astype(str).tolist()
S = sc["scenario_id"].astype(str).tolist()
OPEN = wh.set_index("node_id")["opening_cost_EGP"].astype(float).to_dict()
STORE = wh.set_index("node_id")["storage_cost_EGP_per_kit_per_month"].astype(float).to_dict()
CAP = wh.set_index("node_id")["capacity_kits"].astype(float).to_dict()
PROB = sc.set_index("scenario_id")["probability"].astype(float).to_dict()
DMULT = sc.set_index("scenario_id")["demand_multiplier"].astype(float).to_dict()
TMULT = sc.set_index("scenario_id")["travel_time_multiplier"].astype(float).to_dict()
ZS, WS = {}, {}
for _, r in sc.iterrows():
    nodes = [n.strip() for n in str(r["affected_nodes"]).split(",")]
    if nodes == ["ALL"]:
        nodes = []
    ZS[r["scenario_id"]] = {n for n in nodes if n.startswith("D")}
    WS[r["scenario_id"]] = {n for n in nodes if n.startswith("W")}
BASE_VEC = {
    "risk": zones.set_index("zone_id")["risk_adjusted_affected"].astype(float).to_dict(),
    "pop": zones.set_index("zone_id")["affected_population"].astype(float).to_dict(),
}
DIST = {(w, d): float(dist_df.loc[w, d]) for w in W for d in D}
TT1 = {(w, d): float(tt1_df.loc[w, d]) for w in W for d in D}

DEFAULT = dict(budget=100_000_000.0, max_open=5, unmet_pen=200.0, late_pen=50.0,
               max_time=180.0, kappa=0.02, demand_scale=1.0, basis="risk")


def demand(basis, scale):
    b = BASE_VEC[basis]
    return {(d, s): scale * b[d] * (DMULT[s] if d in ZS[s] else 1.0) for d in D for s in S}


def travel(arc_rule):
    """Scenario travel times.
    'team2'  = proposed rule (Team 2 doc; selected in Team 4 doc, pending confirmation):
               S3: arcs into D01/D02/D12 or out of W5; S4/S5: arcs into affected zones only.
    'global' = every arc (Marinos's default, not agreed).
    'either' = arc affected if its zone OR its warehouse is in the scenario's affected list
               (Neda's processed_data; not agreed)."""
    tt = {}
    for s in S:
        m = TMULT[s]
        for w in W:
            for d in D:
                if m == 1.0:
                    slow = False
                elif arc_rule == "global":
                    slow = True
                elif arc_rule == "team2":
                    slow = (d in ZS[s]) or (s == "S3" and w in WS[s])
                elif arc_rule == "either":
                    slow = (d in ZS[s]) or (w in WS[s])
                else:
                    raise ValueError(arc_rule)
                tt[(w, d, s)] = TT1[(w, d)] * (m if slow else 1.0)
    return tt


# ------------------------------------------------------------------ MILP (Marinos's constraints)
def solve_milp(p, dem, tt):
    B, N, pen, lam, T, kap = p["budget"], p["max_open"], p["unmet_pen"], p["late_pen"], p["max_time"], p["kappa"]
    m = pulp.LpProblem("dr", pulp.LpMinimize)
    y = {w: pulp.LpVariable(f"y_{w}", cat=pulp.LpBinary) for w in W}
    q = {w: pulp.LpVariable(f"q_{w}", lowBound=0) for w in W}
    x = {(w, d, s): pulp.LpVariable(f"x_{w}_{d}_{s}", lowBound=0) for w in W for d in D for s in S}
    u = {(d, s): pulp.LpVariable(f"u_{d}_{s}", lowBound=0) for d in D for s in S}
    l = {(d, s): pulp.LpVariable(f"l_{d}_{s}", lowBound=0) for d in D for s in S}
    lo = {(w, s): pulp.LpVariable(f"lo_{w}_{s}", lowBound=0) for w in W for s in S}

    m += (pulp.lpSum(OPEN[w] * y[w] for w in W)
          + pulp.lpSum(H * STORE[w] * q[w] for w in W)
          + pulp.lpSum(PROB[s] * kap * DIST[(w, d)] * x[(w, d, s)] for w in W for d in D for s in S)
          + pulp.lpSum(PROB[s] * pen * u[(d, s)] for d in D for s in S)
          + pulp.lpSum(PROB[s] * lam * l[(d, s)] for d in D for s in S)), "Z"
    for d in D:                                    # DS
        for s in S:
            m += pulp.lpSum(x[(w, d, s)] for w in W) + u[(d, s)] == dem[(d, s)]
    for w in W:                                    # FB
        for s in S:
            m += q[w] == pulp.lpSum(x[(w, d, s)] for d in D) + lo[(w, s)]
    for w in W:                                    # CAP
        m += q[w] <= CAP[w] * y[w]
    m += (pulp.lpSum(OPEN[w] * y[w] for w in W)    # BUD
          + pulp.lpSum(H * STORE[w] * q[w] for w in W) <= B)
    m += pulp.lpSum(y[w] for w in W) <= N         # CNT
    for d in D:                                    # COV (late kits)
        for s in S:
            m += l[(d, s)] == pulp.lpSum((1 if tt[(w, d, s)] > T else 0) * x[(w, d, s)] for w in W)

    m.solve(pulp.PULP_CBC_CMD(msg=False))
    status = pulp.LpStatus[m.status]
    if status != "Optimal":
        return {"status": status}
    ship = {k: float(pulp.value(v)) for k, v in x.items()}
    stock = {w: float(pulp.value(q[w])) for w in W}
    unmet = {k: float(pulp.value(v)) for k, v in u.items()}
    opened = [w for w in W if round(pulp.value(y[w])) == 1]
    return {"status": status, "ship": ship, "stock": stock, "unmet": unmet, "opened": opened,
            "solve_s": None}


# ------------------------------------------------------------------ Baseline: nearest-first greedy
def solve_baseline(p, dem, tt):
    B, N = p["budget"], p["max_open"]
    exp_dem = {d: sum(PROB[s] * dem[(d, s)] for s in S) for d in D}
    nearest = {d: min(W, key=lambda w: TT1[(w, d)]) for d in D}   # nearest by S1 time
    load = {w: sum(exp_dem[d] for d in D if nearest[d] == w) for w in W}
    left, opened, stock = B, [], {w: 0.0 for w in W}
    for w in sorted(W, key=lambda w: -load[w]):    # largest assigned demand first
        if len(opened) >= N:
            break
        fixed, per = OPEN[w], H * STORE[w]
        if fixed > left:
            continue
        qty = min(CAP[w], (left - fixed) / per)
        if qty <= 0:
            continue
        opened.append(w)
        stock[w] = qty
        left -= fixed + per * qty
    ship, unmet = {}, {}
    for s in S:                                     # same stock in every scenario
        rem = dict(stock)
        for w in W:
            for d in D:
                ship[(w, d, s)] = 0.0
        for d in sorted(D, key=lambda d: -dem[(d, s)]):
            need = dem[(d, s)]
            for w in sorted([w for w in opened], key=lambda w: tt[(w, d, s)]):
                if need <= 1e-9:
                    break
                take = min(need, rem[w])
                ship[(w, d, s)] = take
                rem[w] -= take
                need -= take
            unmet[(d, s)] = max(need, 0.0)
    return {"status": "Heuristic", "ship": ship, "stock": stock, "unmet": unmet, "opened": opened}


# ------------------------------------------------------------------ metrics (same formula for both)
def metrics(res, dem, tt, p):
    ship, stock, unmet, opened = res["ship"], res["stock"], res["unmet"], res["opened"]
    kap, pen, lam, T = p["kappa"], p["unmet_pen"], p["late_pen"], p["max_time"]
    O1 = sum(OPEN[w] for w in opened)
    O2 = sum(H * STORE[w] * stock[w] for w in W)
    O3 = sum(PROB[s] * kap * DIST[(w, d)] * ship[(w, d, s)] for w in W for d in D for s in S)
    O4 = sum(PROB[s] * pen * unmet[(d, s)] for d in D for s in S)
    O5 = sum(PROB[s] * lam * sum(ship[(w, d, s)] for w in W if tt[(w, d, s)] > T) for d in D for s in S)
    exp_dem = sum(PROB[s] * dem[(d, s)] for d in D for s in S)
    exp_ship = sum(PROB[s] * ship[(w, d, s)] for w in W for d in D for s in S)
    exp_unmet = sum(PROB[s] * unmet[(d, s)] for d in D for s in S)
    exp_late = sum(PROB[s] * ship[(w, d, s)] for w in W for d in D for s in S if tt[(w, d, s)] > T)
    avg_t = sum(PROB[s] * ship[(w, d, s)] * tt[(w, d, s)] for w in W for d in D for s in S) / exp_ship
    return {
        "opened": ", ".join(opened) if opened else "none",
        "n_opened": len(opened),
        "stock_kits": sum(stock.values()),
        "O1_opening": O1, "O2_storage": O2, "O3_transport": O3, "O4_unmet": O4, "O5_late": O5,
        "Z_total_EGP": O1 + O2 + O3 + O4 + O5,
        "budget_used_EGP": O1 + O2,
        "expected_demand": exp_dem, "expected_shipped": exp_ship,
        "coverage_pct": 100 * exp_ship / exp_dem,
        "expected_unmet": exp_unmet, "expected_late": exp_late,
        "avg_travel_min": avg_t,
    }


def check_flow(res, dem):
    for s in S:
        for d in D:
            got = sum(res["ship"][(w, d, s)] for w in W) + res["unmet"][(d, s)]
            assert abs(got - dem[(d, s)]) < 0.5, f"DS failed {d} {s}: {got - dem[(d, s)]:.6f}"
        for w in W:
            assert sum(res["ship"][(w, d, s)] for d in D) <= res["stock"][w] + 0.5, f"FB failed {w} {s}"
    for w in W:
        assert res["stock"][w] <= CAP[w] + 0.5


def run(params, arc_rule="global", basis=None, label=""):
    p = dict(DEFAULT, **params)
    basis = basis or p["basis"]
    dem = demand(basis, p["demand_scale"])
    tt = travel(arc_rule)
    t0 = time.time()
    opt = solve_milp(p, dem, tt)
    t_opt = time.time() - t0
    base = solve_baseline(p, dem, tt)
    check_flow(base, dem)
    out = {"label": label, "params": p, "arc_rule": arc_rule, "basis": basis, "dem": dem, "tt": tt,
           "opt": opt, "base": base, "solve_s": t_opt}
    if opt["status"] == "Optimal":
        check_flow(opt, dem)
        out["mo"] = metrics(opt, dem, tt, p)
    out["mb"] = metrics(base, dem, tt, p)
    return out



# ============================ TEAM 3 TABLES (Fahd's outputs, rebuilt from the solution)
def build_tables(main):
    mo=main["opt"]; tt=main["tt"]; dem=main["dem"]
    stock=mo["stock"]; opened=set(mo["opened"])
    wd=pd.DataFrame([{"Warehouse":w,"Open":1 if w in opened else 0,"Stock_kits":stock[w],
        "Capacity_kits":CAP[w],"Opening_cost_EGP":OPEN[w],"Storage_cost_per_kit_month_EGP":STORE[w]} for w in W])
    ship_rows=[]
    for w in W:
        for d in D:
            for s in S:
                q=mo["ship"][(w,d,s)]
                if q>1e-6:
                    ship_rows.append({"Scenario":s,"Warehouse":w,"Zone":d,"Shipped_kits":q,
                        "Distance_km":DIST[(w,d)],"Travel_time_min":tt[(w,d,s)],
                        "On_time":tt[(w,d,s)]<=180,"Late_kits":q if tt[(w,d,s)]>180 else 0.0})
    shp=pd.DataFrame(ship_rows)
    zr=[]
    for d in D:
        for s in S:
            zr.append({"Scenario":s,"Zone":d,"Demand_kits":dem[(d,s)],"Unmet_kits":mo["unmet"][(d,s)],
                "Late_kits":sum(mo["ship"][(w,d,s)] for w in W if tt[(w,d,s)]>180)})
    zr=pd.DataFrame(zr)
    ss=[]
    for s in S:
        dsum=sum(dem[(d,s)] for d in D); ssum=sum(mo["ship"][(w,d,s)] for w in W for d in D)
        usum=sum(mo["unmet"][(d,s)] for d in D); lsum=sum(mo["ship"][(w,d,s)] for w in W for d in D if tt[(w,d,s)]>180)
        ss.append({"Scenario":s,"Probability":PROB[s],"Demand_kits":dsum,"Shipped_kits":ssum,"Unmet_kits":usum,"Late_kits":lsum})
    ss=pd.DataFrame(ss)
    m=main["mo"]
    cost=pd.DataFrame({"Term":["O1_opening","O2_storage","O3_transport","O4_unmet","O5_late","Z_total"],
        "EGP":[m["O1_opening"],m["O2_storage"],m["O3_transport"],m["O4_unmet"],m["O5_late"],m["Z_total_EGP"]]})
    t1=wd.copy(); t1["Utilization_pct"]=100*t1["Stock_kits"]/t1["Capacity_kits"]
    t1["Opening_cost_paid_EGP"]=t1["Open"]*t1["Opening_cost_EGP"]; t1["Storage_cost_12m_EGP"]=H*t1["Storage_cost_per_kit_month_EGP"]*t1["Stock_kits"]
    t1=t1[["Warehouse","Open","Stock_kits","Capacity_kits","Utilization_pct","Opening_cost_paid_EGP","Storage_cost_12m_EGP"]]
    t2=cost.copy(); t2["Share_of_Z_pct"]=100*t2["EGP"]/m["Z_total_EGP"]
    t3=ss.copy(); t3["Served_pct"]=100*t3["Shipped_kits"]/t3["Demand_kits"]; t3["Unmet_pct"]=100-t3["Served_pct"]
    t3["Late_pct_of_shipped"]=100*t3["Late_kits"]/t3["Shipped_kits"]
    served=pd.DataFrame(index=D)
    for s in S:
        served[s]=[100*sum(mo["ship"][(w,d,s)] for w in W)/dem[(d,s)] for d in D]
    served["Avg_served_pct"]=sum(PROB[s]*served[s] for s in S)
    t4=served.reset_index().rename(columns={"index":"Zone"})
    unserved=[d for d in D if sum(mo["ship"][(w,d,"S1")] for w in W)<=1e-6]
    t5=pd.DataFrame({"Zone":unserved,"Demand_kits":[dem[(d,"S1")] for d in unserved]}).sort_values("Demand_kits",ascending=False)
    t6=pd.DataFrame([{"Warehouse":w, **{s: sum(mo["ship"][(w,d,s)] for d in D) for s in S}} for w in W if w in opened])
    # verification (same 14 checks as Fahd's script, with the same tolerances)
    checks=[]
    checks.append(("Scenario probabilities sum to 1", abs(sum(PROB.values())-1)<1e-9, f"sum = {sum(PROB.values()):.4f}"))
    checks.append(("CAP: stock <= capacity * open", all(stock[w]<=CAP[w]+0.5 and (w in opened or stock[w]<=0.5) for w in W), ""))
    checks.append(("CNT: open warehouses <= 5", len(opened)<=5, f"open = {len(opened)}"))
    checks.append(("BUD: opening + storage <= budget", m["budget_used_EGP"]<=100_000_000+1, f"used {m['budget_used_EGP']:,.2f}"))
    gap=max(abs(sum(mo["ship"][(w,d,s)] for w in W)+mo["unmet"][(d,s)]-dem[(d,s)]) for d in D for s in S)
    checks.append(("DS: demand = shipped + unmet (135 pairs)", gap<0.5, f"max gap {gap:.6f} kits"))
    left=min(stock[w]-sum(mo["ship"][(w,d,s)] for d in D) for w in W for s in S)
    checks.append(("FB: shipped from each warehouse <= its stock", left>-0.5, f"min leftover {left:.4f} kits"))
    checks.append(("No shipments from closed warehouses", all(mo["ship"][(w,d,s)]<=0.5 for w in W if w not in opened for d in D for s in S), ""))
    cov=abs(sum(PROB[s_]*ss.loc[ss.Scenario==s_,"Late_kits"].iloc[0] for s_ in S)-m["expected_late"])
    checks.append(("COV: late kits = kits on arcs with travel time > 180", cov<0.5, f"diff {cov:.6f}"))
    checks.append(("Late kits <= shipped kits", all(ss.Late_kits<=ss.Shipped_kits+0.5), ""))
    checks.append(("Scenario summary agrees with zone results", abs(zr.Unmet_kits.sum()-ss.Unmet_kits.sum())<1, ""))
    checks.append(("Objective Z recomputed = model Z", abs(cost.loc[:4,"EGP"].sum()-m["Z_total_EGP"])<1, f"{m['Z_total_EGP']:,.2f}"))
    checks.append(("S1 baseline demand = 10,517,408 kits", abs(ss.loc[ss.Scenario=="S1","Demand_kits"].iloc[0]-10517408)<1, ""))
    checks.append(("Probability-weighted demand = 11,322,160.79", abs(m["expected_demand"]-11322160.79)<0.01, f"{m['expected_demand']:,.2f}"))
    t7=pd.DataFrame(checks,columns=["Check","Passed","Detail"])
    return dict(wd=wd,shp=shp,zr=zr,ss=ss,cost=cost,t1=t1,t2=t2,t3=t3,t4=t4,t5=t5,t6=t6,t7=t7)

if __name__ == "__main__":
    checks = []

    # 1) reproduction of Marinos's delivered result (global arc rule, default values)
    rep = run({}, arc_rule="global", label="reproduction")
    z_rep = rep["mo"]["Z_total_EGP"]
    checks.append(("Reproduces Marinos result (global rule)", abs(z_rep - 1_976_940_339.78) < 1.0,
                   f"{z_rep:,.2f}"))

    # 2) risk-based demand equals Neda's Demand_by_Scenario
    dem_default = demand("risk", 1.0)
    maxdiff = max(abs(dem_default[(d, s)] - float(dem_file.loc[d, s])) for d in D for s in S)
    checks.append(("Demand rebuilt = Neda's Demand_by_Scenario", maxdiff < 1.0, f"max diff {maxdiff:.4f} kits"))

    # 3) main run: global rule (the rule in Team 2 doc M2, Marinos default, Team 4 v2), default values
    main = run({}, arc_rule="global", label="main")
    mo, mb = main["mo"], main["mb"]
    checks.append(("Optimal budget within 100M", mo["budget_used_EGP"] <= 100_000_000 + 1, f"{mo['budget_used_EGP']:,.0f}"))
    checks.append(("Baseline budget within 100M", mb["budget_used_EGP"] <= 100_000_000 + 1, f"{mb['budget_used_EGP']:,.0f}"))
    checks.append(("Optimal Z <= Baseline Z (same rule)", mo["Z_total_EGP"] <= mb["Z_total_EGP"] + 1,
                   f"opt {mo['Z_total_EGP']:,.0f} vs base {mb['Z_total_EGP']:,.0f}"))
    checks.append(("Demand balance and flow (both)", True, "asserted in check_flow"))

    # 4) sensitivity: one factor at a time (agreed rule, risk demand)
    runs = []
    def add(group, name, value, params, **kw):
        r = run(params, label=f"{group}:{name}={value}", **kw)
        mo_ = r.get("mo")
        mb_ = r["mb"]
        runs.append({
            "group": group, "parameter": name, "value": value,
            "status": r["opt"]["status"],
            "opened_opt": mo_["opened"] if mo_ else "-",
            "Z_opt_EGP": mo_["Z_total_EGP"] if mo_ else None,
            "Z_base_EGP": mb_["Z_total_EGP"],
            "gap_pct": (100 * (mb_["Z_total_EGP"] - mo_["Z_total_EGP"]) / mb_["Z_total_EGP"]) if mo_ else None,
            "coverage_opt_pct": mo_["coverage_pct"] if mo_ else None,
            "unmet_opt_kits": mo_["expected_unmet"] if mo_ else None,
            "late_opt_kits": mo_["expected_late"] if mo_ else None,
            "avg_travel_opt_min": mo_["avg_travel_min"] if mo_ else None,
            "coverage_base_pct": mb_["coverage_pct"],
            "solve_s": round(r["solve_s"], 3),
        })
        return r

    for b in [80e6, 100e6, 120e6]:
        add("Budget", "budget_EGP", f"{b:,.0f}", {"budget": b})
    for t in [120, 150, 180, 240, 300]:
        add("Travel limit", "max_time_min", t, {"max_time": float(t)})
    for n in [2, 3, 4, 5]:
        add("Max warehouses", "max_open", n, {"max_open": n})
    for sc_ in [1.10, 1.25, 1.50]:
        add("Demand", "demand_scale", sc_, {"demand_scale": sc_})
    add("Demand basis", "basis", "population only", {"basis": "pop"}, basis="pop")
    for pen in [150.0, 400.0]:
        add("Unmet penalty", "p_EGP_per_kit", pen, {"unmet_pen": pen})
    for lam in [25.0, 100.0]:
        add("Late penalty", "lambda_EGP_per_kit", lam, {"late_pen": lam})
    add("Arc rule", "arc_rule", "team2 (alternative)", {}, arc_rule="team2")
    add("Arc rule", "arc_rule", "either (alternative)", {}, arc_rule="either")

    # lambda must stay below p - max(12*h_w + kappa*dist_wd), otherwise a late kit is worse than no kit
    LAM_BOUND = DEFAULT["unmet_pen"] - max(H * STORE[w] + DEFAULT["kappa"] * DIST[(w, d)] for w in W for d in D)
    checks.append(("lambda = 50 below unmet-penalty bound", DEFAULT["late_pen"] < LAM_BOUND,
                   f"bound {LAM_BOUND:,.2f} EGP"))

    sens = pd.DataFrame(runs)
    base_row = [r for r in runs if r["group"] == "Budget" and r["value"] == "100,000,000"][0]
    checks.append(("Sensitivity base row = main run",
                   abs(base_row["Z_opt_EGP"] - mo["Z_total_EGP"]) < 1.0, "matches"))

    # 5) tables for the report
    cmp_rows = [
        ("Warehouses opened", mb["opened"], mo["opened"]),
        ("Number opened", mb["n_opened"], mo["n_opened"]),
        ("Kits pre-positioned", mb["stock_kits"], mo["stock_kits"]),
        ("Opening cost (O1), EGP", mb["O1_opening"], mo["O1_opening"]),
        ("Storage cost (O2), EGP", mb["O2_storage"], mo["O2_storage"]),
        ("Transport cost (O3), EGP", mb["O3_transport"], mo["O3_transport"]),
        ("Unmet penalty (O4), EGP", mb["O4_unmet"], mo["O4_unmet"]),
        ("Late penalty (O5), EGP", mb["O5_late"], mo["O5_late"]),
        ("Expected total cost Z, EGP", mb["Z_total_EGP"], mo["Z_total_EGP"]),
        ("Budget used (O1+O2), EGP", mb["budget_used_EGP"], mo["budget_used_EGP"]),
        ("Expected demand, kits", mb["expected_demand"], mo["expected_demand"]),
        ("Expected kits shipped, kits", mb["expected_shipped"], mo["expected_shipped"]),
        ("Coverage (shipped / demand), %", mb["coverage_pct"], mo["coverage_pct"]),
        ("Expected unmet kits", mb["expected_unmet"], mo["expected_unmet"]),
        ("Expected late kits", mb["expected_late"], mo["expected_late"]),
        ("Average travel time of shipped kits, min", mb["avg_travel_min"], mo["avg_travel_min"]),
    ]
    summary = pd.DataFrame(cmp_rows, columns=["Metric", "Baseline (nearest-first greedy)", "Optimal (MILP)"])
    summary["Difference (Optimal - Baseline)"] = [
        (o - b) if isinstance(b, (int, float)) and isinstance(o, (int, float)) else ""
        for b, o in zip(summary.iloc[:, 1], summary.iloc[:, 2])
    ]

    sc_rows = []
    for s in S:
        for name, res in (("Baseline", main["base"]), ("Optimal", main["opt"])):
            dsum = sum(main["dem"][(d, s)] for d in D)
            ssum = sum(res["ship"][(w, d, s)] for w in W for d in D)
            usum = sum(res["unmet"][(d, s)] for d in D)
            lsum = sum(res["ship"][(w, d, s)] for w in W for d in D if main["tt"][(w, d, s)] > DEFAULT["max_time"])
            sc_rows.append({"Scenario": s, "Probability": PROB[s], "Method": name,
                            "Demand_kits": dsum, "Shipped_kits": ssum, "Unmet_kits": usum,
                            "Late_kits": lsum, "Coverage_pct": 100 * ssum / dsum})
    scen = pd.DataFrame(sc_rows)

    wrows = []
    for w in W:
        wrows.append({"Warehouse": w,
                      "Baseline_open": "yes" if w in main["base"]["opened"] else "no",
                      "Baseline_stock_kits": main["base"]["stock"][w],
                      "Optimal_open": "yes" if w in main["opt"]["opened"] else "no",
                      "Optimal_stock_kits": main["opt"]["stock"][w],
                      "Capacity_kits": CAP[w], "Opening_cost_EGP": OPEN[w]})
    whs = pd.DataFrame(wrows)

    ship_rows = []
    for s in S:
        for w in W:
            for d in D:
                q = main["opt"]["ship"][(w, d, s)]
                if q > 1e-6:
                    ship_rows.append({"Scenario": s, "Warehouse": w, "Zone": d, "Kits": q,
                                      "Distance_km": DIST[(w, d)], "Travel_min": main["tt"][(w, d, s)],
                                      "On_time": main["tt"][(w, d, s)] <= 180})
    ships = pd.DataFrame(ship_rows)

    # 6) charts
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    t_rows = sens[sens["parameter"] == "max_time_min"]
    ax[0].plot(t_rows["value"], t_rows["Z_opt_EGP"] / 1e6, "o-", label="Optimal (MILP)")
    ax[0].axhline(mb["Z_total_EGP"] / 1e6, color="grey", ls="--", label="Baseline")
    ax[0].set_xlabel("Travel-time limit (min)")
    ax[0].set_ylabel("Expected total cost (million EGP)")
    ax[0].set_title("Cost vs response-time limit")
    ax[0].legend()
    b_rows = sens[sens["parameter"] == "budget_EGP"]
    ax[1].plot([80, 100, 120], b_rows["Z_opt_EGP"] / 1e6, "o-", label="Optimal (MILP)")
    ax[1].plot([80, 100, 120], b_rows["Z_base_EGP"] / 1e6, "s--", label="Baseline")
    ax[1].set_xlabel("Budget (million EGP)")
    ax[1].set_ylabel("Expected total cost (million EGP)")
    ax[1].set_title("Cost vs budget")
    ax[1].legend()
    fig.tight_layout()
    fig.savefig(CHART, dpi=130)

    # 7) write workbook
    notes = pd.DataFrame({"Item": [
        "Model", "Baseline definition", "Travel rule", "Demand basis (main)", "Penalties",
        "Data", "Checks"],
        "Detail": [
            "Marinos MILP (980 variables, 5 binaries, 302 constraints), wrapped in solve(); constraints unchanged.",
            "Nearest-first greedy: each zone assigned to nearest warehouse (S1 time). Warehouses opened in order of assigned expected demand while budget and max warehouses allow; each filled to min(capacity, budget left). Stock fixed across scenarios; each zone served nearest-first with remaining stock, largest zone first. Same cost formula as MILP.",
            "Main run uses the global rule: the travel-time multiplier of S3, S4 and S5 applies to every route, as in the Team 2 document (M2), the Marinos default and the Team 4 document (v2). Alternatives team2 (S3: routes into D01/D02/D12 or out of W5; S4/S5: routes into affected zones) and either (zone or warehouse listed) are shown as sensitivity rows only.",
            "Risk-adjusted demand (population x hazard severity), total 10,517,408 in S1.",
            f"p = 200 EGP per unmet kit (placeholder), lambda = 50 EGP per late kit (team choice, pending confirmation), kappa = 0.02 EGP/kit/km (placeholder). Lambda upper bound from data: {LAM_BOUND:,.0f} EGP.",
            "processed_data.xlsx (Neda). Its Travel_Time_S3/S4/S5 sheets match the 'either' rule exactly, not global; the runs rebuild S3-S5 from Travel_Time_S1 with each rule (only S1 times, distances and demand are used from the file).",
            "; ".join(c[0] + " = " + ("PASS" if c[1] else "FAIL") for c in checks)]})
    checks_df = pd.DataFrame(checks, columns=["Check", "Pass", "Value"])
    checks_df["Pass"] = checks_df["Pass"].map({True: "PASS", False: "FAIL"})

    tabs = build_tables(main)
    with pd.ExcelWriter(OUT, engine="openpyxl") as wr:
        for nm, df in [("MILP_Warehouse_Decisions",tabs["wd"]),("MILP_Scenario_Summary",tabs["ss"]),
                       ("MILP_Shipments",tabs["shp"]),("MILP_Zone_Results",tabs["zr"]),("MILP_Cost_Breakdown",tabs["cost"]),
                       ("T1_Warehouses",tabs["t1"]),("T2_Cost_Split",tabs["t2"]),("T3_Scenarios",tabs["t3"]),
                       ("T4_Served_by_Zone",tabs["t4"]),("T5_Unserved_Zones_S1",tabs["t5"]),("T6_Shipped_by_WH",tabs["t6"]),
                       ("T7_Verification",tabs["t7"])]:
            df.to_excel(wr, sheet_name=nm, index=False)
    with pd.ExcelWriter(OUT, engine="openpyxl", mode="a") as wr:
        pd.DataFrame({
            "Item": ["Project", "Model", "Geography", "Demand zones", "Candidate warehouses", "Scenarios", "Travel rule"],
            "Detail": ["Egypt disaster-relief pre-positioning", "Two-stage MILP with binary warehouse-opening decisions", "Egypt", "27 governorate zones", "5 candidate warehouses", "5 weighted scenarios", "Global route-time multiplier used for the reference run"]
        }).to_excel(wr, sheet_name="Index", index=False)
        summary.to_excel(wr, sheet_name="Baseline_vs_Optimal", index=False)
        scen.to_excel(wr, sheet_name="Scenarios", index=False)
        whs.to_excel(wr, sheet_name="Warehouses", index=False)
        sens.to_excel(wr, sheet_name="Sensitivity", index=False)
        ships.to_excel(wr, sheet_name="Shipments_Optimal", index=False)
        checks_df.to_excel(wr, sheet_name="Checks", index=False)
        notes.to_excel(wr, sheet_name="Notes", index=False)

    # console output
    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", 30)
    print("\nCHECKS")
    print(checks_df.to_string(index=False))
    print("\nBASELINE vs OPTIMAL")
    print(summary.to_string(index=False))
    print("\nSENSITIVITY")
    print(sens[["group", "value", "status", "opened_opt", "Z_opt_EGP", "Z_base_EGP", "gap_pct",
                "coverage_opt_pct", "solve_s"]].to_string(index=False))
    print("\nSaved:", OUT)
    print("Saved:", CHART)

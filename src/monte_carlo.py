"""Team 4 Monte Carlo evaluation. Inputs are read from the repository data/ and results/ folders.
Corrected: global slow-route rule: global slow-route rule, second stage solved as an LP
(same objective as the MILP) for each of 1000 realisations. Stock fixed from the MILP."""
import time
from pathlib import Path
import numpy as np, pandas as pd, pulp
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

BASE=Path(__file__).resolve().parents[1]
OUT=BASE / "results"
OUT.mkdir(parents=True, exist_ok=True)
DATA=BASE/"data"/"processed_data.xlsx"      # Neda's data (S1 times, distances, demand, Scenarios)
RES=BASE/"results"/"Team3_Final_rebuilt.xlsx"        # Team 3 workbook: T1_Warehouses (stock from the MILP)
N_RUNS=1000; SEED=42; DEMAND_CV=0.10; TIME_CV=0.12
KAPPA=0.02; P_UNMET=200.0; LAM=50.0; TMAX=180.0; H=12.0

wh=pd.read_excel(DATA,"Warehouses"); scen=pd.read_excel(DATA,"Scenarios")
dem=pd.read_excel(DATA,"Demand_by_Scenario").set_index("zone_id")
dist=pd.read_excel(DATA,"Distance_km").set_index("ID")
t1=pd.read_excel(DATA,"Travel_Time_S1").set_index("ID")
W=wh["node_id"].astype(str).tolist(); D=dem.index.astype(str).tolist(); S=scen["scenario_id"].astype(str).tolist()
probs=scen["probability"].astype(float).values
TM={r.scenario_id:float(r.travel_time_multiplier) for r in scen.itertuples()}
DM={r.scenario_id:float(r.demand_multiplier) for r in scen.itertuples()}
t1m=t1.loc[W,D].values.astype(float); distm=dist.loc[W,D].values.astype(float)
# demand by scenario (Neda's file)
dem_s={s: dem[s].astype(float).values for s in S}
# stock from the MILP solution (Fahd's T1 table)
t1r=pd.read_excel(RES,"T1_Warehouses")
stock=dict(zip(t1r["Warehouse"],t1r["Stock_kits"].astype(float)))
stock_v=np.array([stock[w] for w in W])
OPEN=dict(zip(wh["node_id"],wh["opening_cost_EGP"].astype(float)))
STORE=dict(zip(wh["node_id"],wh["storage_cost_EGP_per_kit_per_month"].astype(float)))
O1=sum(OPEN[w] for w in W if stock[w]>0)
O2=H*sum(STORE[w]*stock[w] for w in W)

# global rule: every route multiplied in S3, S4, S5
def time_mat(s):
    m=TM[s]
    return t1m*m if m!=1.0 else t1m.copy()

def solve_second_stage(d_real, tt):
    prob=pulp.LpProblem("ss",pulp.LpMinimize)
    x={(i,j): pulp.LpVariable(f"x_{i}_{j}",lowBound=0) for i in range(len(W)) for j in range(len(D))}
    u={j: pulp.LpVariable(f"u_{j}",lowBound=0) for j in range(len(D))}
    prob+= pulp.lpSum(KAPPA*distm[i,j]*x[i,j] + (LAM*x[i,j] if tt[i,j]>TMAX else 0.0)
                      for i in range(len(W)) for j in range(len(D))) + pulp.lpSum(P_UNMET*u[j] for j in range(len(D)))
    for j in range(len(D)):
        prob+= pulp.lpSum(x[i,j] for i in range(len(W))) + u[j] == d_real[j]
    for i in range(len(W)):
        prob+= pulp.lpSum(x[i,j] for j in range(len(D))) <= stock_v[i]
    prob.solve(pulp.PULP_CBC_CMD(msg=False))
    xv=np.array([[x[i,j].value() or 0.0 for j in range(len(D))] for i in range(len(W))])
    uv=np.array([u[j].value() or 0.0 for j in range(len(D))])
    shipped=xv.sum(); late=sum(xv[i,j] for i in range(len(W)) for j in range(len(D)) if tt[i,j]>TMAX)
    transport=KAPPA*(distm*xv).sum()
    return dict(shipped=shipped, unmet=uv.sum(), late=late, O3=transport,
                O4=P_UNMET*uv.sum(), O5=LAM*late)

rng=np.random.default_rng(SEED)
recs=[]; t0=time.time()
TT={s:time_mat(s) for s in S}
for run in range(1,N_RUNS+1):
    s=S[rng.choice(len(S),p=probs)]
    dshock=np.clip(rng.normal(1.0,DEMAND_CV,size=len(D)),0.70,1.40)
    tshock=np.clip(rng.normal(1.0,TIME_CV,size=(len(W),len(D))),0.75,1.50)
    d_real=dem_s[s]*dshock
    tt=TT[s]*tshock
    r=solve_second_stage(d_real,tt)
    total_dem=d_real.sum()
    rec=dict(Run_ID=run,Scenario=s,Total_Demand_Kits=total_dem,Shipped_Kits=r["shipped"],
             Unmet_Kits=r["unmet"],Late_Kits=r["late"],
             O1_Opening_EGP=O1,O2_Storage_EGP=O2,O3_Transport_EGP=r["O3"],
             O4_Unmet_Penalty_EGP=r["O4"],O5_Late_Penalty_EGP=r["O5"])
    rec["Total_Cost_EGP"]=O1+O2+r["O3"]+r["O4"]+r["O5"]
    rec["Demand_Coverage_Pct"]=100*r["shipped"]/total_dem
    rec["OnTime_Delivery_Pct"]=100*(r["shipped"]-r["late"])/max(r["shipped"],1e-9)
    recs.append(rec)
print("runs done in %.1f s"%(time.time()-t0))
mc=pd.DataFrame(recs)
kpi_cols=["Total_Cost_EGP","O3_Transport_EGP","O4_Unmet_Penalty_EGP","O5_Late_Penalty_EGP","Total_Demand_Kits",
          "Shipped_Kits","Unmet_Kits","Late_Kits","Demand_Coverage_Pct","OnTime_Delivery_Pct"]
kpi=pd.DataFrame({"KPI":kpi_cols,"Mean":[mc[c].mean() for c in kpi_cols],"Median":[mc[c].median() for c in kpi_cols],
   "Std_Dev":[mc[c].std() for c in kpi_cols],"P05":[mc[c].quantile(.05) for c in kpi_cols],
   "P95":[mc[c].quantile(.95) for c in kpi_cols],"Min":[mc[c].min() for c in kpi_cols],"Max":[mc[c].max() for c in kpi_cols]})
sc=mc.groupby("Scenario").agg(Runs=("Run_ID","count"),Mean_Cost_EGP=("Total_Cost_EGP","mean"),
   Std_Cost_EGP=("Total_Cost_EGP","std"),Mean_Coverage_Pct=("Demand_Coverage_Pct","mean"),
   Mean_OnTime_Pct=("OnTime_Delivery_Pct","mean"),Mean_Late_Kits=("Late_Kits","mean")).reindex(S).reset_index()
sc.insert(1,"Empirical_Prob",sc["Runs"]/N_RUNS)
with pd.ExcelWriter(OUT/"Monte_Carlo_Results_Team4_global.xlsx",engine="openpyxl") as wr:
    kpi.to_excel(wr,sheet_name="KPI_Summary",index=False); sc.to_excel(wr,sheet_name="Scenario_Breakdown",index=False)
    mc.to_excel(wr,sheet_name="All_1000_Runs",index=False)
print(kpi.round(2).to_string(index=False)); print(sc.round(2).to_string(index=False))
# figures
plt.rcParams["axes.spines.top"]=False; plt.rcParams["axes.spines.right"]=False
fig,ax=plt.subplots(1,2,figsize=(13,4.8))
c=mc["Total_Cost_EGP"]/1e9; p05,med,p95=np.percentile(c,[5,50,95])
ax[0].hist(c,bins=32,color="#1E40AF",alpha=.85,edgecolor="white")
for v,lab,col,ls in [(med,f"Median {med:.2f} B",'#0F172A','-'),(p05,f"P5 {p05:.2f} B",'#15803D','--'),(p95,f"P95 {p95:.2f} B",'#B91C1C','--')]:
    ax[0].axvline(v,color=col,ls=ls,label=lab)
ax[0].set_title("Monte Carlo: total cost Z (global rule, LP dispatch)",fontweight="bold"); ax[0].set_xlabel("Billion EGP"); ax[0].legend()
cv=mc["Demand_Coverage_Pct"]
ax[1].hist(cv,bins=32,color="#0F766E",alpha=.85,edgecolor="white"); ax[1].set_title("Monte Carlo: demand coverage (%)",fontweight="bold"); ax[1].set_xlabel("Covered %")
plt.tight_layout(); plt.savefig(OUT/"Fig1_MC_global_cost_coverage.png",dpi=160); plt.close()
fig,ax=plt.subplots(1,2,figsize=(13,4.6))
ax[0].bar(sc["Scenario"],sc["Mean_Cost_EGP"]/1e9,yerr=sc["Std_Cost_EGP"]/1e9,capsize=4,color="#2563EB")
ax[0].set_title("Expected cost by scenario (±1 SD)",fontweight="bold"); ax[0].set_ylabel("Billion EGP")
ax[1].bar(sc["Scenario"],sc["Mean_OnTime_Pct"],color="#D97706"); ax[1].set_title("On-time share of shipped kits (%)",fontweight="bold"); ax[1].set_ylim(0,105)
plt.tight_layout(); plt.savefig(OUT/"Fig2_MC_global_scenarios.png",dpi=160); plt.close()
print("figures saved")

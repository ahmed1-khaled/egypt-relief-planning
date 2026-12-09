"""Validate the packaged model input workbook before optimization."""
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed_data.xlsx"

REQUIRED_SHEETS = {
    "Zones", "Warehouses", "Scenarios", "Demand_by_Scenario",
    "Distance_km", "Travel_Time_S1", "Parameters",
}


def validate() -> list[str]:
    if not DATA.exists():
        raise FileNotFoundError(f"Input workbook not found: {DATA}")

    workbook = pd.ExcelFile(DATA)
    missing = REQUIRED_SHEETS.difference(workbook.sheet_names)
    if missing:
        raise ValueError(f"Missing required sheets: {sorted(missing)}")

    zones = pd.read_excel(DATA, sheet_name="Zones")
    warehouses = pd.read_excel(DATA, sheet_name="Warehouses")
    scenarios = pd.read_excel(DATA, sheet_name="Scenarios")
    demand = pd.read_excel(DATA, sheet_name="Demand_by_Scenario")
    distance = pd.read_excel(DATA, sheet_name="Distance_km").set_index("ID")
    travel = pd.read_excel(DATA, sheet_name="Travel_Time_S1").set_index("ID")

    zone_ids = zones["zone_id"].astype(str).tolist()
    warehouse_ids = warehouses["node_id"].astype(str).tolist()
    scenario_ids = scenarios["scenario_id"].astype(str).tolist()

    if len(zone_ids) != 27 or len(set(zone_ids)) != 27:
        raise ValueError("Expected 27 unique governorate demand zones.")
    if len(warehouse_ids) != 5 or len(set(warehouse_ids)) != 5:
        raise ValueError("Expected five unique candidate warehouses.")
    if len(scenario_ids) != 5 or len(set(scenario_ids)) != 5:
        raise ValueError("Expected five unique scenarios.")

    probabilities = pd.to_numeric(scenarios["probability"], errors="raise")
    if (probabilities < 0).any() or abs(float(probabilities.sum()) - 1.0) > 1e-9:
        raise ValueError("Scenario probabilities must be non-negative and sum to 1.")

    demand_zone_ids = demand["zone_id"].astype(str).tolist()
    if set(demand_zone_ids) != set(zone_ids):
        raise ValueError("Demand table zone IDs do not match the Zones sheet.")
    for scenario in scenario_ids:
        if scenario not in demand.columns:
            raise ValueError(f"Demand table is missing scenario column {scenario}.")
        values = pd.to_numeric(demand[scenario], errors="raise")
        if values.isna().any() or (values < 0).any():
            raise ValueError(f"Invalid demand values in scenario {scenario}.")

    expected_shape = (len(warehouse_ids), len(zone_ids))
    if distance.loc[warehouse_ids, zone_ids].shape != expected_shape:
        raise ValueError("Distance matrix does not match warehouse and zone dimensions.")
    if travel.loc[warehouse_ids, zone_ids].shape != expected_shape:
        raise ValueError("Travel-time matrix does not match warehouse and zone dimensions.")

    for label, matrix in (("distance", distance), ("travel time", travel)):
        values = matrix.loc[warehouse_ids, zone_ids].apply(pd.to_numeric, errors="raise")
        if values.isna().any().any() or (values < 0).any().any():
            raise ValueError(f"{label.title()} matrix contains missing or negative values.")

    return [
        f"Input workbook: {DATA.name}",
        f"Demand zones: {len(zone_ids)}",
        f"Candidate warehouses: {len(warehouse_ids)}",
        f"Scenarios: {len(scenario_ids)} (probabilities sum to {probabilities.sum():.6f})",
        f"Distance / travel-time matrices: {expected_shape[0]} x {expected_shape[1]} (warehouse -> zone)",
        "All input checks passed.",
    ]


if __name__ == "__main__":
    try:
        for message in validate():
            print(message)
    except Exception as exc:
        print(f"Input validation failed: {exc}", file=sys.stderr)
        raise

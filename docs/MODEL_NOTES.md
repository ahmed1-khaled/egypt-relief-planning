# Model notes and reference conventions

## Reference configuration

| Parameter | Reference value |
|---|---:|
| Facility budget | EGP 100,000,000 |
| Storage horizon | 12 months |
| Maximum open warehouses | 5 |
| Maximum response time | 180 minutes (soft threshold) |
| Unmet-demand penalty | EGP 200 per kit |
| Late-delivery penalty | EGP 50 per kit |
| Transport rate | EGP 0.02 per kit-km |
| Demand basis | Risk-adjusted affected population |
| Travel-time rule | Global |

The late-delivery penalty is kept below the marginal unmet-demand penalty less the maximum storage and transport cost of a served kit. This prevents a late delivery from becoming more expensive than leaving the kit undelivered under the reference assumptions.

## Travel-time rule ambiguity in the source files

Different project files describe the scenario route multipliers differently. This matters most for the late-delivery count, not for the warehouse opening pattern.

- **Global (reference):** in scenarios with a travel-time multiplier, apply it to every warehouse-to-zone route.
- **Team2 (alternative):** S3 applies the multiplier to routes into D01, D02, or D12 and routes leaving W5; S4/S5 apply it only to routes into affected zones.
- **Either (alternative):** apply the multiplier when the route's warehouse or demand zone appears in the scenario's affected-node list.

The global reference run reproduces the saved objective at approximately EGP 1,976,940,339.78. The Team2 alternative yields approximately EGP 1,975,892,494. The objective difference is small (about 0.053%), but the S3 late-kit count differs substantially in the archived comparisons (about 100,759 vs 7,732 kits). This is why the README and outputs identify the travel-time convention explicitly.

The sensitivity_analysis.py script retains the alternative rules so a reviewer can see the impact rather than treating the convention as a hidden implementation detail.

## Baseline definition

The baseline is a deterministic nearest-first greedy heuristic, not another optimization model. It assigns zones to their nearest warehouse using S1 travel time, ranks warehouses by the demand assigned to them, opens warehouses under the same budget and maximum-open constraints, and dispatches stock nearest-first with larger-demand zones considered first.

The baseline and MILP use the same cost components and scenario weights. The comparison shows the value of optimizing pre-positioning decisions under the stated assumptions; it is not a comparison against a commercial emergency-response system.

## Monte Carlo interpretation

The Monte Carlo experiment uses 1,000 realizations and random seed 42. Demand shocks use a 10% coefficient of variation and travel-time shocks use 12%, with normal draws clipped to the documented ranges in the code. The MILP first-stage stock is held fixed. For each realization, a second-stage linear program reallocates stock to minimize transport, unmet-demand, and lateness costs.

The Monte Carlo workbook therefore reports conditional dispatch performance under uncertain demand and travel conditions. It does not re-optimize warehouse opening and stock levels for every draw, and it should not be interpreted as a forecast of real-world disaster outcomes.

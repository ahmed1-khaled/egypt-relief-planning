# Egypt Relief Planning

A scenario-based humanitarian logistics planning project for Egypt. The model uses a two-stage mixed-integer linear programming (MILP) formulation to select pre-disaster warehouse locations and inventory levels, then evaluate relief-kit allocation across five demand and disruption scenarios.

This repository brings together the mathematical model, prepared input data, validation scripts, sensitivity analysis, Monte Carlo evaluation, documented results, a project website, and a separate interactive presentation.

## Project at a glance

**[Visit the project website](https://ahmed1-khaled.github.io/egypt-relief-planning/)** · **[Open the full presentation](https://ahmed1-khaled.github.io/egypt-relief-planning/presentation.html)**

- Geography: 27 governorate-level demand zones in Egypt.
- Facilities: 5 candidate pre-positioning warehouses.
- Uncertainty: 5 scenarios with specified probabilities and demand / travel-time multipliers.
- Planning horizon: 12 months of storage planning; 72-hour emergency relief window.
- Model: 5 binary warehouse-opening variables and 975 continuous variables (980 total); 302 core constraints.
- Solver: PuLP with CBC.
- Relief unit: one simplified kit represents the three-day package for one affected person.

## Key results

The reference run uses the global travel-time multiplier rule and the default parameters documented in the input workbook.

| Metric | Greedy baseline | MILP |
|---|---:|---:|
| Warehouses opened | W1, W5, W2 | W2, W3, W4, W5 |
| Pre-positioned kits | 1,574,868 | 1,955,247 |
| Expected total cost | EGP 2.054B | EGP 1.977B |
| Expected demand coverage | 13.91% | 17.27% |

Under the reference assumptions, the MILP reduces expected total cost by approximately **EGP 76.96 million (3.75%)** compared with the nearest-first greedy baseline, while increasing expected demand coverage by about **3.36 percentage points**.

The EGP 100 million facility budget is binding in the reference solution. Low coverage is not a solver failure: the available facility capacity and budget are limited relative to estimated demand. The unmet-demand penalty is consequently the largest component of the objective.

The Monte Carlo experiment runs 1,000 realizations with a fixed first-stage stock plan and a second-stage LP dispatch model. Its mean simulated cost is approximately EGP 1.974B and mean demand coverage is approximately 17.48%. These are simulation statistics under the stated shock assumptions, not forecasts.

## Explore the project

- Project website: docs/index.html (published through GitHub Pages).
- Interactive 19-slide presentation: docs/presentation.html.
- Core MILP solution: results/MILP_Results_Marinos.xlsx.
- Constraint verification tables: results/Results_Tables_Fahd.xlsx.
- Consolidated baseline and sensitivity results: results/Team3_Final_rebuilt.xlsx.
- Monte Carlo results (1,000 runs): results/Monte_Carlo_Results_Team4_global.xlsx.
- Final course report: docs/reports/Group19_Final_Report.docx.
- Mathematical formulation: docs/model/Mathematical_Model.docx.
- Scenario analysis: docs/scenario-analysis/Team4_Scenario_Analysis.docx.

## Repository structure

    data/
      processed_data.xlsx
    src/
      milp_model.py
      verify_and_tables.py
      sensitivity_analysis.py
      monte_carlo.py
      validate_inputs.py
    results/
      Team3_Final_rebuilt.xlsx
      Monte_Carlo_Results_Team4_global.xlsx
      Monte_Carlo figures
    tests/
      test_data_integrity.py
    docs/
      index.html
      assets/
      MODEL_NOTES.md
      DATA_SOURCES.md
      reports/
      model/
      scenario-analysis/
    requirements.txt
    README.md

## Reproduce the results

Python 3.10 or newer is recommended.

### 1. Create an environment and install dependencies

Windows PowerShell:

~~~powershell
py -3.10 -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
~~~

macOS / Linux:

~~~bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
~~~

### 2. Validate the input workbook

~~~bash
python src/validate_inputs.py
~~~

### 3. Solve the reference MILP

~~~bash
python src/milp_model.py
~~~

This writes results/MILP_Results_Marinos.xlsx.

### 4. Verify the saved solution and build report tables

~~~bash
python src/verify_and_tables.py
~~~

This checks demand balance, stock flow, warehouse capacity, warehouse count, budget feasibility, scenario probabilities, and objective recomputation. It writes results/Results_Tables_Fahd.xlsx.

### 5. Run the baseline comparison and sensitivity analysis

~~~bash
python src/sensitivity_analysis.py
~~~

This creates results/Team3_Final_rebuilt.xlsx and a sensitivity chart. The analysis includes a nearest-first greedy baseline, budget variations, response-time limits, warehouse-count limits, demand scaling, demand-basis alternatives, penalty variations, and alternative travel-time rules.

### 6. Run the Monte Carlo experiment

~~~bash
python src/monte_carlo.py
~~~

This requires the consolidated workbook from Step 5. It keeps the MILP first-stage inventory plan fixed and solves the second-stage allocation LP for each simulation realization.

## Results visualizations

![Monte Carlo total cost and demand coverage](results/Fig1_MC_global_cost_coverage.png)

![Monte Carlo scenario comparison](results/Fig2_MC_global_scenarios.png)

![Budget and response-time sensitivity](results/tradeoff_chart_rebuilt.png)

## Model formulation

The first stage selects which warehouses to open and how much relief stock to pre-position. The second stage allocates available stock to governorate demand zones under each scenario.

The expected-cost objective includes warehouse opening, 12-month storage, scenario-weighted transportation, unmet-demand penalties, and late-delivery penalties.

The 302 core constraints comprise 135 demand-balance constraints, 25 warehouse flow-balance constraints, 5 capacity/opening links, one facility-budget constraint, one maximum-open-warehouse constraint, and 135 late-delivery accounting constraints.

## Assumptions and limitations

This is an academic decision-support model, not an operational emergency-management system.

- The 10% affected-population share, risk-adjusted demand weights, scenario probabilities and multipliers, warehouse capacities and costs, EGP 100 million facility budget, transport rate, and penalty values are team assumptions or planning parameters. They are not official budget allocations, vendor quotations, or empirically estimated disaster probabilities.
- Population estimates are based on the cited 2023 governorate data used by the project. They should be refreshed against the latest official release before operational use.
- Road distances and travel times are derived from OpenStreetMap / OSRM routing. Base times are free-flow estimates and do not include live congestion, damaged roads, or incident-specific closures.
- The relief package is a simplified three-day kit assumption. The water quantity models a drinking-water minimum and does not represent total water requirements for all uses.
- The model excludes procurement of relief items, vehicle-routing constraints, fleet availability, resupply, warehouse transfers, and demand beyond the 72-hour response window.
- Kit quantities are continuous; real operations would require integer packing and handling decisions.

See docs/MODEL_NOTES.md and docs/DATA_SOURCES.md for parameter conventions and source limitations.

## Reproducibility note: travel-time rule

The archived project materials contain more than one interpretation of which routes are affected by scenario travel-time multipliers. The published reference results use the **global** rule: the scenario multiplier is applied to every warehouse-to-zone route in that scenario. Alternative Team2 and Either rules are retained in the sensitivity analysis. Do not mix outputs generated under different rules; see docs/MODEL_NOTES.md.

## Attribution and reuse

This repository consolidates work developed by Group 19 for an Operations Research course project. Source material and team contributions are preserved in the accompanying report and supporting documents. No open-source reuse license has been assigned; please obtain permission from the project contributors before reusing their work.

## Related work

The repository follows common research-software practices: a clear model description, separated input data and outputs, reproducible commands, validation checks, sensitivity analysis, and an explicit assumptions section. Related humanitarian-logistics research examples are listed in docs/DATA_SOURCES.md.
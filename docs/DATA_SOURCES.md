# Data sources and provenance

The following sources are documented in the project's data-preparation workbook and report. Access dates shown below are the dates recorded by the project team.

| Data element | Source | Use | Important limitation |
|---|---|---|---|
| Governorate population | [CAPMAS data via CityPopulation](https://www.citypopulation.de/en/egypt/admin/) | Population estimates used to construct demand | The prepared workbook records 2023-07-01 estimates; refresh against the latest official CAPMAS release before reuse |
| Hazard classes | [ThinkHazard — GFDRR / World Bank](https://thinkhazard.org/en/) | Qualitative governorate hazard ratings used in the risk-adjusted index | Qualitative classes are not event probabilities or return periods |
| Coordinates and road network | [OpenStreetMap](https://www.openstreetmap.org/) via Nominatim | Site geocoding | Geocoded features should be checked before operational use |
| Road distance and time | [OSRM routing service](https://project-osrm.org/) | Warehouse-to-zone distance and free-flow travel-time matrices | Public routing does not model live congestion, road damage, or disaster disruptions |
| Relief standards | [Sphere Standards](https://spherestandards.org/) | Simplified three-day relief-kit assumptions | The model uses 3 L/person/day as a drinking-water minimum; total water-for-all-uses requirements can be materially higher |
| Future disaster calibration | [Humanitarian Data Exchange](https://data.humdata.org/) and [EM-DAT](https://www.emdat.be/) | Potential future calibration of scenario probabilities | These sources were proposed for future work; historical frequencies were not used to estimate this project's scenario probabilities |

## Team-defined assumptions

The following values are assumptions or planning choices, not verified empirical statistics:

- 10% of each governorate's population is treated as affected in baseline demand construction.
- Hazard classes are mapped to an equal-weight numerical index and used to redistribute demand.
- The five scenario probabilities and their demand / travel-time multipliers are specified by the project team.
- Warehouse opening costs, storage costs, capacities, the facility budget, transport rate, late penalty, and unmet-demand penalty are planning assumptions.
- The three-day relief package is simplified to one kit per affected person.

A related academic case-study collection is the [Humanitarian Logistics case studies portal](https://www.mat.ucm.es/humlog/case-studies/). It documents disaster preparedness and last-mile relief-distribution research datasets, scenarios, transport networks, warehouse characteristics, and cost / capacity parameters. The portal cites Ferrer et al. (2018), *Multi-criteria optimization for last mile distribution of disaster relief aid: Test cases and applications*, European Journal of Operational Research, 269(2), 501–515, DOI: 10.1016/j.ejor.2018.02.043.

A related two-stage facility-location / disaster-relief example is the public repository [Two-stage-DRO-FLP-with-drone](https://github.com/gaopan812/Two-stage-DRO-FLP-with-drone), which publishes its data and solution files alongside the paper reference. It is a research reference, not a source of data or code for this project.

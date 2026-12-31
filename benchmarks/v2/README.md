# AgriBench v2 for the submission build

The full suite covers all 15 browser fields in 18 tasks. Rover V5 has separate missions at 10, 30, 60 and 100 stops. See [suite.yaml](suite.yaml) for the deadlines and [worlds](worlds) for the resolved inputs. The original [v1](../v1) suite remains the default so earlier results stay reproducible.

## Reproduce a run

From the project root in PowerShell, set one numerical thread per worker. The keys below reproduce the 31 December 2026 sets. Use a different key for a new independent evaluation.

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
uv run --frozen agrisim suite --suite benchmarks/v2 --tier quick --workers 4 --fresh-key idt-release-20261231-v2 --fail-on hard
uv run --frozen agrisim suite --suite benchmarks/v2 --tier full --workers 4 --fresh-key idt-release-20261231-v2 --fail-on hard
```

For one targeted check add `--tasks v5_b60`. Results go to a new `runs/suite_*` folder. Open `report.md` for comparisons and `brief.md` for gaps. The machine-readable outputs are `rows.csv` and `report.json`. An unjudged recall is blank in the CSV. Undefined JSON values are null. The CI workflow selects quick for changes and full for nightly or manual runs.

| Tier | Tasks | Public seeds | Generated per task | Surveys |
|---|---:|---|---:|---:|
| Quick | 8 | 200–207 | 8 | 1,152 |
| Full | 18 | 200–215 | 16 | 5,184 |

Each field is shared by the submitted planner, six comparison strategies and two simulated oracles. The oracles use information unavailable on a physical rover. A repeated key replays the same fields. Do not add the quick tier to the sample size of a full run with the same key.

## How to interpret the results

- Map accuracy, probabilistic accuracy and dry-zone F1 retain the [v1 scoring rules](../README.md). The headline number is an interquartile mean over informative generated-field comparisons. Zero represents random probing and 100 represents the oracle. Scores are neither percentages of successful missions nor directly comparable across suites.
- At each deadline, reconstruct the map with readings available by then. Compare that map with the simulated moisture at the same time. A later reading cannot improve this score. Full mission time and plant contacts include the entire trip.
- Report the draft app verdict and on-time completion separately. The thresholds are zero contacts, RMSE at most 0.035 m³/m³ and at least 80% valid probes. When dry area exceeds 1%, require at least 30% dry recall and F1 at least 0.60. Count zero-detection cases explicitly. App verdicts on end-of-trip maps may differ from deadline verdicts.
- Calculate one irrigation zone per row from the estimated map. Score shortfall litres at three times the cost of excess litres. Compare with a fixed 5 mm everywhere on the same field. This simulated penalty depends on plot area. It cannot establish litres saved, yield or the correct irrigation depth.
- Wall times describe the machine and worker load. Exclude them from exact repeatability checks.

`--fail-on hard` blocks crashes, contacts, lock errors and significant public-field regressions. Research goals remain separately visible with `--fail-on sota` and `--fail-on saturation`. Keep the lock and reference under review. A new benchmark design needs a separate version. Do not regenerate the reference to clear a failure.

## Submission results on 31 December 2026

All 5,184 surveys completed without plant contacts. Planned survey scored **51.5** with a 95% interval of **44.3–59.1**. Of 54 task metrics, 46 contributed to the score. One beat every comparison strategy under the corrected test and one met the saturation target. The first full run established the v2 public reference. The subsequent quick run matched all 1,152 shared results except compute time. This establishes reproducibility, with no historical v2 trend yet.

Of the 288 generated missions for the planner, 287 finished on time and 57 met all draft targets on time. It missed all dry soil on 52 of the 255 missions with sufficient dry area to judge. Kolar met all targets on 0 of 16. The mean penalty at Kolar was 8,978 against 7,987 for uniform watering. V5 met the targets on 1, 4, 5 and 5 missions respectively out of 16 at the four budgets. Each budget uses its own generated fields, so these are descriptive comparisons.

## Earlier India development pilot

This is a development experiment. The frozen v1 suite, baselines, lock, and scoring protocol are unchanged. Run from the repository root on a Windows laptop.

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
uv run --frozen python benchmarks/v2/pilot.py --seeds 10 --budget 30 --out runs/v2/pilot.csv
```

Each of the five `configs/scenarios/india_*.yaml` profiles gets ten development seeds, two policies, and two map models. A contact stops the pilot. The output records all combinations, including maps with no dry predictions. The benchmark F1 function in `src/agrisim/metrics.py` assigns 0 when only one of the true and estimated dry sets is empty, and 1 when both are empty. Six of the first 200 missions had undefined precision. Scoring them as misses kept them in the comparison.

The planner sees the same initial field for a given seed and scenario. The simulated soil evolves during travel. Policy comparisons therefore include route duration, water input and end time. The KED option changes reconstruction and enables anisotropy. It does not retrain or replace the planner. CPU time includes survey and proposed plan computation on this laptop.

## Observed means on seeds 0–9

Each row has 50 missions. RMSE is in m³/m³. Loss is three times the missing litres plus excess litres against the simulated reference, summed over three segments per row. The uniform comparator applies the largest recommended depth everywhere, so each method has its own comparator. A lower value is preferable.

| Policy | Mapper | RMSE | Dry F1 | Valid of 30 | Weighted loss | Uniform loss |
|---|---|---:|---:|---:|---:|---:|
| Spatial coverage | Ordinary kriging | 0.04947 | 0.513 | 26.98 | 12,200 | 22,495 |
| Spatial coverage | KED | 0.05013 | 0.529 | 26.98 | 12,374 | 22,419 |
| Planned survey | Ordinary kriging | 0.04961 | 0.528 | 27.04 | 11,768 | 21,375 |
| Planned survey | KED | 0.04981 | 0.557 | 27.04 | 11,964 | 22,070 |

All 200 missions had zero simulated contacts. Segmented loss was lower than uniform in 195 and equal in five. Absolute loss depends on field size. These are descriptive means across heterogeneous profiles. They cannot establish real water savings, statistical superiority or yield gains. For the planned route, adding KED improved mean dry F1 but slightly increased mean map error and weighted loss. Keep ordinary kriging as the default while evaluating better covariates and independent field data.

The current v2 benchmark adds the fixed irrigation comparator. Held-out measured Indian grids, positioning errors and device timing on the intended hardware remain open. A yield model would also require crop and harvest observations. Do not use this pilot to tune on v1 holdouts.
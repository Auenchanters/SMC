# AgriRover performance audit · 31 December 2026

## Scope

The reference is the working IDT build on top of `803a52e`, including the five local India scenarios. The previous portable package matched the saved source snapshot for every runtime file. The local benchmark and packaging scripts use the existing Python environment and dependencies. No work was published.

The machine ran Windows 11, an Intel Core i5-13450HX with 16 GB of RAM, Python 3.13.9 and Chrome 159 with WebGL. The comparisons used one numerical library thread for each process. The desktop viewport was 1440 × 900 with medium quality. A 390 × 844 viewport exercised the phone layout. These timings describe this computer. They do not estimate performance on an embedded CPU, a shared server or an actual phone.

The local evidence folder `output/performance` contains an interactive report, the 173-row comparison file, before and after source snapshots, screenshots, timing logs, hardware checks and the quick regression. The ratio in the comparison is baseline divided by the final measurement. Inspect milliseconds, bytes, peak memory and frame rate in their own units. The raw browser keys ending in `_s` are converted to milliseconds in the comparison.

## Three rounds

| Round | Changes | Quality checks |
|---|---|---|
| Baseline | Captured the pre-audit source and saved every timed output before changing runtime code. Profiled the Kolar survey and the replay separately. | 245 tests. Browser found ambiguous stop and reading labels. |
| 1 | Batch weather updates by measurement time. Preserve the scalar two-layer model. Count new probe attempts once. Stop clustering at a fixed point. Reuse repeated math, avoid rebuilding the final map, and limit indexed history reads in SQL. | 248 tests. All 371 checks matched. The first compression setting used too much bandwidth. |
| 2 | Reuse exact repeats safely in the web worker. Retain the generated error curve. Cache replay compression, preload 3D assets and improve polling. Share human-readable field labels across screens and display valid readings over total stops. | 254 tests. All 371 checks matched. Repeat with changed rules preserved the first verdict. |
| 3 | Precompute straight-leg geometry, fill pose arrays directly, use simple pairs for short histories and query the store once per recording. Reuse scoring inputs only when the weather tick and full reading history match. Skip unchanged replay fits after ignored failures. Capture the grid, plot, path and scene bytes as they are generated to avoid reading them back immediately. | 258 tests. All 371 checks matched. Regression tests include direction reversal, zero-length paths, expiry of weather steps, cutoff times and replacement ties. |

A follow-up during round 3 alternating the original and candidate builds found that the cache reopened new files on every fresh job. This cost a median 110 ms on a small 10-stop demo. The revised web export captures the six largest files in memory as it writes them. The CLI keeps its normal disk path. A separate regression test compares streamed, captured and repeated outputs. The initial round 3 evidence is retained under `pass3` and the corrected measurements under `final`.

The [weather model](../src/agrisim/weather.py) applies only steps after each reading. Each lower layer keeps its own moisture and crack state. The [controller](../src/agrisim/control.py) keeps the original order of floating-point operations at stopping boundaries. [Scoring](../src/agrisim/suite.py) still uses the truth at the deadline. The [viewer](../src/agrisim/view3d.py) retains every time step it exported previously. No map resolution, frame, safety check or metric was removed.

## Reading the timing evidence

The interactive audit in the local output folder separates five packaged Kolar user journeys, the three fresh repetitions of each core workload, and a 173-row table of individual measurements. The CSV column called pass3 contains the corrected measurements. The evidence archive preserves the earlier candidate and the final build as separate folders.

The first screen, saved result and playable 3D view are different milestones. Use the wall time from the Start button to a ready replay when estimating live demo time. The packaged Console repeat includes the updated map image. The individual API job time excludes the viewer and all subsequent downloads. Never extrapolate a cache hit or an individual computation to a new end-to-end run.

The 10-stop moisture-seeking correction was checked two ways. First, each version ran nine independent seeds. Second, two packaged servers alternated the order of execution for ten matching seeds, including instrumentation of cache preparation. All 11 output files were compared per seed. The alternating trial showed near parity on small jobs. Both sets of timings are retained. The remaining bottleneck in this case is drawing the map.

## Interpretation

- **Fresh runs** include loading the field, generating the world, following the route, probing, estimating the map, generating the irrigation schedule and plot, exporting the scene and indexing the recording. Three observations per case give a median, with a separate first run. The [probe script](../scripts/performance_probe.py) reproduces the 19 saved runs. The complete audit also compared all 14 presets and 13 policies separately using development seeds. This samples the available combinations.
- **Repeated runs** exercise the web layer. The [one-entry cache](../src/agrisim/survey_cache.py) keys on the resolved configuration, policy, stop budget and seed. A different eligible job replaces the snapshot. External geometry, initial grids and covariate paths bypass it. A snapshot holds at most 16 MiB of generated files. A repeat writes new files, assigns a new ID and uses current rules. The cache excludes annotations, arbitrary folders and historical verdicts. Restarting clears it. Each repeat still uses disk space.
- **Transfer** uses a separate in-memory cache of two scenes, keyed by exact content. A scene above 8 MiB uses the normal file response. Level 6 compression trades some bandwidth for faster first retrieval. Browser playback also depends on GPU shader compilation and image decoding. A short sample of animation callbacks does not establish sustained GPU throughput.
- **Independent checks** compare the old and new packaged runtimes in the same offline environment. Each seed from 7 through 11 starts a fresh 30-stop Kolar survey, waits for the replay and repeats the survey from the Console. Timings include browser polling. Verification compares all 11 files between the two builds and between each first and repeated run. A separate nine-seed check covers small moisture-seeking surveys.
- **Cold start and memory** use one server launch per round. Filesystem and dependency caches can affect launch times. The server peak is the Windows process peak working set, excluding the browser and other workers. SQLite tests query one, 500 and all rows seven times over 19 measured surveys plus 5,000 synthetic entries. The full archive and integrity checks are separate from the web index.

## Verification and limitations

The v1 quick suite used four workers with fresh key `opt-2026-12-22`. Its 1,920 rows matched `runs/suite_20261230T122247Z/rows.csv` for every column except `compute_s`, keyed by task, split, seed and strategy. All clean-run and regression checks passed, with no crashes or plant contacts. The overall score remains 60 (95% interval 46–74.1). The candidate beats every baseline on 0 of 12 task metrics and reaches the saturation criterion on 0 of 12. Across the mixed strategies, median worker time moved from 304 to 292 ms. The reference run predates this audit, so treat that timing as context only.

The browser checks covered field selection, bounds, blank seed generation, tour, theme, playback, viewpoint, layers, Console history, empty results, keyboard selection, CSV and JSON downloads, changing rules, replaying old verdicts, repeated surveys and compact layouts. The API also rejected invalid requests and handled absent jobs and recordings. Each pass used an isolated local store. No real operator history was used for these checks.

Static analysis targeted Windows and Linux. Runtime checks used Windows. The licence gate, 29 configurations, model integrity, viewer sync, run-store integrity and all 45 V3 design checks passed. There was no physical rover test, remote model latency test, multi-user load test, new model training, independent field trial, public deployment or native Linux runtime run. Optional services and the legacy operator page were outside the interactive browser timing. No finite test run exhausts edge cases.

## Reproduce

Run from the project root with the frozen environment. Choose a new directory on every run. The first probe produces a reference for future changes. Use the archived baseline hashes for a comparison against the original build on this machine. Matching figure bytes can depend on library, operating system and font versions.

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
uv run --frozen python scripts/performance_probe.py --out output/performance/reference
uv run --frozen python scripts/performance_probe.py --out output/performance/candidate --compare output/performance/reference/hashes.json
uv run --frozen ruff check .
uv run --frozen ruff format --check .
uv run --frozen mypy
uv run --frozen mypy --platform linux --cache-dir .mypy_cache/linux
uv run --frozen pytest -q
uv run --frozen agrisim doctor
.\scripts\check_licenses.ps1
node hardware/rover-v3/audit.mjs
uv run --frozen agrisim suite --tier quick --workers 4 --fresh-key opt-2026-12-22 --fail-on hard --out output/performance/new-regression
```

Keep the v1 benchmark lock and thresholds fixed. Use development seeds when tuning. The job timings in the parallel benchmark include contention between workers. Use the single-process measurements and packaged browser trials to assess waiting time.

## Work still pending

1. **Application speed.** Profile the remaining PyKrige fits, Matplotlib layout and cold WebGL startup. Test concurrent plot and replay generation with a fixed memory limit. Keep a byte comparison and retest small cases, mobile networks and multiple simultaneous operators.
2. **Operator workflow.** Confirm the native phone layout and accessibility with operators. Test backup schedules, restore after interrupted work, offline distribution, calibration age, permissions and sync. Review translated notes and irrigation assumptions locally.
3. **Field accuracy.** Measure an actual plot with paired cores, probe force and emitter flow. Validate irregular field masks, irrigation areas, rendering, priors, imagery, soil layers, positioning drift and measured replay. Keep advice under human review.
4. **Benchmark and integration.** Close the remaining quick-tier quality gaps, lock a measured v2 protocol and verify hardware and valve interfaces. Disease, nutrient and pH diagnosis remain outside the validated product. See the [milestone and competitor audit](IDT_REVIEW.md) for phase-by-phase evidence and the earlier deployment status.

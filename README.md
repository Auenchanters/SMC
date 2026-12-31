<div align="center">

# agrisim

**Soil-moisture survey simulator, benchmark (`agribench`), AgriRover V3 and V5 3D replay, and per-zone irrigation planner for planted tomato fields.**

[![CI](https://github.com/Auenchanters/SMC/actions/workflows/ci.yml/badge.svg)](https://github.com/Auenchanters/SMC/actions/workflows/ci.yml)
[![agribench](https://github.com/Auenchanters/SMC/actions/workflows/benchmark.yml/badge.svg)](https://github.com/Auenchanters/SMC/actions/workflows/benchmark.yml)
[![Hugging Face Space](https://img.shields.io/badge/Hugging_Face-Live_Simulator-FFD21E?logo=huggingface&logoColor=black)](https://huggingface.co/spaces/Auenchanters/SMC)
[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Windows native](https://img.shields.io/badge/Windows-native,_no_WSL-0078D4?logo=windows&logoColor=white)](#quickstart)
[![tests](https://img.shields.io/badge/tests-258_passing-3FB950)](tests/)
[![Gymnasium](https://img.shields.io/badge/Gymnasium-1.3-0081A5)](https://gymnasium.farama.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[**Try the live Simulator on Hugging Face Spaces**](https://huggingface.co/spaces/Auenchanters/SMC) ·
[**Data sourcing & testing guide**](docs/DATA_SOURCING_AND_INGESTION.md) ·
[**Handover**](HANDOVER.md) ·
[**Explainer video**](docs/media/agrisim-explainer.mp4) ·
[**Live demo video**](docs/media/agrisim-demo.mp4)

<br>

[![AgriRover V5: a low four-wheel rover with a curved white cover, slanted vents and an emergency stop on top, on tilled soil](hardware/rover-v5/pictures/front.png)](hardware/rover-v5/README.md)

<sub><a href="hardware/rover-v5/README.md">AgriRover V5</a>, the newest rover design: <code>439 mm</code> tall, <code>33.5 kg</code>, probes <code>100 mm</code> deep. A Blender render of a design on paper; no rover has been built.</sub>

<br>

[![Live Simulator running on Hugging Face Spaces: AgriRover V3 probing between staked tomato rows with live telemetry, moisture map, and per-zone irrigation summary](docs/img/space-simulator.jpg)](https://huggingface.co/spaces/Auenchanters/SMC)

<sub>Live Simulator running at <a href="https://huggingface.co/spaces/Auenchanters/SMC">huggingface.co/spaces/Auenchanters/SMC</a>: AgriRover V3 running <code>planned_survey</code> between staked tomato rows, with live telemetry, kriging moisture map, verdict rules, and per-zone irrigation plan (<code>6/15 zones · 2170.8 L</code>). Soil parameters are placeholders until calibrated.</sub>

</div>

---

## Overview

**IDT review · 31 December 2026.** [Performance audit and reproduction](docs/PERFORMANCE_AUDIT.md) · [Milestone audit and competitors](docs/IDT_REVIEW.md) · [Demo and panel questions](docs/IDT_DEMO.md) · [Operator commands](docs/IDT_OPERATIONS.md). Launch the local Simulator with `.\scripts\idt_demo.ps1`. Choose **Kolar tomato (simulated)**, **Planned survey**, 30 stops and seed 7. The five India scenarios are local additions. Their values need field validation.

`agrisim` is a pure-Python simulator of a planted row-crop tomato field (Layer A of the AgriRover project, MSRIT). A differential-drive rover drives only the lanes between plant rows, turns in the headlands without touching a canopy, stops to push a soil-moisture probe into the ground, and turns a few dozen noisy readings into:

1. a **full-field volumetric water content (VWC) map** plus calibrated **kriging uncertainty**;
2. a **per-zone drip irrigation plan** (`irrigation_plan.csv`) and **valve schedule** (`valve_schedule.json`);
3. a deterministic **rule-based mission verdict** and interactive **3D Three.js replay**.

> **Headline benchmark result (`agribench v1` full tier, commit `6690e33`, 15,232 surveys):** on fresh unseen fields across 8 tasks, our strategy `planned_survey` scores **75.2 / 100** `[95% CI 70.6, 80.7]` (0 = random probing, 100 = clairvoyant oracle), the highest overall score of all 12 real strategies, ahead of `spatial_coverage` (59.7), `fixed_spacing` (52.6), `moisturemapper_a2` (49.8), `dov` (47.8), `greedy_variance` (30.9), and `mi_greedy` (29.1). It wins dry-zone detection (F1) significantly over every baseline on **7 of 8 tasks** with **zero plant contacts in 15,232 surveys**. On map error (RMSE) it ties the best space-filling baseline, so `agribench` still honestly reports "below state of the art".

## Table of contents

- [Live web app and 3D simulation](#live-web-app-and-3d-simulation)
- [Architecture](#architecture)
- [Benchmark results](#benchmark-results)
- [Soil physics validated on real data](#soil-physics-validated-on-real-data)
- [Quickstart](#quickstart)
- [Production CLI tools](#production-cli-tools)
- [Data sourcing and real-world testing](#data-sourcing-and-real-world-testing)
- [AgriRover V5 engineering review](#agrirover-v5-engineering-review)
- [Hardware: AgriRover V3](#hardware-agrirover-v3)
- [How we compare and honest limits](#how-we-compare-and-honest-limits)
- [What a run produces](#what-a-run-produces)
- [Testing](#testing)
- [AI mission debrief (local Ollama extension)](#ai-mission-debrief-local-ollama-extension)
- [Project structure](#project-structure)
- [Handover and license](#handover-and-license)

---

## Live web app and 3D simulation

The two-page web application (`huggingface_space/app.py`, running on `gr.Server` with plain HTML, CSS and JS in `huggingface_space/web/`) runs live at **[huggingface.co/spaces/Auenchanters/SMC](https://huggingface.co/spaces/Auenchanters/SMC)** and locally on any laptop:

| | |
|:---:|:---:|
| ![Live Hugging Face Space Console showing run history, KPI strip, 2x2 moisture maps, verdict rules, and irrigation/valve exports](docs/img/space-console.jpg)<br>**Run Console (`/console` on Hugging Face Spaces).** Indexed WAL SQLite run history, 2x2 moisture maps, per-zone irrigation summary, CSV/JSON downloads, and configurable verdict rules (`configs/verdict_rules.yaml`). | ![AgriRover V3 close-up in the 3D replay driving between botanical tomato rows](docs/img/viewer3d.jpg)<br>**AgriRover V3 close-up (`Follow` view).** 57-part rover model (`hardware/rover-v3/model.mjs`), split solar canopies, 100 mm probe tower, wheel ruts, drip lines, and staked botanical tomato rows. |
| ![Whole-field overhead 3D view with kriging moisture map overlay and probe flags](docs/img/viewer3d-field.jpg)<br>**Whole-field map overlay (`Whole field` view).** Full `30 x 20 m` field with live kriging estimate, dry-zone threshold line, probe markers, route lines, and telemetry chart. | ![AgriRover V3 operating during a rain shower with wet glistening soil, puddles, and rain streaks](docs/img/viewer3d-rain.jpg)<br>**Weather and rainstorm (`rain_shower.yaml`).** Dynamic rain streaks, glistening wet wheel ruts, darkening soil, and speed/pause-coupled environmental effects. |

Run the web app locally (identical to the Hugging Face Space, zero external CDNs):

```powershell
uv run --with gradio==6.32.0 python huggingface_space/app.py
```

Open `http://127.0.0.1:7860` (Simulator) and `http://127.0.0.1:7860/console` (Console). Or launch any CLI survey directly in the standalone offline 3D viewer (three.js `0.186.1` bundled, MIT; gzip-served `scene.json`):

```powershell
uv run agrisim run --config configs/demo.yaml --seed 7 --policy planned_survey --view
```

Deploy local commits to the Hugging Face Space (stages `huggingface_space/`, `src/agrisim/`, `configs/`, and referenced `benchmarks/v1/worlds/`):

```powershell
uv run --with huggingface_hub python scripts/deploy_huggingface_space.py --dry-run
uv run --with huggingface_hub python scripts/deploy_huggingface_space.py
```

---

## Architecture

![agrisim architecture: real-data calibration, world setup, autonomous survey loop, sensing, mapping, and outputs](docs/img/architecture.svg)

Everything is driven by one validated YAML config ([configs/demo.yaml](configs/demo.yaml)) where uncalibrated parameters are marked `# PLACEHOLDER: calibrate`, or a fitted scenario from `agrisim calibrate`. Mark parameters as measured only after checking provenance. Scenarios in [configs/scenarios/](configs/scenarios/) inherit from a base file via `extends:` and override only what changes (for example `rover_v3.yaml`, `drip_irrigation.yaml`, `rain_shower.yaml`, `monsoon_shower.yaml`, `censored_hard_soil.yaml`, and `cookfarm_fit.yaml`).

Core design guarantees:
- **Truth isolation:** only `metrics.py` and the RL training reward in `env.py` can read hidden `SoilTruth`; every policy and mapper sees noisy `ProbeReading` samples only (verified by a truth-swap test).
- **Lane-only, plant-safe motion:** paths use lane and headland centrelines only, reversing in lanes instead of U-turning; every 0.05 s pose is checked against every nearby canopy via KD-tree.
- **Determinism:** every random draw flows from `SeedSequence(seed)` streams; the same config and seed always produce byte-identical `metrics.json`.

---

## Benchmark results

### Submission review, 31 December 2026

[AgriBench v2](benchmarks/v2/README.md) covers all 15 browser presets, including Rover V5. The full run completed 5,184 surveys with zero simulated plant contacts. Planned survey met all draft targets within the deadline in **57 of 288** generated missions. It missed all dry ground in 52 of 255 missions with enough dry area to judge. See the protocol for the fixed 5 mm irrigation comparison, uncertainty and reproducible commands.

The separate frozen v1 rerun completed 15,232 surveys, passed all 24 public regression checks and scored 76.2 (95% interval 71.3–81.9). The v2 score was 51.5 (44.3–59.1). The protocols differ. Neither run beat every baseline across all metrics. The original v1 leaderboard below is historical.

### Historical agribench v1 full-tier leaderboard

`agribench` (`agrisim suite`) evaluates 12 real probing strategies and 2 clairvoyant oracles across 8 frozen worlds under mission deadlines (`demo_b30`, `demo_b60`, `v2_b30`, `rain_b60`, `drying_b60`, `rough_b60`, `large_b60`, `harsh_b60`). Gates are decided on **fresh unseen fields** drawn from the commit hash (`benchmarks/v1/LOCK.json` locks the worlds). Protocol and rules: [benchmarks/README.md](benchmarks/README.md).

![agribench v1 full-tier leaderboard and per-task scores for planned_survey](docs/img/agribench_leaderboard.png)

| Strategy | Source | Latest full run (`6690e33`) | Three earlier full runs |
|---|---|---|---|
| **planned_survey (ours)** | this project | **75.2** `[70.6, 80.7]` | **78.5**, **75.8**, **73.9** |
| spatial_coverage | Walvoort et al., *Comput. Geosci.* 2010 | 59.7 | 58.2, 60.7, 58.0 |
| fixed_plus_recheck | this project | 54.4 | — |
| fixed_spacing | standard lawnmower baseline | 52.6 | 52.3, 53.8, 55.1 |
| moisturemapper_a2 | MoistureMapper, IEEE CASE 2025 | 49.8 | 47.7, 48.3, 45.3 |
| moisturemapper_a1 | MoistureMapper, IEEE CASE 2025 | 49.4 | 45.2, 44.7, 48.8 |
| dov | Roberts-Elliott et al., *Robotics* 2025 | 47.8 | not comparable (fixed 18 Oct) |
| greedy_variance | Pulido Fentanes et al., *JFR* 2020 | 30.9 | 30.3, 37.8, 32.1 |
| mi_greedy | Krause et al., *JMLR* 2008 | 29.1 | 22.8, 30.6, 25.8 |
| random | lower reference (floor = 0) | 0.0 | 0.0 |

<sub>Honest scope: these are our re-implementations inside `agrisim`, not the original authors' robots in their fields, and soil parameters are placeholders until calibrated. `planned_survey` beats every baseline significantly on dry-zone F1 in 7 of 8 tasks (paired one-sided Wilcoxon with Holm correction) while tying `spatial_coverage` on RMSE and CRPS.</sub>

### Strategy paths on the same field

![Same field, same 30-probe budget: trajectories and probe stops for planned_survey, spatial_coverage, fixed_spacing, moisturemapper_a2, greedy_variance, and hidden soil truth](docs/img/strategies.png)

### Survey replay and per-run diagnostic maps

![Animated planned_survey on seed 7: rover trajectory, live kriging map, and hidden truth](docs/img/survey.gif)

<sub>Real simulator output (`planned_survey`, seed 7, 60 probes, RMSE `0.0305`, R² `0.662`, `59/60` valid, `0` plant contacts). Higher-quality MP4: [docs/media/survey.mp4](docs/media/survey.mp4).</sub>

| | |
|:---:|:---:|
| ![Final frame of planned_survey on seed 7](docs/img/hero.png)<br>**Final frame (`hero.png`).** Route, adaptive dry-boundary clustering, reconstructed VWC map, and hidden truth. | ![2x2 diagnostic maps: truth, estimate, absolute error, and kriging variance](docs/img/maps.png)<br>**Run diagnostic figure (`maps.png`).** Fixed colour scales across truth, estimate, absolute error, and kriging variance. |

<details>
<summary><b>Full per-task agribench table, November scenario studies (drip, monsoon, censored), and earlier 50-field held-out evaluation</b></summary>

#### Per-task `planned_survey` scores (`6690e33`, 64 unseen fields / task; bold = beats all baselines)

| Task | Map error (RMSE) | Map + uncertainty (CRPS) | Dry-zone F1 | Probes by deadline | Mission |
|---|---|---|---|---|---|
| `demo_b30` | 54.7 `[44.5, 64.0]` | 102 `[84.4, 126]` | **72.8** `[50.5, 97.0]` | 30 / 30 | 16 min |
| `demo_b60` | 72.0 `[65.4, 79.0]` | 106 `[94.9, 120]` | **97.9** `[85.7, 114]` | 60 / 60 | 30 min |
| `v2_b30` | 46.0 `[34.2, 57.2]` | 111 `[80.9, 167]` | **68.6** `[51.6, 87.5]` | 30 / 30 | 26 min |
| `rain_b60` | 49.5 `[38.9, 60.7]` | 74.0 `[56.0, 99.1]` | **63.2** `[41.3, 86.2]` | 60 / 60 | 44 min |
| `drying_b60` | 62.9 `[55.5, 70.0]` | 95.1 `[83.1, 109]` | **96.0** `[82.2, 111]` | 60 / 60 | 30 min |
| `rough_b60` | 48.5 `[36.9, 59.0]` | 80.6 `[59.6, 106]` | **71.7** `[50.5, 96.5]` | 60 / 60 | 30 min |
| `large_b60` | 66.3 `[60.2, 72.8]` | 99.8 `[88.4, 115]` | **78.8** `[64.4, 93.6]` | 60 / 60 | 44 min |
| `harsh_b60` | 63.5 `[53.2, 73.6]` | 109 `[89.4, 135]` | 56.9 `[39.3, 79.3]` | 60 / 60 | 30 min |

Against global benchmarks, unbiased RMSE (`ubRMSE`) stays within the SMAP satellite mission target (`0.04 m³/m³`) on all 8 tasks and reaches the factory-calibrated probe class (`0.03`) on `demo_b60`, `rain_b60`, and `drying_b60`. Quick-tier checks (`agrisim suite --tier quick`) verify hard and regression gates on every commit, though 16-field draws swing ~10–20 points so only full-tier scores are quoted for rankings.

#### Drip irrigation, cloudburst, and censored hard-soil stress tests (12–13 Nov 2026)

- **Drip running during survey** (`configs/scenarios/drip_irrigation.yaml`, 30 fields, 60 probes): lane-centre probes miss water wetting the crop rows, raising `planned_survey` RMSE from `0.0263 ± 0.0015` (drip off) to `0.0355 ± 0.0011` (drip on) and dropping 95%-band coverage from `95–97%` to `89%`. `planned_survey` still holds the highest dry-zone F1 (`0.47` vs `0.41` for `spatial_coverage` and `0.33` for `fixed_spacing`).
- **Cloudburst on crusted sandy clay loam** (`configs/scenarios/monsoon_shower.yaml`, 60 mm/h for 15 min, 30 fields): waiting out the storm gives `planned_survey` the highest dry-zone recall (**18%** vs 3–6% for baselines) at `0.0277 ± 0.0014` RMSE.
- **Censored hard-soil readings** (`configs/scenarios/censored_hard_soil.yaml`, 50 fields, opt-in `mapping.censored`): treating failed insertions as truncated-normal samples ("drier than threshold") raises `planned_survey` dry-zone recall from **31% to 47%** and F1 from **0.37 to 0.45** (at lower precision, `0.56` to `0.48`).

#### Earlier held-out evaluation (seeds 100–149, budget 30, including MaskablePPO)

![Held-out 50-field evaluation comparing RMSE, distance driven, and dry-zone F1 with 95% confidence intervals](docs/img/results.png)

| Strategy | RMSE (VWC) | R² | Dry-zone F1 | Distance | Time | Plant contacts |
|---|---|---|---|---|---|---|
| `greedy_variance` | **0.0333 ± 0.0019** | **0.55** | **0.33** | 775 m | 33 min | 0 |
| `fixed_spacing` | 0.0338 ± 0.0018 | 0.54 | 0.24 | 466 m | 23 min | 0 |
| `random` | 0.0354 ± 0.0019 | 0.50 | 0.25 | 733 m | 33 min | 0 |
| `ppo` (MaskablePPO, 200k steps) | 0.0357 ± 0.0020 | 0.49 | 0.27 | 689 m | 31 min | 0 |
| `greedy_variance_per_cost` | 0.0364 ± 0.0023 | 0.46 | 0.28 | **149 m** | **11 min** | 0 |

</details>

---

## Soil physics validated on real data

Adding a `physical:` block under `weather:` replaces the simple bucket with published soil-water physics (`weather.water_balance`): Green-Ampt intake with runoff, Campbell gravity drainage, FAO-56 diurnal evapotranspiration with water-stress cutoff, row-aligned drip irrigation, lateral diffusion, and 11 USDA soil texture classes (Clapp & Hornberger 1978).

Checked on two years of real data from the Cook Agronomy Farm sensor network (fit on 2011, free-running forecast over the unseen 2012 growing season across 19 stations): the physical model achieved a median RMSE of **0.028 m³/m³** against **0.037** for the bucket, improving 12 of 19 stations (paired Wilcoxon `p = 0.005`). Method and limits (wheat on silt loam at 0.3 m depth, not tomato): [docs/CALIBRATION.md](docs/CALIBRATION.md).

| | |
|:---:|:---:|
| ![Measured vs forecast soil moisture at three Cook Agronomy Farm stations in 2012](docs/img/cookfarm_validation.png)<br>**Cook Agronomy Farm validation.** Physical model levels off as soil dries; the simple bucket keeps dropping linearly. | ![Two-day time-lapse of soil moisture under drip irrigation, rain, and diurnal drying](docs/img/soil_timelapse.png)<br>**Two-day soil physics time-lapse (`scripts/soil_timelapse.py`).** Wetting strips under drip rows vs drier lane centres where the rover probes. |

---

## Quickstart

Windows PowerShell 5.1 (Linux and macOS use the same `uv` commands; one command per line, no `&&`). Requires [uv](https://docs.astral.sh/uv/) and git; no WSL, Docker, or C compiler needed.

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
git clone https://github.com/Auenchanters/SMC.git
cd SMC
uv sync
git config core.hooksPath .githooks
uv run agrisim doctor
```

**1. Run a survey** (add `--view` for the offline 3D replay, `--scene` to write `scene.json` only, or `--rerun` for the Rerun live viewer):

```powershell
uv run agrisim run --config configs/demo.yaml --seed 7 --policy planned_survey --view
```

Other ready-made scenarios: `configs/scenarios/rover_v3.yaml`, `drip_irrigation.yaml`, `rain_shower.yaml`, `monsoon_shower.yaml`, `censored_hard_soil.yaml`, `cookfarm_fit.yaml`.

**2. Compare strategies on 50 fields** (~40 s on 4 workers):

```powershell
uv run agrisim bench --config configs/demo.yaml --seeds 0-49 --budget 30 --workers 4 --strategies planned_survey,spatial_coverage,fixed_spacing,greedy_variance
```

**3. Run `agribench`** (~4 min quick tier, ~40–50 min full tier on 8 workers):

```powershell
uv run agrisim suite --tier quick --workers 8
```

**4. Evaluate or train the Gymnasium MaskablePPO policy** (pretrained weights + SHA-256 sidecar ship in [models/ppo_v1/](models/ppo_v1/)):

```powershell
uv run agrisim eval --model models/ppo_v1/model.zip --config configs/demo.yaml --seeds 100-149 --budget 30 --workers 6
uv run agrisim train --config configs/demo.yaml --timesteps 200000 --seed 0 --n-envs 6 --out runs/ppo_v1
```

Ready-made demo scripts: [scripts/demo.ps1](scripts/demo.ps1) (Windows) and [scripts/demo.sh](scripts/demo.sh).

---

## Production CLI tools

Production Plan Phases 1, 2, 3, 6, and 7 ([docs/PRODUCTION_PLAN.md](docs/PRODUCTION_PLAN.md)) are built and tested inside `src/agrisim/`:

```powershell
# Phase 7: check configs, frozen agribench LOCK.json, PPO SHA-256, Rover V3 sync, SQLite store, and disk space
uv run agrisim doctor

# Phase 1: ingest real probe + paired lab CSVs -> calibration.json and a fitted scenario YAML
uv run agrisim calibrate --readings field_readings.csv --lab lab_pairs.csv --out runs/calibration

# Phase 6: compute per-zone irrigation_plan.csv, valve_schedule.json, and offline asymmetric water regret
uv run agrisim irrigate runs\<run_folder> --segments 2 --root-depth 0.15

# Phase 3: write a verified mission debrief offline (--backend none) or via Ollama / OpenAI-compatible API
uv run agrisim debrief runs\<run_folder> --backend none

# Phase 2: execute a mission through the CRC32 JSONL RoverTransport + SafetyGuard mock executor
uv run agrisim robot-run --config configs/scenarios/rover_v3.yaml --seed 7 --policy planned_survey
```

---

## Data sourcing and real-world testing

The simulation, calibration, irrigation, and web stack work end to end; the main remaining gap is real **Indian** farm data and an image-to-world compiler. The complete, self-contained R&D dossier for teammates and coding agents lives in **[docs/india_farm2sim_rd/00_MASTER_RD_BLUEPRINT.md](docs/india_farm2sim_rd/00_MASTER_RD_BLUEPRINT.md)** (quick overview in [docs/DATA_SOURCING_AND_INGESTION.md](docs/DATA_SOURCING_AND_INGESTION.md)):

- **Why AlphaEarth Foundations cannot supply farmland photos for `agrisim`:** AlphaEarth (`GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL`, `gs://alphaearth_foundations`) outputs annual 10 m x 10 m 64-D embeddings, not RGB overhead photos or sub-metre VWC. Our entire `30 x 20 m` plot is only 3 x 2 AlphaEarth pixels. It fits India-wide site similarity search and regional stratification, not sub-metre row-crop simulation.
- **India-only real-data pipeline (no US/Australian target worlds):**
  1. *India ground validation & regional moisture:* **EcoIrrigate** (Kolkata, CC-BY 4.0) for probe calibration, **ICON / COSMOS-India** (4 of 7 stations in Karnataka) for `water_balance()` validation, **Zenodo Pan-India Daily RZSM 0.05 deg** (CC-BY 4.0), **ISRO NISAR L4 100 m** (Dec 2026, Bhoonidhi) / **NASA NISAR L3 200 m**, and our **Gate S0.4** Karnataka tomato-plot campaign (`120–150` probes + `15–20` oven-dry cores) into `agrisim calibrate`.
  2. *Indian soil hydraulics & commercial-safe weather:* **ISRIC SoilGrids 250 m v2.0** COGs (`/vsicurl/`) transformed via **Indian Pedotransfer Functions** (Adhikary/Patil/Santra, with gravimetric-to-volumetric conversion) + **NASA POWER / Copernicus ERA5-Land** hourly rainfall and FAO-56 ET0.
  3. *Image-to-YAML/Python compiler (`farm2sim` / `agrisim digitize`):* converts **Resourcesat-2A LISS-IV (5.8 m)**, **PlanetScope E&R (3 m)**, **DeepMind ALU/AMED** field polygons, and hired DGCA-certified **`1–3 cm/px` UAV orthomosaics + DSM/thermal** into validated `worlds/<farm_id>/` bundles (`world.yaml`, `geometry.geojson`, `covariates.npz`), paired with pure-NumPy Regularized KED, 2-layer Vertisol hydrology, and a 10-crop x 5-soil India profile library (`templates/`).

---

## Hardware: AgriRover

### V5: the newest design

[![AgriRover V5 from the side](hardware/rover-v5/pictures/side.png)](hardware/rover-v5/README.md)

[hardware/rover-v5/](hardware/rover-v5/README.md) folds the tall probe lift into a closed body: `439 mm` tall instead of `672 mm` for V3, `33.5 kg`, with the same `100 mm` probe depth. Clash, weight, tipping, heat and lift checks run in CI. It is a design on paper, and [DESIGN.md](hardware/rover-v5/DESIGN.md) section 5 lists what to prove before building. The Simulator and the 3D replay still show V3.

### V3: the production-intent design the simulator uses
## AgriRover V5 engineering review

Select **Rover v5** in Simulator or use `configs/scenarios/rover_v5.yaml`. The V5 model has its own two-stage probe replay. A representative demonstration uses Planned survey, seed 37 and 60 stops. Compare it with 10 stops and seed 7 to see how a completed route can miss dry ground.

Run `uv run --frozen python hardware/rover-v5/validation/study.py` with Node available, then open `output/engineering/V5-lab.html` to compare plate bending, traction, fan loss and bumps. Read the [results and physical test plan](docs/ROVER_DURABILITY.md) and [current competitor and solver review](docs/ROVER_LANDSCAPE.md) before selecting parts. The simulated design still needs bench and field verification.

## Hardware: AgriRover V3

Production-intent mechanical, electrical, thermal, and hydraulic design lives in [hardware/rover-v3/](hardware/rover-v3/DESIGN.md) (superseding the `rover-v2` and `rover-v1` concepts). Its parametric `model.mjs` is the single source of truth: drawings, `CALCULATIONS.md`, `bom.csv`, 3-sheet blueprints, 45 automated checks, and the 3D replay's rover (`src/agrisim/viewer3d/rover-model.mjs`) are all generated and verified from it in CI.

- **Envelope and mass:** `640 x 392 x 672 mm`, `34.10 kg` (`configs/scenarios/rover_v3.yaml` fits `1.2 m` tomato lanes with `50 mm` safety margin).
- **Probe and cleaning:** open mid-bay `280 N` ballscrew tower (`100 mm` insertion depth, `23.9 s` average cycle), slotted-yoke rocker-differential chassis, and a side-sliding PU wiper cartridge with 5-bar pulsed air knife and 4-bar water wash.
- **Pre-manufacturing gates:** nothing is cut before passing Gates S0–S3 in [hardware/rover-v3/S0_BENCH_PROTOCOL.md](hardware/rover-v3/S0_BENCH_PROTOCOL.md) (soil-bin crust force & pull-out, native STEP CAD + FEA, 50 °C thermal soak & E-stop load break, and staked tomato canopy check).

---

## How we compare and honest limits

| Capability | `agrisim` | MoistureMapper (CASE 2025) | Pulido Fentanes (JFR 2020) | AgriOne (IROS 2024) | RAPID |
|---|:---:|:---:|:---:|:---:|:---:|
| Travel restricted to crop lanes & headlands | **Yes** | No | No | ? | Yes |
| Plant contact measured (hard gate = 0) | **Yes** | No | No | No | No |
| Scored against hidden truth + uncertainty calibration | **Yes** | Partly | Yes | No | n/a |
| Dynamic soil physics during mission (rain, ET, drip) | **Yes** | No | No | No | No |
| Deadline-aware & decision-focused dry-zone probing | **Yes** | No | No | No | Deadline only |
| Open deterministic benchmark on unseen fields | **Yes** | No | No | No | No |
| Physical robot or own tomato-field data | **No (Gate S0)** | Yes | Yes | Yes | Yes |

**Known weaknesses and open work** (full details in [research.md §6](research.md) and [docs/FUTURE_SCOPE.md](docs/FUTURE_SCOPE.md)):
- **No own tomato-field data yet (biggest gap):** every tomato soil and probe number is still a placeholder pending Gate S0.4 (`agrisim calibrate`).
- **Map error (RMSE/CRPS) ties space-filling baselines on static fields:** beating `spatial_coverage` on RMSE requires structural signal such as anisotropic/row-aware kriging or lateral probe reach toward the drip line.
- **Lane-centre probes miss drip water under the rows:** running drip during a survey raises RMSE from `0.026` to `0.036` and lowers 95%-band coverage to `89%`.
- **RL baseline underperforms heuristics:** `MaskablePPO` (200k steps, global CNN head) loses to `planned_survey` and `spatial_coverage`; a per-site convolutional/attention head is untested.
- **Hardware is not yet bench-validated:** Stage 0 indoor kit (`docs/pitch/prototype_kit_bom.csv`, `$266`) is bring-up only; AgriRover V3 (`$3,145` parts estimate) awaits Gates S0–S3.
- **Multi-farm auth and cloud sync (Production Plan Phase 5):** not started; the live Hugging Face Space runs single-workspace on ephemeral storage.

<details>
<summary><b>Why existing commercial and research products leave a gap (Oct 2026 survey)</b></summary>

Full literature and market survey with citations: [research.md](research.md) §3–§5.

- **Fixed in-ground probes** (CropX, Sentek, Soil Scout, Fasal): one point per zone; cannot locate a single clogged drip emitter across a field.
- **Handheld meters** (Stenon FarmLab): manual walking with no adaptive planning or calibrated map uncertainty.
- **Satellites and CRNS** (Planet SWC, SMAP, roving CRNS): 20 m to 1 km pixels or 130–240 m footprints, far coarser than 1.2 m tomato rows.
- **Under-canopy scouting robots** (TerraSentia, VineScout): no direct soil-moisture probe (indirect water proxies reach R² 0.42–0.57).
- **Hardware unit economics:** Mineral (Alphabet X) and Small Robot Company both wound down in 2024 on hardware cost, which is why `agrisim` proves mapping and irrigation value in simulation before cutting metal.

</details>

---

## What a run produces

Each `agrisim run` writes a unique Windows-safe folder `runs/<UTC timestamp>_seed<seed>/`:

| File | Contents |
|---|---|
| `config.yaml` | Exact resolved configuration used |
| `metrics.json` | RMSE, MAE, R², CRPS, dry precision/recall/F1, 95% calibration, distance, time, lane coverage, plant contacts |
| `truth.npy` / `estimate.npy` / `variance.npy` | Hidden truth, kriging mean, and kriging variance on the `0.5 m` output grid |
| `probes.csv` | Every stop: `t_s`, `x_m`, `y_m`, `value_vwc`, `valid`, `sensor_id` |
| `path.csv` | Rover pose `(t_s, x_m, y_m, theta_rad)` every `0.05 s` |
| `irrigation_plan.csv` | Per-row conservative irrigation volumes (L), deficits, confidence, and status |
| `valve_schedule.json` | Controller-agnostic drip valve schedule (`agrisim.valve_schedule.v1`, run minutes per lateral) |
| `maps.png` | 2x2 figure (truth, estimate, absolute error, kriging variance) on fixed colour scales |
| `scene.json` | 3D replay payload (with `--view` or `--scene`; reopen with `uv run agrisim view <folder>`) |
| `recording.rrd` | Rerun timeline recording (with `--rerun`; reopen with `uv run rerun <file>`) |

`bench` and `eval` write `results.csv` and `summary.md`; `suite` writes `report.md`, `report.json`, `rows.csv`, and an agent improvement brief `brief.md`.

---

## Testing

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run mypy --platform linux
uv run pytest -q
.\scripts\check_licenses.ps1
uv run agrisim doctor
```

All **258 tests** run offline. CI is configured on both `windows-latest` and `ubuntu-latest` alongside a hardware rebuild/audit job (`hardware/rover-v1..v3`) and the `agribench` quick tier. Coverage includes geometry and safety guards (0 plant contacts over 20 random fields), truth-swap leak detection, byte-identical determinism, physical soil water conservation, censored truncated-normal mapping, Phase 1 calibration fits, Phase 2 CRC32 transport & `SafetyGuard`, Phase 3 offline/cached debrief contradiction checks, Phase 6 irrigation & water regret, Phase 7 `doctor`, WAL SQLite `RunStore`, Hugging Face Space routes/security headers, PPO archive SHA-256 verification, and Rover V3 viewer sync.

Regenerate all matplotlib charts and `survey.gif`/`survey.mp4` from real runs:

```powershell
uv run python scripts/make_media.py --results runs/eval_20261013T182355Z/results.csv
```

---

## AI mission debrief (local Ollama extension)

In addition to `agrisim debrief --backend none` (which works offline inside `src/agrisim/`), `ai_agronomist/` provides a local Ollama/Streamlit extension (`qwen3.5:4b` on `http://localhost:11434/v1`) so nothing leaves the laptop. Nothing in `src/agrisim/` imports `ai_agronomist/`.

```powershell
uv run python ai_agronomist/run_mission.py --config configs/demo.yaml --budget 60 --strategy planned_survey --model smc-brain
uv run python ai_agronomist/write_debrief.py runs\<run_folder> --model qwen3.5:4b
uv run streamlit run ai_agronomist/control_centre_app.py
```

The verdict (`SUCCESS`, `PARTIAL`, `FAIL`) and every number are computed in Python from `metrics.json` and `configs/verdict_rules.yaml`; the model writes only narrative prose, which is checked for contradictions and rewritten once before flagging. Comparison of 1.5B, 4B, and 8B models: [docs/LLM_COMPARISON.md](docs/LLM_COMPARISON.md).

<details>
<summary><b>Optional: NVIDIA GPU note</b></summary>

The simulator, kriging mapper, and benchmark are CPU work; default PyTorch is the fully open CPU wheel. To test CUDA training on an RTX 3050 anyway:

```powershell
uv pip install --reinstall torch==2.14.1 --index-url https://download.pytorch.org/whl/cu126
uv run --no-sync python -c "import torch; print(torch.cuda.is_available())"
```

Use `uv run --no-sync` afterwards (plain `uv run` restores the CPU build) and note `agrisim train` currently pins `device="cpu"` in [src/agrisim/env.py](src/agrisim/env.py).

</details>

---

## Project structure

```text
src/agrisim/
  config.py       pydantic models + geometry validation, load(path)
  field.py        rows, plants, lanes, headlands, candidate probe sites
  soil.py         hidden truth: FFT Gaussian random field + drip stripes + anomalies
  weather.py      bucket & physical soil-water models (Green-Ampt, Campbell, FAO-56, drip)
  sensor.py       moisture probe: footprint mean, bias, noise, quantisation, hard-soil failures
  rover.py        differential-drive kinematics and footprint
  planning.py     boustrophedon planner and closed-form lane graph
  control.py      turn-in-place, pure pursuit, in-lane reverse
  safety.py       KD-tree footprint vs canopy contact check
  mapping.py      GlobalMean, IDW, OrdinaryKriging (fit-cached, optional censored readings)
  metrics.py      RMSE, MAE, R², CRPS, ubRMSE, dry F1, calibration, clairvoyant oracles
  verdict.py      rule-based verdict engine reading configs/verdict_rules.yaml
  store.py        run store: run folders + WAL SQLite index (runs.sqlite)
  calibrate.py    Phase 1: real probe/lab CSV ingest & calibration -> fitted scenario YAML
  irrigation.py   Phase 6: per-zone irrigation plan, valve_schedule.json, water regret
  robot.py        Phase 2: CRC32 JSONL transport, MockTransport, SafetyGuard, MissionExecutor
  advisor.py      Phase 3: offline `none` + SHA-256 cached debrief service & validator
  doctor.py       Phase 7: config, LOCK.json, PPO SHA-256, Rover V3 sync & SQLite checks
  policies.py     planned_survey, spatial_coverage, moisturemapper, dov, mi_greedy, recheck
  sim.py          run_survey() orchestrator
  env.py          Gymnasium environment, MaskablePPO training & SHA-256 zip verification
  bench.py        multi-seed parallel benchmark with 95% CIs
  suite.py        agribench: frozen tasks, fresh unseen fields, paired tests, gates, brief.md
  viz.py          Rerun logging
  view3d.py       gzip-served 3D replay server & scene.json builder
  viewer3d/       offline Three.js 0.186.1 viewer + AgriRover V3 model copy
  io.py           Windows-safe run folders, CSV/JSON/NPY/PNG writers
  cli.py          agrisim run | view | bench | suite | gate | train | eval | calibrate | irrigate | robot-run | debrief | doctor | version
huggingface_space/  live two-page Simulator & Console app (gr.Server + web/ HTML/CSS/JS)
configs/            demo.yaml, verdict_rules.yaml, and scenarios/*.yaml
benchmarks/         agribench protocol (README.md), solution.yaml, and frozen v1/ suite
hardware/rover-v5/  newest AgriRover design (model.mjs, clash, heat and lift checks, Blender model, pictures)
hardware/rover-v3/  production-intent AgriRover V3 (model.mjs, calc, bom.csv, drawings, blueprints, 45-check audit, S0_BENCH_PROTOCOL.md)
tests/              258 pytest tests across all modules
scripts/            make_media.py, deploy_huggingface_space.py, calibrate_cookfarm.py, soil_timelapse.py, demo_video/, check_licenses.ps1
ai_agronomist/      local Ollama/Streamlit debrief extension (independent of src/agrisim)
docs/               india_farm2sim_rd/ (India data catalog, farm2sim image-to-YAML/Python spec, 10-crop x 5-soil library, 2026 competitor moat, M13-M20 playbook & templates), DATA_SOURCING_AND_INGESTION.md, CALIBRATION.md, FUTURE_SCOPE.md, PRODUCTION_PLAN.md, LLM_COMPARISON.md, pitch/, img/, media/
design/             Direction-C UI spec (DESIGN.md) and mockups
models/ppo_v1/      trained MaskablePPO archive + SHA-256 sidecar + evaluation
examples/           saved historical mission packages & case studies
```

Key documents:
- [docs/india_farm2sim_rd/00_MASTER_RD_BLUEPRINT.md](docs/india_farm2sim_rd/00_MASTER_RD_BLUEPRINT.md): complete India-only real-data catalog, `farm2sim` (`agrisim digitize`) image-to-YAML/Python compiler spec, 10-crop x 5-soil library, 2026 competitive moat teardown, starter templates, and M13–M20 agent execution playbook.
- [docs/DATA_SOURCING_AND_INGESTION.md](docs/DATA_SOURCING_AND_INGESTION.md): quick-start overview of data sourcing and `agrisim calibrate`.
- [HANDOVER.md](HANDOVER.md): step-by-step verification checklist, expected numbers, and open items.
- [docs/PRODUCTION_PLAN.md](docs/PRODUCTION_PLAN.md) and [docs/FUTURE_SCOPE.md](docs/FUTURE_SCOPE.md): production build order and research roadmap.
- [docs/CALIBRATION.md](docs/CALIBRATION.md): physical soil model and Cook Agronomy Farm validation.
- [hardware/rover-v5/DESIGN.md](hardware/rover-v5/DESIGN.md): AgriRover V5, what changed and what to prove before building.
- [hardware/rover-v3/DESIGN.md](hardware/rover-v3/DESIGN.md) and [S0_BENCH_PROTOCOL.md](hardware/rover-v3/S0_BENCH_PROTOCOL.md): AgriRover V3 engineering and pre-fabrication gates.
- [context.md](context.md), [EXECPLAN.md](EXECPLAN.md), [research.md](research.md), and [CLAUDE.md](CLAUDE.md): verified context, decision log, literature survey, and repository rules.

---

## Handover and license

Taking over the repository? Start with [HANDOVER.md](HANDOVER.md) for setup and verification, and [docs/india_farm2sim_rd/00_MASTER_RD_BLUEPRINT.md](docs/india_farm2sim_rd/00_MASTER_RD_BLUEPRINT.md) for the complete India data-sourcing, `farm2sim` image-to-world compiler, and M13–M20 build dossier.

[MIT](LICENSE) © 2026 Auenchanters

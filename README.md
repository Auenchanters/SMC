<div align="center">

# 🌱 agrisim: soil-moisture survey simulator

**A rover drives the lanes of a tomato field without touching a plant, probes the soil, and maps where the field is too dry.**

[![CI](https://github.com/Auenchanters/SMC/actions/workflows/ci.yml/badge.svg)](https://github.com/Auenchanters/SMC/actions/workflows/ci.yml)
[![agribench](https://github.com/Auenchanters/SMC/actions/workflows/benchmark.yml/badge.svg)](https://github.com/Auenchanters/SMC/actions/workflows/benchmark.yml)
[![Hugging Face Space](https://img.shields.io/badge/Hugging_Face-Live_Demo-FFD21E?logo=huggingface&logoColor=black)](https://huggingface.co/spaces/Auenchanters/SMC)
[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Windows native](https://img.shields.io/badge/Windows-native,_no_WSL-0078D4?logo=windows&logoColor=white)](#quickstart)
[![tests](https://img.shields.io/badge/tests-207_passing-3FB950)](tests/)
[![Gymnasium](https://img.shields.io/badge/Gymnasium-1.3-0081A5)](https://gymnasium.farama.org/)
[![Rerun](https://img.shields.io/badge/Rerun-0.39-6E40C9)](https://rerun.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

agrisim is a pure-Python simulator of a planted tomato field. A small differential-drive rover follows the lanes between plant rows, stops to push a moisture probe into the soil, and turns a few dozen noisy readings into a **full-field moisture map, an uncertainty map, and a per-zone drip irrigation plan**. **agribench** pits our probing strategy against re-implemented published methods and a clairvoyant oracle on fresh fields nobody has seen. The same world is also a **Gymnasium environment** for training a rover to decide *where* to probe, and ships with a live two-page **Simulator & Console web app** on [Hugging Face Spaces](https://huggingface.co/spaces/Auenchanters/SMC).

> **On fresh fields nobody had seen, our strategy `planned_survey` scores 75.2 out of 100** (0 = random probing, 100 = a clairvoyant oracle). That is the highest overall score of the 12 real strategies, ahead of re-implementations of spatial-coverage sampling (Walvoort et al. 2010) at 59.7, MoistureMapper (CASE 2025) at 49.8, DOV (Roberts-Elliott et al. 2025) at 47.8 and greedy mutual information (Krause et al. 2008) at 29.1. Three earlier runs on other fresh fields gave 73.9, 75.8 and 78.5. It finds dry zones significantly better than every baseline on 7 of 8 tasks; on map error it ties the best simple design. There were **zero plant contacts in 15,232 benchmark surveys**. Our own benchmark still rates us "below state of the art", because we do not yet win every metric, and we say so.

![A full-coverage survey: the rover (red) drives every lane, each probe updates the map, the hidden truth is on the right](docs/img/survey.gif)

<sub>Real simulator output, seed 7. Higher-quality video: [docs/media/survey.mp4](docs/media/survey.mp4). Soil parameters are placeholders until calibrated.</sub>

**Two narrated videos:** [the explainer](docs/media/agrisim-explainer.mp4) covers the problem, the gaps in existing products, how agrisim works, the agribench results and what is left. [The live demo](docs/media/agrisim-demo.mp4) runs the CLI and drives the 3D replay by hand. Subtitles are in the files and beside them (`.srt`).

</div>

---

## Table of contents

- [Why this exists](#why-this-exists)
- [Problems with existing products](#problems-with-existing-products)
- [How we outpace them](#how-we-outpace-them)
- [Results](#results)
- [What is new here](#what-is-new-here)
- [Project scope](#project-scope)
- [Where we can improve](#where-we-can-improve)
- [Future scope](#future-scope)
- [How it works](#how-it-works)
- [Architecture](#architecture)
- [Web app and Hugging Face Space](#web-app-and-hugging-face-space)
- [3D replay](#3d-replay)
- [Screenshots](#screenshots)
- [Quickstart](#quickstart)
- [Production tools: calibration, irrigation, robot transport and diagnostics](#production-tools-calibration-irrigation-robot-transport-and-diagnostics)
- [Data sourcing and real-world testing](#data-sourcing-and-real-world-testing)
- [What a run produces](#what-a-run-produces)
- [Testing](#testing)
- [Regenerating the images and video](#regenerating-the-images-and-video)
- [AI mission debrief (local extension)](#ai-mission-debrief-local-extension)
- [Optional: NVIDIA GPU](#optional-nvidia-gpu)
- [Project structure](#project-structure)
- [Handover](#handover)
- [License](#license)

---

## Why this exists

Farmers usually water a whole field the same way, and dry patches show up only once the plants suffer. A soil-moisture survey fixes that, but a probe reads one spot at a time and each insertion takes 10 to 30 seconds. This project answers three questions in simulation, before any hardware is bought:

1. **Can a small rover cover a planted field without touching a single plant?** It may only drive the lanes between rows and turn in the headlands at the field edges.
2. **How few probes are enough to map the whole field, and how sure is the map?** Every map comes with its own uncertainty.
3. **Does choosing probe spots adaptively beat a plain evenly-spaced survey?** It is tested against published methods, on the same fields, with the same probe budget and the same deadline.

This is **Layer A** of the AgriRover project (MSRIT, first-year AI & DS team): pure Python, no ROS and no 3D engine, so it runs headless on any laptop. The idea of a scouting rover is not new (see [context.md §4](context.md)). Our value is doing these three things carefully and reporting the results honestly.

## Problems with existing products

We surveyed commercial products and published research robots on 16 and 17 October 2026. The full survey, with sources, is in [research.md](research.md) §3 to §5. No product we found maps soil moisture at sub-metre resolution by probing between the rows of a standing crop. Each existing approach leaves a gap:

| Approach | Examples | What it gives | The issue in a planted row crop |
|---|---|---|---|
| Fixed in-ground probes | CropX, Sentek, Soil Scout, Fasal | Moisture over time at a few fixed points | One point per zone. Several units in one field rarely agree, and one probe cannot represent a whole irrigation zone. |
| Handheld meters | Stenon FarmLab | A reading wherever a person walks | A person walks to every point, and there is no planning and no map uncertainty. An independent 2025 study found its chemical readings not ready for precision nutrient management. |
| Satellite | Planet Soil Water Content | 20 m to 1 km pixels | Far coarser than 1.2 m crop rows, and the top layer of soil only |
| Cosmic-ray neutron sensors | CRNS, also on a rover (Pulido Fentanes et al.) | One value over a 130 to 240 m radius | Cannot find a single clogged drip emitter |
| Tractor-pulled conductivity | Veris iScan | Swaths of electrical conductivity | A proxy that needs calibration, and a tractor cannot drive a standing row crop |
| Soil-coring robots | Rogo SmartCore | Cores for lab nutrient tests | Measures nutrients, not moisture. Lab turnaround, pre-planned grids, and a machine the size of a skid steer. |
| Under-canopy scouting robots | EarthSense TerraSentia, VineScout | Plant traits, canopy temperature | No soil moisture (TerraSentia). Water status is only estimated indirectly, with R² 0.42 to 0.57 (VineScout). |

Research robots that push a probe into the soil exist, but all are recent and each leaves a gap:

| Work | The gap |
|---|---|
| MoistureMapper (IEEE CASE 2025) | Plans in open space (straight-line distance). Its simulation headline is the map's own variance, not error against the truth. The field test was one 10 × 10 m grass plot. |
| AgriOne (IROS 2024 workshop) | Visits preset waypoints, and publishes no accuracy numbers |
| Langenscheidt et al. (J. Field Robotics) | 75.6% insertion success over 41 operations, with no mapping or planning |
| Pulido Fentanes et al. (J. Field Robotics 2020) | The robot drives freely. Constraints from soil beds and rows are listed as future work. |
| Nguyen et al. (ICRA 2025 workshop) | About 10 minutes per sample, but it does not address where to sample |

Benchmarks have the same gap. The 2024 survey of informative path planning (Popović et al., RAS 179) names the lack of shared simulators, metrics and benchmarks as a key open problem. The one agricultural benchmark we found, Waterberry Farms, lets robots move freely, with no lanes, no plants and no probe cost.

**Economics.** Hardware-heavy farm robots have failed on unit economics: Mineral (Alphabet X) shut down in July 2024, and Small Robot Company was wound up in February 2024. That is why this project proves the value in simulation first.

## How we outpace them

**On design**, compared with the closest published systems ([research.md §5.1](research.md)):

| | agrisim | MoistureMapper | Pulido Fentanes | AgriOne | RAPID (vineyards) | CAtNIPP |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| Travel restricted to the lanes between rows | **✅** | ❌ | ❌ | ? | ✅ | ❌ |
| Plant contact measured, and it must be zero | **✅** | ❌ | ❌ | ❌ | ❌ | ❌ |
| Map scored against the truth, not its own variance | **✅** | partly | ✅ | ❌ | n/a | ? |
| Map uncertainty checked for calibration | **✅** | ❌ | ? | ❌ | n/a | ? |
| Soil changes during the mission (rain, drying) | **✅** | ❌ | ❌ | ❌ | ❌ | ❌ |
| Plans to a mission deadline | **✅** | ❌ | ❌ | ❌ | ✅ | ✅ |
| Probes for the farmer's decision (too dry or not) | **✅** | ❌ | ❌ | ❌ | ❌ | ❌ |
| Open, deterministic benchmark with unseen fields | **✅** | ❌ | ❌ | ❌ | ❌ | code only |
| Real robot or real field data | ❌ | ✅ | ✅ | ✅ | ✅ | ❌ |

**On measured results.** Inside agribench we re-implemented the competitors' methods and ran them on the same fields, with the same probe, mapper, budget and deadline. Our entry has the highest overall score of all of them. That is a ranking by overall score; field-by-field significant wins over every baseline at once are rarer, as the next paragraph shows.

agribench scores run from 0 (random) to 100 (oracle). Each run used its own fresh fields. The latest run is the first with DOV set up as its paper describes (below):

| Strategy | Source | Latest run | Three earlier runs |
|---|---|---|---|
| **planned_survey (our entry)** | this project | **75.2** [95% CI 70.6, 80.7] | **78.5**, **75.8**, **73.9** |
| spatial_coverage | Walvoort, Brus and de Gruijter, Computers & Geosciences 2010 | 59.7 | 58.2, 60.7, 58.0 |
| fixed_spacing (lawnmower) | the standard baseline | 52.6 | 52.3, 53.8, 55.1 |
| moisturemapper_a2 | MoistureMapper, IEEE CASE 2025 | 49.8 | 47.7, 48.3, 45.3 |
| moisturemapper_a1 | MoistureMapper, IEEE CASE 2025 | 49.4 | 45.2, 44.7, 48.8 |
| dov | Roberts-Elliott, Das and Cielniak, Robotics 2025 | 47.8 | not comparable (set up wrongly then) |
| greedy_variance | Pulido Fentanes et al., JFR 2020 | 30.9 | 30.3, 37.8, 32.1 |
| mi_greedy | Krause, Singh and Guestrin, JMLR 2008 | 29.1 | 22.8, 30.6, 25.8 |

On the farmer's decision (dry-zone F1), our entry beats **every** baseline in 7 of 8 tasks in the latest run (8, 5 and 7 of 8 in the three earlier runs). These are statistically significant wins, field by field, with one-sided Wilcoxon tests and Holm correction. On map error (RMSE) and on map plus uncertainty (CRPS) it does not beat every baseline in any task: there it ties the best of them.

<sub>Honest scope of this claim: these are our re-implementations, run in our simulator, not the original authors' robots in their fields. Every world number is a placeholder until calibrated. DOV (Roberts-Elliott et al. 2025) is a multi-robot method run here by one rover: it bids on the 3 tasks that their 3-robot trials create each round, checked against their paper and code ([benchmarks/README.md §5](benchmarks/README.md)). Until 18 October 2026 our version bid on every site, so the rover crawled along one lane and scored −109 to −116; scores from those runs are not comparable.</sub>

**In plain terms:** on map error our entry is as good as the best simple design (spatial coverage), not better. It is better at finding the dry zones: on 7 of 8 tasks in the latest run, and on 5 to 8 in earlier ones. Unlike the simple designs, it plans to a deadline and waits out rain.

## Results

### agribench: the strict benchmark

agribench (`agrisim suite`) has 8 frozen tasks:
- the demo field at two budgets;
- rover v2's slow 29 s probe;
- a rain shower;
- an afternoon of drying;
- patchy soil;
- a bigger field;
- a harsh world, where dry soil makes probes fail or read low and positions are off by 0.3 m.

Each task has a deadline, so driving costs probes. Gates are decided on **fresh fields nobody has seen**, so nobody can tune to them: CI draws them from a hash of the commit, and a local run from a random key. Scores are compared field by field against the competition. The benchmark is designed to stay red until our entry is genuinely near the oracle. Protocol, rules and sources: [benchmarks/README.md](benchmarks/README.md).

Latest full run (18 October 2026, commit `6690e33`, fields drawn from that commit): 15,232 surveys, 0 crashes, 0 plant contacts, 53 minutes on 8 workers.

| Rank | Strategy | Score |
|---|---|---|
| ref. | oracle_rmse (knows the truth) | 97.9 |
| **1** | **planned_survey (our entry)** | **75.2** [95% CI 70.6, 80.7] |
| ref. | oracle_dry (knows the truth) | 68.4 |
| 2 | spatial_coverage | 59.7 |
| 3 | fixed_plus_recheck (ours) | 54.4 |
| 4 | fixed_spacing | 52.6 |
| 5 | moisturemapper_a2 | 49.8 |
| 6 | moisturemapper_a1 | 49.4 |
| 7 | dov | 47.8 |
| 8 | greedy_variance (our first entry) | 30.9 |
| 9 | mi_greedy | 29.1 |
| 10 | recheck (ours) | 28.9 |
| 11 | greedy_variance_per_cost (ours) | 18.8 |
| 12 | random | 0.0 |

Our entry per task (normalised score with 95% CI, 64 fresh fields per task). **Bold** means it beats every baseline:

| Task | Map error (RMSE) | Map + uncertainty (CRPS) | Dry-zone F1 | Probes by deadline | Mission |
|---|---|---|---|---|---|
| demo_b30 | 54.7 [44.5, 64.0] | 102 [84.4, 126] | **72.8** [50.5, 97.0] | 30 of 30 | 16 min |
| demo_b60 | 72.0 [65.4, 79.0] | 106 [94.9, 120] | **97.9** [85.7, 114] | 60 of 60 | 30 min |
| v2_b30 | 46.0 [34.2, 57.2] | 111 [80.9, 167] | **68.6** [51.6, 87.5] | 30 of 30 | 26 min |
| rain_b60 | 49.5 [38.9, 60.7] | 74.0 [56.0, 99.1] | **63.2** [41.3, 86.2] | 60 of 60 | 44 min |
| drying_b60 | 62.9 [55.5, 70.0] | 95.1 [83.1, 109] | **96.0** [82.2, 111] | 60 of 60 | 30 min |
| rough_b60 | 48.5 [36.9, 59.0] | 80.6 [59.6, 106] | **71.7** [50.5, 96.5] | 60 of 60 | 30 min |
| large_b60 | 66.3 [60.2, 72.8] | 99.8 [88.4, 115] | **78.8** [64.4, 93.6] | 60 of 60 | 44 min |
| harsh_b60 | 63.5 [53.2, 73.6] | 109 [89.4, 135] | 56.9 [39.3, 79.3] | 60 of 60 | 30 min |

What this says:
- **Dry zones: won on 7 of 8 tasks.** The last fifth of the budget, aimed at cells whose dry/not-dry call is in doubt, is what lifts dry-zone F1 above every baseline. The coverage route alone ties spatial coverage.
- **The harsh world comes and goes.** With positions logged 0.3 m off along the row, the planner used to decide which sites it had visited from the logged positions, so it went back to sites it had already probed. It now uses where the rover stood (commit `b78b3b0`). On the fixed public fields, harsh dry-zone F1 rose from 0.242 to 0.288, and map error did not change. That won harsh dry-zone F1 in the previous run; on this run's fresh fields it is not won, against DOV or against 10 other baselines.
- **DOV is now a real competitor, and it decides no gate on its own.** Set up as its paper describes, it scores 47.8, next to MoistureMapper. It maps well (CRPS 122 on `v2_b30`, above our 111) but drives about 1,200 m for 60 probes and ignores the deadline, so it takes only 43 to 54 of them in time. Wherever our entry does not beat DOV, it also does not beat some other baseline, so the gate count would be the same without it.
- **The overall result holds on new fields.** Four full runs on four different sets of fresh fields scored 73.9, 75.8, 78.5 and 75.2. Our entry had the highest overall score each time. Single per-task wins near the threshold come and go between runs, which is why the gates never reuse fields.
- **Map error ties the best simple design.** On RMSE and CRPS our entry beats no baseline significantly in any task. On soil that does not change, the evidence says this is close to the honest limit of the v1 fields (see [Where we can improve](#where-we-can-improve)).
- **Every probe is taken before the deadline on every task.** In the rain task the rover waits out the shower instead of probing soil the rain is about to change.
- **Against global accuracy levels**, the map's unbiased RMSE (ubRMSE) is within the SMAP satellite mission requirement (0.04) on all 8 tasks. RMSE reaches the factory-calibrated probe class (0.03) on `demo_b60`, `rain_b60` and `drying_b60`.

Every benchmark run also writes `brief.md`, a ready-made task for the next person or coding agent: what to fix first, how close each gate is, and the rules for testing a change. That closes an improvement loop ([benchmarks/README.md §7](benchmarks/README.md)). Run it:

```powershell
uv run agrisim suite --tier quick --workers 8
```

Latest quick run (13 November 2026, commit `9676d46`, after the soil-physics, mission-manager and censored-reading merges): the hard gate and the regression gate pass, and our entry's scores on the public fields are identical to those before the merges. Overall 72.7 [95% CI 59.1, 88.5] on 16 fresh fields per task, highest of the real strategies; status still below state of the art. The quick tier has too few fields for per-task wins to reach significance (0 of 12 here, 1 of 12 on the commit before). A third quick run after the audit fixes, on a third set of fresh fields, also passed both gates with identical public-field scores and gave 63.4 [53.3, 75.9] (the two before gave 70.9 and 72.7): the quick tier's overall score moves by about 10 points between sets of fields, so only the full tier's is worth quoting. No full run has been made since 18 October.

### Earlier results: held-out evaluation

These numbers come from `agrisim eval` (held-out fields, seeds 100 to 149, budget 30 probes, no deadline), measured before agribench existed. Transcripts are in [EXECPLAN.md, *Artifacts and Notes*](EXECPLAN.md#artifacts-and-notes).

![Held-out results: RMSE, distance driven, and dry-zone F1 per strategy with 95% intervals](docs/img/results.png)

| Strategy | Map error (RMSE, VWC) | R² | Dry-zone F1 | Distance | Mission time | Plant contacts |
|---|---|---|---|---|---|---|
| **greedy_variance** | **0.0333 ± 0.0019** | **0.55** | **0.33** | 775 m | 33 min | 0 |
| fixed_spacing (full coverage) | 0.0338 ± 0.0018 | 0.54 | 0.24 | 466 m | 23 min | 0 |
| random | 0.0354 ± 0.0019 | 0.50 | 0.25 | 733 m | 33 min | 0 |
| ppo (MaskablePPO, 200k steps) | 0.0357 ± 0.0020 | 0.49 | 0.27 | 689 m | 31 min | 0 |
| greedy_variance_per_cost | 0.0364 ± 0.0023 | 0.46 | 0.28 | **149 m** | **11 min** | 0 |

<sub>Mean ± 95% Student-t interval over 50 held-out fields. A single field-average value would score RMSE ≈ 0.052 with the same readings. Dry-zone F1 is undefined on fields where a map predicts no dry cell (8 to 17 fields per strategy); those are left out of its mean.</sub>

- **Safety holds.** No strategy ever touched a plant.
- **The map is honest about its uncertainty.** About 96% of cells fall inside the map's own 95% band (target 95%).
- **Variance-driven probing ties even spacing.** That is expected in theory: with fixed model settings, the map's uncertainty depends only on where readings were taken, not on what they read ([research.md §7.3](research.md)). It is why our entry probes for the dry/not-dry decision instead.
- **RL did not win.** The first learned policy behaves close to random. Likely causes are in the [ExecPlan](EXECPLAN.md#surprises--discoveries).

### Weather and going back to check

The soil can change during a mission: rain soaks in (more in some spots than others), and sun and plants dry it out. The probe also sometimes misreads, because of poor soil contact. Two strategies let the robot go back to a spot it doubts: `recheck` and `fixed_plus_recheck`. The robot knows how much it rained, from its rain gauge, but not how much soaked in at each spot.

Scenario `configs/scenarios/rain_shower.yaml` (a 10-minute downpour starting 10 minutes in, 1 misread in 20), 30 fields, budget 60:

| Strategy | Map error (RMSE) | Distance | Mission time |
|---|---|---|---|
| recheck | 0.0276 ± 0.0020 | 1501 m | 65 min |
| greedy_variance | 0.0280 ± 0.0016 | 1502 m | 66 min |
| fixed_plus_recheck | 0.0300 ± 0.0014 | 728 m | 37 min |
| fixed_spacing | 0.0308 ± 0.0012 | 466 m | 28 min |

Going back helps a little: 2 to 3% better, on 18 of the 30 fields. That is not conclusive.

```powershell
uv run agrisim run --config configs/scenarios/rain_shower.yaml --seed 7 --policy fixed_plus_recheck --view
```

### Soil physics, checked against real data (12 November 2026)

The soil can now follow real soil physics instead of the simple bucket: add a `physical:` section under `weather:`.
- **Intake:** dry soil takes water in faster, and a cloudburst on heavy or crusted soil partly runs off (Green-Ampt).
- **Drainage:** fast when soaked and almost nil below field capacity (Campbell).
- **Drying:** follows the sun through the day, slows as the soil dries and stops at the wilting point (FAO-56).
- **Drip irrigation:** wets a strip along each plant row, and the water spreads sideways.
- **Soil properties:** 11 texture classes from Clapp and Hornberger (1978).

On two years of data from the Cook Agronomy Farm sensor network, the physical model forecast an unseen season with a median error of 0.028 m³/m³, against 0.037 for the bucket. It was better at 12 of 19 stations (Wilcoxon p = 0.005). That farm is rain-fed wheat on silt loam, measured at 0.3 m: the test supports the model's form, not our tomato numbers. Method, results and limits: [docs/CALIBRATION.md](docs/CALIBRATION.md).

![Measured and forecast soil moisture at three stations](docs/img/cookfarm_validation.png)

The physics also exposed a weakness: the drip water lands along the rows, and the rover probes the lane centres.

#### Latest simulations (12 and 13 November 2026)

All from `agrisim bench`, with no deadline. These scenarios are not part of the frozen benchmark, and every soil number in them is still a placeholder. The drip and cloudburst tables use 30 fields (seeds 0 to 29) and budget 60; the hard-soil table uses 50 fields (seeds 0 to 49) and budget 60. The drip and hard-soil tables were re-run on 13 November after two fixes found by an audit: each drip row now gets exactly its emitters' water (before, a row got 0.27 to 1.87 times its share, depending on where it fell on the soil grid), and a censored reading no longer shifts the next one. Both fixes made the earlier numbers slightly less dramatic.

**Drip lines running during the survey** (`configs/scenarios/drip_irrigation.yaml`: 2 L/h emitters for 20 minutes, starting 5 minutes in), against the same fields with the drip off:

| Strategy | Map error (RMSE), drip off | Map error (RMSE), drip running | Dry-zone F1, drip running | Cells inside the map's 95% band, drip running | Mission time |
|---|---|---|---|---|---|
| planned_survey (our entry) | 0.0263 ± 0.0015 | 0.0355 ± 0.0011 | **0.47** | 89% | 33 min |
| spatial_coverage | 0.0264 ± 0.0014 | 0.0360 ± 0.0011 | 0.41 | 86% | 29 min |
| fixed_spacing | 0.0271 ± 0.0015 | 0.0368 ± 0.0010 | 0.33 | 87% | 28 min |
| fixed_plus_recheck | 0.0263 ± 0.0014 | 0.0346 ± 0.0010 | 0.40 | 89% | 37 min |
| greedy_variance | 0.0243 ± 0.0017 | 0.0308 ± 0.0013 | 0.41 | 91% | 66 min |

- **The drip raises every strategy's map error on all 30 fields.** For our entry it goes from 0.026 to 0.036 (35% worse). On the 12 fields of the team's first measurement (seeds 200 to 211) it goes from 0.026 to 0.035, on all 12; that measurement gave 0.037 before the drip-volume fix.
- **The map becomes overconfident.** With the drip off, 95 to 97% of cells fall inside the map's own 95% band; with it running, 86 to 91%. The rover's forecast of its old readings leaves irrigation out.
- **Dry-zone detection barely moves.** Our entry's F1 goes from 0.50 to 0.47 and is still the highest, though the intervals (± 0.07 to 0.09) overlap.
- `greedy_variance` has the lowest error but takes twice as long (66 minutes, 1,518 m). The frozen benchmark's deadlines would cut it short.

**A cloudburst on heavy soil** (`configs/scenarios/monsoon_shower.yaml`: 60 mm/h for 15 minutes on crusted sandy clay loam, 1 misread in 20):

| Strategy | Map error (RMSE) | Dry area found (recall) | Distance | Mission time |
|---|---|---|---|---|
| greedy_variance | 0.0273 ± 0.0016 | 6% | 1502 m | 65 min |
| planned_survey (our entry) | 0.0277 ± 0.0014 | **18%** | 1130 m | 52 min |
| spatial_coverage | 0.0288 ± 0.0014 | 4% | 468 m | 29 min |
| fixed_spacing | 0.0290 ± 0.0012 | 4% | 466 m | 28 min |
| fixed_plus_recheck | 0.0306 ± 0.0018 | 3% | 602 m | 33 min |

After the storm almost every strategy loses the dry zones. Our entry, which waits out the rain, finds the most (18%), and that is still low. Map error is close across the strategies.

**Failed probes read as "drier than the threshold"** (`configs/scenarios/censored_hard_soil.yaml`: the benchmark's harsh world with the new opt-in `mapping.censored`), against the same fields with failed probes ignored:

| Strategy | Dry area found (recall), ignored → censored | Dry-zone precision | Dry-zone F1 | Map error (RMSE) |
|---|---|---|---|---|
| planned_survey (our entry) | 31% → **47%** | 0.56 → 0.48 | 0.37 → 0.45 | 0.0358 → 0.0352 |
| moisture_seeker (new) | 31% → **46%** | 0.57 → 0.44 | 0.41 → 0.42 | 0.0361 → 0.0350 |
| spatial_coverage | 22% → **40%** | 0.36 → 0.41 | 0.28 → 0.37 | 0.0358 → 0.0345 |

- **The map finds much more of the dry area**, on 38 to 44 of the 50 fields for each strategy. In hard soil the driest spots are the ones the probe cannot enter, so the map used to have no readings there.
- **Precision falls for the two adaptive strategies** (0.56 to 0.48 for our entry): a censored sample also paints some soil on the wetter side of the threshold as dry.
- **Map error improves a little** (lower on 28 to 36 of 50 fields).
- **It does not change the ranking.** Every strategy shares the mapper and improves together, and `moisture_seeker` does not beat our entry on dry-zone F1 (0.42 ± 0.05 against 0.45 ± 0.05) while driving more than twice as far (1,389 m against 606 m) and taking 62 minutes against 34.

```powershell
uv run agrisim bench --config configs/scenarios/drip_irrigation.yaml --seeds 0-29 --budget 60 --workers 8
uv run agrisim bench --config configs/scenarios/monsoon_shower.yaml --seeds 0-29 --budget 60 --workers 8
uv run agrisim bench --config configs/scenarios/censored_hard_soil.yaml --seeds 0-49 --budget 60 --strategies planned_survey,moisture_seeker,spatial_coverage --workers 8
uv run agrisim run --config configs/scenarios/drip_irrigation.yaml --seed 7 --policy planned_survey --view
uv run python scripts/soil_timelapse.py --out runs/timelapse
```

The frozen benchmark still uses the bucket, and its results are unchanged.

## What is new here

**Built and tested:**

1. **Probing for the farmer's decision, not for the map's variance.** `planned_survey` spends its last probes where a reading most reduces the expected number of cells on the wrong side of the dry threshold. This expected misclassification reduction is computed in closed form with Gauss-Hermite quadrature. Unlike variance, it depends on the values read, so the probing is genuinely adaptive ([policies.py](src/agrisim/policies.py)).
2. **Plans that fit the deadline.** Coverage sites are chosen by k-means and routed with nearest neighbour plus 2-opt on the lane graph. The plan shrinks until driving plus probing fits the mission time.
3. **Waiting out the rain.** When rain is forecast before the deadline, the rover drives to its farthest planned site instead of probing soil the rain is about to change.
4. **Lane-only, plant-safe motion.** Paths use only lane and headland centrelines, the rover reverses instead of making a U-turn inside a lane, and every pose is checked against every nearby canopy. A plant contact fails the benchmark.
5. **A benchmark that is hard to game.**
   - Fresh fields come from a hash of the commit.
   - The worlds are frozen under a SHA-256 lock.
   - Statistics are paired, with Holm correction and interquartile-mean headlines.
   - A regression ratchet guards against slipping back.
   - A *truth-swap test* proves no strategy or mapper can see the hidden truth.
6. **An improvement loop.** Every benchmark run writes `brief.md`, the next agent's task. CI adds it to the job summary.
7. **Hardware designed from the physics.** Production-intent AgriRover V3 ([hardware/rover-v3/](hardware/rover-v3/DESIGN.md), superseding `rover-v2` and `rover-v1`):
   - A 34.1 kg desert-hardened chassis (`640 × 392 × 672 mm`) with an open mid-bay 280 N ballscrew probe tower (`100 mm` insertion depth) and slotted-yoke rocker-differential suspension.
   - An autonomous side-sliding PU wiper cartridge with pulsed air knife and 4-bar water wash, plus an automated 45-check audit (3D collisions, structural FoS, thermal, electrical fault coordination, hydraulics) rebuilt in CI, structured `bom.csv`, and pre-manufacturing S0–S3 bench gates ([S0_BENCH_PROTOCOL.md](hardware/rover-v3/S0_BENCH_PROTOCOL.md)).
8. **Reproducible on any laptop.**
   - Windows-native with no WSL, Docker or compiler.
   - The same config and seed give a byte-identical `metrics.json`.
   - Windows no longer throttles benchmark workers in the background.
9. **Soil physics checked on real data.** An opt-in physical soil-water model (intake, drainage, drying, drip irrigation) that forecast an unseen season at a real farm better than the simple bucket ([Soil physics](#soil-physics-checked-against-real-data-12-november-2026)).
10. **Production software pipeline (Phases 1, 2, 3, 6 and 7) and web app.**
    - Real-reading CSV ingest and probe/variogram/hard-soil calibration (`agrisim calibrate`, [calibrate.py](src/agrisim/calibrate.py)).
    - Per-zone conservative drip irrigation plans (`irrigation_plan.csv`), controller-agnostic valve schedules (`valve_schedule.json`), and asymmetric water regret (`agrisim irrigate`, [irrigation.py](src/agrisim/irrigation.py)), generated automatically on every run.
    - Framed CRC32 JSONL rover transport with `MockTransport`, `StreamTransport`, and geofence/E-stop/link-loss/30%-SoC `SafetyGuard` (`agrisim robot-run`, [robot.py](src/agrisim/robot.py)).
    - Offline deterministic and SHA-256 cached debrief service with a 5-rule contradiction validator (`agrisim debrief`, [advisor.py](src/agrisim/advisor.py)) backed by rule-based verdicts ([verdict.py](src/agrisim/verdict.py)) and a WAL SQLite run store ([store.py](src/agrisim/store.py)).
    - Repository and store integrity checks (`agrisim doctor`, [doctor.py](src/agrisim/doctor.py)).
    - A two-page Simulator & Console web app (`huggingface_space/`, live on [Hugging Face Spaces](https://huggingface.co/spaces/Auenchanters/SMC)).

**Innovations we can make next** (detail in [docs/FUTURE_SCOPE.md](docs/FUTURE_SCOPE.md) and [docs/DATA_SOURCING_AND_INGESTION.md](docs/DATA_SOURCING_AND_INGESTION.md)):

- **Real field data ingestion and replay.** Load dense public TDR moisture grids (Tarrawarra), fetch local soil-texture and weather priors (SoilGrids 250m, Open-Meteo), and run our Gate S0.4 local tomato-plot campaign into `agrisim calibrate`.
- **Zone-level adaptive probing and `agribench v2` water-regret gating.** Per-zone irrigation plans and asymmetric water regret are now computed on every run; next step is targeting zone irrigation regret directly in the planner and gating it in a new benchmark version.
- **Failed insertions as information: built as an opt-in, not yet in the benchmark.** A probe that fails in hard soil says "drier than X". `mapping.censored` now maps it that way and raises the dry area found from 31% to 47% on the harsh world ([latest simulations](#latest-simulations-12-and-13-november-2026)). It lowers precision, and using it in agribench needs a new benchmark version.
- **Side reach plus row-aware kriging.** Lane-centre readings cannot tell probe bias apart from the wetter drip line under the rows ([research.md §7.1](research.md)). A reach of 0.30 m would see half of it, against about 2% with the ±60 mm rail concept.
- **Lookahead planning.** It matters more as probes get slower: 23.9 s average cycle for Rover V3, 29 s for Rover V2, about 10 minutes for an onboard lab.

## Project scope

| In scope (this repository) | Out of scope (for now) |
|---|---|
| Simulating a planted tomato field: rows, plants, lanes, headlands, hidden soil moisture, weather during a mission | ROS, Gazebo, Unity, Isaac or other 3D-engine code (Phase 2, a separate plan) |
| Rover kinematics, lane-only path planning and following, plant-contact checks | Building the physical rover. `rover-v3` ([hardware/rover-v3/](hardware/rover-v3/)) is the production-intent design mirrored in the 3D replay (superseding `rover-v2`/`rover-v1`); none is built yet, pending S0–S3 bench/field gates. |
| Probe model: noise, bias, failures, hard soil, misreads | Cameras and disease detection (Phase 3) |
| Kriging map plus uncertainty, scored against the truth | Data from our own field. The soil physics is checked on a public wheat-farm dataset; every tomato number is a placeholder until calibrated. |
| Probing strategies, the published baselines and a learned policy (Gymnasium + MaskablePPO) | Hosted multi-farm cloud sync, auth and billing (Phase 5); a single-workspace live demo runs on Hugging Face Spaces (`huggingface_space/`) |
| Per-zone irrigation plans (`irrigation_plan.csv`), valve schedules (`valve_schedule.json`) and asymmetric water regret | Physical valve-controller hardware actuation (live field controller handoff) |
| Real-reading calibration CLI (`agrisim calibrate`), Phase-2 rover transport (`agrisim robot-run`), offline advisor (`agrisim debrief`), run store (`store.py`) and diagnostics (`agrisim doctor`) | Crops other than tomato, until calibrated crop profiles exist |
| agribench: frozen tasks, fresh fields, paired statistics, CI on every push | Real-data benchmark track in `agribench v2` (see [docs/DATA_SOURCING_AND_INGESTION.md](docs/DATA_SOURCING_AND_INGESTION.md)) |
| Web Simulator & Console (`huggingface_space/`), photoreal 3D replay (AgriRover V3 + botanical plants) and Rerun live view | Multi-robot fleet scheduling |

## Where we can improve

Our known weaknesses, with evidence. The full list, with severity and fixes, is in [research.md §6](research.md).

- **No real data yet (the biggest gap).** Every soil and probe number is a placeholder: moisture levels, noise, patch sizes, row spacing, the "dry" threshold. The results compare strategies *inside the simulator*; they are not field accuracy. Every research robot we compare against has a real robot or real data.
- **Map error ties the coverage designs on soil that does not change.** Two noise draws of the same probe layout already differ by 7 to 15% per field, and an optimised layout lowers kriging variance only 0.3 to 1.9% below k-means. A significant win needs information the v1 fields do not offer to a strategy that cannot see the truth.
- **Dry zones under hard soil are won only narrowly** (`harsh_b60`). The probe reads 0.02 wet, so probes at the edge of a dry zone read wet, and half the probes in dry soil fail. Since the repeat-probe fix our entry beats every baseline there, but the interval is wide (71 to 121), and earlier runs did not win it.
- **Lane-centre probes cannot see the drip line under the rows.** In the demo config, the placeholder probe bias happens to cancel most of that unseen difference ([research.md §7.1](research.md)). With the physical soil model it is now measured: running the drip during a survey raises map error from 0.026 to 0.036 and leaves the map overconfident ([latest simulations](#latest-simulations-12-and-13-november-2026)).
- **The learned policy loses to simple baselines.** Its global network cannot easily point at one specific site among 464, and 200k training steps are few. A per-site action head is untested.
- **The weather model flatters the robot.** The robot's own rain correction is nearly perfect. Irrigation during a mission exists only in the opt-in physical model, not in the benchmark, and the physical model's drip and sideways spread have not been checked against data.
- **The AI debrief leans on the simulator's hidden truth.** Its accuracy numbers (map error, dry area found) cannot be computed on a real rover, and no agronomist has checked its advice ([AI agronomist debrief](#ai-mission-debrief-local-extension)).
- **Hardware is not yet bench-validated.** `docs/pitch/prototype_kit_bom.csv` ($266) is now explicitly scoped to indoor Stage 0 electronics bring-up only (not field soil truth), while `hardware/rover-v3/` ($3,145 parts estimate, 34.1 kg, 280 N ballscrew, 100 mm depth) requires S0–S3 bench/CAD/FEA/canopy gates before cutting metal.
- **One crop and one field geometry.** Generalisation across row spacings and field sizes is only partly tested (the large-field task).
- **Positioning error is independent per reading.** Real GNSS error without RTK drifts over time.

## Future scope

The research plan, with evidence and "done when" criteria for each item, is in **[docs/FUTURE_SCOPE.md](docs/FUTURE_SCOPE.md)**. The software needed to take this from a simulator to a system that surveys a real farm (data store, real-reading ingest, probe calibration, rover link, LLM service, sync, irrigation plan) is ordered in **[docs/PRODUCTION_PLAN.md](docs/PRODUCTION_PLAN.md)**. In short:

1. **Win the remaining gates:** censored readings for hard soil, anisotropic/row-aware mapping, lookahead under a time budget.
2. **Ground the simulator in real data:** ingest dense public soil-moisture grids (Tarrawarra) and site soil/weather priors (SoilGrids 250m, Open-Meteo), run our own drip-irrigated tomato-plot campaign (Gate S0.4) through `agrisim calibrate`, then add a real-data track to `agribench v2`. Full data-sourcing and testing plan: **[docs/DATA_SOURCING_AND_INGESTION.md](docs/DATA_SOURCING_AND_INGESTION.md)**.
3. **Close the loop to the farmer:** `irrigation_plan.csv`, `valve_schedule.json`, and asymmetric `water_regret` are now built; next steps are zone-level decision probing, `agribench v2` water-regret gating, and partner valve-controller integration.
4. **More realism:** side probe reach co-designed with the rover, drifting GNSS error, a space-time map, blocked lanes, multi-depth soil layers.
5. **Learning, optionally:** a per-site policy and a faster environment. A negative result is still a result.
6. **agribench v2:** a non-myopic oracle, zone water-regret metrics, a real-data track, a compute-time gate.
7. **A test bench for field robots:** a scenario library, crop profiles, robots as plug-ins, several robots, then Gazebo and ROS 2 (Phase 2).
8. **Hardware and product:** pass AgriRover V3 pre-manufacturing Gates S0–S3 ([S0_BENCH_PROTOCOL.md](hardware/rover-v3/S0_BENCH_PROTOCOL.md)), build and field-test the rover, then offer surveys as a service. Then cameras and disease detection (Phase 3).
9. **A research paper** on decision-focused, lane-constrained probing ([research.md §9](research.md)).

## How it works

Per mission, from one config file and one integer seed:

1. **Build a field.** Rows, plants with random canopy sizes and gaps, lanes and headlands ([field.py](src/agrisim/field.py)). Config validation refuses a rover that would not fit in a lane or could not turn in the headland, and the error message states the numbers.
2. **Hide a believable moisture field.** It is a spatially correlated Gaussian random field made with FFT ([soil.py](src/agrisim/soil.py)). On top come wetter drip-line stripes along the rows, random dry patches (a clogged emitter) and wet patches (a leak). Only the probe, the metrics and the RL reward may read it. With a `weather:` section it changes during the mission: rain soaks in unevenly, while sun and plants dry it ([weather.py](src/agrisim/weather.py)).
3. **Choose where to probe** ([policies.py](src/agrisim/policies.py)):
   - our entry `planned_survey`;
   - fixed spacing, random, greedy max-variance, variance per travel cost;
   - recheck, which also goes back to readings it doubts;
   - the published baselines;
   - a trained PPO policy.
4. **Drive there safely.** Paths use only lane and headland centrelines ([planning.py](src/agrisim/planning.py)). The rover turns in place in headlands, follows lanes with pure pursuit, and **reverses** instead of making a U-turn inside a lane ([control.py](src/agrisim/control.py)). Every pose is checked against every nearby canopy ([safety.py](src/agrisim/safety.py)).
5. **Probe.** The reading is the footprint average plus bias, Gaussian noise and quantisation. Probes sometimes fail, more often in hard dry soil when that is switched on ([sensor.py](src/agrisim/sensor.py)).
6. **Map.** Ordinary kriging with a fitted variogram gives a mean map and a variance map. With too few readings it falls back to the field average; it never crashes ([mapping.py](src/agrisim/mapping.py)). An optional `mapping.censored` block reads a failed insertion as a censored sample, "drier than this threshold", instead of dropping it ([example](configs/scenarios/censored_hard_soil.yaml)); it is off by default, so no earlier result changes.
7. **Score.** The metrics are ([metrics.py](src/agrisim/metrics.py)):
   - RMSE, MAE and R²;
   - CRPS;
   - dry-cell precision, recall and F1;
   - uncertainty calibration;
   - distance, time and lane coverage;
   - plant contacts.

The same config and seed always give a byte-identical `metrics.json`.

## Architecture

![agrisim architecture](docs/img/architecture.svg)

Everything is driven by one YAML file ([configs/demo.yaml](configs/demo.yaml)). Every physical number in it is marked `# PLACEHOLDER: calibrate`. Scenarios in [configs/scenarios/](configs/scenarios/) start from it with `extends:` and change only what differs, for example adding a rain shower. The benchmark's frozen worlds are in [benchmarks/v1/worlds/](benchmarks/v1/worlds/).

## Web app and Hugging Face Space

A live two-page web application (`huggingface_space/app.py`, running on `gr.Server` with plain HTML, CSS and JS in `huggingface_space/web/`) is deployed at **[https://huggingface.co/spaces/Auenchanters/SMC](https://huggingface.co/spaces/Auenchanters/SMC)**:

- **Simulator (`/`):** pick any scenario config (`configs/` and `configs/scenarios/`), sampling strategy, probe budget, and optional seed; launch a survey, inspect the interactive 3D replay, read the computed verdict and irrigation summary, and download `probes.csv`, `irrigation_plan.csv`, or `valve_schedule.json`.
- **Console (`/console`):** browse and filter every run indexed in the WAL SQLite store (`src/agrisim/store.py`), inspect 2x2 moisture maps and probe lists, open any run's 3D replay, and view or update verdict thresholds (`configs/verdict_rules.yaml`, password-protected on public Spaces).
- Both pages support light and dark themes, a guided first-time tour, and run locally with zero external CDNs:

```powershell
uv run --with gradio==6.32.0 python huggingface_space/app.py
```

Open `http://127.0.0.1:7860` (Simulator) and `http://127.0.0.1:7860/console` (Console). To deploy the latest commit to the Hugging Face Space (stages `huggingface_space/`, `src/agrisim/`, `configs/`, and referenced `benchmarks/v1/worlds/`):

```powershell
uv run --with huggingface_hub python scripts/deploy_huggingface_space.py --dry-run
uv run --with huggingface_hub python scripts/deploy_huggingface_space.py
```

## 3D replay

Add `--view` to any run to replay it in 3D in your browser:
- **AgriRover V3** (built directly from `hardware/rover-v3/model.mjs`, 57 parts including slotted-yoke rocker beams, split solar canopies, 100 mm probe tower, and animated lateral wiper-cartridge slide) drives between staked botanical tomato rows, leaves wheel tracks in the soil, parks, and pushes its probe into the ground. Follow it, watch from a drone circling above it (`D`), or see the whole field (`O`).
- **Environment and weather** scale with playback speed and stop cleanly when paused (with idle WebGL render skipping): wind and leaf flutter, rain streaks, drip-irrigation indicators, dust/soil particles, and darkening wet soil.
- **Right now** says in plain words what is happening. Six bars follow the probe cycle, the latest reading shows its value and colour, and a small chart shows the map error after every reading.
- Every reading lands as a ripple and a coloured flag, and the moisture map fades to its new picture.
- **The time bar** shows the whole mission: a tick per reading in its colour, rain in blue, drip intervals, and a red line for any plant touched. Point at it to preview a moment; `←` `→` jump between stops.
- **The field from above** shows the route and every reading. Click one to jump there; it is ringed in the 3D view too.
- Buttons switch the ground colour between the robot's map, the real moisture, the map error and the uncertainty. Short notes appear when rain starts, drip runs, a probe fails or the rover checks a spot again.
- Works offline (three.js 0.186.1 is bundled, MIT) with gzip-compressed `scene.json` serving and needs no install beyond `uv sync`.

```powershell
uv run agrisim run --config configs/demo.yaml --seed 7 --view
```

| | |
|:---:|:---:|
| ![3D replay, following the robot](docs/img/viewer3d.jpg) **Following the robot.** It has parked and is pushing the probe into the soil. | ![3D replay, whole field](docs/img/viewer3d-field.jpg) **The whole field.** Orange = too dry, blue = wet; each round mark is a reading, and the selected one is ringed in both views. |

Reopen a run later with `uv run agrisim view runs\<folder>`. Press `?` in the page for a guide.

## Screenshots

| | |
|:---:|:---:|
| ![Strategies on one field](docs/img/strategies.png) **Same field, same budget.** Where each strategy drives (blue) and probes (black). | ![Maps](docs/img/maps.png) **One run's output.** Truth, estimate, absolute error and kriging variance, all on fixed colour scales. |

![Final frame of the survey](docs/img/hero.png)

**Live view:** `--rerun` opens the [Rerun](https://rerun.io/) viewer. It shows:
- the field and the moving rover;
- probes coloured by reading;
- the four maps, updating after each probe;
- the average map error over time.

A "How to read this" panel explains each view. Drag the time bar to replay a mission.

## Quickstart

Windows PowerShell (Linux and macOS use the same commands). You need [uv](https://docs.astral.sh/uv/) and git. You do not need WSL, Docker or a compiler.

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
git clone https://github.com/Auenchanters/SMC.git
cd SMC
uv sync
git config core.hooksPath .githooks
```

`uv sync` installs Python 3.13 and every pinned dependency into `.venv`. The last line turns on the repository's git hooks (see [CLAUDE.md](CLAUDE.md)).

**1. One survey** (add `--view` for the 3D replay, or `--rerun` for the Rerun viewer):

```powershell
uv run agrisim run --config configs/demo.yaml --seed 7
```

```text
run folder     runs\20261013T173847Z_seed7
policy         fixed_spacing
RMSE / MAE     0.0299 / 0.0230 m3/m3   R2 0.677
dry cells      precision 0.870  recall 0.116  F1 0.205  (truth dry fraction 0.072)
calibration95  0.979
probes         59 valid / 60 used
path / time    465.7 m / 1685 s
lane coverage  1.000
plant contacts 0
```

Other options:
- `--policy planned_survey|random|greedy_variance|greedy_variance_per_cost|spatial_coverage|moisturemapper_a1`, and others;
- `--budget 30`;
- the shipped learned policy, with `--policy ppo --model models/ppo_v1/model.zip`.

**2. Compare strategies** on 50 random fields with the same probe budget (about 40 s with 4 workers):

```powershell
uv run agrisim bench --config configs/demo.yaml --seeds 0-49 --budget 30 --workers 4 --strategies fixed_spacing,random,greedy_variance,greedy_variance_per_cost
```

Without `--strategies`, it runs every strategy, which takes several minutes.

**3. Run the benchmark.** On 8 workers, the quick tier takes about 4 minutes and the full tier about 40:

```powershell
uv run agrisim suite --tier quick --workers 8
```

**4. Train and evaluate a learned policy.** Training takes about 25 min on a 16-thread laptop CPU. Evaluation runs every baseline on the same 50 held-out fields:

```powershell
uv run agrisim train --config configs/demo.yaml --timesteps 200000 --seed 0 --n-envs 6 --out runs/ppo_v1
uv run agrisim eval --model runs/ppo_v1/model.zip --config configs/demo.yaml --seeds 100-149 --budget 30 --workers 6
```

The model behind the results table ships in [models/ppo_v1/](models/ppo_v1/), so you can run `eval` without training first. Training draws field seeds of 1000 and above, and `eval` refuses seeds of 1000 or more, so evaluation fields are always unseen.

There is also a ready-made demo: [scripts/demo.ps1](scripts/demo.ps1) (Windows) or [scripts/demo.sh](scripts/demo.sh).

## Production tools: calibration, irrigation, robot transport and diagnostics

Beyond simulation and benchmarking, the CLI ships Production Plan Phases 1, 2, 3, 6 and 7 ([docs/PRODUCTION_PLAN.md](docs/PRODUCTION_PLAN.md)):

```powershell
# Verify configs, frozen agribench LOCK.json, PPO SHA-256, Rover V3 sync, and SQLite run store
uv run agrisim doctor

# Phase 1: ingest real handheld/rover probe CSV + paired lab samples -> calibration.json & # MEASURED YAML
uv run agrisim calibrate --readings field_readings.csv --lab lab_pairs.csv --out runs/calibration

# Phase 6: compute per-zone irrigation_plan.csv, valve_schedule.json, and offline water regret
uv run agrisim irrigate runs\<run_folder> --segments 2 --root-depth 0.15

# Phase 3: write a verified agronomist debrief offline (--backend none) or via Ollama/OpenAI-compatible endpoint
uv run agrisim debrief runs\<run_folder> --backend none

# Phase 2: execute a mission through the CRC32 RoverTransport + SafetyGuard mock executor
uv run agrisim robot-run --config configs/scenarios/rover_v3.yaml --seed 7 --policy planned_survey
```

## Data sourcing and real-world testing

The simulation and calibration pipeline are working, so the main open gap is real farm data. **[docs/DATA_SOURCING_AND_INGESTION.md](docs/DATA_SOURCING_AND_INGESTION.md)** is the teammate build guide for bringing real data into `agrisim`. In short:

- **Why AlphaEarth Foundations does not replace field data:** AlphaEarth (`GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL`, `gs://alphaearth_foundations`) produces 10 m x 10 m annual 64-D embeddings, not top-down RGB photographs or sub-metre soil VWC. Our entire `30 m x 20 m` plot is only 3 x 2 pixels in AlphaEarth. It is useful for regional site selection and multi-farm clustering, not for feeding crop rows or soil moisture into `agrisim`.
- **What `agrisim` actually reads:** metric field geometry (`FieldConfig`), volumetric water content grids (`SoilTruth`), soil texture and weather forcing (`WeatherConfig` / `PhysicalSoilConfig`), and real probe + lab CSVs (`agrisim calibrate`).
- **Recommended hybrid sources:** dense public TDR moisture grids (**Tarrawarra**) and daily weather/soil networks (**Cook Agronomy Farm**, **ISMN**) for testing strategies on real soil patterns; **SoilGrids 250m** + **Open-Meteo / NASA POWER** for site soil texture and rain/ET0 priors; **DeepMind ALU/AMED**, **OSM**, or `1–5 cm/px` drone orthomosaics (**OpenAerialMap** / local UAV) for real field boundaries and row geometry; and our own **Gate S0.4** tomato-plot campaign (100–150 handheld probes + 10–20 oven-dry cores) to calibrate the 1.2 m drip stripes.

## What a run produces

Each run writes a new folder `runs/<UTC time>_seed<seed>/`, for example `runs/20261013T173847Z_seed7/`. The name has no `:`, so it is valid on Windows, and earlier runs are never overwritten.

| File | Contents |
|---|---|
| `config.yaml` | The exact configuration used |
| `metrics.json` | Every metric below, plus the hidden field's correlation length and its dry and wet patches |
| `truth.npy` / `estimate.npy` / `variance.npy` | Truth, estimate and kriging variance on the 0.5 m output grid (rows = y, columns = x) |
| `probes.csv` | Every probe: time, position, reading, whether it worked, sensor ID |
| `path.csv` | The rover pose every 0.05 s |
| `irrigation_plan.csv` | Per-row conservative irrigation volumes (litres), deficits, confidence and zone status |
| `valve_schedule.json` | Controller-agnostic drip valve schedule JSON (`agrisim.valve_schedule.v1`, run minutes per lateral) |
| `maps.png` | Truth, estimate, error and variance with fixed colour scales |
| `recording.rrd` | Rerun recording (only with `--rerun`); reopen it with `uv run rerun <file>` |
| `scene.json` | Data for the 3D replay (with `--view` or `--scene`); reopen it with `uv run agrisim view <folder>` |

`bench` and `eval` write `runs/bench_<time>/` or `runs/eval_<time>/`, with `results.csv` (one row per strategy and seed) and `summary.md` (mean and 95% interval per strategy). `suite` writes `runs/suite_<time>/`, with `report.md`, `report.json`, `rows.csv` and `brief.md`.

<details>
<summary><b>What every metric means</b></summary>

Soil moisture is volumetric water content (VWC): cubic metres of water per cubic metre of soil, so 0.25 means 25%.

| Metric | Meaning | Better |
|---|---|---|
| `rmse`, `mae` | Typical error of the map over every 0.5 m cell (root-mean-square and mean absolute) | Lower |
| `r2` | Share of the field's moisture variation the map explains (1 = perfect, 0 = no better than one average) | Higher |
| `crps` | (suite) The map and its uncertainty together, as a proper scoring rule, so a wide band cannot buy a good score | Lower |
| `ubrmse` | (suite) RMSE with the overall bias removed, the SMAP / ISMN convention | Lower |
| `dry_precision` | Of the cells the map calls dry (below `dry_threshold`), the fraction that really are. Empty if the map calls nothing dry | Higher |
| `dry_recall` | Of the truly dry cells, the fraction the map found | Higher |
| `dry_f1` | The balance of the two above. In the suite it is defined on every field. | Higher |
| `calibration_95` | Fraction of cells whose truth lies inside the map's own 95% band | ≈ 0.95 |
| `rmse_global_mean`, `rmse_idw` | (bench) Error if the same readings were mapped by one average or by inverse-distance weighting | Comparison |
| `probes_used`, `valid_probes` | Probes taken, and how many returned a value (probes can fail) | |
| `path_length_m`, `mission_time_s` | Distance driven; total time including each probe insertion | Lower |
| `lane_coverage` | Fraction of all lane length driven | 1.0 for a full survey |
| `plant_contacts` | Times the rover body overlapped a canopy | **Must be 0** |

</details>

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

There are 207 tests. They take about 2 minutes and need no network. They cover:
- geometry validation;
- field determinism;
- the soil generator's correlation structure, checked against the exponential covariance;
- probe bias, noise and failure rates;
- **zero plant contacts over a full survey on 20 random fields**;
- shortest paths that never cross a row;
- in-lane reversing;
- kriging beating the field average;
- hand-checked dry-cell metrics;
- byte-identical repeat runs;
- the Rerun recording and Rover V3 3D viewer model sync;
- serial and parallel bench giving identical results;
- clean CLI errors for bad configs, policies and benchmark reports;
- Gymnasium's `check_env` and PPO archive SHA-256 / zip-slip checks;
- an end-to-end train-and-eval smoke test;
- the DOV baseline no longer crawling along one lane (it must drive far and beat random);
- the physical soil-water model (intake, drainage, drying, drip);
- censored readings, checked against `scipy.stats.truncnorm`;
- Phase 1 calibration CSV ingest, deduplication, probe lab fit, hard-soil threshold and variogram fit;
- Phase 2 CRC32 wire framing, `MockTransport`, `StreamTransport`, `SafetyGuard` (geofence, E-stop, link loss, low battery) and `MissionExecutor`;
- Phase 3 offline/cached advisor service and 5-rule contradiction checks;
- Phase 6 per-zone irrigation plans, valve schedules and asymmetric water regret;
- Phase 7 `agrisim doctor` integrity checks, WAL SQLite `RunStore`, `verdict_rules.yaml`, and Hugging Face Space API routes and security headers;
- the AI debrief's verdict rules and its check of the model's prose.

For agribench they cover:
- CRPS against its definition;
- the scoring and the statistics;
- the hash lock and the regression ratchet;
- the improvement brief;
- **a truth-swap test showing no strategy or mapper can see the hidden truth**. The oracle's readings do change, which shows the test can detect a leak.

For our entry `planned_survey` they cover:
- its 2-opt route;
- fitting the plan to a deadline;
- waiting out forecast rain;
- the dry-threshold gain peaking at a dry patch's edge;
- no repeat probes when positions are logged with error, and no crash on a small field.

They also check that the Windows worker speed-up never fails a run.

`mypy` runs in strict mode. The licence gate fails on any GPL, AGPL or LGPL package. CI runs all of this on **windows-latest and ubuntu-latest** on every push. The agribench quick tier runs as a separate job on every push, and the full tier nightly ([benchmark.yml](.github/workflows/benchmark.yml)).

**Fresh-clone check (17 October 2026).** A clean clone of `main` (`a158688`) from GitHub, with a fresh virtual environment (`uv sync --locked`), on the team's Windows 11 laptop:

| Check | Result |
|---|---|
| ruff, ruff format, mypy strict (Windows and `--platform linux`), licence gate, benchmark lock | all pass |
| pytest | 131 passed in 111 s |
| Smoke run, seed 7 | RMSE 0.0299, 59 of 60 probes, 465.7 m, 0 contacts, as [HANDOVER.md](HANDOVER.md) expects |
| `agrisim bench`, 4 strategies, seeds 0 to 49 | completes, 0 contacts |
| agribench quick tier | hard and regression gates pass; 63.8 [49.2, 77.5] on 16 fresh fields per task; 4 min |
| agribench full tier | hard and regression gates pass; 75.8 [70.2, 81.1]; 0 contacts in 15,232 surveys; 39 min |
| GitHub Actions on the same commit | CI (Windows, Ubuntu, hardware) and Benchmark both green |

## Regenerating the images and video

Everything in [docs/img](docs/img) and [docs/media](docs/media) is real simulator output, made by one script:

```powershell
uv run python scripts/make_media.py --model runs/ppo_v1/model.zip
```

It re-runs seed 7 and writes:
- `survey.gif`;
- `survey.mp4` (needs `ffmpeg` on PATH);
- `hero.png`, `maps.png` and `strategies.png`.

It draws `results.png` from the newest `runs/eval_*/results.csv`, or from a file you pass with `--results <file>`. Without `--model`, the PPO panel is skipped. It takes about 8 minutes, mostly frame rendering. [architecture.svg](docs/img/architecture.svg) is edited by hand.

The two videos and the 3D replay screenshots (`viewer3d*.jpg`) are made by [scripts/demo_video/](scripts/demo_video/README.md): a local voice, real commands, and the replay driven with real input in headless Chrome.

## AI mission debrief (local extension)

The repository has an AI layer on top of the simulator: a local language model writes a debrief of a run for a farm manager. Nothing in `src/agrisim` imports it, so the core results and gates above are unaffected.

```powershell
uv run python ai_agronomist/run_mission.py --config configs/demo.yaml --budget 60 --strategy moisture_seeker --model smc-brain
uv run streamlit run ai_agronomist/control_centre_app.py
uv run python ai_agronomist/write_debrief.py runs/<run folder> --model qwen3.5:4b
```

- `ai_agronomist/run_mission.py` runs a whole mission: survey, debrief and a mission package.
- `ai_agronomist/control_centre_app.py` is a small local page (Streamlit) that launches a mission and shows the debrief.
- `ai_agronomist/write_debrief.py` writes a debrief for a run folder you already have. Add `--print-prompt` to see the verdict and the prompt without calling a model.

It needs a local [Ollama](https://ollama.com/) serving the model, reached through the OpenAI-compatible endpoint at `http://localhost:11434/v1`, so nothing leaves the laptop. The files in `ai_agronomist/modelfiles/` build the `smc-*` models on Qwen 3.5 (4B, Apache-2.0, a 3.3 GB download that runs on a 6 GB graphics card), and `ai_agronomist/setup_models.bat` creates them (`ollama list` shows what is pulled). Qwen 3.5 needs a current Ollama: version 0.13.5 refused the download and 0.40.16 works (`winget upgrade Ollama.Ollama`).

The division of work matters. `metrics.json` decides the verdict (SUCCESS, PARTIAL or FAIL) and supplies every number; `ai_agronomist/write_debrief.py` checks the model's prose against it; only the narrative is generated. A report that claims a plant contact when `plant_contacts` is 0, or invents a duration, is rewritten once and then flagged at the end of the file rather than trusted.

The verdict rules:
- any plant contact is a FAIL;
- under 30% of the truly dry area found, or under 80% of probes returning a reading, is a PARTIAL;
- SUCCESS also needs dry-zone F1 of at least 0.60 and map error (RMSE) of at most 0.035. These two thresholds are draft values.

The model is told why the verdict is what it is, and that zero plant contacts is the goal; the same reasons are printed at the top of the debrief. The rules exist because an 8B model called a random survey a success when nothing touched a plant. [docs/LLM_COMPARISON.md](docs/LLM_COMPARISON.md) compares three models on the same runs: the smallest (1.5B) missed coordinates and invented numbers, and the 8B one read the data correctly but misjudged the mission.

Each mission writes `mission_packages/Mission_<run>/` (gitignored; six saved ones are in `examples/mission_packages/`) with the debrief, `metrics.json`, `probes.csv`, `scene.json` and `START_HERE.txt`. Replay it with `uv run agrisim view <package folder>`; add `--scene` to `agrisim run` to write `scene.json` without starting the viewer.

What to know before a demo:
- **The two case studies are mislabelled.** By their own `metrics.json`, `examples/case_studies/success` found 6% of the dry area and `examples/case_studies/failure` found 34%. The rules above call both PARTIAL. Their saved debriefs were written before the rules and say otherwise.
- **It works on simulated runs only.** The accuracy numbers in the debrief come from the simulator's hidden truth, which a real rover will not have.
- **No agronomist has checked the advice.**

The pitch material around it: [docs/pitch/PITCH.md](docs/pitch/PITCH.md), [docs/pitch/DEMO_GUIDE.md](docs/pitch/DEMO_GUIDE.md), [docs/pitch/ROADMAP.md](docs/pitch/ROADMAP.md), [docs/pitch/HARDWARE_INTERFACE.md](docs/pitch/HARDWARE_INTERFACE.md) and [docs/pitch/prototype_kit_bom.csv](docs/pitch/prototype_kit_bom.csv). `ai_agronomist/demo_pipeline.py` runs the simulation, the debrief and the 3D replay in one go.

## Optional: NVIDIA GPU

You don't need a GPU. The default PyTorch is the CPU build and the models are small. NVIDIA's CUDA libraries are free but not open source, so the CPU build is the fully open path. The simulator and the benchmark are CPU work (kriging and path planning); a GPU would not speed them up.

To try the RTX 3050 for training anyway (torch 2.14.1 publishes Windows CUDA 12.6 and 13.0 builds):

```powershell
uv pip install --reinstall torch==2.14.1 --index-url https://download.pytorch.org/whl/cu126
uv run --no-sync python -c "import torch; print(torch.cuda.is_available())"
```

After that, use `uv run --no-sync ...`, because a plain `uv run` or `uv sync` restores the CPU build. Also note that `agrisim train` pins `device="cpu"` in [env.py](src/agrisim/env.py). *Not yet verified on the team laptop.*

## Project structure

```
src/agrisim/
  config.py     pydantic models + geometry validation, load(path)
  field.py      rows, plants, lanes, headlands, candidate probe sites
  soil.py       hidden truth: FFT Gaussian random field + drip stripes + dry/wet patches
  weather.py    rain, evapotranspiration, drainage during a mission; the physical soil-water model and drip irrigation
  sensor.py     moisture probe: footprint mean, bias, noise, quantisation, failures, hard soil
  rover.py      differential-drive kinematics, footprint
  planning.py   boustrophedon full-coverage planner, closed-form lane graph
  control.py    turn-in-place + pure pursuit, reverse along lanes
  safety.py     rectangle-vs-canopy contact test (KD-tree, vectorised)
  mapping.py    Mapper protocol: GlobalMean, IDW, Kriging (PyKrige, fit-cached, optional censored readings)
  metrics.py    map and run metrics, CRPS, the benchmark's clairvoyant oracle (may read the truth)
  verdict.py    rule-based mission verdict engine reading configs/verdict_rules.yaml
  store.py      run store: run folders plus WAL SQLite index (runs.sqlite)
  calibrate.py  Phase 1: real probe/lab CSV ingest, bias/noise/hard-soil/variogram calibration -> MEASURED YAML
  irrigation.py Phase 6: per-zone drip irrigation plan, valve_schedule.json, asymmetric water regret
  robot.py      Phase 2: CRC32 JSONL wire protocol, StreamTransport, MockTransport, SafetyGuard, MissionExecutor
  advisor.py    Phase 3: offline `none` + SHA-256 cached LLM debrief service & contradiction validator
  doctor.py     Phase 7: config, LOCK.json, PPO SHA-256, Rover V3 sync, SQLite & disk health checks
  policies.py   our entry planned_survey, fixed, random, greedy variance, recheck, published baselines
  sim.py        run_survey(): drive, probe, map, score
  env.py        Gymnasium env, MaskablePPO training, learned policy + SHA-256 archive check
  bench.py      multi-seed benchmark, 95% intervals, Markdown summary, full-speed workers
  suite.py      agribench: frozen tasks, fresh fields, normalised scores, paired tests, gates, brief
  viz.py        Rerun logging
  view3d.py     3D replay: scene.json (gzip-served) and a local web server
  viewer3d/     the 3D replay page (three.js 0.186.1 bundled, MIT; Rover V3 model copy)
  io.py         Windows-safe run folders and outputs (including irrigation_plan.csv & valve_schedule.json)
  cli.py        agrisim run | view | bench | suite | gate | train | eval | calibrate | irrigate | robot-run | debrief | doctor | version
huggingface_space/  live two-page Simulator & Console app (gr.Server + web/ HTML/CSS/JS, deployed to Auenchanters/SMC)
configs/            demo.yaml (all placeholders, marked "PLACEHOLDER: calibrate"), verdict_rules.yaml, and scenarios/
benchmarks/         agribench: protocol (README.md), our entry (solution.yaml), frozen v1/ suite
tests/              pytest suite (207 tests), one file per module (test_<module>.py)
scripts/            demo.ps1 / demo.sh, check_licenses.ps1 / .sh, make_media.py, demo_video/,
                    calibrate_cookfarm.py, soil_timelapse.py, deploy_huggingface_space.py
ai_agronomist/      legacy local Ollama/Streamlit AI debrief layer; nothing in src/agrisim imports it
  write_debrief.py        a run folder -> a written debrief, with a rule-based verdict
  run_mission.py          survey + debrief + one mission package
  control_centre_app.py   local Streamlit page: launch a mission, read the debrief
  demo_pipeline.py        survey + debrief + 3D replay in one go
  setup_models.bat        pulls qwen3.5:4b and builds the smc-* Ollama models
  modelfiles/             one <model name>.Modelfile per smc-* model; unused/ holds older ones
design/             UI design specifications (DESIGN.md) and mockups for the Simulator & Console app
docs/               DATA_SOURCING_AND_INGESTION.md, CALIBRATION.md, FUTURE_SCOPE.md, PRODUCTION_PLAN.md,
                    LLM_COMPARISON.md, RENDERING_RD.md, RENDERING_MASTER_PLAN.md, WEEK_PLAN.md, img/, media/
  pitch/            PITCH.md, ROADMAP.md, DEMO_GUIDE.md, HARDWARE_INTERFACE.md, prototype_kit_bom.csv
examples/           saved outputs, kept as they were written; nothing reads them
  case_studies/           two runs with their AI debriefs (labels need redoing, see HANDOVER.md)
  mission_packages/       six mission packages (debrief, metrics, probes)
  debrief_samples/        early debriefs of a good and a bad run
  moisture_seeker_bench/  the first bench of the moisture_seeker strategy
models/ppo_v1/      trained MaskablePPO policy + SHA-256 sidecar + held-out evaluation
hardware/rover-v3/  production-intent rover design (mirrored in 3D replay & CI): model, calculations, bom.csv, drawings, 3-sheet blueprints, 45-check audit, S0_BENCH_PROTOCOL.md (superseded concepts in rover-v2/ and rover-v1/)
runs/, mission_packages/   outputs of your own runs (gitignored)
```

The planning and data documents:
- [docs/DATA_SOURCING_AND_INGESTION.md](docs/DATA_SOURCING_AND_INGESTION.md): teammate guide to real farm data sources (including AlphaEarth evaluation), `agrisim calibrate` input contracts, and the next four data-testing build tracks.
- [context.md](context.md): verified research, licence and platform rules. It is the source of truth.
- [EXECPLAN.md](EXECPLAN.md): the milestone plan, with every decision, surprise and result.
- [research.md](research.md): competitors, papers, our flaws, and the work packages.
- [docs/FUTURE_SCOPE.md](docs/FUTURE_SCOPE.md): research roadmap.
- [docs/CALIBRATION.md](docs/CALIBRATION.md): the soil physics and its check against real Cook Farm data.
- [docs/PRODUCTION_PLAN.md](docs/PRODUCTION_PLAN.md): the software needed to survey a real farm, in order.
- [hardware/rover-v3/DESIGN.md](hardware/rover-v3/DESIGN.md) and [hardware/rover-v3/S0_BENCH_PROTOCOL.md](hardware/rover-v3/S0_BENCH_PROTOCOL.md): production-intent AgriRover V3 design and mandatory S0–S3 pre-manufacturing gates.
- [docs/pitch/PITCH.md](docs/pitch/PITCH.md), [docs/pitch/ROADMAP.md](docs/pitch/ROADMAP.md), [docs/pitch/DEMO_GUIDE.md](docs/pitch/DEMO_GUIDE.md), [docs/pitch/HARDWARE_INTERFACE.md](docs/pitch/HARDWARE_INTERFACE.md), [docs/pitch/prototype_kit_bom.csv](docs/pitch/prototype_kit_bom.csv): the funding pitch and Stage 0 bench kit plan.
- [docs/LLM_COMPARISON.md](docs/LLM_COMPARISON.md): three language models compared on the AI debrief.
- [CLAUDE.md](CLAUDE.md): rules for coding agents and repository conventions.

## Handover

Taking the project over? Start with [HANDOVER.md](HANDOVER.md) for the step-by-step test plan, expected numbers, and open items. If you are wiring real farm data into the working simulator, start with [docs/DATA_SOURCING_AND_INGESTION.md](docs/DATA_SOURCING_AND_INGESTION.md). If you are working on our agribench entry, start from the latest `runs/suite_*/brief.md`.

## License

[MIT](LICENSE) © 2026 Auenchanters

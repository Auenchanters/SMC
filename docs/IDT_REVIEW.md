# AgriRover IDT engineering review

31 December 2026 · MSRIT, Bengaluru · Working tree based on [803a52e](https://github.com/Auenchanters/SMC/commit/803a52ee3248b0d8554d0e68aceb4c6c2a0ceec7)

**Decision for the department** — approve a supervised handheld study on a staked tomato plot. The team can demonstrate a complete simulated mission today. A claim about water savings, reliable field autonomy or diagnostic accuracy needs independent field evidence. A fabrication decision should follow the sensor and clearance tests.

[Live demonstration and technical questions](IDT_DEMO.md) · [India research plan](india_farm2sim_rd/05_AGENT_EXECUTION_PLAYBOOK.md) · [Production plan](PRODUCTION_PLAN.md) · [Hardware protocol](../hardware/rover-v3/S0_BENCH_PROTOCOL.md)

## What the push actually delivered

After a fast-forward-only pull, the checked-out main branch and origin/main both pointed at 803a52e. A later fetch showed zero commits ahead or behind. The repository contains 391 tracked files at that revision. This review covered the plans, Git changes, application, CLI, simulator, mapping, data flows, tests, deployment staging, viewer, hardware checks and benchmark workflows. Generated assets, historical examples and bundled dependencies were inventoried. The review does not certify each line or physical component.

| Baseline commit | Evidence | What remained |
|---|---|---|
| [803a52e](https://github.com/Auenchanters/SMC/commit/803a52e) | 23 research and template files, 1,711 added lines | M13–M20 described a future implementation. The push added no executable simulator path. |
| [0d391ac](https://github.com/Auenchanters/SMC/commit/0d391ac) and [29cb8c2](https://github.com/Auenchanters/SMC/commit/29cb8c2) | README, diagrams and field-data guide | Data collection, validation and product integration |
| [ef99705](https://github.com/Auenchanters/SMC/commit/ef99705) | Offline or model-backed debrief and health checks | Farm-linked reports, restore workflow and operational testing |
| [97b30f9](https://github.com/Auenchanters/SMC/commit/97b30f9) and [2987c00](https://github.com/Auenchanters/SMC/commit/2987c00) | Calibration, mock transport, irrigation export, hardware design, viewer and Space improvements | Physical probes, field trials and controller integration |

**Still running.** GitHub recorded successful [push CI](https://github.com/Auenchanters/SMC/actions/runs/52108076359), [push benchmark](https://github.com/Auenchanters/SMC/actions/runs/52108076234) and three scheduled runs on that revision. [Scheduled run 109](https://github.com/Auenchanters/SMC/actions/runs/52716721879) had eight task artefacts. The workflow's hard checks cover crashes, contacts, frozen files and baseline regressions. A green workflow does not certify research superiority.

The [public Space](https://huggingface.co/spaces/Auenchanters/SMC) returned nine scenarios via [its run endpoint](https://auenchanters-smc.hf.space/api/runs?limit=1) and HTTP 200 for the [example scene](https://auenchanters-smc.hf.space/api/example/scene.json). The host can sleep. A metadata request timed out during a recheck, while both application endpoints responded. The local version has 14 selectable fields including five new India scenarios. No remote branch or Space was updated.

## Milestone audit after the local work

| Milestone | Working software and evidence | Remaining acceptance work |
|---|---|---|
| M0–M12 | Existing simulation, planner, sensor, benchmark, dashboard, replay, weather and learned comparison policy. Original geometry and v1 scores retained. | Independent validation of soil, probe and motion parameters. A better average on a few tasks does not clear the full benchmark. |
| M13 · India profiles | Five soils, ten crop configurations, five composed V3 scenarios and ordered multi-parent YAML. [Profile tests](../tests/test_india_profiles.py) cover 20 ten-stop runs and reject V3 on the two narrow layouts. [Kolkata calibration script](../scripts/calibrate_ecoirrigate.py) ran on both farms. | The software checks pass. Plant dimensions, failure rates and soil values remain estimates. Onion and capsicum are alternative chassis approximations. |
| M14 · Field geometry | [Field loading](../src/agrisim/field.py), [route planning](../src/agrisim/planning.py) and [safety](../src/agrisim/safety.py) accept local polygons, stems, curved lanes, obstacles, and bounded arrays. The pond test excluded the blocked lane. | An obstructed lane is excluded as a whole. Curved boundaries and obstacles need complete support in the renderer, cell scoring and irrigation area calculations. Never rely on the artwork for clearance. |
| M15 · Estimation and hydrology | Optional [external drift kriging](../src/agrisim/mapping.py) uses ridge regularisation and spatial residuals. [Two-layer water balance](../src/agrisim/weather.py) supports upward flow and crack bypass. [Synthetic tests](../tests/test_real_world_loading.py) require a lower error in ≥27/30 seeds for each of two informative signals and storage closure within 10⁻⁹ mm over 24 h. | Lane-centre samples alone can give a constant row-distance predictor. The planner still uses its existing acquisition model. Check the benefits with lateral samples and Indian soil data. |
| M16 · Site priors | [NASA POWER input](../src/agrisim/farm2sim/priors.py), offline cache, 336 hourly observations, screening estimate of reference evaporation and a runnable uniform initial raster. Tested with two locations. | SoilGrids, validated local hydraulic functions, complete radiation balance, terrain flow, irrigation history, satellites, alternate providers and polygon-dependent spatial priors remain open. |
| M17 · Image conversion | [Build and check](../src/agrisim/farm2sim/package.py) accept aligned north-up horizontal RGB rows at 1–5 cm/px, manual UTM origin and optional aligned elevation array. Emit a hashed world, preview, geometry, vegetation covariate and audit. The synthetic 3 cm test catches a 20° slope. | Requires manual row alignment, headlands, stems and obstacle checks. No general GeoTIFF reprojection, reliable curved row extraction from imagery, DSM canopy separation, thermal workflow or external WeedMap validation. Inspect the audit even when hashes pass. |
| M18 · Guided walk | [Handheld CLI](../src/agrisim/walk.py) resumes from valid and failed CSV attempts and proposes a next point. Calibration reads direct paired VWC or net wet/dry masses and dry bulk density. | A real plot, operator, calibrated probe, force measurements and paired cores are required before publishing a measured Kolar profile. The CSV workflow has no navigation hardware. |
| M19 · Benchmark v2 | [Pilot](../benchmarks/v2/README.md) completed 200 surveys on five simulated profiles. Scores include map RMSE, dry F1, contacts, CPU time and asymmetric error in proposed water volume. | Measured replay tasks, correlated positioning drift, longer lookahead, embedded timing, independent yield measurements and a locked v2 protocol are open. |
| M20 · Operator workflow | [Irrigation export](../src/agrisim/irrigation.py) now uses the scenario's rated emitter settings and can flag weak responses against paired neighbours. [Offline notes](../src/agrisim/advisor.py) in five languages use the probe success threshold and inspection IDs. | Local language review and a labelled blockage trial are needed. No voice service, WhatsApp delivery, OEM valve adapters, power-loss recovery, multi-rover coordination or ROS 2 bridge. |

### Production phases and original IDT scope

- **Phases 0 and 7.** The opt-in [SQLite archive](../src/agrisim/archive.py) stores farms, fields, missions, probe readings, track points, zones, plans, events and file hashes. Two actual demo missions were imported, backed up, restored and verified. Tests also relocate the originals and reject corrupt copies. Archive paths are local. Use the restore command to copy to another location. A packaged offline installer, scheduled backups, calibration age checks, mid-mission recovery and a run by a new operator remain outstanding.
- **Phases 1, 2 and 4.** Calibration currently requires one depth per fit. Database ingestion of heterogeneous field campaigns, calibrated hardware timing, real serial or MQTT trials and measured end-to-end replay remain open. The stream and mock transports in [robot.py](../src/agrisim/robot.py) exercise software interfaces. The 45 design checks cannot demonstrate traction or insertion force.
- **Phases 3 and 5.** The Console displays recorded debriefs. CLI offline summaries and optional model calls are available. The local archive is separate from the web run index. Role-based access, per-farm permissions, sync conflict handling, per-mission model accounting and a complete accessibility review remain open. Keep private farmer data off the public demo.
- **Phase 6.** Simulation saves a CSV and JSON schedule. Runtime assumes the first configured irrigation event describes a line. Explicit flow and spacing options override that rating. Without an event, nominal defaults are 1 L/h and 0.5 m. Unknown pressure, actual discharge and root depth can change the result. A grower or agronomist must review the assumptions.
- **Original concept.** [Project context](../context.md) includes disease imaging and nutrient recommendations. This milestone only supports a soil-moisture survey. No validated pH, NPK, pathogen, pesticide or nutrient diagnosis is available. The interview activity provides prompts. The team still needs documented user evidence.

## Evidence behind the recommendation

**Reproducibility.** The working tree passed 245 local tests, Ruff checks and formatting, mypy for Windows and Linux targets, the licence check and `agrisim doctor` on 29 configurations. The hardware design audit passed 45/45 checks. The local browser produced the recorded run and a matching readings download. The PowerPoint was reopened and exported in desktop PowerPoint. Its embedded MP4 matches the standalone file byte for byte. A projector and audio check in the actual venue remains necessary.

**Frozen v1.** The same comparison key `opt-2026-12-22` yielded 1,920 quick-suite rows matching the earlier results apart from compute time. No frozen files changed. The score was **60.0**, with 95% interval **46.0 to 74.1**, on a scale anchored by random and a privileged oracle. No task metric cleared the requirement to beat every baseline after multiple-comparison correction (0/12). The README's older 75.2 is a separate full-tier run with more tasks. Treat the numbers as different experiments.

| Public subset, 16 fields per task | Planned RMSE | Coverage RMSE | Planned F1 | Coverage F1 |
|---|---:|---:|---:|---:|
| Demo, 30 | 0.03325 | 0.03336 | 0.323 | 0.193 |
| V2 rover, 30 | 0.03318 | 0.03336 | 0.320 | 0.193 |
| Hard soil, 60 | 0.03546 | 0.03646 | 0.309 | 0.208 |
| Rain, 60 | 0.02866 | 0.02997 | 0.323 | 0.075 |

**India comparison.** On 50 matched simulated fields per combination, planned survey with ordinary kriging averaged 0.528 dry F1 against 0.513 for spatial coverage, with RMSE 0.04961 against 0.04947. Adding external drift brought planned F1 to 0.557 and raised RMSE to 0.04981. Retain ordinary kriging as the default and test the decision value of new covariates separately. No simulated contacts occurred. All 200 missions count, including six with no overlap score available from ordinary precision and recall. The benchmark's set-based F1 scored these as zero. The [pilot notes](../benchmarks/v2/README.md) explain the loss and its comparator.

**Kolar, seed 7.** Planned survey returned 25/30 readings, zero contacts, RMSE 0.0489 and dry F1 0.493. The simulation flagged every row. Comparing equal budgets, spatial coverage found a larger fraction of dry cells, 66.3% vs 51.4%, and finished earlier. Weather and simulated irrigation evolve over the route. Compare again at equal time before drawing conclusions about efficiency.

**Kolkata records.** [EcoIrrigate v1](https://data.mendeley.com/datasets/8x4v7yy3ds/1) provided 21,312 records across two farms. For each farm, we fit raw ADC to the published VWC on the first 70% and evaluated the last 3,197 readings. The biases were 0.00141 and 0.00119 m³/m³. Bias-removed RMSE was 0.00919 and 0.00798. Both slope flags fired. Agreement with the dataset's own calibrated column cannot establish probe accuracy or physical drift against independent soil cores.

**Weather check.** [NASA POWER hourly data](https://power.larc.nasa.gov/api/temporal/hourly/point) for 1–14 March 2025 gave 1 mm rain at Kolar and 0 mm at Nashik. The implementation follows the hourly structure in [FAO-56](https://www.fao.org/4/x0490s/x0490s.pdf#page=95) with an approximate radiation term that omits net longwave. Without farm irrigation records, start-up VWC approached the assumed wilting points (0.0903 and 0.2200). Only 3 and 5 of 10 simulated probes succeeded respectively. These are stress tests, separate from the Kolar demo. Do not infer either farm's measured moisture from regional weather.

## Competitors and equipment alternatives

The sources below describe advertised features or published research. No vendor performance or return-on-investment claims were independently tested.

| Alternative | What is already available | Gap and consequence for AgriRover |
|---|---|---|
| [NEERX SHOOL](https://www.neerx.in/shool) | Offline geotagged field observations | A portable sensor is a direct alternative. Demonstrate that selecting the next point adds value over a fixed grid. |
| [Fyllo](https://www.fyllo.in/solutions) | Root-zone monitoring, weather and crop-specific irrigation guidance | We lack continuous local measurements. Pair fixed stations with a walk to measure spatial variation. |
| [FasalJet](https://www.fasal.co/fasal-jet-irrigation-automation-system) | Phone control of pumps and drip valves | Our schedule is a file. A real controller needs verified commands, pump interlocks, pressure checks and recovery tests. |
| [Netafim GrowSphere](https://www.netafim.com/en/digital-farming) | Irrigation and fertigation monitoring, operation and alerts | Our demonstration covers a single mission. Operations need continuous telemetry and alarms. |
| [SoilOptix](https://soiloptix.com/what-is-soiloptix/our-technology/) | A field scan combined with calibration samples maps topsoil properties | Different target properties. The transferable lesson is to reserve independent reference samples for map validation. |
| [AgriOne research](https://meetingorganizer.copernicus.org/EGU26/EGU26-5265.html) | Physical robotic soil sampling trials | Mechanical sampling already exists in research. Show a repeatable gain in dry-area detection per minute and test the probe in local soil. |

The practical product hypothesis is a guided irrigation inspection that an operator can carry out with a handheld probe. Ask growers how they currently identify blocked lines and how much time a check takes. Compare the proposed walk with their current method, a fixed grid and a stationary sensor. A commercial decision needs repeat use, time saved, cost per visit and purchase intent. No verified payback period is available.

## Feasibility and decision gates

1. **Now.** Present the simulator, show a failed reading and disclose the Partial verdict. The field model has a 1.50 m row pitch and simulated canopy radius up to 0.30 m, leaving 0.90 m nominal clearance. V3 requires approximately 0.596 m. At 1.20 m pitch the nominal margin falls to about 4 mm. Reject narrow or overgrown rows until surveyed.
2. **Before fabrication.** Request a supervised plot, dry and wet insertion tests, paired reference cores and measured emitter rates. The [student kit in the India plan](india_farm2sim_rd/02_INDIA_CROPS_SOILS_AND_FIELD_CAMPAIGN.md) is a planning estimate of ₹18,000–₹24,000, subject to quotes and access to laboratory equipment. Collect 120–150 attempts including refusals, 15–20 paired cores and cross-row measurements. Hold out independent points before fitting. Use the 0.03 m³/m³ probe ubRMSE target separately from the 0.035 map RMSE target. A small core sample is a pilot, with further replication needed across moisture levels and farms.
3. **Before a physical pilot.** Follow [S0](../hardware/rover-v3/S0_BENCH_PROTOCOL.md) through the documented mechanical, electrical and canopy checks. Validate a stop on lost communication and test hand intervention. A proposed 0.30 m lateral reach, field positioning and multi-robot operations remain later research.
4. **Before advising a grower.** Meter actual water, compare controlled paired plots and document crop response. Review translations with local speakers. A weak post-irrigation signal can reflect soil variation or measurement error. Confirm blockage in person.

[Commands, CSV formats and recovery steps](IDT_OPERATIONS.md)
# 🗺️ Project Roadmap: Simulation to Physical Rover

This roadmap outlines the transition from the software prototype to a physical, autonomous soil-moisture survey rover.

## Phase 1: Software Baseline (Complete ✅)
- [x] Core Simulator (`agrisim`) developed.
- [x] Precision Probing Policies implemented.
- [x] Local AI Agronomist (`write_debrief.py`) integrated.
- [x] 3D Replay Visualization system functional.

## Phase 2: Stage 0 Bench Rig & Real Field Calibration (Weeks 1-3)
Before cutting metal for the full field rover, replace simulator placeholders with measured data (`research.md §13` & `hardware/rover-v3/blueprints/sheet-3.svg`):
- **Week 1: Real Field Campaign (Handheld FDR/TDR Probe)**
    - Collect 100–150 handheld moisture readings plus row-to-lane transects on one drip-irrigated tomato plot.
    - Measure dry-crust cone resistance (MPa), wet-clay pull-out force (N), and oven-dried bias samples.
    - Note: `$4` capacitive v1.2 probes (`prototype_kit_bom.csv`) are used ONLY for indoor ADC/wiring bench tests, never for agronomic ground truth (RMSE 4.5–4.9%, 6.5–16% unit variation).
- **Week 2: Bench Electronics & Telemetry Pipeline (`$266` kit)**
    - Assemble the Raspberry Pi 5 bench test rig to validate `probes.csv` / `metrics.json` logging, E-stop contactor logic, and offline `write_debrief.py` sync.
- **Week 3: Soil-Bin & Wiper Endurance Gate (S0)**
    - Test 1,000+ wiper strokes in wet clay/sand and confirm ballscrew insertion force & wiper life before machining AgriRover V3.

## Phase 3: AgriRover V3 Build & Field Gates S1-S3 (Weeks 4-8)
- **S1 CAD & FEA**: Import `hardware/rover-v3/model.mjs` dimensions (`640 × 392 × 672 mm`, `34.1 kg`, `$3,145` parts estimate) into FreeCAD/SolidWorks for GD&T, weld symbols, and 3g bump FEA.
- **S2 Electrical & Thermal Bench**: Verify dual-pole E-stop break under loaded stall, regen clamp, 50°C thermal soak, and isolated RS485 FDR probe wiring.
- **S3 Field Canopy & Mission Demo**: Verify `672 mm` tower clearance in staked tomato rows and run end-to-end `Plan -> Drive -> Probe (100 mm) -> Rule-Checked AI Debrief -> 3D Replay`.

## Phase 4: Service Economics & Scale (Future)
- Validate per-acre irrigation-audit economics (Robotics-as-a-Service model, since a ~1.15 ha farm cannot own a `$3k+` rover).
- Integrate RTK-GNSS, valve-controller irrigation plan exports, and multi-robot coordination.

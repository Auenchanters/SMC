# 🚀 Project Pitch: AI-Driven Autonomous Soil-Moisture Survey System

## The Problem
Traditional soil moisture monitoring is either too coarse (satellite) or too labor-intensive (handheld). Current robotic solutions are expensive and often fail to map "dry-zone" anomalies accurately, leading to uneven irrigation and crop loss.

## Our Solution: `agrisim` + AI Agronomist
We have developed a full-stack software prototype that simulates a precision rover mission. The system doesn't just collect data; it **analyzes it using a local Large Language Model (LLM)** to provide actionable agricultural advice.

### Core Innovations (The "Proof of Concept")
1. **Safe-Path Simulation**: A pure-Python simulator that ensures zero plant contacts.
2. **Decision-Focused Probing**: Using `planned_survey` to target the most uncertain dry zones.
3. **AI Mission Debrief**: An AI Agronomist that transforms raw telemetry (RMSE, VWC) into a professional executive report for farm managers.

## The "ROI" for the College
By funding a staged hardware & field-validation phase, the college will ground this simulation in real soil data before machining a full field rover:
- **Academic Impact**: Research on "Decision-Focused, Lane-Constrained Informative Path Planning" and "Grounded Local-LLM Telemetry Debriefing."
- **Resource Efficiency**: On the frozen 64-field `agribench v1` full tier (`6690e33`), `planned_survey` has the highest overall score (**75.2** [70.6, 80.7]) and beats every baseline on dry-zone F1 in 7/8 tasks, while tying simple spatial coverage on overall RMSE/CRPS (status: `below_sota`). Every tomato-field soil parameter is still a placeholder, so **Stage 0 real handheld field data comes first**.
- **Two-Stage Hardware Budget**:
  1. **Stage 0 Bench & Field Calibration Rig** ([prototype_kit_bom.csv](prototype_kit_bom.csv), `$266` electronics bench kit + a soil-calibrated handheld reference moisture probe): collects 100–150 real tomato-plot readings and validates electronics/logging. Note: `$4` capacitive v1.2 probes are for bench wiring tests only (4.5–4.9% RMSE, 6.5–16% unit spread; `research.md §13`).
  2. **AgriRover V3 Field-Ready Prototype** ([../../hardware/rover-v3/DESIGN.md](../../hardware/rover-v3/DESIGN.md), `$3,145` parts estimate, 34.1 kg, 100 mm 3-rod 17-4PH FDR probe, IP66 desert-hardened, 45/45 automated design checks passing): machined only after Stage 0 soil-bin & field gates pass.

## Prototype Demo Workflow
1. **Simulation**: Rover executes a lane-constrained survey (`agrisim run`).
2. **Telemetry**: Logs `metrics.json`, `probes.csv`, and `scene.json`.
3. **AI Analysis**: Local Qwen 3.5 (`qwen3.5:4b`) generates a rule-checked `debrief.md` grounded in `configs/verdict_rules.yaml`.
4. **Visualization**: Interactive 3D Replay of the Rover V3 mission.

**Current Status**: Software simulator, `agribench`, 3D Rover V3 replay, and rule-checked AI debrief working | Zero own field data yet | Rover V3 parametric design audited (45/45), pending S0–S3 bench/field validation gates.
**Immediate Need**: Soil-calibrated handheld FDR/TDR probe + tomato plot access (Stage 0), followed by bench kit (`$266`) and S0–S3 validation toward AgriRover V3 (`$3,145`).

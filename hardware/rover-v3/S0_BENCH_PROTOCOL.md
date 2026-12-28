# AgriRover V3 — Pre-Manufacturing Validation Protocol (Gates S0–S3)

Every pass/fail criterion below is derived directly from [`model.mjs`](model.mjs) and [`CALCULATIONS.md`](CALCULATIONS.md). **Do not order CNC frame machining or production enclosures until Gate S0 passes.**

## Gate S0 — Soil Bin, Probe Insertion & Wiper Endurance Rig
*Goal: replace all `[A]` soil-force and wiper-life assumptions with measured data from the target soil.*

| Check | Procedure | Pass Criterion (from `model.mjs`) |
|---|---|---|
| **S0.1 Dry crust force** | Push a 3-rod Ø3.5 mm 17-4PH H900 test head to `100 mm` depth in dried local tomato-bed soil (×20 strokes) with a 500 N inline load cell. | Peak insertion force ≤ `258 N` (15° slope chassis lift-off limit) and ≤ `280 N` actuator rating; zero permanent rod bend (`294.4 N` single-rod buckling limit). |
| **S0.2 Wet clay pull-out** | Insert to `100 mm` in saturated clay/loam, dwell `5 s`, extract at `20 mm/s` (×20 strokes). | Peak pull-out force ≤ `220 N` actuator pull rating (model estimate: `107.5 N`). |
| **S0.3 Wiper & cartridge life** | Cycle side-sliding PU wiper cartridge + 5-bar pulsed air (`0.4 s`) + 4-bar water jet (`2 mL` / `0.4 s`, `8.49 m/s`) across `1,000` muddy strokes. | Post-clean air reading stays within `±0.02 VWC` of dry-air baseline on ≥ 98% of strokes; zero binding in `+52 mm` lateral slide rail. |
| **S0.4 Reference soil calibration** | Take 100–150 handheld FDR readings + 10–20 oven-dried gravimetric cores in one drip-irrigated tomato plot; ingest with `uv run agrisim calibrate`. | Fitted probe bias, noise std, hard-soil failure threshold, and variogram range committed to a calibrated scenario YAML (`# MEASURED`). |

## Gate S1 — Detailed 3D STEP CAD & Structural FEA
*Goal: convert parametric `model.mjs` envelope (`640 × 392 × 672 mm`, `34.10 kg`) into machine-ready STEP + drawings.*

- [ ] Export native assembly in FreeCAD or SolidWorks with ISO 2768-m tolerances, GD&T datums on rocker pivots (`H7/h6`), weld/fillet callouts, and A4-80 / Nord-Lock fastener stackups.
- [ ] Verify 3g vertical bump + `150.5 N` lateral skid FEA on 5 mm 6061-T6 side plates (analytic static FoS = `8.17`; FEA target ≥ `2.0` under 3g peak) and slotted 4140 differential forks.
- [ ] Confirm Chainflex continuous-flex cable bend radius through hollow OD30/ID22 stainless pivot shafts across `±15°` twist (`100,000` cycles).

## Gate S2 — Electrical Protection, E-Stop & 50°C Thermal Soak
- [ ] **Fault coordination:** Measure worst-case stall/climb draw at `32.4 V` cutoff (`≤ 30.25 A`), confirm `40 A` active-balance BMS trips cleanly below `45 A` main fuse, and confirm regen clamp prevents DC bus overvoltage (> `44.5 V`) during downhill stops.
- [ ] **E-stop break under load:** Hit latching mushroom E-stop while ballscrew is pushing `200 N` and wheels are driven; verify dual-pole contactor opens all actuator rails in `< 50 ms` while `130 J` supercap UPS keeps CM5 alive for `≥ 10 s` clean log flush.
- [ ] **50°C desert chamber soak:** Run `20 W` compute load + `18 W` FOC load under `1000 W/m²` radiant lamp at `50°C` ambient for 2 hours. Pass: internal compute & FOC temps `< 75°C` (model estimate: `65.5°C` / `66.5°C`); battery charge interlock blocks charging above `50°C`.
- [ ] **Galvanic isolation:** Verify ≥ `1 kV` isolation between chassis/drive negative and RS485 soil probe bus while rods are immersed in saline water.

## Gate S3 — Target Farm Canopy & First Autonomous Row Trial
- [ ] Measure lowest tomato trellis wires, stakes, and foliage overhang across 5 rows (`1.2 m` nominal spacing) against Rover V3's `392 mm` track width and `672 mm` tower top height.
- [ ] Run tethered mock-to-real transport dry run (`agrisim robot-run`) verifying link-loss watchdog stops rover within 1 control step (`≤ 100 ms`), zero plant contacts, and byte-accurate log ingestion back into `agrisim view`.

# AgriRover V3 — Engineering Calculations

Generated directly from `hardware/rover-v3/model.mjs`. Do not edit by hand; run `node hardware/rover-v3/calc.mjs`.

## 1. Envelope, Mass & Stability
- Overall dimensions: **640 × 392 × 672 mm** (L × W × H)
- Belly clearance: **150 mm**, beam clearance: **182.5 mm**
- Wheelbase / Track: **340 mm / 336 mm**
- Total realistic as-built mass: **34.10 kg** (**334.5 N**)
- Centre of gravity: **(-17.0, -2.6, 213.2) mm**
- Roll / Fwd pitch / Back pitch limits: **37.8° / 41.3° / 35.7°**
- Braking limit: **0.88 g**
- Row clearance (1.2 m row, 0.30 m canopy = 0.600 m clear): fits with **50 mm** safety margin + tracking allowance (0.596 m needed <= 0.600 m).

## 2. Slotted-Yoke Rocker-Differential Kinematics
| Metric | Rest (0°) | Max twist (15°) | Margin / Limit |
|---|---:|---:|---|
| Step height absorbed | 0.0 mm | 88.0 mm | Bump stop @ ±15° |
| Differential bar angle | 0.00° | 14.93° | Clears lid by 20.0 mm |
| Fork slot X slide | 0.00 mm | 4.09 mm | Slot ±8 mm |
| Pin axial Y float | 0.00 mm | 3.93 mm | Pin ±6 mm |
| Rigid link length error | **0.00 mm** | **0.00 mm** | Zero telescoping |
| Front tyre → scan beam | 26.0 mm | 31.8 mm | Includes +10 mm mud |

## 3. Traction & Structural Integrity (6061-T6 (5 mm side plates, 4 mm gussets/decks), ISO 2768-m)
- Soft tilled loam (`μ = 0.45`, `c_rr = 0.16`): max drive **150.5 N**, rolling resist **53.5 N**, climbable grade **16.2°**
- Side-plate bending stress (5 mm 6061-T6, no pivot holes, 1× skid load): **33.8 MPa** (yield **276 MPa**, FoS **8.17**)
- Double-supported stub axle shear (Ø16 mm): **0.21 MPa**
- Dual Ø12 mm hardened steel Y-rail deflection at 220 N: **0.10 mm**

## 4. Soil Probe Mechanics (100 mm depth)
- Moist insertion force: **67.6 N**
- Hard dry desert crust insertion force (4.5 MPa cone): **228.8 N**
- Wet clay pull-out adhesion + suction: **107.5 N**
- Usable chassis lift-off weight: **267.6 N** (flat), **258.5 N** (15° cross-slope)
- Ballscrew actuator (5:1 geared NEMA 17 closed-loop w/ brake + 500 N load cell): **280 N** push / **220 N** pull
- Rod Euler buckling (Ø3.5 mm 17-4PH, K=2, L=110 mm): **294.4 N** single rod / **883.2 N** combined (3 rods)

## 5. Pulsed Air-Knife & Water-Spray Cleaning
- Air reservoir: **0.6 L Al tank** (8 bar rated, 5 bar op), **0.4 s** pulsed blowdown (`6.0 → 3.5 bar abs`)
- Air mass per pulse: **1.63 g**; recharge time on **25 W** filtered mini-compressor: **11.3 s**
- Water spray: **2 mL** in **0.4 s** through 3× Ø0.5 mm flat-fan nozzles → **8.49 m/s** jet velocity
- Tank autonomy: **1000 mL** supports **5 surveys** (60 stops, 15% wet share + 150 mL dock rinse)

## 6. Volumetric Packaging (<= 78% target)
| Compartment | Inner Vol (L) | Used Vol (L) | Fill % |
|---|---:|---:|---:|
| Rear battery bay (IP66) | 3.16 | 2.15 | 68.1% |
| Front wet bay (isolated) | 1.62 | 1.22 | 75.4% |
| Front dry FOC bay (IP66) | 1.42 | 0.85 | 59.8% |
| Top compute box (IP66 finned) | 2.09 | 1.42 | 67.9% |

## 7. Desert Thermal Budget (50°C ambient, white double-skin shade roof)
- IP66 finned compute box (`20 W` avg): **65.5°C** (limit **75°C**)
- IP66 finned front dry FOC bay (`18 W` avg): **66.5°C** (limit **75°C**)
- Battery charge / discharge thermal interlock: **≤ 50°C** charge / **≤ 60°C** discharge (plus 15 W cold-morning pad heater)

## 8. Electrical, Safety & Cycle Time
- Battery: **12S2P 32700 LiFePO4 (38.4 V nom, 12.0 Ah, 460.8 Wh)** (usable 70% = **322.6 Wh**)
- Worst-case current at 32.4 V cutoff: **30.25 A** < BMS **40 A** cont < Main fuse **45 A**
- E-stop cuts ALL actuators (drive, probe, Y-rail, scan arms, pumps): **YES**
- Hold-up UPS energy (10 s CM5 clean shutdown): **130 J** (5.5 V supercap module)
- Realistic energy per 60-stop survey: **48.5 Wh** → **6.7 surveys/charge**
- Cycle time: **21.3 s** base; **23.9 s** avg @ 15% wet (honestly includes Level 2 retry + Level 3 wash)

## 9. Prototype BOM Estimate (single-unit USD, excludes labor/shipping)
| Item | Qty | Unit ($) | Total ($) |
|---|---:|---:|---:|
| 4x IP65 planetary geared hub motors + 8.5x2.2" foam tyres + 1000 CPR encoders | 4 | 145 | 580 |
| CNC 6061-T6 frame plates, rocker beams, yokes, bumpers, canopy | 1 | 420 | 420 |
| Differential cross-bar, GE10ES-2RS, 4140 slotted forks, seals, boots | 1 | 140 | 140 |
| 12S2P 32700 LFP cells + 40 A active-balance BMS + heater + fuse + contactor | 1 | 310 | 310 |
| 2x dual IP67 BLDC FOC controllers + regen clamp | 2 | 115 | 230 |
| Industrial CM5 + carrier + MCU + 5.5 V supercap UPS + LoRa/4G + GNSS | 1 | 340 | 340 |
| IP66 finned die-cast enclosures + 12x M12/Deutsch DT bulkheads + Chainflex | 1 | 210 | 210 |
| 1204 ballscrew actuator + 5:1 NEMA17 closed-loop w/ brake + dual bellows + 500 N load cell | 1 | 240 | 240 |
| 3-rod Ø3.5 mm 17-4PH H900 FDR soil probe (isolated RS485, 110 mm rods) | 1 | 135 | 135 |
| Side-sliding wiper cartridge + 0.6 L Al air tank + 25 W compressor + 1.0 L water system | 1 | 185 | 185 |
| 2D IP65 lidar + ultrasonic/whisker ground sensor + beacon/buzzer + e-stop | 1 | 260 | 260 |
| A4-80 fasteners, Nord-Lock washers, seals, V-rings, gaskets, wire | 1 | 95 | 95 |
| **Total** | | | **$3,145** |

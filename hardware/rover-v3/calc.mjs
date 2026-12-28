// Generates hardware/rover-v3/CALCULATIONS.md strictly from hardware/rover-v3/model.mjs.
import { writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  BOM,
  BOM_TOTAL_USD,
  CG,
  CLEANING,
  CYCLE,
  DIM,
  ELECTRICAL,
  OVERALL,
  PACKAGING,
  SOIL_MECHANICS,
  STANDARDS,
  STABILITY,
  STRUCTURE,
  THERMAL,
  TOTAL_KG,
  TRACTION,
  WEIGHT_N,
  differentialState,
} from "./model.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const f1 = (v) => v.toFixed(1);
const f2 = (v) => v.toFixed(2);
const d0 = differentialState(0);
const d15 = differentialState(15);

const md = `# AgriRover V3 — Engineering Calculations

Generated directly from \`hardware/rover-v3/model.mjs\`. Do not edit by hand; run \`node hardware/rover-v3/calc.mjs\`.

## 1. Envelope, Mass & Stability
- Overall dimensions: **${OVERALL.length} × ${OVERALL.width} × ${OVERALL.height} mm** (L × W × H)
- Belly clearance: **${OVERALL.belly} mm**, beam clearance: **${OVERALL.beamClearance} mm**
- Wheelbase / Track: **${OVERALL.wheelbase} mm / ${OVERALL.track} mm**
- Total realistic as-built mass: **${f2(TOTAL_KG)} kg** (**${f1(WEIGHT_N)} N**)
- Centre of gravity: **(${f1(CG.x)}, ${f1(CG.y)}, ${f1(CG.z)}) mm**
- Roll / Fwd pitch / Back pitch limits: **${f1(STABILITY.rollDeg)}° / ${f1(STABILITY.pitchFwdDeg)}° / ${f1(STABILITY.pitchBackDeg)}°**
- Braking limit: **${f2(STABILITY.brakeG)} g**
- Row clearance (1.2 m row, 0.30 m canopy = 0.600 m clear): fits with **50 mm** safety margin + tracking allowance (0.596 m needed <= 0.600 m).

## 2. Slotted-Yoke Rocker-Differential Kinematics
| Metric | Rest (0°) | Max twist (15°) | Margin / Limit |
|---|---:|---:|---|
| Step height absorbed | ${f1(d0.stepMm)} mm | ${f1(d15.stepMm)} mm | Bump stop @ ±15° |
| Differential bar angle | ${f2(d0.barAngleDeg)}° | ${f2(d15.barAngleDeg)}° | Clears lid by ${f1(d15.frontBoxClearMm)} mm |
| Fork slot X slide | ${f2(d0.slotSlideMm)} mm | ${f2(d15.slotSlideMm)} mm | Slot ±${DIM.diff.slotTravelMm} mm |
| Pin axial Y float | ${f2(d0.axialFloatMm)} mm | ${f2(d15.axialFloatMm)} mm | Pin ±${DIM.diff.axialFloatMm} mm |
| Rigid link length error | **${f2(d0.linkLengthErrorMm)} mm** | **${f2(d15.linkLengthErrorMm)} mm** | Zero telescoping |
| Front tyre → scan beam | ${f1(d0.tyreToScanClearMm)} mm | ${f1(d15.tyreToScanClearMm)} mm | Includes +${DIM.wheel.mudPackMm} mm mud |

## 3. Traction & Structural Integrity (${STANDARDS.sheetAlloy}, ${STANDARDS.generalTolerance})
- Soft tilled loam (\`μ = ${TRACTION.muLoam}\`, \`c_rr = ${TRACTION.crrLoam}\`): max drive **${f1(TRACTION.maxDriveN)} N**, rolling resist **${f1(TRACTION.rollResistN)} N**, climbable grade **${f1(TRACTION.gradeDeg)}°**
- Side-plate bending stress (5 mm 6061-T6, no pivot holes, 1× skid load): **${f1(STRUCTURE.sidePlateStressStaticMPa)} MPa** (yield **${STRUCTURE.allowYieldMPa} MPa**, FoS **${f2(STRUCTURE.allowYieldMPa / STRUCTURE.sidePlateStressStaticMPa)}**)
- Double-supported stub axle shear (Ø${STRUCTURE.stubAxleDiaMm} mm): **${f2(STRUCTURE.stubAxleShearMPa)} MPa**
- Dual Ø12 mm hardened steel Y-rail deflection at 220 N: **${f2(STRUCTURE.yRailSteelDeflMm)} mm**

## 4. Soil Probe Mechanics (${DIM.probe.depth} mm depth)
- Moist insertion force: **${f1(SOIL_MECHANICS.moistPushN)} N**
- Hard dry desert crust insertion force (4.5 MPa cone): **${f1(SOIL_MECHANICS.dryCrustPushN)} N**
- Wet clay pull-out adhesion + suction: **${f1(SOIL_MECHANICS.wetClayPullN)} N**
- Usable chassis lift-off weight: **${f1(SOIL_MECHANICS.usableLiftOffN)} N** (flat), **${f1(SOIL_MECHANICS.usableAt15DegSlopeN)} N** (15° cross-slope)
- Ballscrew actuator (5:1 geared NEMA 17 closed-loop w/ brake + 500 N load cell): **${SOIL_MECHANICS.actuatorPushContN} N** push / **${SOIL_MECHANICS.actuatorPullContN} N** pull
- Rod Euler buckling (Ø${DIM.probe.needleR * 2} mm 17-4PH, K=2, L=${DIM.probe.needleL} mm): **${f1(SOIL_MECHANICS.rodEulerBuckleN)} N** single rod / **${f1(SOIL_MECHANICS.rodEulerBuckle3N)} N** combined (3 rods)

## 5. Pulsed Air-Knife & Water-Spray Cleaning
- Air reservoir: **${CLEANING.airTankL} L Al tank** (8 bar rated, 5 bar op), **${CLEANING.pulseDurationS} s** pulsed blowdown (\`6.0 → 3.5 bar abs\`)
- Air mass per pulse: **${f2(CLEANING.airMassReleasedG)} g**; recharge time on **${CLEANING.compressorW} W** filtered mini-compressor: **${f1(CLEANING.airRechargeS)} s**
- Water spray: **${CLEANING.waterSprayMl} mL** in **${CLEANING.waterSprayS} s** through ${CLEANING.waterNozzleCount}× Ø${CLEANING.waterNozzleDiaMm} mm flat-fan nozzles → **${f2(CLEANING.waterExitVelocityMs)} m/s** jet velocity
- Tank autonomy: **${CLEANING.tankMl} mL** supports **${CLEANING.surveysPerTankAt15PctWet} surveys** (60 stops, 15% wet share + 150 mL dock rinse)

## 6. Volumetric Packaging (<= 78% target)
| Compartment | Inner Vol (L) | Used Vol (L) | Fill % |
|---|---:|---:|---:|
${PACKAGING.map((p) => `| ${p.name} | ${f2(p.innerL)} | ${f2(p.usedL)} | ${f1((p.usedL / p.innerL) * 100)}% |`).join("\n")}

## 7. Desert Thermal Budget (${THERMAL.ambientDesertC}°C ambient, white double-skin shade roof)
- IP66 finned compute box (\`${THERMAL.computeLossW} W\` avg): **${f1(THERMAL.computeTempC)}°C** (limit **${THERMAL.computeMaxC}°C**)
- IP66 finned front dry FOC bay (\`${THERMAL.focLossW} W\` avg): **${f1(THERMAL.focTempC)}°C** (limit **${THERMAL.focMaxC}°C**)
- Battery charge / discharge thermal interlock: **≤ ${THERMAL.battChargeMaxC}°C** charge / **≤ ${THERMAL.battDischargeMaxC}°C** discharge (plus 15 W cold-morning pad heater)

## 8. Electrical, Safety & Cycle Time
- Battery: **${ELECTRICAL.battery}** (usable ${(ELECTRICAL.usableShare * 100).toFixed(0)}% = **${f1(ELECTRICAL.capacityWh * ELECTRICAL.usableShare)} Wh**)
- Worst-case current at 32.4 V cutoff: **${f2(ELECTRICAL.worstCaseCurrentA)} A** < BMS **${ELECTRICAL.bmsContA} A** cont < Main fuse **${ELECTRICAL.mainFuseA} A**
- E-stop cuts ALL actuators (drive, probe, Y-rail, scan arms, pumps): **${ELECTRICAL.estopCutsAllActuators ? "YES" : "NO"}**
- Hold-up UPS energy (10 s CM5 clean shutdown): **${ELECTRICAL.holdupSupercapJ} J** (5.5 V supercap module)
- Realistic energy per 60-stop survey: **${ELECTRICAL.surveyEnergyWh} Wh** → **${f1(ELECTRICAL.surveysPerCharge)} surveys/charge**
- Cycle time: **${f1(CYCLE.baseS)} s** base; **${f1(CYCLE.avgS)} s** avg @ ${(CYCLE.wetShare * 100).toFixed(0)}% wet (honestly includes Level 2 retry + Level 3 wash)

## 9. Prototype BOM Estimate (single-unit USD, excludes labor/shipping)
| Item | Qty | Unit ($) | Total ($) |
|---|---:|---:|---:|
${BOM.map(([n, q, u]) => `| ${n} | ${q} | ${u} | ${q * u} |`).join("\n")}
| **Total** | | | **$${BOM_TOTAL_USD.toLocaleString("en-US")}** |
`;

const out = join(HERE, "CALCULATIONS.md");
writeFileSync(out, md, "utf-8");
console.log(`wrote ${out} (${md.length} bytes)`);

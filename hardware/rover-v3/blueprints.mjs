// Generates hardware/rover-v3/blueprints/sheet-1..3.svg + index.html strictly from model.mjs.
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  BOM,
  BOM_TOTAL_USD,
  CLEANING,
  CYCLE,
  DIM,
  ELECTRICAL,
  OVERALL,
  PACKAGING,
  SOIL_MECHANICS,
  STANDARDS,
  THERMAL,
  TOTAL_KG,
  differentialState,
} from "./model.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const OUT = join(HERE, "blueprints");
mkdirSync(OUT, { recursive: true });
const d15 = differentialState(15);

const frame = (num, title, body) => `<svg xmlns="http://www.w3.org/2000/svg" width="1188" height="840" viewBox="0 0 1188 840">
  <rect width="1188" height="840" fill="#ffffff"/>
  <rect x="20" y="20" width="1148" height="800" fill="none" stroke="#0f172a" stroke-width="2"/>
  <line x1="20" y1="74" x2="1168" y2="74" stroke="#0f172a" stroke-width="1.2"/>
  <text x="36" y="54" font-family="Segoe UI, sans-serif" font-size="22" font-weight="700" fill="#0f172a">AGRIROVER V3 · SHEET ${num}/3 — ${title}</text>
  <text x="1152" y="54" text-anchor="end" font-family="Segoe UI, sans-serif" font-size="12" fill="#475569">${STANDARDS.generalTolerance} · ${TOTAL_KG.toFixed(1)} kg · ${OVERALL.length}×${OVERALL.width}×${OVERALL.height} mm</text>
  ${body}
  <rect x="820" y="756" width="348" height="64" fill="#f8fafc" stroke="#0f172a" stroke-width="1"/>
  <text x="832" y="778" font-family="Segoe UI, sans-serif" font-size="11" font-weight="700" fill="#0f172a">TEAM AUENCHANTERS · SMC ROVER V3</text>
  <text x="832" y="796" font-family="Segoe UI, sans-serif" font-size="10" fill="#334155">Single source: hardware/rover-v3/model.mjs (pre-S0 bench sign-off)</text>
  <text x="832" y="810" font-family="Segoe UI, sans-serif" font-size="10" fill="#64748b">Alloy: ${STANDARDS.sheetAlloy}</text>
</svg>
`;

const s1 = frame(
  1,
  "CHASSIS, ROCKER-DIFFERENTIAL & PACKAGING",
  `
  <g font-family="Segoe UI, sans-serif" font-size="13" fill="#1e293b">
    <text x="40" y="108" font-weight="700" font-size="15">Slotted-Yoke Rocker Differential (Zero Telescoping Link Error)</text>
    <text x="40" y="132">• Twist bump stops: ±${DIM.diff.maxTwistDeg}° (${d15.stepMm.toFixed(1)} mm step height absorbed)</text>
    <text x="40" y="154">• Pin-in-slot X slide: ${d15.slotSlideMm.toFixed(2)} mm vs ±${DIM.diff.slotTravelMm} mm 4140 fork slot (EPDM boot sealed)</text>
    <text x="40" y="176">• Bar arc axial Y float: ${d15.axialFloatMm.toFixed(2)} mm vs ±${DIM.diff.axialFloatMm} mm GE10ES-2RS pin float</text>
    <text x="40" y="198">• Front tyre (+10 mm mud) → scan beam clearance: ${d15.tyreToScanClearMm.toFixed(1)} mm at 15°, ${differentialState(0).tyreToScanClearMm.toFixed(1)} mm at rest</text>
    <text x="40" y="220">• Hollow pivot shaft: OD 30 / ID 22 mm 17-4PH stainless (Igus Chainflex continuous-flex cable pass-through)</text>
    <text x="40" y="242">• Beam: solid CNC 6061-T6 15×65 mm (10 mm body gap, 16 mm tyre gap, zero weld fatigue)</text>

    <text x="40" y="294" font-weight="700" font-size="15">Isolated Packaging Volumes (Target ≤ 78% Fill)</text>
    ${PACKAGING.map((p, i) => `<text x="40" y="${322 + i * 24}">• ${p.name}: ${p.usedL.toFixed(2)} L / ${p.innerL.toFixed(2)} L (${((p.usedL / p.innerL) * 100).toFixed(1)}%)</text>`).join("\n    ")}

    <text x="40" y="454" font-weight="700" font-size="15">Desert Thermal &amp; Environmental Hardening</text>
    <text x="40" y="480">• Split white double-skin solar canopies (+${DIM.canopyRear.gap} mm ventilated air gap over compute, battery &amp; FOC)</text>
    <text x="40" y="504">• Zero top vents anywhere; IP66 die-cast finned Al compute (${THERMAL.computeTempC.toFixed(1)}°C @ 50°C amb) &amp; FOC (${THERMAL.focTempC.toFixed(1)}°C)</text>
    <text x="40" y="528">• Front wet bay isolated by sealed bulkhead + bottom drain hole; removable 1.0 L baffled HDPE tank</text>
    <text x="40" y="552">• Two 40 kg tubular lift handles + front/rear elastomer bumpers + mud scrapers behind every tyre</text>
  </g>`,
);

const s2 = frame(
  2,
  "PROBE TOWER, CLEANING CARTRIDGE & ELECTRICAL SAFETY",
  `
  <g font-family="Segoe UI, sans-serif" font-size="13" fill="#1e293b">
    <text x="40" y="108" font-weight="700" font-size="15">Geared Ballscrew Probe Tower (${DIM.probe.depth} mm Depth)</text>
    <text x="40" y="132">• 5:1 planetary geared NEMA 17 closed-loop stepper w/ holding brake + sealed 1204 rolled ballscrew</text>
    <text x="40" y="154">• Push / Pull rating: ${SOIL_MECHANICS.actuatorPushContN} N / ${SOIL_MECHANICS.actuatorPullContN} N vs ${SOIL_MECHANICS.dryCrustPushN.toFixed(0)} N dry crust &amp; ${SOIL_MECHANICS.wetClayPullN.toFixed(0)} N wet clay pull-out</text>
    <text x="40" y="176">• 500 N inline button load cell + Belleville stone-strike compliance (replaces StallGuard guessing)</text>
    <text x="40" y="198">• 3× Ø${DIM.probe.needleR * 2} mm 17-4PH H900 rods: ${SOIL_MECHANICS.rodEulerBuckleN.toFixed(0)} N single-rod Euler buckling (${SOIL_MECHANICS.rodEulerBuckle3N.toFixed(0)} N combined)</text>
    <text x="40" y="220">• Dual-end dust bellows + stainless strip seal covering BOTH above and below carriage</text>
    <text x="40" y="242">• Dual ground sensor: IP67 ultrasonic + mechanical whisker feeler (sun-immune vs VL53L1X)</text>

    <text x="40" y="294" font-weight="700" font-size="15">Side-Sliding Cleaning Cartridge &amp; Pulsed Air/Water Hydraulics</text>
    <text x="40" y="320">• Cartridge slides +${DIM.cartridge.slideStrokeMm} mm clear on Y-axis so Ø36 mm probe head NEVER forces open Ø3.5 mm wipers</text>
    <text x="40" y="344">• Pulsed air knife: ${CLEANING.airTankL} L 8-bar Al tank (5 bar op), ${CLEANING.pulseDurationS} s blast (${CLEANING.airMassReleasedG.toFixed(2)} g/pulse)</text>
    <text x="40" y="368">• ${CLEANING.compressorW} W IP65 mini-compressor (10 µm pleated intake filter) recharges in ${CLEANING.airRechargeS.toFixed(1)} s during drive</text>
    <text x="40" y="392">• Dedicated water spray: ${CLEANING.waterSprayMl} mL / ${CLEANING.waterSprayS} s → ${CLEANING.waterExitVelocityMs.toFixed(2)} m/s exit jet (vs v2's 0.42 m/s dribble)</text>
    <text x="40" y="416">• Cycle time: ${CYCLE.baseS.toFixed(1)} s base, ${CYCLE.avgS.toFixed(1)} s avg @ ${(CYCLE.wetShare * 100).toFixed(0)}% wet (includes Level 2 retry + Level 3 wash)</text>

    <text x="40" y="468" font-weight="700" font-size="15">Electrical Protection &amp; Safety Architecture</text>
    <text x="40" y="494">• ${ELECTRICAL.battery} — usable ${(ELECTRICAL.usableShare * 100).toFixed(0)}% (${(ELECTRICAL.capacityWh * ELECTRICAL.usableShare).toFixed(0)} Wh) ≈ ${ELECTRICAL.surveysPerCharge.toFixed(1)} surveys/charge</text>
    <text x="40" y="518">• Fault coordination: ${ELECTRICAL.worstCaseCurrentA.toFixed(2)} A worst-case (32.4 V) &lt; ${ELECTRICAL.bmsContA} A BMS &lt; ${ELECTRICAL.mainFuseA} A main fuse + branch PTCs</text>
    <text x="40" y="542">• Dual-pole E-STOP contactor cuts ALL drive, probe, Y-rail, scan-arm &amp; pump power (supercap UPS keeps CM5 alive 10 s)</text>
    <text x="40" y="566">• ${ELECTRICAL.connectorCount}× IP67 M12/Deutsch DT bulkheads strictly separating power/PWM from isolated RS485 probe</text>
    <text x="40" y="590">• Amber strobe + pre-move buzzer + &gt;20° IMU tilt interlock + regen braking clamp resistor</text>
  </g>`,
);

const s3 = frame(
  3,
  "BILL OF MATERIALS & PRE-FABRICATION GATES",
  `
  <g font-family="Segoe UI, sans-serif" font-size="12" fill="#1e293b">
    <text x="40" y="106" font-weight="700" font-size="14">Prototype BOM (Single-Unit USD Estimate; excl. shipping/labor)</text>
    ${BOM.map(([n, q, u], i) => `<text x="40" y="${136 + i * 26}">${String(i + 1).padStart(2, "0")}. ${n}</text><text x="860" y="${136 + i * 26}" text-anchor="end">×${q}</text><text x="980" y="${136 + i * 26}" text-anchor="end">$${u}</text><text x="1120" y="${136 + i * 26}" text-anchor="end" font-weight="600">$${q * u}</text>`).join("\n    ")}
    <line x1="40" y1="454" x2="1120" y2="454" stroke="#0f172a" stroke-width="1.2"/>
    <text x="40" y="476" font-weight="700" font-size="14">TOTAL PROTOTYPE PARTS</text>
    <text x="1120" y="476" text-anchor="end" font-weight="700" font-size="14">$${BOM_TOTAL_USD.toLocaleString("en-US")}</text>

    <text x="40" y="528" font-weight="700" font-size="14">Mandatory Pre-Manufacturing Validation Gates (Do Not Cut Metal First)</text>
    <text x="40" y="556">• S0 Soil Bin Test: measure real dry crust cone resistance (MPa), wet-clay pull-out force (N), and wiper cycle life (1,000+ strokes)</text>
    <text x="40" y="582">• S1 Step CAD &amp; FEA: import parametric dimensions into FreeCAD/SolidWorks; verify GD&amp;T, weld symbols, and 3g bump fatigue</text>
    <text x="40" y="608">• S2 Electrical Bench: test contactor break under loaded probe stall, regen clamp, 50°C soak chamber, and RS485 isolation</text>
    <text x="40" y="634">• S3 Field Canopy Check: verify ${OVERALL.height} mm tower height against staked tomato trellis wires &amp; low branches in target farm</text>
    <text x="40" y="660">• Fastener Spec: ${STANDARDS.fasteners}</text>
  </g>`,
);

writeFileSync(join(OUT, "sheet-1.svg"), s1, "utf-8");
writeFileSync(join(OUT, "sheet-2.svg"), s2, "utf-8");
writeFileSync(join(OUT, "sheet-3.svg"), s3, "utf-8");
writeFileSync(
  join(OUT, "index.html"),
  `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>AgriRover V3 Blueprints</title><style>body{font-family:Segoe UI,sans-serif;margin:20px;background:#f1f5f9}img{display:block;max-width:100%;margin:0 auto 24px;box-shadow:0 4px 16px rgba(0,0,0,.15);background:#fff}</style></head><body><img src="sheet-1.svg" alt="Sheet 1"><img src="sheet-2.svg" alt="Sheet 2"><img src="sheet-3.svg" alt="Sheet 3"></body></html>\n`,
  "utf-8",
);
console.log(`wrote 3 blueprint sheets + index.html to ${OUT}`);

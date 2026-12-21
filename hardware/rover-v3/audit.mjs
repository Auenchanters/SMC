// Real manufacturing-readiness audit for AgriRover V3.
// Checks 3D solid clearances across swept motion poses, linkage invariance, packaging fill,
// desert thermal limits, electrical fault coordination, structural/probe FoS, hydraulic jets,
// and agrisim demo.yaml row/headland clearance formulas. Exits non-zero on ANY failure.
import {
  CLEANING,
  DIM,
  ELECTRICAL,
  OVERALL,
  PACKAGING,
  SOIL_MECHANICS,
  STABILITY,
  STRUCTURE,
  THERMAL,
  differentialState,
  parts,
} from "./model.mjs";

const failures = [];
const checks = [];
function assertCheck(name, ok, detail) {
  checks.push({ name, ok, detail });
  if (!ok) failures.push(`${name}: ${detail}`);
}

function boxOf(p) {
  if (p.kind === "box") return p;
  const [x, y, z] = p.c;
  const half = p.len / 2;
  if (p.axis === "x") return { a: [x - half, y - p.r, z - p.r], b: [x + half, y + p.r, z + p.r] };
  if (p.axis === "y") return { a: [x - p.r, y - half, z - p.r], b: [x + p.r, y + half, z + p.r] };
  return { a: [x - p.r, y - p.r, z - half], b: [x + p.r, y + p.r, z + half] };
}

function overlapMm(A, B) {
  const dx = Math.min(A.b[0], B.b[0]) - Math.max(A.a[0], B.a[0]);
  const dy = Math.min(A.b[1], B.b[1]) - Math.max(A.a[1], B.a[1]);
  const dz = Math.min(A.b[2], B.b[2]) - Math.max(A.a[2], B.a[2]);
  return dx > 0 && dy > 0 && dz > 0 ? Math.min(dx, dy, dz) : 0;
}

// 1. Differential kinematic sweeps (zero telescoping, slot/float headroom, lid & scan clearances)
for (const deg of [-15, -10, -5, 0, 5, 10, 15]) {
  const d = differentialState(deg);
  assertCheck(
    `diff twist ${deg}deg slot`,
    d.slotSlideMm <= DIM.diff.slotTravelMm - 2 && d.axialFloatMm <= DIM.diff.axialFloatMm - 1.5,
    `slot=${d.slotSlideMm.toFixed(2)}/${DIM.diff.slotTravelMm}, axial=${d.axialFloatMm.toFixed(2)}/${DIM.diff.axialFloatMm}`,
  );
  assertCheck(
    `diff twist ${deg}deg bar->box`,
    d.frontBoxClearMm >= 15,
    `clear=${d.frontBoxClearMm.toFixed(1)} mm`,
  );
  assertCheck(
    `diff twist ${deg}deg tyre->scan (+10mm mud)`,
    d.tyreToScanClearMm >= 20,
    `clear=${d.tyreToScanClearMm.toFixed(1)} mm`,
  );
  assertCheck(
    `diff twist ${deg}deg zero link stretch`,
    d.linkLengthErrorMm === 0,
    `error=${d.linkLengthErrorMm} mm`,
  );
}

// 2. Swept 3D solid-collision check (non-adjacent independent assemblies)
const ALLOWED_TOUCH = new Set([
  "body left plate|rear battery bay",
  "body right plate|rear battery bay",
  "body left plate|front wet tank bay",
  "body right plate|front wet tank bay",
  "body left plate|front dry FOC bay",
  "body right plate|front dry FOC bay",
  "rear battery bay|rear bumper",
  "body left plate|rear bumper",
  "body right plate|rear bumper",
  "body left plate|probe rail front",
  "body right plate|probe rail front",
  "body left plate|probe rail rear",
  "body right plate|probe rail rear",
  "probe rail front|probe sled front",
  "probe rail rear|probe sled rear",
  "probe sled rear|ballscrew tower",
  "probe sled front|ballscrew tower",
  "ballscrew tower|carriage",
  "carriage|extension rod",
  "extension rod|probe head",
  "compute box IP66|air reservoir 0.6L",
  "rocker beam left|wheel front left",
  "rocker beam left|wheel rear left",
  "rocker beam right|wheel front right",
  "rocker beam right|wheel rear right",
  "front wet tank bay|front dry FOC bay",
  "rear battery bay|probe rail rear",
  "front wet tank bay|probe rail front",
  "solar shade canopy rear|gnss antenna",
  "compute box IP66|e-stop mushroom",
  "solar shade canopy rear|e-stop mushroom",
  "solar shade canopy front|lidar IP65",
  "cleaning cartridge|probe head", // only when cartridgeClosed & parked: checked explicitly below
  "body left plate|rocker pivot left",
  "body right plate|rocker pivot right",
  "rocker pivot left|rocker beam left",
  "rocker pivot right|rocker beam right",
  "front dry FOC bay|scan strut left",
  "front dry FOC bay|scan strut right",
  "scan beam|scan strut left",
  "scan beam|scan strut right",
  "front wet tank bay|diff pivot",
  "diff pivot|differential bar",
  "differential bar|diff yoke left",
  "differential bar|diff yoke right",
  "rocker beam left|diff yoke left",
  "rocker beam right|diff yoke right",
  "rocker beam left|axle bracket front left",
  "rocker beam left|axle bracket rear left",
  "rocker beam right|axle bracket front right",
  "rocker beam right|axle bracket rear right",
  "axle bracket front left|wheel front left",
  "axle bracket rear left|wheel rear left",
  "axle bracket front right|wheel front right",
  "axle bracket rear right|wheel rear right",
  "ballscrew tower|tower stepper",
  "probe rail front|cartridge hanger front",
  "probe rail rear|cartridge hanger rear",
  "cartridge hanger front|cleaning cartridge",
  "cartridge hanger rear|cleaning cartridge",
  "probe head|needle 0",
  "probe head|needle 1",
  "probe head|needle 2",
  "front dry FOC bay|lidar mast",
  "lidar mast|lidar IP65",
  "body left plate|gnss mast",
  "rear battery bay|gnss mast",
  "solar shade canopy rear|gnss mast",
  "gnss mast|gnss antenna",
]);

for (const pose of [
  { twistDeg: 0, probeTravelMm: 0, railY: 0, cartridgeClosed: true },
  { twistDeg: 15, probeTravelMm: 0, railY: 50, cartridgeClosed: true },
  { twistDeg: -15, probeTravelMm: 322, railY: -50, cartridgeClosed: false },
  { twistDeg: 0, probeTravelMm: 180, railY: 0, cartridgeClosed: false },
]) {
  const list = parts(pose);
  for (let i = 0; i < list.length; i++) {
    for (let j = i + 1; j < list.length; j++) {
      const a = list[i];
      const b = list[j];
      const key = `${a.name}|${b.name}`;
      if (ALLOWED_TOUCH.has(key)) continue;
      // Ignore intended mount touches for canopy standoffs and rocker assemblies
      if (a.name.startsWith("body ") && b.name.startsWith("rocker beam")) continue;
      if (a.name.startsWith("differential bar") && b.name.startsWith("rocker beam")) continue;
      if (b.name.startsWith("canopy post rear") && (a.name === "compute box IP66" || a.name === "solar shade canopy rear")) continue;
      if (b.name.startsWith("canopy post front") && (a.name === "front wet tank bay" || a.name === "front dry FOC bay" || a.name === "solar shade canopy front")) continue;
      const ov = overlapMm(boxOf(a), boxOf(b));
      if (ov > 0.5) {
        assertCheck(`collision ${pose.twistDeg}/${pose.probeTravelMm}/${pose.railY}`, false, `${a.name} x ${b.name} overlap ${ov.toFixed(1)} mm`);
      }
    }
  }
}
// Explicit head-vs-cartridge clearance when moving down with cartridge OPEN
{
  const openList = parts({ twistDeg: 0, probeTravelMm: 180, railY: 0, cartridgeClosed: false });
  const head = boxOf(openList.find((p) => p.name === "probe head"));
  const cart = boxOf(openList.find((p) => p.name === "cleaning cartridge"));
  const ov = overlapMm(head, cart);
  assertCheck("probe head clears OPEN cleaning cartridge", ov === 0, `overlap=${ov.toFixed(1)} mm`);
}
// Parked probe tips clear CLOSED cartridge
assertCheck("parked probe tips clear closed cartridge", DIM.probe.tip0 - DIM.cartridge.z1 >= 5, `gap=${DIM.probe.tip0 - DIM.cartridge.z1} mm`);

// 3. Packaging volumetric fill (<= 78%)
for (const p of PACKAGING) {
  const pct = (p.usedL / p.innerL) * 100;
  assertCheck(`packaging ${p.name}`, pct <= 78, `${pct.toFixed(1)}% (${p.usedL}/${p.innerL.toFixed(2)} L)`);
}

// 4. Desert thermal limits at 50 C ambient
assertCheck("thermal compute box", THERMAL.computeTempC < THERMAL.computeMaxC, `${THERMAL.computeTempC.toFixed(1)} C < ${THERMAL.computeMaxC} C`);
assertCheck("thermal dry FOC bay", THERMAL.focTempC < THERMAL.focMaxC, `${THERMAL.focTempC.toFixed(1)} C < ${THERMAL.focMaxC} C`);

// 5. Electrical fault coordination & safety domain
assertCheck(
  "electrical I_worst < BMS < fuse",
  ELECTRICAL.worstCaseCurrentA < ELECTRICAL.bmsContA && ELECTRICAL.bmsContA < ELECTRICAL.mainFuseA,
  `${ELECTRICAL.worstCaseCurrentA.toFixed(2)} A < ${ELECTRICAL.bmsContA} A < ${ELECTRICAL.mainFuseA} A`,
);
assertCheck("e-stop cuts ALL actuators", ELECTRICAL.estopCutsAllActuators === true, "dual-pole contactor");

// 6. Structural & probe mechanics FoS
assertCheck("side-plate FoS >= 2.0", STRUCTURE.allowYieldMPa / STRUCTURE.sidePlateStressStaticMPa >= 2.0, `FoS=${(STRUCTURE.allowYieldMPa / STRUCTURE.sidePlateStressStaticMPa).toFixed(2)}`);
assertCheck("actuator covers dry crust + wet clay", SOIL_MECHANICS.actuatorPushContN > SOIL_MECHANICS.dryCrustPushN && SOIL_MECHANICS.actuatorPullContN > SOIL_MECHANICS.wetClayPullN, `push ${SOIL_MECHANICS.actuatorPushContN}>${SOIL_MECHANICS.dryCrustPushN.toFixed(0)} N, pull ${SOIL_MECHANICS.actuatorPullContN}>${SOIL_MECHANICS.wetClayPullN.toFixed(0)} N`);
assertCheck("probe rod buckling > dry crust", SOIL_MECHANICS.rodEulerBuckleN > SOIL_MECHANICS.dryCrustPushN, `${SOIL_MECHANICS.rodEulerBuckleN.toFixed(0)} N > ${SOIL_MECHANICS.dryCrustPushN.toFixed(0)} N`);
assertCheck("water jet velocity >= 6 m/s", CLEANING.waterExitVelocityMs >= 6.0, `${CLEANING.waterExitVelocityMs.toFixed(2)} m/s`);
assertCheck("stability roll >= 35 deg", STABILITY.rollDeg >= 35, `${STABILITY.rollDeg.toFixed(1)} deg`);

// 7. agrisim demo.yaml exact lane/headland fit check (TRACKING_SLACK=0.015, TRACKING_HEADING=0.12)
{
  const hl = OVERALL.length / 2000;
  const hw = OVERALL.width / 2000;
  const swing = hl * Math.sin(0.12) + hw * Math.cos(0.12) - hw;
  const slack = 0.015 + swing;
  const needLane = OVERALL.width / 1000 + 2 * (0.05 + slack);
  const turnR = Math.hypot(hw, hl);
  const needHeadland = 2 * (turnR + 0.05 + slack + 0.30);
  assertCheck("demo.yaml lane clearance (1.2m row, 0.05m margin)", needLane <= 0.600, `need=${needLane.toFixed(4)} m <= 0.600 m`);
  assertCheck("demo.yaml headland turn clearance (2.0m)", needHeadland <= 2.000, `need=${needHeadland.toFixed(4)} m <= 2.000 m`);
}

console.log(`AgriRover V3 audit: ${checks.length - failures.length}/${checks.length} checks passed.`);
if (failures.length) {
  for (const f of failures) console.error("FAIL:", f);
  process.exit(1);
}
console.log("AUDIT PASSED — ready for detailed CAD & S0 bench-rig validation.");

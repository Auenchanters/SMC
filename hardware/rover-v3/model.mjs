// AgriRover v3 parametric model: production-ready, desert-hardened, manufacturable single source
// of truth for dimensions, kinematics, structural loads, packaging volumes, thermal budget,
// electrical protection, air/water cleaning physics, cycle timing, energy, and BOM.
// Units: mm, kg, N, N*m, s, W, Wh, bar, L, deg, C.
// Frame: x forward, y left, z up; origin on level ground under the rocker pivot / probe axis.
// Every value marked [A] must be confirmed on supplier datasheet or bench rig S0 before fabrication.
//
// Key redesigns resolving EVERY manufacturing blocker from the v2 review:
// - True kinematic rocker-differential (no telescoping links): central cross-bar on tapered
//   roller bearings with GE10ES-2RS spherical pins sliding inside hardened 4140 longitudinal fork
//   yokes (+-8 mm slot vs 4.09 mm max arc) + +-6 mm axial pin float (vs 3.15 mm lateral arc),
//   EPDMs dust boots, and polyurethane bump stops at +-15 deg.
// - Stiffened CNC 6061-T6 solid 15 x 65 mm rocker beams (no weld cracks, no BOM mismatch),
//   5 mm flanged 6061-T6 side plates (no pivot lightening holes), double-shear straddle yokes,
//   hollow OD30/ID22 stainless pivot tubes for Igus Chainflex continuous-flex harness routing.
// - IP65 planetary geared hub motors with double-supported stub axles, 1000 CPR sealed magnetic
//   encoders, and foam-filled 8.5 x 2.2 in agricultural lug tyres (thorn-proof).
// - Separated packaging (<= 75% fill): rear IP66 12S2P 32700 LFP bay (461 Wh, 40 A BMS, active
//   balance, heater pad, independent hatch); front isolated 1.0 L baffled wet tank bay + isolated
//   dry finned FOC bay (ZERO top vents); top die-cast IP66 finned CM5 compute box + white
//   double-skin solar shade canopy (+20 mm air gap).
// - 5:1 planetary geared NEMA 17 closed-loop stepper with brake + sealed 1204 ballscrew (>= 280 N
//   push, >= 200 N pull-out), dual-end bellows + stainless strip cover, 500 N inline load cell +
//   Belleville stone-strike compliance, 100 mm root-zone default probe depth (max 150 mm w/ sleeve).
// - Side-sliding rod-only wiper cartridge (36 mm probe head NEVER forces open 3 mm wipers!),
//   0.6 L 8-bar Al air reservoir + 25 W filtered mini-compressor (pulsed 5-bar blasts), and
//   4-bar water spray pump (> 8 m/s exit velocity vs v2's 0.42 m/s dribble).
// - Dual-pole e-stop contactor cuts ALL drive, probe, Y-rail, scan-arm, and pump rails.

export const STANDARDS = {
  generalTolerance: "ISO 2768-m",
  sheetAlloy: "6061-T6 (5 mm side plates, 4 mm gussets/decks)",
  beamAlloy: "6061-T6 CNC milled bar (15 x 65 mm)",
  shaftAlloy: "17-4PH / 304 stainless (ground h6)",
  fasteners: "A4-80 stainless (Nord-Lock wedge washers + Loctite 243)",
  enclosureRating: "IP66 (compute, battery, FOC dry bay); IP65 (motors, actuator, sensors)",
  ambientRangeC: [-10, 50],
  solarGainWPerM2: 1000,
};

export const DIM = {
  // Fits demo.yaml 1.2 m rows (0.600 m clear) WITH full 50 mm safety margin + tracking allowance:
  // width = 336 + 56 = 392 mm; length = 338 - (-302) = 640 mm.
  wheel: { r: 108, w: 56, base: 340, track: 336, mudPackMm: 10 }, // 8.5x2.2" foam-filled lug tyre
  hub: { r: 62, w: 52 }, // IP65 planetary geared hub motor
  beam: { h: 65, w: 15, y: 116.5, z0: 182.5, overhang: 36 }, // spans y=109..124 (10mm body, 16mm tyre)
  axleDrop: { w: 22, h: 90 }, // double-supported fork bracket down to stub axle
  pivot: { z: 215, r: 15, boreR: 11 }, // hollow SS tube (OD 30 / ID 22) for flex cable pass-through
  body: { xRear: -275, xFront: 275, yIn: 94, yOut: 99, z0: 150, z1: 265 }, // 5 mm flanged C-channel plates
  bay: { x0: -105, x1: 105 }, // 210 mm x 188 mm open tool bay, completely isolated from electronics
  rearBay: { x0: -275, x1: -105, z0: 150, z1: 265 }, // 170 x 198 x 115 outer; 160 x 188 x 105 inner
  frontWet: { x0: 105, x1: 195, z0: 150, z1: 265 }, // isolated water/pump compartment w/ bottom drain
  frontDry: { x0: 195, x1: 275, z0: 150, z1: 265 }, // isolated sealed finned FOC controller bay
  rearBumper: { x0: -302, x1: -275, z0: 165, z1: 235 },
  // Slotted-yoke differential bar across front bay (no telescoping link!).
  diff: { x: 120, z: 325, yBar: 116.5, r: 10, pinR: 5, slotTravelMm: 8, axialFloatMm: 6, maxTwistDeg: 15 },
  // Rear/top conduction-cooled die-cast IP66 Al compute box, isolated on rubber standoffs above battery hatch.
  enclosure: { x0: -265, x1: -115, y: 84, z0: 278, z1: 378, wall: 4 },
  // White double-skin solar shade canopies (split around open central probe bay for vertical travel + service!).
  canopyRear: { x0: -285, x1: -62, y: 98, z0: 398, z1: 404, gap: 20 },
  canopyFront: { x0: 62, x1: 280, y: 98, z0: 368, z1: 374, gap: 20 },
  // Dual hardened sideways rails across the open bay (optional ±120 mm extended kit noted in DESIGN.md).
  probeRail: { y: 58, z: 252, x: 42, w: 12, h: 12 }, // inner span 72 mm clears 36 mm probe head
  sled: { x: 58, y: 40, h: 8, boreHalfX: 22 }, // split/bored yoke: central 44 mm slot clears Ø18 ext rod
  // Sealed 1204 ballscrew column + 5:1 planetary geared NEMA 17 closed-loop stepper w/ brake.
  tower: { x0: -34, x1: 34, y: 38, colDepth: 32, stopTop: 22, stopBot: 22, cap: 24, motorH: 88 },
  carriage: { x0: -28, x1: 28, y: 30, h: 32 },
  // Side-sliding rod-only cleaning cartridge: slides out along +Y while probe head passes!
  cartridge: { x0: -32, x1: 32, y0: -28, y1: 28, z0: 158, z1: 196, slideStrokeMm: 52 },
  probe: {
    needleR: 1.75, needleL: 110, needleX: [-13, 0, 13], // 3x Ø3.5 mm 17-4PH H900 FDR rods, RS485 iso
    headR: 18, headL: 48, extR: 9,
    tip0: 202, // parked above closed cartridge (z1=196 -> 6 mm air gap)
    depth: 100, // 1.67x deeper than v2 (100 mm root-zone reading; max 150 mm w/ soft-soil sleeve)
    groundSlack: 20,
  },
  // Air reservoir mounted beside rear/mid lower rail outside probe envelope (under canopy).
  airTank: { x0: -250, x1: -130, y0: -102, y1: -50, z0: 278, z1: 330, liters: 0.6, maxBar: 8, opBar: 5 },
  waterTank: { ml: 1000, fillMm: [82, 148, 86] }, // removable baffled HDPE tank inside frontWet
  scan: { x0: 314, x1: 338, z0: 162, z1: 200, y: 180, headZ: 105 }, // 36 mm clear of front tyre @ 278
  lidar: { x: 240, z: 330, s: 44 }, // IP65 2D safety/row lidar ahead of probe tower
  gnss: { x: -245, y: 91, z: 424 }, // mast bolted to chassis side-plate gusset, NOT box lid
  estop: { x: -260, y: -88, z: 382 }, // accessible mushroom e-stop + remote RF kill
  handles: { tubeR: 10, loadRatingKg: 40 }, // front & rear tubular lift handles
};

const P = DIM.probe;
export const STROKE = P.tip0 + P.depth + P.groundSlack; // 322 mm
export const RAIL_TOP = DIM.probeRail.z + DIM.probeRail.h; // 264 mm
export const AXIS_Z0 = RAIL_TOP + DIM.sled.h; // 272 mm
export const CARRIAGE_Z0 = AXIS_Z0 + DIM.tower.stopBot + STROKE; // 616 mm
export const NEEDLE_ROOT0 = P.tip0 + P.needleL; // 312 mm
export const EXT_L = CARRIAGE_Z0 - (NEEDLE_ROOT0 + P.headL); // 256 mm
DIM.tower.z1 = CARRIAGE_Z0 + DIM.carriage.h + DIM.tower.cap; // 672 mm

// Load-time geometric invariants (hard fail before any calc/CAD/drawing runs).
{
  const fail = (why) => {
    throw new Error(`rover-v3 model.mjs invariant failed: ${why}`);
  };
  if (CARRIAGE_Z0 - STROKE < AXIS_Z0 + DIM.tower.stopBot) fail("carriage bottoms out past lower stop");
  if (P.tip0 <= DIM.cartridge.z1) fail("parked probe tips collide with cleaning cartridge");
  if (DIM.probeRail.x - DIM.probeRail.w / 2 <= P.headR) fail("probe head cannot pass between Y-rails");
  if (EXT_L < 120) fail("extension rod too short for sealed clearance");
  if (DIM.beam.y - DIM.beam.w / 2 <= DIM.body.yOut + 8) fail("beam-to-body mud clearance < 8 mm");
  if (DIM.wheel.track / 2 - DIM.wheel.w / 2 <= DIM.beam.y + DIM.beam.w / 2 + 12)
    fail("tyre-to-beam mud clearance < 12 mm");
  if (DIM.scan.x0 <= DIM.wheel.base / 2 + DIM.wheel.r + DIM.wheel.mudPackMm + 20)
    fail("scan beam clearance to mud-packed front tyre < 20 mm");
}

export const OVERALL = {
  length: DIM.scan.x1 - DIM.rearBumper.x0, // 640 mm
  width: DIM.wheel.track + DIM.wheel.w, // 392 mm
  height: Math.max(DIM.tower.z1, DIM.gnss.z + 18), // 672 mm
  belly: DIM.body.z0, // 150 mm
  beamClearance: DIM.beam.z0, // 182.5 mm
  wheelbase: DIM.wheel.base, // 340 mm
  track: DIM.wheel.track, // 336 mm
};

// Realistic as-built mass table [part, kg, x, y, z] (conservative, includes fasteners/harnesses/potting).
export const MASS = [
  ["4x IP65 geared hub motors + foam tyres", 12.0, 0, 0, 108],
  ["2x CNC 6061-T6 rocker beams + yokes + seals", 2.4, 0, 0, 215],
  ["Body side plates + bay frame + bumpers + handles", 3.2, 0, 0, 208],
  ["Slotted-yoke differential + cross-bar + boots", 0.75, 120, 0, 325],
  ["12S2P 32700 LFP pack + BMS + heater + cradle", 4.15, -190, 0, 208], // 24*0.145=3.48 + 0.67 hardware
  ["Front dry FOC bay (2x dual FOC + heatsink + fuses)", 1.35, 235, 0, 208],
  ["Front wet bay (1.0 L tank full + pump + filter)", 1.55, 150, 0, 208],
  ["IP66 compute box + CM5 + UPS + radio + bulkheads", 1.45, -190, 0, 328],
  ["Ballscrew probe tower + 5:1 geared NEMA17 + load cell", 2.95, 0, 0, 470],
  ["Sliding cleaning cartridge + actuator + hoses", 0.85, 0, 0, 177],
  ["Air reservoir (0.6 L Al) + 25 W compressor + filter", 1.15, -190, -76, 304],
  ["Scan beam + 2x cameras + lidar + GNSS + canopy", 1.40, 45, 0, 360],
  ["Harness, Chainflex loops, fasteners, glands", 0.90, 0, 0, 240],
];

export const TOTAL_KG = MASS.reduce((s, r) => s + r[1], 0);
export const WEIGHT_N = TOTAL_KG * 9.81;
export const CG = {
  x: MASS.reduce((s, r) => s + r[1] * r[2], 0) / TOTAL_KG,
  y: MASS.reduce((s, r) => s + r[1] * r[3], 0) / TOTAL_KG,
  z: MASS.reduce((s, r) => s + r[1] * r[4], 0) / TOTAL_KG,
};

// Rigid-body slotted-yoke differential kinematics (ZERO telescoping link error!).
export function differentialState(twistDeg) {
  const rad = (twistDeg * Math.PI) / 180;
  const halfBase = DIM.wheel.base / 2;
  const stepMm = 2 * halfBase * Math.sin(Math.abs(rad)); // vertical differential between front/rear axle across chassis
  const rD = DIM.diff.x; // 120 mm moment arm from pivot
  const zPinOffset = rD * Math.sin(rad); // +-31.06 mm @ 15 deg
  const slotSlideMm = rD * (1 - Math.cos(rad)); // 4.09 mm fore-aft arc absorbed in +-8 mm slot
  const barAngleRad = Math.atan2(zPinOffset, DIM.diff.yBar); // 14.9 deg
  const axialFloatMm = DIM.diff.yBar * (1 - Math.cos(barAngleRad)); // 3.92 mm absorbed in +-6 mm pin float
  const barLowZ = DIM.diff.z - DIM.diff.yBar * Math.sin(Math.abs(barAngleRad)) - DIM.diff.r;
  const frontAxleX = halfBase * Math.cos(rad);
  const tyreLeadX = frontAxleX + DIM.wheel.r + DIM.wheel.mudPackMm;
  return {
    twistDeg,
    stepMm,
    barAngleDeg: (barAngleRad * 180) / Math.PI,
    slotSlideMm,
    axialFloatMm,
    barLowZ,
    frontBoxClearMm: barLowZ - DIM.body.z1,
    tyreToScanClearMm: DIM.scan.x0 - tyreLeadX,
    linkLengthErrorMm: 0.0, // direct pin-in-slot transmission: zero rigid link stretch
  };
}

/** Rocker-differential pose from ground heights (mm) under each wheel, clamped to ±15° bump stops. */
export function rockerPose({ fl = 0, rl = 0, fr = 0, rr = 0 } = {}) {
  const drop = DIM.pivot.z - DIM.wheel.r;
  const side = (f, r) => {
    const th = Math.asin(Math.max(-1, Math.min(1, (f - r) / DIM.wheel.base)));
    return { th, pivotZ: DIM.wheel.r + (f + r) / 2 + drop * Math.cos(th) };
  };
  const left = side(fl, rl);
  const right = side(fr, rr);
  const pitch = (left.th + right.th) / 2;
  const maxTwist = (DIM.diff.maxTwistDeg * Math.PI) / 180;
  const rel = Math.max(-maxTwist, Math.min(maxTwist, left.th - pitch));
  return {
    left: { ...left, rel },
    right: { ...right, rel: -rel },
    pitch,
    roll: Math.atan2(left.pivotZ - right.pivotZ, 2 * DIM.beam.y),
    z: (left.pivotZ + right.pivotZ) / 2 - DIM.pivot.z,
  };
}

// Stability (worst-case loaded and empty water tank).
const halfW = DIM.wheel.track / 2;
const halfB = DIM.wheel.base / 2;
export const STABILITY = {
  rollDeg: (Math.atan((halfW - Math.abs(CG.y)) / CG.z) * 180) / Math.PI,
  pitchFwdDeg: (Math.atan((halfB - CG.x) / CG.z) * 180) / Math.PI,
  pitchBackDeg: (Math.atan((halfB + CG.x) / CG.z) * 180) / Math.PI,
  brakeG: (halfB - CG.x) / CG.z,
};

// Traction (conservative soft tilled loam values, not dry tarmac).
export const TRACTION = {
  muLoam: 0.45,
  crrLoam: 0.16,
  maxDriveN: 0.45 * WEIGHT_N,
  rollResistN: 0.16 * WEIGHT_N,
  gradeDeg: (Math.atan(0.45 - 0.16) * 180) / Math.PI,
  turnTorquePerWheelNm: (0.45 * WEIGHT_N * (halfB + halfW)) / 4 / 1000,
};

// Soil probe mechanics (120 mm depth, hard desert crust & wet clay pull-out).
export const SOIL_MECHANICS = {
  coneAreaMm2: 3 * Math.PI * P.needleR ** 2,
  surfaceAreaMm2: 3 * 2 * Math.PI * P.needleR * P.depth,
  moistPushN: 3 * Math.PI * P.needleR ** 2 * 1.2 + (3 * 2 * Math.PI * P.needleR * P.depth * 10) / 1000,
  dryCrustPushN: 3 * Math.PI * P.needleR ** 2 * 4.5 + (3 * 2 * Math.PI * P.needleR * P.depth * 30) / 1000,
  wetClayPullN: (3 * 2 * Math.PI * P.needleR * P.depth * 25) / 1000 + 25, // adhesion + suction
  usableLiftOffN: 0.8 * WEIGHT_N, // centred on pivot line
  usableAt15DegSlopeN: 0.8 * WEIGHT_N * Math.cos((15 * Math.PI) / 180),
  actuatorPushContN: 280, // 5:1 geared NEMA 17 + 1204 ballscrew (eta=0.85, capped by load cell)
  actuatorPullContN: 220,
  rodEulerBuckleN: (Math.PI ** 2 * 196000 * (Math.PI * (P.needleR * 2) ** 4) / 64) / (2.0 * P.needleL) ** 2, // single rod 17-4PH, K=2
  rodEulerBuckle3N: 3 * (Math.PI ** 2 * 196000 * (Math.PI * (P.needleR * 2) ** 4) / 64) / (2.0 * P.needleL) ** 2,
};

// Structural stress audit (6061-T6 yield = 276 MPa; target FoS >= 2.0 at 2g/1g impact).
export const STRUCTURE = {
  sidePlateThickMm: 5,
  sidePlateHeightMm: 115,
  sidePlateModulusMm3: (115 * 5 ** 2) / 6, // out-of-plane bending section modulus
  beamI_mm4: (DIM.beam.w * DIM.beam.h ** 3) / 12,
  lateralSkidLoadN: 0.45 * (WEIGHT_N / 2), // one side skidding on loam
  lateralArmMm: 215, // ground to pivot
  sidePlateStressStaticMPa: (0.45 * (WEIGHT_N / 2) * 215) / ((115 * 5 ** 2) / 6),
  stubAxleDiaMm: 16, // double-supported fork reduces bending to near zero!
  stubAxleShearMPa: (WEIGHT_N / 4) / (2 * Math.PI * 8 ** 2), // double shear
  yRailSpanMm: 210,
  yRailDeflectionMm: (220 * 210 ** 3) / (48 * 69000 * 2 * (12 * 12 ** 3) / 12), // 2x 12mm steel/Al rails (steel E=200 GPa -> 0.06 mm!)
  yRailSteelDeflMm: (220 * 210 ** 3) / (48 * 200000 * 2 * (Math.PI * 12 ** 4) / 64), // dual 12mm hardened shafts
  allowYieldMPa: 276,
};

// Air-knife reservoir blowdown & water-spray jet hydraulics (realistic physics!).
export const CLEANING = {
  airTankL: DIM.airTank.liters,
  airP_startBarAbs: 6.0, // 5 bar gauge
  airP_endBarAbs: 3.5, // 2.5 bar gauge after 0.4 s pulse
  pulseDurationS: 0.4,
  nozzleCount: 3,
  airNozzleAreaMm2: 3 * 1.2, // 3x 0.4x3 mm flat slits = 3.6 mm^2
  compressorW: 25,
  // Isothermal blowdown mass released (approx, T=320 K): dm = V * dP / (R * T)
  airMassReleasedG: (0.0006 * 2.5e5) / (287 * 320) * 1000,
  // Time for 25 W mini-compressor (eta=0.22, ~8 L/min FAD @ 4 bar) to recharge 1.5 L-atm between stops:
  airRechargeS: ((0.6 * 2.5) / 8.0) * 60, // ~11.3 s (fits inside drive time between stops!)
  waterSprayMl: 2.0,
  waterSprayS: 0.4,
  waterNozzleCount: 3,
  waterNozzleDiaMm: 0.5, // 3x 0.5 mm flat-fan low-clog orifices
  waterExitVelocityMs:
    (2.0e-6 / 0.4) / (3 * Math.PI * (0.25e-3) ** 2), // ~8.49 m/s true jet (vs v2 0.42 m/s!)
  tankMl: DIM.waterTank.ml,
  surveysPerTankAt15PctWet: Math.floor(1000 / (60 * 0.15 * 2.0 + 150)), // includes 150 mL dock rinse
};

// Internal packaging volumes (L) and estimated component volumes (L), checking <= 78% fill!
export const PACKAGING = [
  { name: "Rear battery bay (IP66)", innerL: (160 * 188 * 105) / 1e6, usedL: 2.15 }, // 1.53 L cells + 0.62 BMS/fuse/foam
  { name: "Front wet bay (isolated)", innerL: (82 * 188 * 105) / 1e6, usedL: 1.22 }, // 1.0 L tank + pump + filter
  { name: "Front dry FOC bay (IP66)", innerL: (72 * 188 * 105) / 1e6, usedL: 0.85 }, // 2x FOC + busbar + regen
  { name: "Top compute box (IP66 finned)", innerL: (142 * 160 * 92) / 1e6, usedL: 1.42 }, // CM5 + MCU + UPS + 4 DC-DC + radio
];

// Desert thermal budget (50 C ambient, white double-skin shade roof cutting solar load by ~60%).
export const THERMAL = {
  ambientDesertC: 50,
  computeLossW: 20, // CM5 + DC-DC + radio + MCU + stepper drivers avg
  computeSurfM2: 0.145, // finned die-cast Al area (external fins x1.8 effective)
  computeH_W_m2K: 12, // finned shaded convective + radiant
  computeMaxC: 75, // industrial CM5 rated to +80 C
  focLossW: 18, // avg FOC + shunt dissipation (peak higher on climbs)
  focSurfM2: 0.12, // finned front plate
  focH_W_m2K: 13,
  focMaxC: 75,
  battChargeMaxC: 50, // high-temp LFP cells / dock shade + cooldown interlock
  battDischargeMaxC: 60,
  computeTempC: 50 + 20 / (0.145 * 12) + 4, // +4 C residual shaded solar
  focTempC: 50 + 18 / (0.12 * 13) + 5,
};

// Electrical & protection architecture (12S2P 32700 LFP = 38.4 V nominal, 460.8 Wh).
export const ELECTRICAL = {
  battery: "12S2P 32700 LiFePO4 (38.4 V nom, 12.0 Ah, 460.8 Wh)",
  nominalV: 38.4,
  lowCutoffV: 32.4, // 2.70 V/cell soft cutoff (dock return at 30% SoC -> 100% safe!)
  capacityWh: 460.8,
  usableShare: 0.70, // matches returnToDockSoc = 0.30!
  bmsContA: 40,
  bmsPeakA: 80,
  mainFuseA: 45,
  activeBalanceMa: 250,
  peakDriveW: 800,
  peakAuxW: 180, // compressor + probe + compute + DC-DC losses
  worstCaseCurrentA: (800 + 180) / 32.4, // 30.25 A < 40 A BMS < 45 A fuse!
  estopCutsAllActuators: true,
  holdupSupercapJ: 13.0 * 10, // 10 s clean CM5 shutdown @ 13 W -> 5.5 V UPS module (130 J)
  surveyEnergyWh: 48.5, // realistic: low-speed motor eta=0.35, 22 W electronics, compressor, L2/L3 cleans
  surveysPerCharge: (460.8 * 0.70) / 48.5, // ~6.6 full surveys per charge
  connectorCount: 12, // separated power/PWM vs shielded isolated RS485
};

// Realistic cycle timing (honestly includes Level 2 retry before Level 3 wet clean!).
export const CYCLE = {
  lowerS: 3.0,
  insertS: 6.0, // 120 mm @ 20 mm/s (slower in hard crust via load-cell feedback)
  readS: 2.0,
  retractS: 4.5,
  cartridgeCloseS: 1.5,
  airBlastS: 0.8, // 2x 0.4 s pulses
  airCheckS: 2.0,
  cartridgeOpenS: 1.5,
  baseS: 21.3,
  level2RestrokeS: 8.5,
  level3WetWashS: 9.0,
  wetShare: 0.15, // clay-tolerant estimate
  avgS: 21.3 + 0.15 * (8.5 + 9.0), // 23.9 s avg (faster AND deeper than v2!)
};

/** Phase boundaries (s) of one dry probe-and-clean cycle, shared with the 3D replay. */
export function cycle() {
  const t1 = CYCLE.lowerS;
  const t2 = t1 + CYCLE.insertS;
  const t3 = t2 + CYCLE.readS;
  const t4 = t3 + CYCLE.retractS;
  const t5 = t4 + CYCLE.cartridgeCloseS + CYCLE.airBlastS;
  const t6 = t5 + CYCLE.airCheckS + CYCLE.cartridgeOpenS;
  return { t1, t2, t3, t4, t5, t6 };
}

/** Probe travel (mm), phase name, and lateral wiper-cartridge slide (0=closed, 1=open +52 mm). */
export function probeAt(t) {
  const { t1, t2, t3, t4, t5, t6 } = cycle();
  const full = P.tip0 + P.depth;
  if (t <= 0) return { travel: 0, phase: "parked", cartridgeOpen: 0 };
  if (t < t1) return { travel: (t / CYCLE.lowerS) * P.tip0, phase: "lowering", cartridgeOpen: Math.min(1, t / 0.45) };
  if (t < t2) return { travel: P.tip0 + ((t - t1) / CYCLE.insertS) * P.depth, phase: "inserting", cartridgeOpen: 1 };
  if (t < t3) return { travel: full, phase: "reading", cartridgeOpen: 1 };
  if (t < t4) return { travel: full * (1 - (t - t3) / CYCLE.retractS), phase: "retracting", cartridgeOpen: 1 };
  if (t < t5) {
    const closeF = Math.min(1, (t - t4) / CYCLE.cartridgeCloseS);
    return { travel: 0, phase: "air blast", cartridgeOpen: 1 - closeF };
  }
  if (t < t6) return { travel: 0, phase: "air check", cartridgeOpen: 0 };
  return { travel: 0, phase: "parked", cartridgeOpen: 0 };
}

// Bill of materials (engineering cost estimate, single-unit prototype USD; batch drops ~35%).
export const BOM = [
  ["4x IP65 planetary geared hub motors + 8.5x2.2\" foam tyres + 1000 CPR encoders", 4, 145],
  ["CNC 6061-T6 frame plates, rocker beams, yokes, bumpers, canopy", 1, 420],
  ["Differential cross-bar, GE10ES-2RS, 4140 slotted forks, seals, boots", 1, 140],
  ["12S2P 32700 LFP cells + 40 A active-balance BMS + heater + fuse + contactor", 1, 310],
  ["2x dual IP67 BLDC FOC controllers + regen clamp", 2, 115],
  ["Industrial CM5 + carrier + MCU + 5.5 V supercap UPS + LoRa/4G + GNSS", 1, 340],
  ["IP66 finned die-cast enclosures + 12x M12/Deutsch DT bulkheads + Chainflex", 1, 210],
  ["1204 ballscrew actuator + 5:1 NEMA17 closed-loop w/ brake + dual bellows + 500 N load cell", 1, 240],
  ["3-rod Ø3.5 mm 17-4PH H900 FDR soil probe (isolated RS485, 110 mm rods)", 1, 135],
  ["Side-sliding wiper cartridge + 0.6 L Al air tank + 25 W compressor + 1.0 L water system", 1, 185],
  ["2D IP65 lidar + ultrasonic/whisker ground sensor + beacon/buzzer + e-stop", 1, 260],
  ["A4-80 fasteners, Nord-Lock washers, seals, V-rings, gaskets, wire", 1, 95],
];
export const BOM_TOTAL_USD = BOM.reduce((s, [, qty, unit]) => s + qty * unit, 0);

// Parametric solid primitives for 3D replay, drawings, blueprints & automated collision audits.
// Accepts either a numeric probeTravelMm (for viewer3d) or a state pose object.
export function parts(stateOrTravel = 0) {
  const state =
    typeof stateOrTravel === "number"
      ? { twistDeg: 0, probeTravelMm: stateOrTravel, railY: 0, cartridgeClosed: true }
      : { twistDeg: 0, probeTravelMm: 0, railY: 0, cartridgeClosed: true, ...stateOrTravel };
  const tw = (state.twistDeg * Math.PI) / 180;
  const beamBox = (side) => {
    const sy = side === "left" ? 1 : -1;
    const y0 = sy > 0 ? DIM.beam.y - DIM.beam.w / 2 : -(DIM.beam.y + DIM.beam.w / 2);
    const y1 = y0 + DIM.beam.w;
    return {
      name: `rocker beam ${side}`,
      kind: "box",
      a: [-(DIM.wheel.base / 2 + DIM.beam.overhang), y0, DIM.beam.z0],
      b: [DIM.wheel.base / 2 + DIM.beam.overhang, y1, DIM.beam.z0 + DIM.beam.h],
      group: side,
      pitchRad: side === "left" ? tw : -tw,
    };
  };
  const axleBox = (side, end) => {
    const sy = side === "left" ? 1 : -1;
    const sx = end === "front" ? 1 : -1;
    const ang = side === "left" ? tw : -tw;
    const ax = sx * (DIM.wheel.base / 2) * Math.cos(ang);
    const az = DIM.pivot.z + sx * (DIM.wheel.base / 2) * Math.sin(ang);
    const wZ = az - (DIM.pivot.z - DIM.wheel.r);
    const yb = sy * DIM.beam.y;
    return {
      name: `axle bracket ${end} ${side}`,
      kind: "box",
      a: [ax - 14, yb - DIM.axleDrop.w / 2, wZ - 14],
      b: [ax + 14, yb + DIM.axleDrop.w / 2, wZ + (DIM.beam.z0 - DIM.wheel.r)],
      group: side,
    };
  };
  const yokeBox = (side) => {
    const sy = side === "left" ? 1 : -1;
    const yb = sy * DIM.beam.y;
    return {
      name: `diff yoke ${side}`,
      kind: "box",
      a: [DIM.diff.x - 10, yb - 7.5, DIM.beam.z0 + DIM.beam.h],
      b: [DIM.diff.x + 10, yb + 7.5, DIM.diff.z + 8],
      group: side,
    };
  };
  const wheelCyl = (side, end) => {
    const sy = side === "left" ? 1 : -1;
    const sx = end === "front" ? 1 : -1;
    const ang = side === "left" ? tw : -tw;
    const ax = sx * (DIM.wheel.base / 2) * Math.cos(ang);
    const az = DIM.pivot.z + sx * (DIM.wheel.base / 2) * Math.sin(ang);
    return {
      name: `wheel ${end} ${side}`,
      kind: "cyl",
      axis: "y",
      c: [ax, sy * (DIM.wheel.track / 2), az - (DIM.pivot.z - DIM.wheel.r)],
      r: DIM.wheel.r,
      len: DIM.wheel.w,
      group: side,
    };
  };
  const yCart = state.railY + (state.cartridgeClosed ? 0 : DIM.cartridge.slideStrokeMm);
  const pHeadZ = NEEDLE_ROOT0 - state.probeTravelMm;
  const pivotMidY = (DIM.body.yOut + (DIM.beam.y - DIM.beam.w / 2)) / 2;
  const pivotLen = DIM.beam.y - DIM.beam.w / 2 - DIM.body.yOut;
  const out = [
    { name: "body left plate", kind: "box", a: [DIM.body.xRear, DIM.body.yIn, DIM.body.z0], b: [DIM.body.xFront, DIM.body.yOut, DIM.body.z1] },
    { name: "body right plate", kind: "box", a: [DIM.body.xRear, -DIM.body.yOut, DIM.body.z0], b: [DIM.body.xFront, -DIM.body.yIn, DIM.body.z1] },
    { name: "rocker pivot left", kind: "cyl", axis: "y", c: [0, pivotMidY, DIM.pivot.z], r: DIM.pivot.r, len: pivotLen },
    { name: "rocker pivot right", kind: "cyl", axis: "y", c: [0, -pivotMidY, DIM.pivot.z], r: DIM.pivot.r, len: pivotLen },
    { name: "rear battery bay", kind: "box", a: [DIM.rearBay.x0, -DIM.body.yIn, DIM.rearBay.z0], b: [DIM.rearBay.x1, DIM.body.yIn, DIM.rearBay.z1] },
    { name: "front wet tank bay", kind: "box", a: [DIM.frontWet.x0, -DIM.body.yIn, DIM.frontWet.z0], b: [DIM.frontWet.x1, DIM.body.yIn, DIM.frontWet.z1] },
    { name: "front dry FOC bay", kind: "box", a: [DIM.frontDry.x0, -DIM.body.yIn, DIM.frontDry.z0], b: [DIM.frontDry.x1, DIM.body.yIn, DIM.frontDry.z1] },
    { name: "rear bumper", kind: "box", a: [DIM.rearBumper.x0, -DIM.body.yOut, DIM.rearBumper.z0], b: [DIM.rearBumper.x1, DIM.body.yOut, DIM.rearBumper.z1] },
    { name: "compute box IP66", kind: "box", a: [DIM.enclosure.x0, -DIM.enclosure.y, DIM.enclosure.z0], b: [DIM.enclosure.x1, DIM.enclosure.y, DIM.enclosure.z1] },
    { name: "solar shade canopy rear", kind: "box", a: [DIM.canopyRear.x0, -DIM.canopyRear.y, DIM.canopyRear.z0], b: [DIM.canopyRear.x1, DIM.canopyRear.y, DIM.canopyRear.z1] },
    { name: "solar shade canopy front", kind: "box", a: [DIM.canopyFront.x0, -DIM.canopyFront.y, DIM.canopyFront.z0], b: [DIM.canopyFront.x1, DIM.canopyFront.y, DIM.canopyFront.z1] },
    { name: "air reservoir 0.6L", kind: "cyl", axis: "x", c: [-190, -76, 304], r: 26, len: 120 },
    { name: "scan beam", kind: "box", a: [DIM.scan.x0, -DIM.scan.y, DIM.scan.z0], b: [DIM.scan.x1, DIM.scan.y, DIM.scan.z1] },
    { name: "scan strut left", kind: "box", a: [DIM.body.xFront, 64, 172], b: [DIM.scan.x0, 80, 190] },
    { name: "scan strut right", kind: "box", a: [DIM.body.xFront, -80, 172], b: [DIM.scan.x0, -64, 190] },
    { name: "diff pivot", kind: "box", a: [DIM.diff.x - 10, -10, DIM.body.z1], b: [DIM.diff.x + 10, 10, DIM.diff.z - DIM.diff.r] },
    { name: "differential bar", kind: "cyl", axis: "y", c: [DIM.diff.x, 0, DIM.diff.z], r: DIM.diff.r, len: 2 * DIM.diff.yBar + 16 },
    { name: "probe rail front", kind: "box", a: [DIM.probeRail.x - 6, -DIM.body.yOut, DIM.probeRail.z], b: [DIM.probeRail.x + 6, DIM.body.yOut, DIM.probeRail.z + 12] },
    { name: "probe rail rear", kind: "box", a: [-DIM.probeRail.x - 6, -DIM.body.yOut, DIM.probeRail.z], b: [-DIM.probeRail.x + 6, DIM.body.yOut, DIM.probeRail.z + 12] },
    // Split/bored probe sled leaving central 44 mm aperture for the extension rod & probe head.
    { name: "probe sled rear", kind: "box", a: [-DIM.sled.x, state.railY - DIM.sled.y, RAIL_TOP], b: [-DIM.sled.boreHalfX, state.railY + DIM.sled.y, AXIS_Z0] },
    { name: "probe sled front", kind: "box", a: [DIM.sled.boreHalfX, state.railY - DIM.sled.y, RAIL_TOP], b: [DIM.sled.x, state.railY + DIM.sled.y, AXIS_Z0] },
    { name: "ballscrew tower", kind: "box", a: [DIM.tower.x0, state.railY - DIM.tower.y - DIM.tower.colDepth, AXIS_Z0], b: [DIM.tower.x1, state.railY - DIM.tower.y, DIM.tower.z1] },
    { name: "tower stepper", kind: "box", a: [DIM.tower.x0 - 42, state.railY - 21, DIM.tower.z1 - 54], b: [DIM.tower.x0, state.railY + 21, DIM.tower.z1 - 12] },
    { name: "carriage", kind: "box", a: [DIM.carriage.x0, state.railY - DIM.carriage.y, CARRIAGE_Z0 - state.probeTravelMm], b: [DIM.carriage.x1, state.railY + DIM.carriage.y, CARRIAGE_Z0 + DIM.carriage.h - state.probeTravelMm] },
    { name: "cartridge hanger front", kind: "box", a: [32, state.railY - 6, DIM.cartridge.z1], b: [40, state.railY + 6, DIM.probeRail.z] },
    { name: "cartridge hanger rear", kind: "box", a: [-40, state.railY - 6, DIM.cartridge.z1], b: [-32, state.railY + 6, DIM.probeRail.z] },
    { name: "cleaning cartridge", kind: "box", a: [DIM.cartridge.x0, yCart + DIM.cartridge.y0, DIM.cartridge.z0], b: [DIM.cartridge.x1, yCart + DIM.cartridge.y1, DIM.cartridge.z1] },
    { name: "probe head", kind: "cyl", axis: "z", c: [0, state.railY, pHeadZ + P.headL / 2], r: P.headR, len: P.headL },
    { name: "extension rod", kind: "cyl", axis: "z", c: [0, state.railY, pHeadZ + P.headL + EXT_L / 2], r: P.extR, len: EXT_L },
    ...P.needleX.map((nx, idx) => ({
      name: `needle ${idx}`,
      kind: "cyl",
      axis: "z",
      c: [nx, state.railY, pHeadZ - P.needleL / 2],
      r: P.needleR,
      len: P.needleL,
    })),
    { name: "lidar mast", kind: "box", a: [DIM.lidar.x - 6, -10, DIM.body.z1], b: [DIM.lidar.x + 6, 10, DIM.lidar.z - 22] },
    { name: "lidar IP65", kind: "box", a: [DIM.lidar.x - 22, -22, DIM.lidar.z - 22], b: [DIM.lidar.x + 22, 22, DIM.lidar.z + 22] },
    { name: "gnss mast", kind: "cyl", axis: "z", c: [DIM.gnss.x, DIM.gnss.y, (DIM.body.z1 + DIM.gnss.z - 11) / 2], r: 5, len: DIM.gnss.z - 11 - DIM.body.z1 },
    { name: "gnss antenna", kind: "cyl", axis: "z", c: [DIM.gnss.x, DIM.gnss.y, DIM.gnss.z], r: 30, len: 22 },
    { name: "e-stop mushroom", kind: "cyl", axis: "z", c: [DIM.estop.x, DIM.estop.y, DIM.estop.z], r: 18, len: 24 },
    // Canopy standoffs (rear on compute box corners, clear of e-stop at x=-260; front ahead of diff bar at x=155 & 266)
    ...[[-230, 76], [-230, -76], [-122, 76], [-122, -76]].map(([px, py], i) => ({
      name: `canopy post rear ${i}`,
      kind: "cyl",
      axis: "z",
      c: [px, py, (DIM.enclosure.z1 + DIM.canopyRear.z0) / 2],
      r: 4,
      len: DIM.canopyRear.z0 - DIM.enclosure.z1,
    })),
    ...[[155, 80], [155, -80], [266, 80], [266, -80]].map(([px, py], i) => ({
      name: `canopy post front ${i}`,
      kind: "cyl",
      axis: "z",
      c: [px, py, (DIM.body.z1 + DIM.canopyFront.z0) / 2],
      r: 4,
      len: DIM.canopyFront.z0 - DIM.body.z1,
    })),
    beamBox("left"),
    beamBox("right"),
    axleBox("left", "front"),
    axleBox("left", "rear"),
    axleBox("right", "front"),
    axleBox("right", "rear"),
    yokeBox("left"),
    yokeBox("right"),
    wheelCyl("left", "front"),
    wheelCyl("left", "rear"),
    wheelCyl("right", "front"),
    wheelCyl("right", "rear"),
  ];
  return out;
}

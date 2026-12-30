// AgriRover V5: steady-state heat balance of the two sealed electronics boxes under the closed cover.
// Millimetres, watts, degrees C. A hand calculation, not a proof: it needs a soak test on the built rover.
// Run directly to print the cases and checks: node hardware/rover-v5/model/heat.mjs
// [A] marks an assumed coefficient; the reason is beside it. The air under the cover is taken as one
// well-mixed temperature, and each box is one lumped node (V3's h and fin areas): both [A].

import { pathToFileURL } from "node:url";
import { D, roofline } from "./model.mjs";
import { THERMAL as V3 } from "../../rover-v3/model.mjs";

const G = 9.81; // m/s2
const R_AIR = 287.05; // J/(kg K)
const CP = 1005; // J/(kg K) [A] dry air at about 60 C
const P_ATM = 101325; // Pa [A] sea level; at 500 m the flow drops about 3%, so this is slightly generous
const SIGMA = 5.67e-8; // W/(m2 K4)
const K0 = 273.15;

// Assumed values. Defaults are conservative where the answer is uncertain.
export const ASSUME = {
  dniWm2: 1000, // W/m2 direct sun, as V3 THERMAL (clear desert noon)
  diffuseWm2: 100, // [A] diffuse and ground-reflected light on every outer face; a clear sky with bright ground
  sunElevDeg: 60, // [A] sun elevation: the roof gets sin 60 = 0.87 and the side facing the sun gets cos 60 = 0.50. The worst side load is at low sun; this is a middle value
  emissivity: 0.9, // [A] plastic or paint, typically 0.85 to 0.92
  hOut: 5, // W/m2K [A] still air, natural convection. Driving at 1 m/s would give about 9.5, so this is the conservative end
  hIn: 6, // W/m2K [A] natural convection inside the cover at low air speed
  cd: 0.6, // [A] discharge coefficient for sharp-edged openings in a thin wall, typically 0.6 to 0.65
  bayBlocked: 0.5, // [A] share of the open probe-bay gap blocked by the lift, carriage and wiring
  bayZ: D.plate.z0 / 2, // mm [A] mid-height of the open gap between the ground and the bay floor (z 0 to 150)
  boxHScale: 1, // multiplies V3's box h values; set to 0.7 for the 30% worse test
  computeW: V3.computeLossW, // W, from V3 THERMAL
  drivesW: V3.focLossW, // W, from V3 THERMAL
};

// Cover outer faces from model.mjs (D.shell and its roofline), in m2. Each side wall stands on the floor
// line z0 up to the front wall, and on the chin beyond it, as the model draws it.
const S = D.shell;
const WIDTH = 2 * S.y1; // mm, outer width
const LINE = roofline(); // [x, z] points from the rear foot to the nose, mm
let roofMm2 = 0;
let sideMm2 = 0; // one side wall
for (let i = 0; i < LINE.length - 1; i++) {
  const [xa, za] = LINE[i];
  const [xb, zb] = LINE[i + 1];
  const dx = xb - xa;
  const dl = Math.hypot(dx, zb - za);
  const foot = (xa + xb) / 2 >= S.front ? S.chin : S.z0;
  roofMm2 += dl * WIDTH;
  sideMm2 += ((za + zb) / 2 - foot) * dx;
}
export const AREA = {
  roof: roofMm2 / 1e6, // flat roof plus the sloped nose roof
  side: sideMm2 / 1e6, // one side wall
  nose: Math.max(0, LINE[LINE.length - 1][1] - S.chin) * WIDTH / 1e6,
  front: (S.chin - S.z0) * WIDTH / 1e6, // front wall under the chin
  rear: (LINE[0][1] - S.z0) * WIDTH / 1e6, // rear wall up to the roof foot
};
const AREA_TOTAL = AREA.roof + 2 * AREA.side + AREA.nose + AREA.front + AREA.rear;

// Probe bay: open to the ground between x -105 and 105 (model.mjs D.rear.x1 and the bay half-width D.plate.y0).
// The bay is the only inlet that is always there; the side slots below are the vents.
const BAY_MM2 = -2 * D.rear.x1 * 2 * D.plate.y0 * (1 - ASSUME.bayBlocked);

// Vents as model.mjs lists them: the front gills and tail slots are low, the gills over the fan are high.
const V = D.shell.vents;
const gills = (v) => 2 * v.n * v.w * v.h; // both sides, mm2
const tailMm2 = V.tail.z.length * 2 * V.tail.half * V.tail.h;
const tailZ = V.tail.z.reduce((a, b) => a + b, 0) / V.tail.z.length;
const lowMm2All = gills(V.front) + tailMm2;
export const DRAWN_FRONT = { mm2: lowMm2All, z: (gills(V.front) * V.front.z + tailMm2 * tailZ) / lowMm2All }; // low
export const DRAWN_REAR = { mm2: gills(V.fan), z: V.fan.z }; // high
const FAN_SIDE_MM2 = gills(V.fan) / 2; // the fan blows out of one side only

// Fins on the two boxes, so that they have at least the cooling area V3's figures assume.
const boxArea = (b, fins) => {
  const [l, w, h] = [b.x1 - b.x0, 2 * b.y, b.z1 - b.z0];
  const bare = 2 * (l + w) * h + l * w; // no credit for the underside
  return (bare + fins.reduce((a, f) => a + 2 * f.n * f.len * f.deep, 0)) / 1e6;
};
export const FINNED = { compute: boxArea(D.compute, D.fins.compute), drives: boxArea(D.drives, D.fins.drives) };

// Box limits and heat paths: V3 values for h, fin area and limit, reused where the boxes match.
const BOX = {
  compute: { h: V3.computeH_W_m2K, area: V3.computeSurfM2, max: V3.computeMaxC },
  drives: { h: V3.focH_W_m2K, area: V3.focSurfM2, max: V3.focMaxC },
};

const rhoOf = (tC) => P_ATM / (R_AIR * (tC + K0));

// Solar and diffuse load on the outer cover, before paint absorptance (W).
function sunLoadW(k) {
  const e = (k.sunElevDeg * Math.PI) / 180;
  const roof = k.dniWm2 * Math.sin(e) + k.diffuseWm2;
  const sunSide = k.dniWm2 * Math.cos(e) + k.diffuseWm2; // side facing the sun
  const shade = k.diffuseWm2; // other side, nose, front and rear
  return AREA.roof * roof + AREA.side * sunSide + AREA.side * shade + (AREA.nose + AREA.front + AREA.rear) * shade;
}

// Mass flow into the cover through the openings, with the neutral pressure height found by bisection.
// Openings below the neutral height take air in, those above let it out.
function stackInflow(tIn, tOut, openings, k) {
  if (tIn === tOut) return { mIn: 0, zn: 0 }; // no density difference, no stack flow
  const rO = rhoOf(tOut);
  const rI = rhoOf(tIn);
  const term = (zn, o) => {
    const dp = (rO - rI) * G * (zn - o.z) * 1e-3; // Pa, outside minus inside
    const a = k.cd * o.mm2 * 1e-6;
    return dp >= 0 ? a * Math.sqrt(2 * dp * rO) : -a * Math.sqrt(-2 * dp * rI);
  };
  const net = (zn) => openings.reduce((s, o) => s + term(zn, o), 0);
  let lo = -3000;
  let hi = 3000;
  for (let i = 0; i < 100; i++) {
    const mid = (lo + hi) / 2;
    if (net(mid) < 0) lo = mid;
    else hi = mid;
  }
  const zn = (lo + hi) / 2;
  const mIn = openings.reduce((s, o) => s + Math.max(0, term(zn, o)), 0);
  return { mIn, zn };
}

// Cover outer-surface balance: absorbed sun plus inner convection equals outer convection plus sky radiation.
function coverTemp(tIn, tOut, qAbs, k) {
  const f = (tc) => {
    const tk = tc + K0;
    const ta = tOut + K0;
    const hr = k.emissivity * SIGMA * (tk * tk + ta * ta) * (tk + ta);
    return qAbs + k.hIn * AREA_TOTAL * (tIn - tc) - (k.hOut + hr) * AREA_TOTAL * (tc - tOut);
  };
  let lo = tOut - 40; // f > 0 here
  let hi = tOut + 300; // f < 0 here
  for (let i = 0; i < 100; i++) {
    const mid = (lo + hi) / 2;
    if (f(mid) > 0) lo = mid;
    else hi = mid;
  }
  return (lo + hi) / 2;
}

/**
 * Steady state for one design. Options (all optional; defaults are the drawn slots, yellow paint):
 *   alpha         solar absorptance of the paint
 *   lowMm2, lowZ  total open area of the low vents and their height (mm2, mm)
 *   highMm2, highZ total open area of the high vents and their height
 *   fanM3h        sealed fan airflow through the cover (m3/h), 0 for none; the larger of fan and stack flow counts
 *   ambientC      outside air temperature
 *   plus any key of ASSUME to override it (for the sensitivity tests)
 */
export function heat(opts = {}) {
  const k = { ...ASSUME, ...opts };
  const alpha = opts.alpha ?? 0.6;
  const tOut = opts.ambientC ?? 50;
  const lowMm2 = opts.lowMm2 ?? DRAWN_FRONT.mm2;
  const lowZ = opts.lowZ ?? DRAWN_FRONT.z;
  const highMm2 = opts.highMm2 ?? DRAWN_REAR.mm2;
  const highZ = opts.highZ ?? DRAWN_REAR.z;
  const openings = [
    { mm2: BAY_MM2, z: k.bayZ },
    { mm2: lowMm2, z: lowZ },
    { mm2: highMm2, z: highZ },
  ];
  const qAbs = alpha * sunLoadW(k);
  const pElec = k.computeW + k.drivesW;
  const mFan = rhoOf(tOut) * ((opts.fanM3h ?? 0) / 3600);
  // The fan works against the same openings, so count the larger flow, never the sum.
  const massAt = (tIn) => Math.max(stackInflow(tIn, tOut, openings, k).mIn, mFan);
  const g = (tIn) => {
    const tc = coverTemp(tIn, tOut, qAbs, k);
    return pElec + k.hIn * AREA_TOTAL * (tc - tIn) - massAt(tIn) * CP * (tIn - tOut);
  };
  // Bisection on the under-cover air temperature: g > 0 at the ambient, g < 0 well above it.
  let lo = tOut;
  let hi = tOut + 400;
  for (let i = 0; i < 80; i++) {
    const mid = (lo + hi) / 2;
    if (g(mid) > 0) lo = mid;
    else hi = mid;
  }
  const tIn = (lo + hi) / 2;
  const tc = coverTemp(tIn, tOut, qAbs, k);
  const stack = stackInflow(tIn, tOut, openings, k);
  const mTot = Math.max(stack.mIn, mFan);

  // Energy check, computed from the outer side and the air separately.
  const tk = tc + K0;
  const ta = tOut + K0;
  const qConv = k.hOut * AREA_TOTAL * (tc - tOut);
  const qRad = k.emissivity * SIGMA * (tk ** 4 - ta ** 4) * AREA_TOTAL;
  const qAir = mTot * CP * (tIn - tOut);
  const qIn = qAbs + pElec;
  const qOut = qConv + qRad + qAir;

  // Pressure the fan must overcome across the high openings, from the orifice law (Pa). Zero without a fan.
  const qFan = (opts.fanM3h ?? 0) / 3600;
  const fanDpPa = qFan > 0 ? 0.5 * rhoOf(tOut) * (qFan / (k.cd * FAN_SIDE_MM2 * 1e-6)) ** 2 : 0;

  const boxes = {};
  for (const [name, b] of Object.entries(BOX)) {
    const p = name === "compute" ? k.computeW : k.drivesW;
    const h = b.h * k.boxHScale;
    boxes[name] = { tC: tIn + p / (h * b.area), max: b.max };
    boxes[name].margin = b.max - boxes[name].tC;
  }
  return {
    alpha,
    ambientC: tOut,
    sunElevDeg: k.sunElevDeg,
    tIn,
    tCover: tc,
    neutralMm: stack.zn,
    airflowM3h: (mTot / rhoOf(tOut)) * 3600,
    fanDpPa,
    boxes,
    worstMargin: Math.min(...Object.values(boxes).map((b) => b.margin)),
    energy: { qIn, qOut, errPct: (100 * Math.abs(qIn - qOut)) / qIn, qAbs, qConv, qRad, qAir },
  };
}

// Smallest high-vent area at roof height that keeps every box at or under `targetC` with passive venting only.
// Low vent fixed at 12000 mm2 at z 150 (a generous low inlet). Returns Infinity if it is not reached by 200000 mm2.
export function passiveRoofNeed(alpha, targetC) {
  const worst = (a) => {
    const r = heat({ alpha, lowMm2: 12000, lowZ: 150, highMm2: a, highZ: 410 });
    return Math.max(r.boxes.compute.tC, r.boxes.drives.tC);
  };
  if (worst(200000) > targetC) return Infinity;
  let lo = 0;
  let hi = 200000;
  for (let i = 0; i < 60; i++) {
    const mid = (lo + hi) / 2;
    if (worst(mid) > targetC) lo = mid;
    else hi = mid;
  }
  return hi;
}

// Fan airflow needed for a target box temperature, by bisection. Returns Infinity if not reached by 300 m3/h.
export function fanNeed(alpha, targetC) {
  const worst = (f) => {
    const r = heat({ alpha, fanM3h: f });
    return Math.max(r.boxes.compute.tC, r.boxes.drives.tC);
  };
  if (worst(300) > targetC) return Infinity;
  let lo = 0;
  let hi = 300;
  for (let i = 0; i < 60; i++) {
    const mid = (lo + hi) / 2;
    if (worst(mid) > targetC) lo = mid;
    else hi = mid;
  }
  return hi;
}

// The design recommended for the cover. Light cool paint, the drawn slots unchanged, and a small sealed fan
// blowing out through the gills beside it. Passive venting alone does not reach the 5 C margin with practical openings.
// The run exits 1 if this design breaks a limit or the 5 C margin.
export const RECOMMENDED = {
  name: "white + fan 25 m3/h",
  alpha: 0.25,
  lowMm2: DRAWN_FRONT.mm2,
  lowZ: DRAWN_FRONT.z,
  highMm2: DRAWN_REAR.mm2,
  highZ: DRAWN_REAR.z,
  fanM3h: 25,
};

const MARGIN_C = 5;

function fmt(x, d = 1) {
  return x.toFixed(d).padStart(6);
}

function row(label, r) {
  return [
    label.padEnd(34),
    fmt(r.tIn),
    fmt(r.tCover),
    fmt(r.boxes.compute.tC),
    fmt(r.boxes.drives.tC),
    fmt(r.worstMargin),
    fmt(r.airflowM3h, 1),
    fmt(r.energy.errPct, 4),
  ].join(" ");
}

function main() {
  let fail = 0;
  const check = (ok, text) => {
    console.log(`${ok ? "PASS" : "FAIL"}  ${text}`);
    if (!ok) fail++;
  };

  console.log("Geometry, from model.mjs (D.shell, roofline)");
  console.log(
    `  drawn front (low) slots ${DRAWN_FRONT.mm2} mm2 at z ${DRAWN_FRONT.z.toFixed(0)} mm; drawn rear (high) slots ${DRAWN_REAR.mm2} mm2 at z ${DRAWN_REAR.z} mm`,
  );
  console.log(
    `  cover outer area ${AREA_TOTAL.toFixed(3)} m2 (roof ${AREA.roof.toFixed(3)}, each side ${AREA.side.toFixed(3)}); probe-bay inlet ${BAY_MM2.toFixed(0)} mm2 at z ${ASSUME.bayZ} mm`,
  );
  console.log(
    `  V3 box areas and h reused: compute ${V3.computeSurfM2} m2 at ${V3.computeH_W_m2K} W/m2K; drives ${V3.focSurfM2} m2 at ${V3.focH_W_m2K} W/m2K`,
  );
  console.log(
    `  sun: elevation ${ASSUME.sunElevDeg} deg, DNI ${ASSUME.dniWm2} W/m2, diffuse ${ASSUME.diffuseWm2} W/m2; loads ${ASSUME.computeW} W compute + ${ASSUME.drivesW} W drives, ambient 50 C`,
  );

  const header = [
    "Case".padEnd(34),
    "  air",
    " cover",
    "compute",
    " drive",
    "margin",
    "  m3/h",
    "errPct",
  ].join(" ");
  console.log("\n" + header);
  console.log("-".repeat(header.length));

  const yellow = { alpha: 0.6 };
  const white = { alpha: 0.25 };
  const cases = [
    ["(a) drawn slots, yellow a=0.6", heat(yellow)],
    ["(b) drawn slots, white a=0.25", heat(white)],
    ["(c) bigger passive vents, white", heat({ ...white, lowMm2: 12000, lowZ: 150, highMm2: 24000, highZ: 410 })],
    ["(d) drawn slots + fan 25 m3/h, yellow", heat({ ...yellow, fanM3h: 25 })],
  ];
  for (const [label, r] of cases) console.log(row(label, r));

  // What it would take without a fan, and what the fan must move, for 70 C on each box.
  console.log("\nPassive only: roof vent needed for 70 C (with a 12000 mm2 low inlet at z 150):");
  for (const [label, a] of [["yellow a=0.6", 0.6], ["white a=0.25", 0.25]]) {
    const need = passiveRoofNeed(a, 70);
    console.log(`  ${label}: ${Number.isFinite(need) ? Math.round(need) + " mm2 at z 410" : "not reachable below 200000 mm2"}`);
  }
  console.log(`  fan airflow for 70 C: yellow ${fanNeed(0.6, 70).toFixed(1)} m3/h, white ${fanNeed(0.25, 70).toFixed(1)} m3/h`);

  // The recommended design, from the file. Edit RECOMMENDED after the numbers are checked.
  const rec = heat(RECOMMENDED);
  console.log("\nRecommended design:");
  console.log(row(RECOMMENDED.name, rec));
  console.log(
    `  air leaves ${rec.airflowM3h.toFixed(1)} m3/h; neutral pressure height ${rec.neutralMm.toFixed(0)} mm; fan pressure across the high slots ${rec.fanDpPa.toFixed(2)} Pa`,
  );
  console.log(
    `  boxes: compute ${rec.boxes.compute.tC.toFixed(1)} C, drives ${rec.boxes.drives.tC.toFixed(1)} C (limit ${BOX.compute.max} C each); cover ${rec.tCover.toFixed(1)} C`,
  );

  // Sensitivity of the recommended design to 30% worse assumptions, largest change first.
  const base = rec.worstMargin;
  const sens = [
    ["paint absorptance +30%", heat({ ...RECOMMENDED, alpha: RECOMMENDED.alpha * 1.3 })],
    ["fan delivers 30% less", heat({ ...RECOMMENDED, fanM3h: RECOMMENDED.fanM3h * 0.7 })],
    ["box h -30% (V3 values)", heat({ ...RECOMMENDED, boxHScale: 0.7 })],
    ["electronics heat +30%", heat({ ...RECOMMENDED, computeW: ASSUME.computeW * 1.3, drivesW: ASSUME.drivesW * 1.3 })],
    ["outside h -30% (air still)", heat({ ...RECOMMENDED, hOut: ASSUME.hOut * 0.7 })],
    ["vent discharge -30% (Cd)", heat({ ...RECOMMENDED, cd: ASSUME.cd * 0.7 })],
  ].sort((p, q) => q[1].worstMargin - p[1].worstMargin);
  console.log(`\nSensitivity of the recommended design, 30% worse each (worst box margin to 75 C; base ${base.toFixed(1)} C):`);
  for (const [label, r] of sens) console.log(`  ${label.padEnd(30)} margin ${r.worstMargin.toFixed(1)} C (change ${(r.worstMargin - base).toFixed(1)})`);

  // Energy check and limit tests.
  console.log("\nChecks:");
  for (const [label, r] of cases.concat([["recommended", rec]])) {
    check(r.energy.errPct < 1, `${label}: energy in ${r.energy.qIn.toFixed(2)} W, out ${r.energy.qOut.toFixed(2)} W (error ${r.energy.errPct.toFixed(4)}%)`);
  }
  const zero = heat({ alpha: 0.6, dniWm2: 0, diffuseWm2: 0, computeW: 0, drivesW: 0 });
  check(
    Math.abs(zero.tIn - 50) < 1e-6 && Math.abs(zero.tCover - 50) < 1e-6 && Math.abs(zero.boxes.compute.tC - 50) < 1e-6 && Math.abs(zero.boxes.drives.tC - 50) < 1e-6,
    `zero sun and zero power give ambient (air ${zero.tIn.toFixed(6)}, cover ${zero.tCover.toFixed(6)}, boxes ${zero.boxes.compute.tC.toFixed(6)} and ${zero.boxes.drives.tC.toFixed(6)} C)`,
  );

  for (const [name, need] of [["compute", V3.computeSurfM2], ["drives", V3.focSurfM2]]) {
    check(FINNED[name] >= need, `${name} box has ${FINNED[name].toFixed(3)} m2 with its fins; the figures assume ${need}`);
  }

  // The recommended design must stay under each limit and keep the 5 C margin.
  const within = Object.values(rec.boxes).every((b) => b.tC <= b.max && b.margin >= MARGIN_C);
  check(within, `recommended design keeps each box at least ${MARGIN_C} C under its limit`);

  console.log(fail === 0 ? "\nAll checks passed." : `\n${fail} check(s) failed.`);
  process.exitCode = fail === 0 ? 0 : 1;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) main();

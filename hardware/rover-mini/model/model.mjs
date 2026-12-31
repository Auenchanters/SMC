// AgriRover Mini: every dimension, mass and pose. Millimetres and kilograms.
// x forward, y left, z up; origin on level ground under the probe. No imports.
// [A] marks an assumption to measure once parts arrive.

export const D = {
  wheel: { r: 55, w: 30, x: 118, y: 65 }, // 110 mm off-road wheels
  swing: { z: 58, deg: 10 }, // the front axle rolls about this line, up to rubber stops
  gear: { x: 23, y0: 12, y1: 40, z: 16, motorX: 58, motorR: 12.2 }, // worm-gear motor, half sizes about the axle
  tower: { x: 58, y: 48, z0: 50, z1: 246, t: 2 },
  box: { x0: 58, x1: 154, y: 39, z0: 84, z1: 190 },
  battery: { x: 90, y: 70, z: 101 }, // 12 V 4.5 Ah sealed lead-acid
  screw: { y: 34, r: 4, z0: 52, z1: 254 }, // two T8 lead screws, 2 mm per turn
  carriage: { z0: 178, z1: 184, x: 55 }, // parked
  anchor: { x: 42, r: 10, wire: 4, pitch: 12, turnsZ: 65 }, // corkscrews
  probe: { tip: 45, needle: 70, head: 55, depth: 60, low: 10 },
  bar: { x: 166, y: 36, z: 135, r: 6 },
  gap: 200, // clear width between crop rows it is made for
};
D.probe.travel = D.probe.tip + D.probe.depth + D.probe.low;

const AL = 2.7e-6; // kg per cubic mm
const { tower: t, box: b } = D;
const boxMid = (b.x0 + b.x1) / 2;
const shell = 2 * (96 * 106) + 2 * (78 * 106) + 2 * (96 * 78); // six faces of one battery box, square mm

// [what, kg, x, y, z]. Bought parts are estimates [A]; plates come from their size.
export const MASSES = [
  ["4 wheels with hubs", 1.0, 0, 0, 55],
  ["4 worm-gear motors", 0.64, 0, 0, 55],
  ["2 axle beams, front pivot", 0.3, 0, 0, 58],
  ["battery, front", 1.45, 107, 0, 138],
  ["battery, rear", 1.45, -107, 0, 138],
  ["2 battery boxes, 1.5 mm aluminium", 2 * shell * 1.5 * AL, 0, 0, 137],
  ["tower plates, 2 mm aluminium", (2 * 96 * 196 + 2 * 112 * 196) * t.t * AL, 0, 0, 148],
  ["tower top plate, belt, cover", 0.16, 0, 0, 250],
  ["probe lift: motor and 2 lead screws", 0.24, 0, 0, 190],
  ["carriage with 2 anchor motors", 0.36, 0, 0, 200],
  ["2 corkscrew anchors", 0.08, 0, 0, 110],
  ["soil probe and spring foot", 0.26, 0, 0, 120],
  ["motor drivers in their box", 0.18, boxMid, 0, 206],
  ["ESP32, gyro, radio in their box", 0.18, -boxMid, 0, 206],
  ["2 grab bars", 2 * 160 * 0.0002, 0, 0, 135],
  ["wire, plugs, bolts", 0.35, 0, 0, 130],
];

const rad = Math.PI / 180;
export const SOIL = {
  moistN: 42, dryN: 106, // push needed at 60 mm, from rover-v1/DESIGN.md
  reserve: 0.8, // share of the weight that may be used before wheels unload
};

export function balance() {
  const kg = MASSES.reduce((s, m) => s + m[1], 0);
  const [x, y, z] = [2, 3, 4].map((i) => MASSES.reduce((s, m) => s + m[1] * m[i], 0) / kg);
  const weightPushN = SOIL.reserve * kg * 9.81 * (D.wheel.x / (D.wheel.x + Math.abs(x)));
  // Tipping sideways. Until the front axle meets its stops, the body can roll about a line from
  // a rear wheel's contact to the front pivot; after that it stands on all four wheels.
  const k = (x + D.wheel.x) / (2 * D.wheel.x);
  const soft = Math.atan((D.wheel.y * (1 - k) - Math.abs(y)) / (z - D.swing.z * k)) / rad;
  const full = Math.atan((D.wheel.y - Math.abs(y)) / z) / rad;
  return { kg, x, y, z, weightPushN, sideTipDeg: Math.min(soft, full), sideTipOnStopsDeg: full, foreAftTipDeg: Math.atan((D.wheel.x - Math.abs(x)) / z) / rad };
}

/** What both corkscrews must hold in dry soil, and the soil strength along them that this takes. */
export function anchors() {
  const needN = Math.max(0, SOIL.dryN - balance().weightPushN);
  const area = 2 * Math.PI * D.anchor.r * D.probe.depth; // side of the soil plug each one grips, square mm
  return { needN, needKPa: (needN / 2 / area) * 1000 };
}

/** The lift: speed, time for one probe, and motor torque at the dry-soil push. */
export function lift(rpm = 200, lead = 2, efficiency = 0.25) {
  const mmPerS = (rpm / 60) * lead;
  const cycleS = (2 * (D.probe.tip + D.probe.depth)) / mmPerS + 3;
  return { mmPerS, cycleS, torqueNm: (SOIL.dryN * lead) / 1000 / (2 * Math.PI * efficiency), anchorRpm: (mmPerS / D.anchor.pitch) * 60 };
}

/** Circle it sweeps when it turns on the spot. */
export const turningCircle = () => 2 * Math.hypot(D.wheel.x + D.wheel.r, D.wheel.y + D.wheel.w / 2);

/**
 * Pose on uneven ground: heights under the front-left, rear-left, front-right and rear-right wheels.
 * Finds the pitch, roll, height and front-axle swing that put all four wheels on the ground.
 */
export function pose(heights) {
  const { x, y, r } = D.wheel;
  const wheels = [[x, y], [-x, y], [x, -y], [-x, -y]];
  const error = ([pitch, roll, z, swing]) =>
    wheels.map(([wx, wy], i) => {
      const a = wx > 0 ? swing : 0;
      const dz = r - D.swing.z;
      const py = wy * Math.cos(a) - dz * Math.sin(a);
      const pz = D.swing.z + wy * Math.sin(a) + dz * Math.cos(a);
      const up = py * Math.sin(roll) + pz * Math.cos(roll);
      return z - wx * Math.sin(pitch) + up * Math.cos(pitch) - (heights[i] + r);
    });
  let v = [0, 0, 0, 0];
  for (let n = 0; n < 6; n++) {
    const e = error(v);
    const step = [1e-5, 1e-5, 1e-3, 1e-5];
    const m = e.map((ei, row) => [...v.map((_, j) => (error(v.map((q, l) => (l === j ? q + step[j] : q)))[row] - ei) / step[j]), -ei]);
    for (let i = 0; i < 4; i++) {
      let p = i;
      for (let o = i + 1; o < 4; o++) if (Math.abs(m[o][i]) > Math.abs(m[p][i])) p = o;
      [m[i], m[p]] = [m[p], m[i]];
      for (let j = 0; j < 4; j++) {
        if (j === i) continue;
        const f = m[j][i] / m[i][i];
        m[j] = m[j].map((q, l) => q - f * m[i][l]);
      }
    }
    v = v.map((q, i) => q + m[i][4] / m[i][i]);
  }
  const limit = D.swing.deg * rad;
  return { pitch: v[0], roll: v[1], z: v[2], swing: Math.max(-limit, Math.min(limit, v[3])), rawSwingDeg: v[3] / rad };
}

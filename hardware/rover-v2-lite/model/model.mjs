// AgriRover v2-lite: every dimension, mass and pose. Millimetres and kilograms.
// x forward, y left, z up; origin on level ground under the probe. No imports.

export const D = {
  wheel: { r: 82.5, w: 60, x: 150, y: 167.5 }, // 6.5 in hoverboard hub-motor wheels
  pivot: { y: 120, z: 180 },
  beam: { w: 15, h: 30, x0: -172, x1: 212 }, // 30 x 15 x 2 box section
  bar: { x: 200, r: 10, pinR: 5, slot: 26, float: 9 }, // balance bar, at pivot height
  twistDeg: 12, // rubber stops
  body: { x: 185, bayX: 95, y: 100, z0: 150, z1: 310 },
  cage: { x: 90, y: 95, z0: 160, z1: 620, r: 9.5 },
  bull: { x: 250, y: 120, z0: 130, z1: 250, r: 11 },
  rear: { x: -235, y: 100, z: 200, r: 11 },
  rail: { z0: 160, z1: 612 },
  carriageZ: 430, // parked; carriage is 64 tall
  probe: { tip: 150, needle: 70, head: 55, depth: 60, low: 20 },
};
D.probe.travel = D.probe.tip + D.probe.depth + D.probe.low;

const { cage: c, bull: b, rear: k, body } = D;
const both = (f) => [f(1), f(-1)].flat();

// Tubes: [from, to] pairs. The 3D model and the weight both come from these lists.
export const TUBES = {
  cage: {
    kgPerM: 0.53, // 19 x 1.2 mm round tube
    r: c.r,
    lines: both((s) => [
      ...[c.x, -c.x].map((x) => [[x, s * c.y, c.z0], [x, s * c.y, c.z1]]),
      [[-c.x, s * c.y, c.z1], [c.x, s * c.y, c.z1]],
      [[-c.x, s * c.y, 440], [c.x, s * c.y, 440]],
      [[s * c.x, -c.y, c.z1], [s * c.x, c.y, c.z1]],
      ...[1, -1].map((f) => [[f * c.x, s * c.y, 500], [f * 178, s * c.y, 316]]),
    ]).concat([[[-30, -c.y, c.z1], [-30, c.y, c.z1]]]),
  },
  bull: {
    kgPerM: 0.76, // 22 x 1.5 mm round tube
    r: b.r,
    lines: [
      [[b.x, -b.y + 25, b.z1], [b.x, b.y - 25, b.z1]],
      [[b.x, -b.y + 25, b.z0], [b.x, b.y - 25, b.z0]],
      ...both((s) => [
        [[b.x, s * (b.y - 25), b.z1], [b.x, s * b.y, b.z1 - 25]],
        [[b.x, s * b.y, b.z1 - 25], [b.x, s * b.y, b.z0 + 25]],
        [[b.x, s * b.y, b.z0 + 25], [b.x, s * (b.y - 25), b.z0]],
        [[body.x, s * 60, b.z1], [b.x, s * 60, b.z1]],
        [[body.x, s * 30, 135], [b.x, s * 30, b.z0]],
      ]),
    ],
  },
  rear: {
    kgPerM: 0.76,
    r: k.r,
    lines: [
      [[k.x, -k.y, k.z], [k.x, k.y, k.z]],
      ...both((s) => [[[-body.x, s * 60, k.z], [k.x, s * 60, k.z]]]),
    ],
  },
  frame: {
    kgPerM: 0.87, // 20 x 20 x 1.5 mm square tube
    square: 20,
    lines: [
      ...both((s) => [[[-body.x, s * 90, 160], [body.x, s * 90, 160]]]),
      ...[-175, -105, 105, 175].map((x) => [[x, -90, 160], [x, 90, 160]]),
    ],
  },
};
const length = (lines) =>
  lines.reduce((sum, [p, q]) => sum + Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]), 0) / 1000;
const centre = (lines) => {
  let total = 0;
  const at = [0, 0, 0];
  for (const [p, q] of lines) {
    const l = Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]);
    total += l;
    for (let i = 0; i < 3; i++) at[i] += (l * (p[i] + q[i])) / 2;
  }
  return at.map((v) => v / total);
};

const tubes = (name, label) => [
  label, length(TUBES[name].lines) * TUBES[name].kgPerM, ...centre(TUBES[name].lines),
];
const STEEL = 7.85e-6; // kg per cubic mm

// [what, kg, x, y, z]. Bought parts are estimates [A]; steel comes from its size.
export const MASSES = [
  ["4 hub-motor wheels", 9.6, 0, 0, 82.5],
  ["2 batteries, rear box", 4.8, -136, 0, 230],
  ["1 battery, front box", 2.4, 136, 50, 230],
  ["fuses and motor driver, front box", 0.3, 136, -50, 200],
  ["2 motor boards in a steel box", 0.9, 142, 0, 331],
  ["ESP32 in its box", 0.35, -142, 0, 337],
  ["window mechanism and slide", 1.4, -40, 0, 420],
  ["probe, carriage and foot", 0.7, 0, 0, 300],
  ["wire, plugs, bolts", 0.7, 0, 0, 260],
  tubes("frame", "base frame"),
  ["2 steel boxes, 1.2 mm", 2 * 125200 * 1.2 * STEEL, 0, 0, 230],
  ["2 skid plates, 3 mm", 2 * 85 * 200 * 3 * STEEL, 0, 0, 152],
  ["2 rocker beams with wheel brackets", 2 * (0.384 * 1.29 + 4 * 0.07 + 0.2), 8, 0, 160],
  ["balance bar, pins and slots", 0.5, 200, 0, 180],
  tubes("cage", "roll cage"),
  tubes("bull", "front bull bar"),
  tubes("rear", "rear bar"),
];

export function balance() {
  const kg = MASSES.reduce((s, m) => s + m[1], 0);
  const at = [2, 3, 4].map((i) => MASSES.reduce((s, m) => s + m[1] * m[i], 0) / kg);
  const off = Math.abs(at[0]);
  const lift = kg * 9.81 * (D.wheel.x / (D.wheel.x + off));
  const deg = 180 / Math.PI;
  return {
    kg,
    x: at[0],
    y: at[1],
    z: at[2],
    usablePushN: 0.8 * lift,
    sideTipDeg: Math.atan((D.wheel.y - Math.abs(at[1])) / at[2]) * deg,
    foreAftTipDeg: Math.atan((D.wheel.x - off) / at[2]) * deg,
  };
}

/** How far a balance-bar pin moves in its slot, along the bar, and how far the bar tilts. */
export function barMovement(deg, x = D.bar.x, above = 0) {
  const t = (deg * Math.PI) / 180;
  const slide = Math.max(
    ...[t, -t].map((a) => Math.abs((x + above * Math.sin(a)) / Math.cos(a) - x)),
  );
  const tilt = Math.asin((x * Math.sin(t)) / D.pivot.y);
  return { slide, along: D.pivot.y * (1 - Math.cos(tilt)), tiltDeg: (tilt * 180) / Math.PI };
}

/**
 * Pose on uneven ground: heights under the front-left, rear-left, front-right and rear-right wheels.
 * Finds the pitch, roll, height and beam angle that put all four wheels on the ground.
 */
export function pose(heights) {
  const { x, y, r } = D.wheel;
  const drop = r - D.pivot.z;
  const wheels = [[x, 1], [-x, 1], [x, -1], [-x, -1]];
  const error = ([pitch, roll, z, twist]) =>
    wheels.map(([wx, s], i) => {
      const a = s * twist;
      const px = wx * Math.cos(a) + drop * Math.sin(a);
      const pz = D.pivot.z - wx * Math.sin(a) + drop * Math.cos(a);
      const up = s * y * Math.sin(roll) + pz * Math.cos(roll);
      return z - px * Math.sin(pitch) + up * Math.cos(pitch) - (heights[i] + r);
    });
  let v = [0, 0, 0, 0];
  for (let n = 0; n < 6; n++) {
    const e = error(v);
    const step = [1e-5, 1e-5, 1e-3, 1e-5];
    const m = e.map((ei, row) => [
      ...v.map((_, j) => (error(v.map((q, l) => (l === j ? q + step[j] : q)))[row] - ei) / step[j]),
      -ei,
    ]);
    for (let i = 0; i < 4; i++) {
      const p = m.slice(i).reduce((best, _, o) => (Math.abs(m[i + o][i]) > Math.abs(m[best][i]) ? i + o : best), i);
      [m[i], m[p]] = [m[p], m[i]];
      for (let j = 0; j < 4; j++) {
        if (j === i) continue;
        const f = m[j][i] / m[i][i];
        m[j] = m[j].map((q, l) => q - f * m[i][l]);
      }
    }
    v = v.map((q, i) => q + m[i][4] / m[i][i]);
  }
  const limit = (D.twistDeg * Math.PI) / 180;
  return { pitch: v[0], roll: v[1], z: v[2], twist: Math.max(-limit, Math.min(limit, v[3])) };
}

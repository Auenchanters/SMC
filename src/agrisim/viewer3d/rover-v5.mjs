// AgriRover V5: V4 with a two-stage lift inside a closed body. Every dimension, mass, part position and motion. Millimetres, kilograms, newtons.
// x forward, y left, z up; origin on level ground under the probe and the rocker pivots. No imports.
// [A] marks an assumption to confirm on a datasheet or a bench rig before buying or cutting metal.

const rad = Math.PI / 180;

export const D = {
  wheel: { r: 108, w: 56, x: 170, y: 168, mud: 10 }, // 8.5 x 2.2 in foam-filled lug tyres on geared hub motors
  stub: { d: 16 },
  pivot: { z: 215, r: 15 },
  beam: { y0: 109, y1: 124, h: 65, x: 206, // 15 x 65 mm, centred on the pivot height
    // Hollow: a milled tub with a bonded 3 mm lid, solid at the pivot, the slider slot and the wheel brackets.
    wall: 3, solid: [[-184, -156], [-24, 24], [98, 140], [156, 184]] },
  plate: { y0: 95, y1: 98, x: 275, z0: 150, z1: 272 },
  window: { x0: 105, x1: 135, z0: 173, z1: 257 }, // opening in each side plate for the balance bar
  // Balance bar at PIVOT HEIGHT, in its own tunnel. A slider on each end rides in a slot cut in the beam.
  bar: { x: 120, z: 215, r: 8, bore: 5.5, end: 103, pinR: 5, sliderX: 18, sliderZ: 19, slotX: 34, reach: 122, maxDeg: 15 },
  rear: { x0: -275, x1: -105 },
  front: { x0: 135, x1: 275 },
  wall: 5,
  air: { r: 27.5, len: 128, wall: 1.5 }, // two small tanks, one above the other
  compute: { x0: -265, x1: -115, y: 84, z0: 278, z1: 378 },
  drives: { x0: 142, x1: 256, y: 84, z0: 278, z1: 352, wall: 4 },
  roofRear: { x0: -285, x1: -80, y: 98, z0: 398, z1: 404 },
  roofFront: { x0: 62, x1: 280, y: 98, z0: 368, z1: 374 },
  // One moulded plastic cover: a single curve from the tail, over the lift, to a thin nose.
  shell: { x0: -287, x1: 288, y0: 95.5, y1: 98, z0: 272, front: 257, chin: 327, t: 3, wall: 2.5, edge: 20, top: 424,
    tail: { x: -95, ctrl: -200, z: 408 }, hood: { x: 40, ctrl: 200, z: 336 },
    plan: { tail: 24, nose: 55 }, roll: { tail: 14, nose: 5 }, // corner radii seen from above, and of the end edges
    vents: { // gills on both sides: n slots, first centre x, pitch, width, height, centre z, lean in degrees
      fan: { n: 6, x: 68, pitch: 12, w: 7, h: 52, z: 346, lean: 20 },
      front: { n: 6, x: 170, pitch: 12, w: 6, h: 26, z: 312, lean: 20 },
      tail: { half: 60, h: 7, z: [306, 318, 330] }, // slots across the tail
    } },
  // Fins on the sealed boxes: n fins in all, each len long and standing deep off the box.
  fins: {
    compute: [{ side: "sides", n: 24, len: 150, deep: 8 }],
    drives: [{ side: "sides", n: 18, len: 90, deep: 8 }, { side: "top", n: 14, len: 88, deep: 14 }],
  },
  fan: { x: [68, 128], y: [78, 93], z: [316, 376] }, // 60 x 60 x 15 mm, sealed, blows out of the left side
  // Two-stage lift. The middle stage moves half as far as the probe. [A] bearing and belt sizes.
  tele: { x: 30, housing: [-88, -67], stage: [-66, -42], foot: 199, len: 203, bearing: [155, 236] },
  estop: { x: -247, y: -66, body: [380, 403], z: 428 }, // on top of the roof, in reach
  bumper: { x0: -290, x1: -275 },
  scan: { x0: 283, x1: 307, y: 122, z0: 162, z1: 200 }, // sits between the tyres, not across them
  lidar: { x: 284, z: 302, s: 44 },
  rail: { x: 42, w: 12, z0: 252, z1: 264 },
  cartridge: { x: 32, y: 28, z0: 158, z1: 196, slide: 52 },
  probe: { tip: 202, needle: 110, needleR: 1.75, headR: 18, headL: 48, rodR: 9, depth: 100, slack: 20 },
  lane: 600, // clear width between tomato rows in configs/demo.yaml
};
const P = D.probe;
export const STROKE = P.tip + P.depth + P.slack;
const AXIS = D.rail.z1 + 8;
export const CARRIAGE = P.tip + P.needle + P.headL; // sits straight on the probe head: no long rod
export const TOP = D.tele.foot + D.tele.len;
// Probe lift: two stages. 12 mm ballscrew, 2 mm lead, moves the middle stage; a belt doubles it. Driven 1:1 by a closed-loop NEMA 17 with a brake.
export const LIFT = {
  lead: 2, ratio: 1, stages: 2, efficiency: 0.85 * 0.95, // screw, then the doubling belt [A]
   dragNm: 0.03,
  lowerMmS: 50, insertMmS: 16.7, pullMmS: 25, raiseMmS: 50, rampS: 0.2,
  // Usable motor torque against speed at 36 V [A]: replace with the chosen motor's datasheet curve.
  curve: [[0, 0.6], [200, 0.55], [400, 0.42], [600, 0.31], [900, 0.2], [1200, 0.12], [1500, 0.05]],
  pushN: 240, clayN: 107.5, dryN: 228.8, // push limit; pull-out and dry crust as in V3 [A]
  movingKg: 1.0,
  // The rest of one probe stop, unchanged from V3: read, close wiper, blast, check, open wiper.
  restS: 2.0 + 1.5 + 0.8 + 2.0 + 1.5,
};
export function motorTorque(rpm) {
  const c = LIFT.curve;
  for (let i = 1; i < c.length; i++) if (rpm <= c[i][0]) {
    const [a, b] = [c[i - 1], c[i]];
    return a[1] + ((b[1] - a[1]) * (rpm - a[0])) / (b[0] - a[0]);
  }
  return 0;
}
/** Each move of the lift: speed, motor speed, torque needed and torque available. */
export function lift() {
  const L = LIFT;
  const weight = L.movingKg * 9.81;
  const move = (name, mm, mmS, force) => {
    const rpm = (mmS / L.stages / L.lead) * 60 * L.ratio;
    const needNm = ((force * L.stages * L.lead) / 1000 / (2 * Math.PI * L.efficiency) + L.dragNm) / L.ratio;
    return { name, seconds: mm / mmS + L.rampS, rpm, needNm, haveNm: motorTorque(rpm) };
  };
  const moves = [
    move("lower", P.tip, L.lowerMmS, 0),
    move("insert", P.depth, L.insertMmS, L.pushN),
    move("pull out", P.depth, L.pullMmS, L.clayN + weight),
    move("raise", P.tip, L.raiseMmS, weight),
  ];
  return { moves, cycleS: moves.reduce((s, m) => s + m.seconds, 0) + L.restS };
}

// Weight of the drawn metal whose name matches, in kg, so that the list below cannot drift from the design.
const DENSITY = { alloy: 2.7e-6, paint: 2.7e-6, steel: 7.85e-6, shell: 1.05e-6 }; // kg/mm3
export function beamFill() {
  const { y0, y1, h, x, wall, solid } = D.beam, w = y1 - y0;
  const hollow = 1 - ((w - 2 * wall) * (h - 2 * wall)) / (w * h);
  const block = solid.reduce((s, [a, b]) => s + b - a, 0) / (2 * x);
  return block + (1 - block) * hollow - (D.bar.slotX * D.bar.sliderZ) / (2 * x * h);
}
function drawnKg(re) {
  return parts().filter((p) => re.test(p.name)).reduce((s, p) => {
    const mm3 = p.kind === "box" ? [p.x, p.y, p.z].reduce((v, [a, b]) => v * (b - a), 1) : Math.PI * p.r ** 2 * p.len;
    const fill = /^rocker beam/.test(p.name) ? beamFill() : /^balance bar/.test(p.name) ? 1 - (D.bar.bore / D.bar.r) ** 2 : 1;
    return s + mm3 * fill * DENSITY[p.look];
  }, 0);
}

// [what, kg, x, y, z]. Metal is weighed from the drawing; bought parts are V3's estimates [A].
export const MASSES = [
  ["4 hub motors with foam tyres", 12.0, 0, 0, 108],
  ["2 hollow rocker beams, axle brackets, pivots, seals", drawnKg(/^(rocker beam|axle bracket|stub axle|pivot tube)/) + 0.05, 0, 0, 190],
  ["side plates, floors, walls, lids, bumper", drawnKg(/^(side plate|tunnel wall|(rear|front) bay)/) + 0.1, 0, 0, 208],
  ["balance bar, sliders, bearing, boots", drawnKg(/^(balance bar|bar )/) + 0.18, 120, 0, 215],
  ["battery pack, protection board, heater, cradle", 4.15, -190, 0, 208],
  ["2 dual motor drives in finned box", 1.35, 199, 0, 315],
  ["1 L water tank full, pump, filter", 1.55, 205, 25, 200],
  ["air tank, compressor, filter", 1.15, 205, -62, 205],
  ["compute box with backup supply and radio", 1.45, -190, 0, 328],
  ["two-stage lift: screw, stages, belt, motor, load cell", 3.0, -12, -50, 315],
  ["wiper cartridge, actuator, hoses", 0.85, 0, 0, 177],
  ["scan bar, 2 cameras, lidar, GNSS, e-stop", 0.95, 60, 0, 290],
  ["moulded cover with ribs and fixings", drawnKg(/^cover/) + 0.15, -10, 0, 370],
  ["wiring, fasteners, glands", 0.9, 0, 0, 240],
  ["cooling fan with filter", 0.08, 98, 85, 346],
];

export function balance() {
  const kg = MASSES.reduce((s, m) => s + m[1], 0);
  const [x, y, z] = [2, 3, 4].map((i) => MASSES.reduce((s, m) => s + m[1] * m[i], 0) / kg);
  // The body hangs on the two rocker pivots, so sideways it stands on all four wheels.
  return {
    kg, x, y, z,
    sideDeg: Math.atan((D.wheel.y - Math.abs(y)) / z) / rad,
    foreAftDeg: Math.atan((D.wheel.x - Math.abs(x)) / z) / rad,
    pushN: 0.8 * kg * 9.81,
  };
}

/** Balance-bar motion with the rockers tilted `deg` each way, from the real pivot and slot positions. */
export function suspension(deg, bar = D.bar) {
  const a = deg * rad;
  const h = bar.z - D.pivot.z;
  const along = bar.x * Math.cos(a) - h * Math.sin(a) - bar.x; // how far the beam's slot carries away
  const up = bar.x * Math.sin(a) + h * Math.cos(a) - h;
  const mid = (D.beam.y0 + D.beam.y1) / 2;
  const tilt = Math.atan2(up, mid);
  return {
    slideMm: along,
    freeMm: (bar.slotX - bar.sliderX) / 2,
    barDeg: tilt / rad,
    // How much of the beam's 15 mm thickness the tilted pin still passes through.
    pinInBeamMm: Math.min(D.beam.y1, bar.reach * Math.cos(tilt)) - D.beam.y0,
    // The largest bump under ONE wheel, the other three level, that gives this tilt.
    oneWheelBumpMm: 2 * D.wheel.x * Math.sin(2 * Math.abs(a)),
  };
}

/** Stresses in the parts V4 changes or V3 described wrongly, for a 3 g bump. */
export function strength() {
  const { kg } = balance();
  const wheelN = (kg * 9.81) / 4;
  const pinN = (3 * wheelN * D.wheel.x) / D.bar.x; // one wheel's bump carried to the bar end
  const mid = (D.beam.y0 + D.beam.y1) / 2;
  const barMPa = (pinN * mid) / (((Math.PI * (2 * D.bar.r) ** 3) / 32) * (1 - (D.bar.bore / D.bar.r) ** 4));
  const arm = D.wheel.y - 127.5; // hub centre to the axle bracket: held from ONE side
  const side = 0.45 * wheelN * D.wheel.r; // skidding sideways on loam
  const stubMPa = (3 * wheelN * arm + side) / ((Math.PI * D.stub.d ** 3) / 32);
  // Beam: a 3 g bump on one wheel while its tyre skids sideways. The wheel stands outboard of the beam, so this twists it too.
  const { h, wall } = D.beam, w = D.beam.y1 - D.beam.y0, [wi, hi] = [w - 2 * wall, h - 2 * wall];
  const [upN, skidN] = [3 * wheelN, 0.45 * wheelN];
  const [bendUp, bendSide] = [upN * D.wheel.x, skidN * D.wheel.x];
  const twist = upN * (D.wheel.y - mid) + skidN * D.pivot.z;
  const vonMises = (s, t) => Math.hypot(s, Math.sqrt(3) * t);
  const tubeMPa = vonMises(
    bendUp / ((w * h ** 3 - wi * hi ** 3) / 6 / h) + bendSide / ((h * w ** 3 - hi * wi ** 3) / 6 / w),
    twist / (2 * (w - wall) * (h - wall) * wall), // closed tube
  );
  const leg = (h - D.bar.sliderZ) / 2; // solid metal above and below the slot
  const slotMPa = vonMises(
    bendUp / ((w * (h ** 3 - D.bar.sliderZ ** 3)) / 6 / h) + bendSide / ((2 * leg * w ** 2) / 6),
    twist / (2 * 0.22 * leg * w ** 2), // two separate bars in twist
  );
  const beamMPa = Math.max(tubeMPa, slotMPa);
  return { pinN, barMPa, barFoS: 655 / barMPa, stubMPa, stubFoS: 860 / stubMPa, beamMPa, beamFoS: 276 / beamMPa };
}

/** Air the two tanks hold, in litres, from their drawn size. */
export const airLitres = () => (2 * Math.PI * (D.air.r - D.air.wall) ** 2 * (D.air.len - 2 * D.air.wall)) / 1e6;

/** The top outline of the cover, tail to nose, as [x, z] points on two smooth curves joined by a flat. */
export function roofline(steps = 12) {
  const H = D.shell;
  const curve = (x0, x1, c, zEnd) => Array.from({ length: steps + 1 }, (_, i) => {
    const t = i / steps, u = 1 - t;
    return [u * u * x0 + 2 * u * t * c + t * t * x1, H.top + (zEnd - H.top) * t * t];
  });
  const hood = curve(H.hood.x, H.x1, H.hood.ctrl, H.hood.z);
  const k = hood.findIndex(([x]) => x > H.front); // a point exactly over the front wall
  const [a, b] = [hood[k - 1], hood[k]], f = (H.front - a[0]) / (b[0] - a[0]);
  hood.splice(k, 0, [H.front, a[1] + f * (b[1] - a[1])]);
  return [...curve(H.tail.x, H.x0, H.tail.ctrl, H.tail.z).reverse(), ...hood];
}

/** Room between a point and the inside of the cover, whose long edges are rounded. Negative means it sticks out. */
export function roomUnderCover(x, y, z) {
  const H = D.shell, line = roofline();
  const i = Math.max(1, line.findIndex(([px]) => px >= x));
  const [a, b] = [line[i - 1], line[i]];
  const top = a[1] + ((b[1] - a[1]) * (x - a[0])) / (b[0] - a[0]) - H.t;
  // The ends are rounded too, seen from above and from the side.
  const rolled = (d, r) => (d < r ? r - Math.sqrt(Math.max(0, r * r - (r - d) ** 2)) : 0);
  const [dt, dn] = [Math.max(0, x - H.x0), Math.max(0, H.x1 - x)];
  const half = H.y0 - Math.max(rolled(dt, H.plan.tail), rolled(dn, H.plan.nose));
  const roof = top - rolled(dt, H.roll.tail) - rolled(dn, H.roll.nose);
  const r = H.edge - H.t, dy = Math.abs(y) - (half - r), dz = z - (roof - r);
  if (dy > 0 && dz > 0) return r - Math.hypot(dy, dz);
  return Math.min(half - Math.abs(y), roof - z);
}

/** Lane width needed, by the same formula as V3's audit (configs/demo.yaml). */
export function laneNeed(length, width) {
  const hl = length / 2, hw = width / 2;
  return width + 2 * (50 + 15 + hl * Math.sin(0.12) + hw * Math.cos(0.12) - hw);
}

/**
 * Every solid, in the body's frame. `tilt` is the rocker angle in degrees (left nose-up positive),
 * `travel` how far the probe is lowered, `wiper` 0 closed to 1 slid aside.
 * move: which rigid group a part belongs to. Blender animates the same groups about the same pivots.
 */
export function parts({ tilt = 0, travel = 0, wiper = 0 } = {}) {
  const list = [];
  const box = (name, x, y, z, look = "steel", move = "body") => list.push({ name, kind: "box", x, y, z, look, move });
  const cyl = (name, axis, c, r, len, look = "steel", move = "body") => list.push({ name, kind: "cyl", axis, c, r, len, look, move });
  const { plate: pl, window: w, wall: t } = D;
  for (const s of [1, -1]) {
    const S = s > 0 ? "left" : "right";
    const Y = (a, b) => (s > 0 ? [a, b] : [-b, -a]);
    const y = Y(pl.y0, pl.y1);
    box(`side plate ${S} rear`, [-pl.x, w.x0], y, [pl.z0, pl.z1], "paint");
    box(`side plate ${S} front`, [w.x1, pl.x], y, [pl.z0, pl.z1], "paint");
    box(`side plate ${S} over window`, [w.x0, w.x1], y, [w.z1, pl.z1], "paint");
    box(`side plate ${S} under window`, [w.x0, w.x1], y, [pl.z0, w.z0], "paint");
    cyl(`pivot tube ${S}`, "y", [0, s * 103.5, D.pivot.z], D.pivot.r, 11, "steel");
    const m = `rocker ${S}`;
    box(`rocker beam ${S}`, [-D.beam.x, D.beam.x], Y(D.beam.y0, D.beam.y1), [D.pivot.z - D.beam.h / 2, D.pivot.z + D.beam.h / 2], "alloy", m);
    for (const e of [1, -1]) {
      const E = e > 0 ? "front" : "rear";
      box(`axle bracket ${E} ${S}`, [e * D.wheel.x - 14, e * D.wheel.x + 14], Y(105.5, 127.5), [94, 182.5], "alloy", m);
      cyl(`stub axle ${E} ${S}`, "y", [e * D.wheel.x, s * 134, D.wheel.r], D.stub.d / 2, 13, "steel", m);
      cyl(`wheel ${E} ${S}`, "y", [e * D.wheel.x, s * D.wheel.y, D.wheel.r], D.wheel.r, D.wheel.w, "tyre", m);
    }
  }
  cyl("balance bar", "y", [D.bar.x, 0, D.bar.z], D.bar.r, 2 * D.bar.end, "steel", "bar");
  for (const s of [1, -1]) cyl(`bar pin ${s > 0 ? "left" : "right"}`, "y", [D.bar.x, s * (D.bar.end + D.bar.reach) / 2, D.bar.z], D.bar.pinR, D.bar.reach - D.bar.end, "steel", "bar");
  cyl("bar bearing shaft", "x", [120, 0, D.bar.z], 6, 30, "steel");
  box("tunnel wall rear", [105, 107], [-95, 95], [150, 272], "alloy");
  box("tunnel wall front", [133, 135], [-95, 95], [150, 272], "alloy");

  // Rear bay: 24 cells lying along x in 2 rows of 12, with the electrics beside them.
  box("rear bay floor", [-275, -105], [-95, 95], [150, 152], "alloy");
  box("rear bay end wall", [-275, -272], [-95, 95], [152, 272], "alloy");
  box("rear bay inner wall", [-107, -105], [-95, 95], [152, 252], "alloy");
  box("rear bay lid", [-272, -107], [-95, 95], [270, 272], "alloy");
  for (let i = 0; i < 24; i++) {
    const [a, b, c] = [i % 2, Math.floor(i / 2) % 4, Math.floor(i / 8)];
    cyl(`cell ${i + 1}`, "x", [-226 + a * 72, 74 - b * 33, 172 + c * 33], 16.1, 70.5, "cell");
  }
  box("battery protection board", [-262, -122], [-62, -46], [158, 238], "board");
  box("contactor and fuse", [-250, -170], [-90, -66], [158, 230], "dark");

  // Front bay: water on the left, air on the right. Nothing electrical.
  box("front bay floor", [135, 275], [-95, 95], [150, 152], "alloy");
  box("front bay end wall", [272, 275], [-95, 95], [152, 272], "alloy");
  box("front bay lid", [135, 272], [-95, 95], [270, 272], "alloy");
  box("water tank 1 L", [140, 268], [-28, 90], [155, 230], "tank");
  cyl("water pump", "x", [180, 60, 246], 14, 70, "dark");
  for (const [n, z] of [["lower", 184], ["upper", 240]]) cyl(`air tank ${n}`, "x", [204, -62, z], D.air.r, D.air.len, "alloy");
  box("compressor", [145, 215], [-28, 22], [232, 267], "dark");
  box("bumper", [D.bumper.x0, D.bumper.x1], [-99, 99], [165, 235], "rubber");

  const B = (name, b, look) => box(name, [b.x0, b.x1], [-b.y, b.y], [b.z0, b.z1], look);
  B("compute box", D.compute, "dark");
  B("motor drive box", D.drives, "dark");
  for (const s of [1, -1]) {
    const S = s > 0 ? "left" : "right", side = (b, f) => (s > 0 ? [b.y, b.y + f.deep] : [-b.y - f.deep, -b.y]);
    const [cf, df] = [D.fins.compute[0], D.fins.drives[0]];
    box(`compute box fins ${S}`, [D.compute.x0, D.compute.x0 + cf.len], side(D.compute, cf), [D.compute.z0 + 3, D.compute.z1 - 5], "fins");
    box(`motor drive box fins ${S}`, [D.drives.x0, D.drives.x0 + df.len], side(D.drives, df), [D.drives.z0 + 3, D.drives.z1 - 5], "fins");
  }
  const tf = D.fins.drives[1];
  box("motor drive box fins top", [D.drives.x0, D.drives.x0 + tf.len], [-72, 72], [D.drives.z1, D.drives.z1 + tf.deep], "fins");
  box("cooling fan", D.fan.x, D.fan.y, D.fan.z, "dark");
  const H = D.shell, line = roofline();
  for (let i = 1; i < line.length; i++) {
    const [[xa, za], [xb, zb]] = [line[i - 1], line[i]];
    box(`cover roof ${i}`, [xa, xa + Math.hypot(xb - xa, zb - za)], [-H.y1, H.y1], [za - H.t, za], "shell");
    list.at(-1).fixed = { axis: "y", a: Math.atan2(zb - za, xb - xa), at: [xa, 0, za] };
    const foot = xa >= H.front - 0.01 ? H.chin : H.z0, head = Math.min(za, zb) - H.t - 0.6;
    for (const s of [1, -1]) if (head > foot + 1) box(`cover side ${s > 0 ? "left" : "right"} ${i}`, [xa, xb], s > 0 ? [H.y0, H.y1] : [-H.y1, -H.y0], [foot, head], "shell");
  }
  box("cover rear", [H.x0, H.x0 + H.wall], [-H.y0, H.y0], [H.z0, H.tail.z - H.t - 0.6], "shell");
  box("cover front", [H.front, H.front + H.wall], [-H.y0, H.y0], [H.z0, H.chin - H.wall], "shell");
  box("cover chin", [H.front, H.x1], [-H.y1, H.y1], [H.chin - H.wall, H.chin], "shell");
  box("e-stop body", [D.estop.x - 20, D.estop.x + 20], [D.estop.y - 20, D.estop.y + 20], D.estop.body, "yellow");
  cyl("e-stop button", "z", [D.estop.x, D.estop.y, D.estop.z], 20, 22, "red");
  cyl("GNSS antenna", "z", [-225, 58, 393], 30, 22, "white"); // under the roof: plastic lets the signal through

  // Sensors at the nose, narrow enough to stay between the front tyres.
  B("scan bar", { ...D.scan }, "dark");
  for (const s of [1, -1]) box(`scan strut ${s > 0 ? "left" : "right"}`, [275, 283], s > 0 ? [64, 80] : [-80, -64], [172, 190], "steel");
  for (const s of [1, -1]) box(`camera ${s > 0 ? "left" : "right"}`, [285, 305], s > 0 ? [92, 120] : [-120, -92], [138, 162], "glass");
  box("lidar bracket", [262, 280], [-12, 12], [272, 280], "steel");
  box("lidar", [262, 306], [-22, 22], [280, 324], "glass");

  // Probe unit.
  for (const e of [1, -1]) {
    const E = e > 0 ? "front" : "rear";
    const X = (a, b) => (e > 0 ? [a, b] : [-b, -a]);
    box(`rail ${E}`, X(36, 48), [-95, 95], [D.rail.z0, D.rail.z1], "alloy");
    box(`sled ${E}`, X(22, 58), [-40, 40], [D.rail.z1, AXIS], "alloy");
    box(`wiper hanger ${E}`, X(32, 40), [-6, 6], [D.cartridge.z1, D.rail.z0], "steel");
  }
  const T = D.tele, half = travel / 2;
  box("lift housing", [-T.x - 3, T.x + 3], T.housing, [T.bearing[0], TOP], "alloy");
  box("lift stage", [-T.x, T.x], T.stage, [T.foot - half, TOP - half], "steel", "stage");
  box("lift motor", [-84, -42], [-91, -49], [TOP - 72, TOP - 2], "dark");
  box("belt cover", [-84, 33], [-88, -52], [TOP, TOP + 12], "dark");
  const c0 = CARRIAGE - travel, tip = P.tip - travel, root = tip + P.needle;
  box("carriage", [-20, 20], [-41, 18], [c0, c0 + 40], "alloy", "probe");
  cyl("probe head", "z", [0, 0, root + P.headL / 2], P.headR, P.headL, "dark", "probe");
  for (const x of [-13, 0, 13]) cyl(`probe needle ${x}`, "z", [x, 0, tip + P.needle / 2], P.needleR, P.needle, "steel", "probe");
  const y0 = wiper * D.cartridge.slide;
  box("wiper cartridge", [-32, 32], [y0 - 28, y0 + 28], [D.cartridge.z0, D.cartridge.z1], "paint", "wiper");
  return list.map((p) => ({ ...p, turn: p.fixed ?? turnOf(p.move, tilt) }));
}

/** Rotation of a moving group: axis, angle in radians and pivot. */
export function turnOf(move, tilt) {
  const a = tilt * rad;
  if (move === "rocker left") return { axis: "y", a, at: [0, 0, D.pivot.z] };
  if (move === "rocker right") return { axis: "y", a: -a, at: [0, 0, D.pivot.z] };
  if (move === "bar") return { axis: "x", a: suspension(tilt).barDeg * rad, at: [D.bar.x, 0, D.bar.z] };
  return null;
}

/** Corner points of a part after its motion. Cylinders become 20-sided prisms drawn outside the circle. */
export function corners(p) {
  let v = [];
  if (p.kind === "box") for (const x of p.x) for (const y of p.y) for (const z of p.z) v.push([x, y, z]);
  else for (const e of [-1, 1]) for (let i = 0; i < 20; i++) {
    const a = (i / 20) * 2 * Math.PI, R = p.r / Math.cos(Math.PI / 20);
    const [u, w, l] = [R * Math.cos(a), R * Math.sin(a), (e * p.len) / 2];
    const d = p.axis === "x" ? [l, u, w] : p.axis === "y" ? [u, l, w] : [u, w, l];
    v.push(d.map((q, k) => q + p.c[k]));
  }
  if (!p.turn) return v;
  const { axis, a, at } = p.turn, [c, s] = [Math.cos(a), Math.sin(a)];
  return v.map((q) => {
    const [x, y, z] = q.map((n, k) => n - at[k]);
    const r = axis === "y" ? [x * c - z * s, y, x * s + z * c] : [x, y * c - z * s, y * s + z * c];
    return r.map((n, k) => n + at[k]);
  });
}

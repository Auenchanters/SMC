// Checks V5 from its real geometry. Nothing here is a typed-in result: every figure is worked out from model.mjs.
import * as M from "./model.mjs";

// Parts that are meant to touch, and the deepest overlap (mm) each contact may have.
const FIT = [
  [/^wheel/, /^stub axle/, 14], // the axle runs into the hub
  [/^stub axle/, /^axle bracket/, 0.6],
  [/^axle bracket/, /^rocker beam/, 0.6],
  [/^bar pin/, /^rocker beam/, 13.5], // inside the slot; the slot itself is checked in suspension()
  [/^bar bearing shaft/, /^balance bar/, 14.5], // passes through it
  [/^bar bearing shaft/, /^tunnel wall/, 3.1],
];
const allowed = (a, b) => {
  for (const [p, q, mm] of FIT) if ((p.test(a) && q.test(b)) || (p.test(b) && q.test(a))) return mm;
  return 0.6; // faces that meet
};

const sub = (a, b) => a.map((v, i) => v - b[i]);
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const unit = (a) => { const l = Math.hypot(...a); return l < 1e-9 ? null : a.map((v) => v / l); };

function solid(p) {
  const v = M.corners(p);
  let edges, faces;
  if (p.kind === "box") {
    edges = [sub(v[4], v[0]), sub(v[2], v[0]), sub(v[1], v[0])].map(unit);
    faces = edges;
  } else {
    const along = unit(sub(v[20], v[0]));
    edges = [along];
    for (let i = 0; i < 10; i++) edges.push(unit(sub(v[i + 1], v[i])));
    faces = [along, ...edges.slice(1).map((e) => unit(cross(e, along)))];
  }
  const lo = [0, 1, 2].map((k) => Math.min(...v.map((q) => q[k])));
  const hi = [0, 1, 2].map((k) => Math.max(...v.map((q) => q[k])));
  return { name: p.name, move: p.move, v, edges, faces, lo, hi };
}

/** Depth of overlap of two convex solids by the separating-axis test, or 0. */
function depth(A, B) {
  for (let k = 0; k < 3; k++) if (A.lo[k] >= B.hi[k] || B.lo[k] >= A.hi[k]) return 0;
  let least = Infinity;
  const axes = [...A.faces, ...B.faces];
  for (const a of A.edges) for (const b of B.edges) { const c = unit(cross(a, b)); if (c) axes.push(c); }
  for (const n of axes) {
    let [a0, a1, b0, b1] = [Infinity, -Infinity, Infinity, -Infinity];
    for (const q of A.v) { const d = dot(q, n); a0 = Math.min(a0, d); a1 = Math.max(a1, d); }
    for (const q of B.v) { const d = dot(q, n); b0 = Math.min(b0, d); b1 = Math.max(b1, d); }
    const o = Math.min(a1 - b0, b1 - a0);
    if (o <= 0) return 0;
    least = Math.min(least, o);
  }
  return least;
}

export function check() {
  const problems = [];
  const need = (ok, why) => { if (!ok) problems.push(why); };
  const P = M.D.probe;

  // Clashes, over the full suspension swing and a whole probe stroke.
  const poses = [];
  for (const tilt of [-15, -12, -9, -6, -3, 0, 3, 6, 9, 12, 15]) poses.push({ tilt, travel: 0, wiper: 0 });
  for (const tilt of [-15, 0, 15]) for (const f of [0, 0.1, 0.25, 0.5, 0.75, 1]) poses.push({ tilt, travel: f * M.STROKE, wiper: 1 });
  for (const wiper of [0.25, 0.5, 0.75]) poses.push({ tilt: 0, travel: 0, wiper });
  const seen = new Set();
  let tyreGap = Infinity;
  for (const pose of poses) {
    const s = M.parts(pose).map(solid);
    for (let i = 0; i < s.length; i++) for (let j = i + 1; j < s.length; j++) {
      const d = depth(s[i], s[j]), key = `${s[i].name} and ${s[j].name}`;
      if (d > allowed(s[i].name, s[j].name) && !seen.has(key)) {
        seen.add(key);
        problems.push(`${key} overlap by ${d.toFixed(1)} mm at tilt ${pose.tilt}, travel ${pose.travel.toFixed(0)}`);
      }
    }
    // Room for mud between each tyre and everything fixed to the body, sideways or lengthways.
    for (const w of s.filter((q) => /^wheel/.test(q.name))) for (const b of s.filter((q) => q.move === "body")) {
      const gap = Math.max(...[0, 1, 2].map((k) => Math.max(w.lo[k] - b.hi[k], b.lo[k] - w.hi[k])));
      if (gap < tyreGap) tyreGap = gap;
    }
  }
  need(tyreGap >= 15, `only ${tyreGap.toFixed(1)} mm between a tyre and the body`);

  // Balance bar.
  let slide = 0, pin = Infinity;
  for (let a = -M.D.bar.maxDeg; a <= M.D.bar.maxDeg; a++) {
    const q = M.suspension(a);
    slide = Math.max(slide, Math.abs(q.slideMm));
    pin = Math.min(pin, q.pinInBeamMm);
  }
  const free = M.suspension(0).freeMm;
  need(slide <= free - 2, `balance-bar slider needs ${slide.toFixed(1)} mm each way and has ${free.toFixed(1)}`);
  need(pin >= 6, `balance-bar pin reaches only ${pin.toFixed(1)} mm into the beam`);

  // Probe lift.
  const lift = M.lift();
  for (const m of lift.moves) need(m.haveNm >= 1.8 * m.needNm, `lift "${m.name}" needs ${m.needNm.toFixed(2)} Nm at ${m.rpm.toFixed(0)} rpm; motor gives ${m.haveNm.toFixed(2)}`);

  // Two-stage lift: grip left when fully out, and height of the stage above the soil.
  const T = M.D.tele, foot = T.foot - M.STROKE / 2, head = foot + T.len;
  const grip = Math.min(head, T.bearing[1]) - T.bearing[0];
  need(grip >= 70, // two rail blocks, see lift_parts.mjs
    `stage held by only ${grip.toFixed(0)} mm of bearing at full reach`);
  need(M.CARRIAGE - M.STROKE >= foot - 0.6, "carriage runs off the stage");
  need(foot >= 30, `stage foot only ${foot.toFixed(0)} mm above the soil`);

  // The cover's edges are rounded, which boxes cannot show: test every corner of what sits under it.
  let room = Infinity;
  for (const p of M.parts()) if (/^(compute box|motor drive box|GNSS|lift housing|lift stage|lift motor|belt cover|carriage|e-stop body|cooling fan)/.test(p.name)) {
    for (const [x, y, z] of M.corners(p)) if (z > M.D.shell.z0) {
      const r = M.roomUnderCover(x, y, z);
      if (r < 2) problems.push(`${p.name} is ${r.toFixed(1)} mm from the cover`);
      room = Math.min(room, r);
    }
  }

  // Emergency stop: nothing within 60 mm above the button or in the hand's way.
  const rest = M.parts().map(solid);
  const stop = rest.find((q) => q.name === "e-stop button");
  for (const q of rest) if (q !== stop && q.hi[2] > stop.hi[2] - 5 && q.lo[2] < stop.hi[2] + 60 && [0, 1].every((k) => q.lo[k] < stop.hi[k] + 25 && q.hi[k] > stop.lo[k] - 25)) problems.push(`${q.name} blocks the e-stop button`);

  need(M.airLitres() >= 0.5, `air tanks hold only ${M.airLitres().toFixed(2)} L`);

  // Size, weight, tipping, strength.
  const lo = [0, 1, 2].map((k) => Math.min(...rest.map((q) => q.lo[k])));
  const hi = [0, 1, 2].map((k) => Math.max(...rest.map((q) => q.hi[k])));
  // Tyres are drawn slightly outside the circle, so take their true size.
  const size = [Math.max(hi[0], M.D.wheel.x + M.D.wheel.r) - lo[0], hi[1] - lo[1], hi[2]];
  const lane = M.laneNeed(size[0], size[1]);
  need(size[0] <= 640, `${size[0].toFixed(0)} mm long`);
  need(size[1] <= 392.5, `${size[1].toFixed(0)} mm wide`);
  need(lane <= M.D.lane - 5, `needs a ${lane.toFixed(0)} mm lane`);
  const b = M.balance();
  need(b.kg <= 34, `weighs ${b.kg.toFixed(1)} kg`);
  need(b.sideDeg >= 35 && b.foreAftDeg >= 35, `tips at ${b.sideDeg.toFixed(0)} degrees sideways, ${b.foreAftDeg.toFixed(0)} lengthways`);
  need(b.pushN >= M.LIFT.pushN + 5, `a ${M.LIFT.pushN} N push would lift the wheels; only ${b.pushN.toFixed(0)} N is safe`);
  need(M.LIFT.pushN >= M.LIFT.dryN + 5, `push limit ${M.LIFT.pushN} N is too low for dry crust`);
  const st = M.strength();
  need(Math.min(st.barFoS, st.stubFoS, st.beamFoS) >= 2, `strength margin too low: bar ${st.barFoS.toFixed(1)}, axle ${st.stubFoS.toFixed(1)}, beam ${st.beamFoS.toFixed(1)}`);
  return { problems, room, grip, foot, poses: poses.length, parts: rest.length, size, lane, tyreGap, slide, free, pin, lift, balance: b, strength: st };
}

if (import.meta.url === `file://${process.argv[1]}` || process.argv[1]?.endsWith("check.mjs")) {
  const r = check();
  if (r.problems.length) {
    console.error(`V5 check FAILED:\n- ${r.problems.join("\n- ")}`);
    process.exit(1);
  }
  const { balance: b, strength: s } = r;
  console.log(`V5 check passed: ${r.parts} parts, ${r.poses} positions, no clashes`);
  console.log(`size ${r.size.map((v) => v.toFixed(0)).join(" x ")} mm, ${b.kg.toFixed(1)} kg, needs a ${r.lane.toFixed(0)} mm lane of ${M.D.lane}`);
  console.log(`balance bar slides ${r.slide.toFixed(1)} of ${r.free.toFixed(1)} mm at ${M.D.bar.maxDeg} degrees; pin ${r.pin.toFixed(1)} mm into the beam; tyres clear the body by ${r.tyreGap.toFixed(0)} mm`);
  for (const m of r.lift.moves) console.log(`lift ${m.name}: ${m.seconds.toFixed(1)} s, ${m.rpm.toFixed(0)} rpm, needs ${m.needNm.toFixed(2)} of ${m.haveNm.toFixed(2)} Nm`);
  console.log(`lift fully out: ${r.grip.toFixed(0)} mm of stage still held, stage foot ${r.foot.toFixed(0)} mm above soil`);
  console.log(`parts under the cover clear it by ${r.room.toFixed(1)} mm`);
  console.log(`one probe stop ${r.lift.cycleS.toFixed(1)} s; tips at ${b.sideDeg.toFixed(0)} degrees sideways, ${b.foreAftDeg.toFixed(0)} lengthways; strength margins bar ${s.barFoS.toFixed(1)}, axle ${s.stubFoS.toFixed(1)}, beam ${s.beamFoS.toFixed(1)}`);
}

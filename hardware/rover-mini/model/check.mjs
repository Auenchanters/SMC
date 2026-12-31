// Does it fit the row, and does anything hit anything? Moves every part through its range and
// tests oriented boxes. Also checks weight, tipping and probe push. Run by build.mjs.
import { D, SOIL, anchors, balance, lift, pose } from "./model.mjs";

// Parts that touch or slide through each other by design
const CONNECTED = {
  "front axle": [/^Front axle pivot$/, /^Rubber stops$/],
  "rear axle": [/^Rear axle bolts$/],
  probe: [/^Lead screws$|^Foot guides$/],
  foot: [/^Probe rods$|^Foot flange$|^Soil probe$/],
};

export function check(THREE, rover) {
  const problems = [];
  const say = (ok, text) => ok || problems.push(text);
  const b = balance(), a = anchors(), l = lift();
  say(Math.hypot(b.x, b.y) <= 5, `balance is ${b.x.toFixed(0)}, ${b.y.toFixed(0)} mm off the probe`);
  say(b.kg <= 8, `weighs ${b.kg.toFixed(1)} kg`);
  say(b.weightPushN >= SOIL.moistN * 1.2, `its weight gives only ${b.weightPushN.toFixed(0)} N of push`);
  say(a.needKPa <= 10, `anchors need ${a.needKPa.toFixed(1)} kPa from the soil`);
  say(b.sideTipDeg >= 15, `starts to tip sideways at ${b.sideTipDeg.toFixed(0)} degrees`);
  say(l.cycleS <= 45, `one probe takes ${l.cycleS.toFixed(0)} s`);
  const low = D.carriage.z0 - D.probe.travel;
  say(low >= D.tower.z0 + 8 + 2, `carriage stops at ${low} mm, too near the screw bearings`);
  say(pose([20, 0, 0, 0]).rawSwingDeg < D.swing.deg, "a 20 mm clod under one wheel reaches the stops");

  rover.pose();
  const sizeOf = () => {
    rover.root.updateMatrixWorld(true);
    return new THREE.Box3().setFromObject(rover.root, true).getSize(new THREE.Vector3());
  };
  const size = sizeOf();
  say(size.y <= 160.5, `is ${size.y.toFixed(0)} mm wide`);
  say(size.x <= 350, `is ${size.x.toFixed(0)} mm long`);
  say(size.z <= 265, `is ${size.z.toFixed(0)} mm tall`);

  const t = (D.swing.deg * Math.PI) / 180;
  rover.pose({ swing: t });
  const swungWidth = sizeOf().y;
  say(swungWidth <= D.gap - 20, `is ${swungWidth.toFixed(0)} mm wide with the front axle at its stop`);
  const { tip, travel: all } = D.probe;
  const states = [-1, -0.5, 0, 0.5, 1].flatMap((k) => [0, 20, tip, 70, 90, all - D.probe.low, all].map((travel) => ({ swing: k * t, travel, ground: travel > all - D.probe.low ? -D.probe.low : 0 })));
  const hits = new Set();
  for (const s of states) {
    rover.pose(s);
    rover.root.updateMatrixWorld(true);
    const world = rover.boxes.map((o) => {
      const q = o.group.getWorldQuaternion(new THREE.Quaternion()).multiply(o.q);
      const axes = [0, 1, 2].map((i) => new THREE.Vector3().setComponent(i, 1).applyQuaternion(q));
      let top = o.group;
      while (top.parent && top.parent !== rover.root) top = top.parent;
      return { ...o, top: top.name, c: o.group.localToWorld(o.at.clone()), axes, h: o.size.toArray().map((v) => v / 2 - 0.2) };
    });
    for (let i = 0; i < world.length; i++) for (let j = i + 1; j < world.length; j++) {
      const p = world[i], q = world[j];
      if (p.top === q.top) continue;
      if (CONNECTED[p.top]?.some((r) => r.test(q.part)) || CONNECTED[q.top]?.some((r) => r.test(p.part))) continue;
      if (overlap(THREE, p, q)) hits.add(`${p.part} hits ${q.part}`);
    }
  }
  rover.pose();
  problems.push(...hits);
  return { problems, size, swungWidth, balance: b, anchors: a, lift: l, poses: states.length };
}

/** Separating-axis test for two oriented boxes. */
function overlap(THREE, a, b) {
  const d = b.c.clone().sub(a.c);
  const axes = [...a.axes, ...b.axes];
  for (const u of a.axes) for (const v of b.axes) {
    const c = new THREE.Vector3().crossVectors(u, v);
    if (c.lengthSq() > 1e-6) axes.push(c.normalize());
  }
  const reach = (o, n) => o.axes.reduce((s, u, i) => s + Math.max(0, o.h[i]) * Math.abs(u.dot(n)), 0);
  return axes.every((n) => Math.abs(d.dot(n)) < reach(a, n) + reach(b, n));
}

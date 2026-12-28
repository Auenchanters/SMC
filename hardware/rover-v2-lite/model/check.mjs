// Does anything hit anything? Moves every part through its range and tests oriented boxes.
// Also checks the size, weight and balance limits. Run by build.mjs.
import { D, balance, barMovement, pose } from "./model.mjs";

const CONNECTED = {
  "left beam": [/pivot/, /^Rubber stops$/],
  "right beam": [/pivot/, /^Rubber stops$/],
  bar: [/Balance bar pin/, /Slotted end/],
  probe: [/Drawer slide|Car window|Lift cable|Top switch|Foot|Stripper|Rubber wiper/],
  foot: [/Probe rods|Foot flange|Soil probe/],
};

export function check(THREE, rover) {
  const problems = [];
  const say = (ok, text) => ok || problems.push(text);
  const b = balance();
  say(Math.abs(b.x) <= 15 && Math.abs(b.y) <= 15, `balance is ${b.x.toFixed(0)}, ${b.y.toFixed(0)} mm off the probe`);
  say(b.usablePushN >= 175, `usable push is only ${b.usablePushN.toFixed(0)} N`);
  say(b.kg <= 34, `weighs ${b.kg.toFixed(1)} kg`);
  const low = D.carriageZ - 32 - D.probe.travel;
  say(low >= D.rail.z0, `carriage runs ${(D.rail.z0 - low).toFixed(0)} mm off the end of its rail`);
  const m = barMovement(D.twistDeg);
  say(m.slide + D.bar.pinR + 1 <= D.bar.slot / 2, `bar pin slides ${m.slide.toFixed(1)} mm: slot too short`);
  say(m.along <= D.bar.float, `bar pin needs ${m.along.toFixed(1)} mm along the bar`);
  const step = pose([100, 0, 0, 0]);
  say((Math.abs(step.twist) * 180) / Math.PI < D.twistDeg, "a 100 mm step reaches the rubber stops");

  rover.pose();
  const size = new THREE.Box3().setFromObject(rover.root).getSize(new THREE.Vector3());
  say(size.z <= 650, `is ${size.z.toFixed(0)} mm tall`);
  say(size.y <= 400, `is ${size.y.toFixed(0)} mm wide`);

  const t = (D.twistDeg * Math.PI) / 180;
  const states = [-1, -0.5, 0, 0.5, 1].flatMap((k) => [0, 80, 150, 210, D.probe.travel].map((travel) => ({ twist: k * t, travel, ground: travel > 210 ? -20 : 0 })));
  const hits = new Set();
  for (const s of states) {
    rover.pose(s);
    rover.root.updateMatrixWorld(true);
    const world = rover.boxes.map((o) => {
      const q = o.group.getWorldQuaternion(new THREE.Quaternion()).multiply(o.q);
      const axes = [0, 1, 2].map((i) => new THREE.Vector3().setComponent(i, 1).applyQuaternion(q));
      let top = o.group;
      while (top.parent && top.parent !== rover.root) top = top.parent;
      return { ...o, top: top.name, c: o.group.localToWorld(o.at.clone()), axes, h: o.size.toArray().map((v) => v / 2 - 0.4) };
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
  return { problems, size, balance: b, bar: m, poses: states.length };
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

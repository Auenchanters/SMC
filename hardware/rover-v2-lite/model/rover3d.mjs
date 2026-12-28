// Turns model.mjs into 3D parts. Used by the viewer, the .glb file and the clash check.
import { D, TUBES } from "./model.mjs";

export const COLOURS = {
  paint: 0xd8920c, dark: 0x2b2d2e, steel: 0x8d9092, weld: 0x3a3836, alu: 0xb4b8ba, rubber: 0x1b1b1a, tread: 0x232221,
  plastic: 0x26292b, battery: 0x5a6570, label: 0xc9c3b2, red: 0xc3210f, brass: 0xb08a3e,
  green: 0x1f5b3a, reel: 0xe3b11c, cable: 0x111111,
};
const METAL = { steel: 1, alu: 1, brass: 1 };

export function buildRover(THREE, material = plain) {
  const V = (a) => new THREE.Vector3(...a);
  const root = new THREE.Group();
  const boxes = []; // oriented box of every primitive, for the clash check
  const mats = {};
  const mat = (name) => (mats[name] ??= material(THREE, name, COLOURS[name], METAL[name] ?? 0));
  const group = (name, parent, at = [0, 0, 0]) => {
    const g = new THREE.Group();
    g.name = name;
    g.position.set(...at);
    parent.add(g);
    return g;
  };

  /** Starts a named part; the returned helpers add shapes to it, in the group's own coordinates. */
  function part(parent, name, colour, tag = "") {
    const lists = [];
    const add = (geometry, matrix) => {
      const g = geometry.index ? geometry.toNonIndexed() : geometry;
      g.applyMatrix4(matrix ?? new THREE.Matrix4());
      lists.push(g);
      return api;
    };
    const mark = (size, at, q = new THREE.Quaternion()) =>
      boxes.push({ group: parent, part: name, size: V(size), at: V(at), q: q.clone() });
    const api = {
      box(x, y, z, bevel = 1.2) {
        const size = [x[1] - x[0], y[1] - y[0], z[1] - z[0]];
        const at = [(x[0] + x[1]) / 2, (y[0] + y[1]) / 2, (z[0] + z[1]) / 2];
        mark(size, at);
        return add(bevelBox(THREE, ...size, bevel), new THREE.Matrix4().makeTranslation(...at));
      },
      tube(p, q, r, sides = 14, square = false) {
        const a = V(p), b = V(q), d = b.clone().sub(a), l = d.length();
        const turn = new THREE.Quaternion().setFromUnitVectors(V([0, 1, 0]), d.normalize());
        const at = a.add(b).multiplyScalar(0.5);
        mark([2 * r, l, 2 * r], at.toArray(), turn);
        const g = square ? bevelBox(THREE, 2 * r, l, 2 * r, 1.5) : new THREE.CylinderGeometry(r, r, l, sides);
        return add(g, new THREE.Matrix4().compose(at, turn, V([1, 1, 1])));
      },
      /** A hexagon bolt head with its washer, pointing along `dir`. */
      bolt(at, dir, r = 5) {
        const q = new THREE.Quaternion().setFromUnitVectors(V([0, 1, 0]), V(dir).normalize());
        const place = (h) => new THREE.Matrix4().compose(V(at).addScaledVector(V(dir).normalize(), h), q, V([1, 1, 1]));
        add(new THREE.CylinderGeometry(r * 1.45, r * 1.45, 1.2, 14), place(0.6));
        return add(new THREE.CylinderGeometry(r, r, r * 0.8, 6), place(1.2 + r * 0.4));
      },
      /** An uneven weld bead round a joint. */
      weld(at, r) {
        const g = new THREE.IcosahedronGeometry(r, 3);
        const p = g.attributes.position;
        for (let i = 0; i < p.count; i++) {
          const [x, y, z] = [p.getX(i), p.getY(i), p.getZ(i)];
          const k = 1 + 0.035 * Math.sin(x * 1.9 + y * 1.3) + 0.035 * Math.sin(z * 2.1 - y * 1.1);
          p.setXYZ(i, x * k, y * k, z * k);
        }
        g.computeVertexNormals();
        return add(g, new THREE.Matrix4().makeTranslation(...at));
      },
      add,
      mark,
      done() {
        const mesh = new THREE.Mesh(merge(THREE, lists), mat(colour));
        mesh.name = name;
        mesh.userData = { part: name, tag };
        mesh.castShadow = mesh.receiveShadow = true;
        parent.add(mesh);
        return mesh;
      },
    };
    return api;
  }

  const body = group("body", root);
  const { x: X, bayX, y: Y, z0, z1 } = D.body;

  // Frame, cage and bars
  const frame = part(body, "Base frame", "dark");
  for (const [p, q] of TUBES.frame.lines) frame.tube(p, q, 10, 4, true);
  frame.done();
  for (const [name, label] of [["cage", "Roll cage"], ["bull", "Front bull bar"], ["rear", "Rear bar"]]) {
    const t = part(body, label, "dark", "guard");
    const joints = new Map();
    for (const [p, q] of TUBES[name].lines) {
      t.tube(p, q, TUBES[name].r);
      for (const e of [p, q]) joints.set(e.join(), e);
    }
    t.done();
    const w = part(body, `${label} welds`, "weld", "guard");
    for (const e of joints.values()) w.weld(e, TUBES[name].r * 1.14);
    w.done();
  }
  const hook = part(body, "Tow hook", "red", "guard");
  hook.add(new THREE.TorusGeometry(15, 5, 8, 20), new THREE.Matrix4().makeRotationY(Math.PI / 2).setPosition(D.bull.x + 14, 0, D.bull.z0));
  hook.done();

  // Steel boxes, open tops closed by bolted lids; the panels can be made see-through
  for (const s of [1, -1]) {
    const x = s > 0 ? [bayX + 5, X] : [-X, -bayX - 5];
    const side = s > 0 ? "Front" : "Rear";
    const shell = part(body, `${side} steel box`, "paint", "panel");
    shell.box(x, [-Y, Y], [z0 + 3, z1 - 3], 3).done();
    part(body, `${side} lid`, "paint", "panel").box([x[0] - 2, x[1] + 2], [-Y - 2, Y + 2], [z1 - 3, z1 + 1], 1.5).done();
    const skid = part(body, `${side} skid plate`, "steel");
    skid.box([x[0], x[1]], [-Y, Y], [z0, z0 + 3], 0.8).done();
    const trim = part(body, `${side} box bolts`, "steel", "panel");
    for (const y of [-88, -44, 0, 44, 88]) for (const e of [x[0] + 8, x[1] - 8]) if (Math.abs(y) > 80 || s < 0) trim.bolt([e, y, z1 + 1], [0, 0, 1], 4);
    for (const y of [-1, 1]) for (const e of [x[0] + 12, x[1] - 12]) for (const h of [172, 290]) trim.bolt([e, y * Y, h], [0, y, 0], 4);
    trim.done();
  }
  const cells = part(body, "UPS batteries, 12 V 7 Ah", "battery");
  const tops = part(body, "Battery labels", "label");
  for (const [x, y] of [[-168, 3], [-168, -97], [103, 3]]) {
    cells.box([x, x + 65], [y, y + 94], [156, 300], 2.5);
    tops.box([x + 8, x + 57], [y + 12, y + 82], [300, 301], 0.2);
  }
  cells.done();
  tops.done();
  part(body, "Fuses and probe motor driver", "green").box([106, 166], [-80, -20], [160, 185], 1).done();

  const deck = part(body, "Motor boards, in a steel box", "dark");
  deck.box([104, 180], [-78, 78], [z1 + 1, z1 + 40], 3);
  for (let y = -66; y <= 66; y += 12) deck.box([108, 176], [y - 2, y + 2], [z1 + 40, z1 + 47], 0.6);
  deck.done();
  const lunch = part(body, "ESP32, in a sealed box", "plastic");
  lunch.box([-180, -106], [-60, 60], [z1 + 1, z1 + 46], 6).box([-183, -103], [-63, 63], [z1 + 38, z1 + 44], 3).done();
  const clips = part(body, "Box clips", "steel");
  for (const y of [-34, 34]) clips.box([-187, -183], [y - 9, y + 9], [z1 + 24, z1 + 44], 1);
  clips.done();

  // Kill plug and its cord
  part(body, "Kill plug", "red").box([-202, -X], [-52, -28], [262, 286], 2).done();
  const cord = part(body, "Kill cord", "red");
  const curve = new THREE.CatmullRomCurve3([[-202, -40, 274], [-232, -44, 282], [-250, -20, 340], [-232, 18, 420], [-150, 40, 520], [-98, 60, 600], [-104, 60, 560], [-110, 62, 500]].map(V));
  cord.add(new THREE.TubeGeometry(curve, 60, 3.2, 8));
  cord.add(new THREE.TorusGeometry(24, 5, 10, 28), new THREE.Matrix4().makeRotationY(Math.PI / 2).setPosition(-111, 62, 472));
  cord.done();

  // Rocker pivots on the body
  const hub = part(body, "Rocker pivot bearings", "steel");
  for (const s of [1, -1]) {
    hub.tube([0, s * 100, D.pivot.z], [0, s * 111, D.pivot.z], 23, 24).tube([0, s * 111, D.pivot.z], [0, s * 130, D.pivot.z], 6, 12);
    hub.box([-34, 34], s > 0 ? [100, 104] : [-104, -100], [152, 214], 1);
    hub.bolt([0, s * 130, D.pivot.z], [0, s, 0], 9);
    for (const x of [-26, 26]) hub.bolt([x, s * 104, 204], [0, s, 0], 4);
  }
  hub.done();
  const stops = part(body, "Rubber stops", "rubber");
  for (const s of [1, -1]) for (const x of [-120, 120]) stops.box([x - 9, x + 9], s > 0 ? [111, 127] : [-127, -111], [225, 237], 2);
  stops.done();
  const stopArms = part(body, "Stop brackets", "dark");
  for (const s of [1, -1]) for (const x of [-120, 120]) stopArms.box([x - 9, x + 9], s > 0 ? [100, 127] : [-127, -100], [237, 241], 0.8);
  stopArms.done();

  // Window mechanism
  const cTop = D.carriageZ + 32;
  const { z0: r0, z1: r1 } = D.rail;
  const rail = part(body, "Car window mechanism", "steel");
  rail.box([-36, -33], [-18, 18], [r0, r1], 0.6).box([-36, -27], [-18, -15.5], [r0, r1], 0.6).box([-36, -27], [15.5, 18], [r0, r1], 0.6);
  for (const z of [r0 + 14, r1 - 14]) rail.tube([-33, 0, z], [-27, 0, z], 13, 24).bolt([-27, 0, z], [1, 0, 0], 4);
  rail.box([-36, -33], [-90, 90], [r0, r0 + 16], 0.6).box([-36, -33], [-94, 94], [431, 449], 0.6);
  rail.done();
  part(body, "Drawer slide", "alu").box([-33, -25], [26, 40], [r0 + 6, r1 - 30], 0.8).done();
  const gear = part(body, "Window motor", "plastic");
  gear.tube([-66, -20, 500], [-38, -20, 500], 34, 30).tube([-52, -34, 470], [-52, -44, 370], 19, 22).box([-64, -40], [-46, -26], [462, 486], 3).done();
  const rope = part(body, "Lift cable", "cable");
  for (const y of [-12, 12]) rope.tube([-29, y, r0 + 14], [-29, y, r1 - 14], 1.1, 6);
  rope.done();
  part(body, "Depth reel with magnet sensor", "reel").tube([-26, 33, 596], [-12, 33, 596], 17, 26).done();
  part(body, "Switch bracket", "steel").box([-33, -8], [-37, -34], [cTop, cTop + 20], 0.5).box([-36, -33], [-37, -16], [cTop, cTop + 20], 0.5).done();
  part(body, "Top switch", "red").box([-22, -8], [-34, -22], [cTop + 4, cTop + 18], 1).done();

  // Carriage and probe: travel moves this whole group down
  const probe = group("probe", root);
  const cz = D.carriageZ;
  const lift = part(probe, "Probe carriage", "alu");
  lift.box([-25, -20], [-16, 42], [cz - 32, cz + 32], 1).box([-20, 11], [-12, 12], [cz - 14, cz + 12], 2);
  for (const [y, z] of [[-9, 22], [35, 22], [-9, -24], [35, -24]]) lift.bolt([-20, y, cz + z], [1, 0, 0], 3.5);
  lift.done();
  const { tip, needle, head } = D.probe;
  const h0 = tip + needle;
  part(probe, "Push rod", "steel").tube([0, 0, h0 + head - 4], [0, 0, cz - 10], 8, 20).done();
  part(probe, "Soil probe", "plastic").box([-7.5, 7.5], [-22.5, 22.5], [h0 + 2, h0 + head], 3).done();
  part(probe, "Foot flange", "steel").box([-13, 13], [-37, 37], [h0 - 2, h0 + 2], 0.8).done();
  const rods = part(probe, "Probe rods", "alu");
  for (const y of [-12, 0, 12]) {
    rods.tube([0, y, tip + 6], [0, y, h0], 1.5, 10);
    rods.add(new THREE.ConeGeometry(1.5, 6, 10), new THREE.Matrix4().makeRotationX(-Math.PI / 2).setPosition(0, y, tip + 3));
  }
  rods.done();

  // Stripper foot: rides down with the probe, then stays on the soil
  const foot = group("foot", root);
  part(foot, "Stripper foot", "steel").box([-26, 26], [-39, 39], [tip + 3, tip + 6], 0.8).done();
  part(foot, "Rubber wiper", "rubber").box([-22, 22], [-35, 35], [tip, tip + 3], 0.5).done();
  const guides = part(foot, "Foot guides", "alu");
  for (const y of [-30, 30]) guides.tube([0, y, tip + 6], [0, y, tip + 84], 2.5, 10);
  guides.done();
  const springs = group("springs", root, [0, 0, 0]);
  for (const y of [-30, 30]) {
    const turns = 8;
    const pts = Array.from({ length: turns * 14 + 1 }, (_, i) => {
      const a = (i / 14) * Math.PI * 2;
      return new THREE.Vector3(Math.cos(a) * 6, y + Math.sin(a) * 6, i / (turns * 14));
    });
    const s = part(springs, "Foot springs", "steel");
    s.add(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), turns * 14, 0.9, 6));
    s.done();
  }
  const string = group("string", root);
  part(string, "Depth string", "reel").tube([-19, 33, 0], [-19, 33, 1], 0.8, 6).done();

  // Rocker beams with their wheels
  const spinners = [];
  const beams = [1, -1].map((s) => {
    const g = group(s > 0 ? "left beam" : "right beam", root, [0, s * D.pivot.y, D.pivot.z]);
    const { w, h, x0, x1 } = D.beam;
    const bm = part(g, "Rocker beam", "paint");
    bm.box([x0, x1 - 26], [-w / 2, w / 2], [-h / 2, h / 2], 2);
    bm.done();
    const slot = part(g, "Slotted end for the balance bar", "steel");
    const c = D.bar.x, half = D.bar.slot / 2;
    slot.box([c - half - 9, c + half + 9], [-3, 3], [6, 15], 0.8).box([c - half - 9, c + half + 9], [-3, 3], [-15, -6], 0.8);
    slot.box([c - half - 9, c - half], [-3, 3], [-7, 7], 0.8).box([c + half, c + half + 9], [-3, 3], [-7, 7], 0.8).done();
    const drop = D.wheel.r - D.pivot.z;
    const legs = part(g, "Wheel brackets", "steel");
    for (const x of [-D.wheel.x, D.wheel.x]) {
      for (const e of [-1, 1]) legs.box([x - 24, x + 24], e > 0 ? [w / 2 - 3, w / 2] : [-w / 2, -w / 2 + 3], [drop - 20, -h / 2 + 6], 0.8);
      for (const b2 of [[-15, -30], [15, -30], [-15, drop + 14], [15, drop + 14]]) legs.bolt([x + b2[0], (-s * w) / 2, b2[1]], [0, -s, 0], 4);
    }
    legs.done();
    const clamp = part(g, "Hoverboard axle clamps", "alu");
    for (const x of [-D.wheel.x, D.wheel.x]) clamp.box([x - 17, x + 17], [-w / 2 + 3, w / 2 - 3], [drop - 15, drop + 15], 2);
    clamp.done();
    for (const x of [D.wheel.x, -D.wheel.x]) {
      const spin = group("wheel", g, [x, s * (D.wheel.y - D.pivot.y), drop]);
      wheel(spin, s);
      spinners.push(spin);
    }
    return g;
  });

  function wheel(g, s) {
    const { r, w } = D.wheel;
    const half = w / 2;
    const core = r - 7;
    const tyre = part(g, "Tyre, wrapped in tread", "rubber");
    const profile = [[52, -half + 5], [core - 9, -half + 1], [core - 2, -half + 7], [core, -half + 14], [core, half - 14], [core - 2, half - 7], [core - 9, half - 1], [52, half - 5]];
    tyre.add(new THREE.LatheGeometry(profile.map((p) => new THREE.Vector2(...p)), 48));
    tyre.mark([2 * r, w, 2 * r], [0, 0, 0]);
    tyre.done();
    const lugs = part(g, "Tread blocks", "tread");
    const n = 18;
    for (let i = 0; i < n; i++) for (const e of [-1, 1]) {
      const a = ((i + (e > 0 ? 0.5 : 0)) / n) * Math.PI * 2;
      const m = new THREE.Matrix4().makeRotationY(a)
        .multiply(new THREE.Matrix4().makeTranslation(0, e * 14.5, core + 2.6))
        .multiply(new THREE.Matrix4().makeRotationZ(e * 0.5));
      lugs.add(bevelBox(THREE, 13, 29, 8.4, 1.6), m);
      const shoulder = new THREE.Matrix4().makeRotationY(a).multiply(new THREE.Matrix4().makeTranslation(0, e * (half - 3), core - 8));
      lugs.add(bevelBox(THREE, 12, 5, 15, 1.2), shoulder);
    }
    lugs.done();
    const rim = part(g, "Hub motor", "alu");
    rim.tube([0, -half + 7, 0], [0, half - 7, 0], 53, 40).tube([0, s * (half - 8), 0], [0, s * (half - 3), 0], 34, 32);
    rim.tube([0, -s * (half - 8), 0], [0, -s * (half + 12), 0], 8, 16);
    rim.done();
    const nuts = part(g, "Hub bolts", "steel");
    for (let i = 0; i < 6; i++) {
      const a = (i / 6) * Math.PI * 2;
      nuts.bolt([Math.cos(a) * 43, s * (half - 7), Math.sin(a) * 43], [0, s, 0], 4);
    }
    nuts.done();
  }

  // Balance bar: turns about its middle pin, on the front of the body
  const bar = group("bar", root, [D.bar.x, 0, D.pivot.z]);
  const ty = D.pivot.y;
  part(bar, "Balance bar", "steel").tube([0, -ty + 16, 0], [0, ty - 16, 0], D.bar.r, 18).tube([0, -ty - 13, 0], [0, ty + 13, 0], D.bar.pinR, 14).done();
  part(body, "Balance bar pin", "steel").tube([X, 0, D.pivot.z], [D.bar.x + 16, 0, D.pivot.z], 6, 12).bolt([D.bar.x + 16, 0, D.pivot.z], [1, 0, 0], 8).done();

  /** state: { pitch, roll, z, twist, travel, ground, spin } */
  function pose({ pitch = 0, roll = 0, z = 0, twist = 0, travel = 0, ground = 0, spin = 0 } = {}) {
    root.rotation.set(roll, pitch, 0, "YXZ");
    root.position.z = z;
    beams[0].rotation.y = twist;
    beams[1].rotation.y = -twist;
    bar.rotation.x = -Math.asin(Math.max(-1, Math.min(1, (D.bar.x * Math.sin(twist)) / D.pivot.y)));
    probe.position.z = -travel;
    const down = Math.min(travel, tip - ground);
    foot.position.z = -down;
    springs.position.z = tip + 6 - down;
    springs.scale.z = h0 - 2 - travel - (tip + 6 - down);
    const top = 582, bottom = cz + 32 - travel;
    string.position.z = bottom;
    string.scale.z = top - bottom;
    for (const w of spinners) w.rotation.y = spin;
  }
  pose();
  return { root, body, probe, foot, beams, bar, pose, boxes, materials: mats };
}

function plain(THREE, name, colour, metal) {
  return new THREE.MeshStandardMaterial({ name, color: colour, metalness: metal, roughness: metal ? 0.5 : 0.75 });
}

/** A box with flat chamfered edges, so corners catch the light like cut steel. */
function bevelBox(THREE, x, y, z, c) {
  const b2 = Math.min(c, x / 2.01, y / 2.01, z / 2.01);
  const [i, j, k] = [x / 2, y / 2, z / 2];
  const pts = [];
  const rim = [];
  const quad = (p, q, r, s, [e, f, g2, h] = [1, 1, 1, 1]) => {
    pts.push(...p, ...q, ...r, ...p, ...r, ...s);
    rim.push(e, f, g2, e, g2, h);
  };
  const face = (map) => {
    // map(u, v, w): u, v across the face, w outwards; half sizes come from the axis order
    const [hu, hv, hw] = map.half;
    const p = (u, v, w) => map.at(u, v, w);
    const [ou, ov] = [hu - b2, hv - b2]; // edge of the flat face, and a line inside it
    const [iu, iv] = [ou - Math.min(9, ou * 0.45), ov - Math.min(9, ov * 0.45)];
    quad(p(-iu, -iv, hw), p(iu, -iv, hw), p(iu, iv, hw), p(-iu, iv, hw), [0, 0, 0, 0]);
    quad(p(-ou, -ov, hw), p(ou, -ov, hw), p(iu, -iv, hw), p(-iu, -iv, hw), [1, 1, 0, 0]);
    quad(p(ou, -ov, hw), p(ou, ov, hw), p(iu, iv, hw), p(iu, -iv, hw), [1, 1, 0, 0]);
    quad(p(ou, ov, hw), p(-ou, ov, hw), p(-iu, iv, hw), p(iu, iv, hw), [1, 1, 0, 0]);
    quad(p(-ou, ov, hw), p(-ou, -ov, hw), p(-iu, -iv, hw), p(-iu, iv, hw), [1, 1, 0, 0]);
    // chamfer towards +v, shared edges are covered by the six cyclic faces
    quad(p(-hu + b2, hv - b2, hw), p(hu - b2, hv - b2, hw), p(hu - b2, hv, hw - b2), p(-hu + b2, hv, hw - b2));
    quad(p(hu - b2, -hv + b2, hw), p(-hu + b2, -hv + b2, hw), p(-hu + b2, -hv, hw - b2), p(hu - b2, -hv, hw - b2));
  };
  const faces = [
    { half: [i, j, k], at: (u, v, w) => [u, v, w] },
    { half: [i, j, k], at: (u, v, w) => [-u, v, -w] },
    { half: [j, k, i], at: (u, v, w) => [w, u, v] },
    { half: [j, k, i], at: (u, v, w) => [-w, -u, v] },
    { half: [k, i, j], at: (u, v, w) => [v, w, u] },
    { half: [k, i, j], at: (u, v, w) => [v, -w, -u] },
  ];
  faces.forEach(face);
  for (const sx of [1, -1]) for (const sy of [1, -1]) for (const sz of [1, -1]) {
    const t = [[sx * (i - b2), sy * (j - b2), sz * k], [sx * i, sy * (j - b2), sz * (k - b2)], [sx * (i - b2), sy * j, sz * (k - b2)]];
    pts.push(...(sx * sy * sz > 0 ? t : [t[0], t[2], t[1]]).flat());
    rim.push(1, 1, 1);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
  g.setAttribute("rim", new THREE.Float32BufferAttribute(rim, 1));
  g.computeVertexNormals();
  return g;
}

function merge(THREE, geometries) {
  const out = new THREE.BufferGeometry();
  for (const [name, size] of [["position", 3], ["normal", 3], ["rim", 1]]) {
    const total = geometries.reduce((s, g) => s + g.attributes.position.count * size, 0);
    const all = new Float32Array(total);
    let at = 0;
    for (const g of geometries) {
      const from = g.attributes[name]?.array;
      if (from) all.set(from, at);
      else all.fill(0.35, at, at + g.attributes.position.count); // round parts wear evenly
      at += g.attributes.position.count * size;
    }
    out.setAttribute(name, new THREE.BufferAttribute(all, size));
  }
  return out;
}

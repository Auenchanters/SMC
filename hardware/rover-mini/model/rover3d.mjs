// Turns model.mjs into 3D parts. Used by the viewer, the .glb file and the clash check.
import { D } from "./model.mjs";

export const COLOURS = {
  paint: 0xd8920c, dark: 0x2b2d2e, steel: 0x8d9092, alu: 0xb4b8ba, rubber: 0x1b1b1a, tread: 0x232221,
  plastic: 0x26292b, battery: 0x5a6570, label: 0xc9c3b2, red: 0xc3210f, brass: 0xb08a3e,
  green: 0x1f5b3a, reel: 0xe3b11c, cable: 0x111111, clear: 0xbfd0d6,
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
  const { tower: T, box: B, gear: GB, wheel: W, screw: S, carriage: C, anchor: A, bar: H } = D;

  // Tower: four corner posts, end plates and clear side windows round the probe
  const posts = part(body, "Tower frame", "dark");
  for (const s of [1, -1]) {
    const y = s > 0 ? [T.y - T.t, T.y] : [-T.y, -T.y + T.t];
    for (const e of [1, -1]) posts.box(e > 0 ? [T.x - 15, T.x] : [-T.x, -T.x + 15], y, [T.z0, T.z1], 0.6);
    posts.box([-T.x + 15, T.x - 15], y, [T.z1 - 20, T.z1], 0.6).box([-T.x + 15, T.x - 15], y, [T.z0, T.z0 + 14], 0.6);
  }
  posts.done();
  const ends = part(body, "Tower end plates", "paint", "panel");
  for (const e of [1, -1]) ends.box(e > 0 ? [T.x - T.t, T.x] : [-T.x, -T.x + T.t], [-T.y + T.t, T.y - T.t], [T.z0, T.z1], 0.5);
  ends.done();
  const panes = part(body, "Clear side windows", "clear", "window");
  for (const s of [1, -1]) panes.box([-T.x + 15, T.x - 15], s > 0 ? [T.y - 1.8, T.y - 0.4] : [-T.y + 0.4, -T.y + 1.8], [T.z0 + 14, T.z1 - 20], 0.2);
  panes.done();
  const rivets = part(body, "Tower bolts", "steel");
  for (const s of [1, -1]) for (const e of [1, -1]) for (const z of [62, 120, 178, 236]) rivets.bolt([e * (T.x - 7), s * T.y, z], [0, s, 0], 2.6);
  rivets.done();
  part(body, "Tower top plate", "alu").box([-T.x, T.x], [-T.y, T.y], [T.z1, T.z1 + 3], 0.8).done();
  const cover = part(body, "Belt cover", "paint", "panel");
  cover.box([-T.x, T.x], [-T.y, T.y], [T.z1 + 3, T.z1 + 14], 1.4).done();

  // Battery boxes, with electronics on top
  for (const e of [1, -1]) {
    const side = e > 0 ? "Front" : "Rear";
    const x = (p, q) => (e > 0 ? [p, q] : [-q, -p]);
    part(body, `${side} battery box`, "paint", "panel").box(x(B.x0, B.x1), [-B.y, B.y], [B.z0, B.z1], 1.4).done();
    const trim = part(body, `${side} box bolts`, "steel", "panel");
    for (const s of [1, -1]) for (const [px, z] of [[B.x0 + 9, B.z1 - 10], [B.x1 - 9, B.z1 - 10], [B.x1 - 9, 124], [B.x0 + 9, 124]]) trim.bolt([e * px, s * B.y, z], [0, s, 0], 2.6);
    trim.done();
    const mid = (B.x0 + B.x1) / 2, half = [D.battery.x / 2, D.battery.y / 2];
    part(body, `${side} battery, 12 V 4.5 Ah`, "battery").box([e * mid - half[0], e * mid + half[0]], [-half[1], half[1]], [B.z0 + 2, B.z0 + 2 + D.battery.z], 2).done();
    part(body, `${side} battery terminals`, "red").box([e * mid - 38, e * mid - 30], [-28, -20], [B.z0 + 2 + D.battery.z, B.z1 - 1.6], 0.3).done();
    const grab = part(body, `${side} grab bar`, "dark");
    grab.tube([e * H.x, -H.y, H.z], [e * H.x, H.y, H.z], H.r, 18);
    for (const y of [-H.y + 6, H.y - 6]) grab.tube([e * B.x1, y, H.z], [e * H.x, y, H.z], 4.5, 12);
    grab.done();
  }
  part(body, "Motor drivers, in a metal box", "dark").box([62, 150], [-36, 36], [B.z1, B.z1 + 24], 1.3).done();
  const fins = part(body, "Driver cooling fins", "alu");
  for (let y = -30; y <= 30; y += 7.5) fins.box([68, 144], [y - 1, y + 1], [B.z1 + 24, B.z1 + 32], 0.3);
  fins.done();
  const brain = part(body, "ESP32, gyro and radio, in a plastic box", "plastic");
  brain.box([-150, -62], [-36, 36], [B.z1, B.z1 + 28], 5).box([-152, -60], [-38, 38], [B.z1 + 20, B.z1 + 25], 2).done();
  part(body, "Kill plug", "red").box([-128, -108], [-26, -10], [B.z1 + 28, B.z1 + 40], 2).done();
  const cord = part(body, "Kill cord", "red");
  const curve = new THREE.CatmullRomCurve3([[-118, -18, 230], [-122, -12, 250], [-134, 2, 250], [-146, 14, 226], [-157, 16, 212], [-160, 18, 196]].map(V));
  cord.add(new THREE.TubeGeometry(curve, 40, 1.8, 8));
  cord.add(new THREE.TorusGeometry(14, 3, 10, 26), new THREE.Matrix4().makeRotationY(Math.PI / 2).setPosition(-160, 18, 180));
  cord.done();

  // Probe lift: one motor turns two lead screws by belt
  const screws = part(body, "Lead screws", "steel");
  const pulleys = part(body, "Belt pulleys", "alu");
  const bearings = part(body, "Screw bearings", "brass");
  for (const s of [1, -1]) {
    screws.tube([0, s * S.y, S.z0], [0, s * S.y, S.z1], S.r - 0.8, 16);
    for (let z = S.z0 + 6; z < T.z1 - 3; z += 4) screws.add(new THREE.TorusGeometry(S.r - 0.7, 0.7, 5, 16), new THREE.Matrix4().makeTranslation(0, s * S.y, z));
    pulleys.tube([0, s * S.y, T.z1 + 3.5], [0, s * S.y, T.z1 + 11], 11.5, 26);
    bearings.box([-10, 10], s > 0 ? [29.5, T.y - T.t] : [-T.y + T.t, -29.5], [T.z0 + 1, T.z0 + 8], 0.8);
  }
  pulleys.tube([0, 0, T.z1 + 3.5], [0, 0, T.z1 + 11], 6.5, 20).done();
  screws.done();
  bearings.done();
  const belt = part(body, "Drive belt", "cable");
  for (const s of [1, -1]) belt.box(s > 0 ? [11, 12.5] : [-12.5, -11], [-S.y, S.y], [T.z1 + 4.5, T.z1 + 10], 0.2);
  belt.done();
  part(body, "Lift motor", "dark").box([-17.5, 17.5], [-17.5, 17.5], [T.z1 - 34, T.z1], 2.5).done();
  part(body, "Top switch", "red").box([-54, -44], [30, 40], [C.z1 + 12, C.z1 + 24], 0.8).done();

  // Carriage: carries the probe and both ground anchors, so the anchors pull the probe straight down
  const probe = group("probe", root);
  const plate = part(probe, "Carriage plate", "alu");
  plate.box([-C.x, C.x], [-43, 43], [C.z0, C.z1], 1).done();
  const nuts = part(probe, "Lead screw nuts", "brass");
  for (const s of [1, -1]) nuts.tube([0, s * S.y, C.z1], [0, s * S.y, C.z1 + 10], 8, 20);
  nuts.done();
  const turners = part(probe, "Anchor motors", "steel");
  for (const e of [1, -1]) turners.tube([e * A.x, 0, C.z1], [e * A.x, 0, C.z1 + 48], 8, 22);
  turners.done();
  const { tip, needle, head } = D.probe;
  const h0 = tip + needle;
  part(probe, "Push rod", "steel").tube([0, 0, h0 + head - 3], [0, 0, C.z0], 7, 18).done();
  part(probe, "Soil probe", "plastic").box([-7.5, 7.5], [-22.5, 22.5], [h0 + 2, h0 + head], 3).done();
  part(probe, "Foot flange", "steel").box([-12, 12], [-28, 28], [h0 - 1, h0 + 2], 0.6).done();
  const rods = part(probe, "Probe rods", "alu");
  for (const y of [-12, 0, 12]) {
    rods.tube([0, y, tip + 6], [0, y, h0], 1.5, 10);
    rods.add(new THREE.ConeGeometry(1.5, 6, 10), new THREE.Matrix4().makeRotationX(-Math.PI / 2).setPosition(0, y, tip + 3));
  }
  rods.done();
  const augers = [1, -1].map((e) => {
    const g = group("anchor", probe, [e * A.x, 0, 0]);
    const steps = Math.round((A.turnsZ / A.pitch) * 20), rr = A.r - A.wire / 2;
    const pts = Array.from({ length: steps + 1 }, (_, i) => {
      const a = (i / 20) * Math.PI * 2;
      const k = Math.min(1, (steps - i) / 12); // the top of the coil winds in to the shaft
      return new THREE.Vector3(Math.cos(a) * rr * k, Math.sin(a) * rr * k, tip + 2 + (i / 20) * A.pitch);
    });
    const coil = part(g, "Corkscrew ground anchor", "steel");
    coil.add(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), steps * 2, A.wire / 2, 9));
    coil.mark([2 * A.r, 2 * A.r, A.turnsZ], [0, 0, tip + A.turnsZ / 2]);
    coil.tube([0, 0, tip + A.turnsZ], [0, 0, C.z0], 3.5, 14).done();
    return g;
  });

  // Spring foot: finds the soil surface, then wipes the rods as they come out
  const foot = group("foot", root);
  part(foot, "Spring foot", "steel").box([-22, 22], [-28, 28], [tip + 3, tip + 6], 0.8).done();
  part(foot, "Rubber wiper", "rubber").box([-19, 19], [-25, 25], [tip, tip + 3], 0.5).done();
  const guides = part(foot, "Foot guides", "alu");
  for (const y of [-25, 25]) guides.tube([0, y, tip + 6], [0, y, tip + 80], 1.8, 10);
  guides.done();
  const springs = group("springs", root);
  for (const y of [-25, 25]) {
    const turns = 9;
    const pts = Array.from({ length: turns * 14 + 1 }, (_, i) => {
      const a = (i / 14) * Math.PI * 2;
      return new THREE.Vector3(Math.cos(a) * 3.4, y + Math.sin(a) * 3.4, i / (turns * 14));
    });
    const s = part(springs, "Foot springs", "steel");
    s.add(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), turns * 14, 0.6, 6));
    s.done();
  }

  // Axles. The front one rolls about a pin; the rear one is bolted solid.
  const spinners = [];
  const axles = [1, -1].map((e) => {
    const g = group(e > 0 ? "front axle" : "rear axle", root, [e * W.x, 0, D.swing.z]);
    const drop = W.r - D.swing.z;
    const beam = part(g, `${e > 0 ? "Front, pivoting" : "Rear, fixed"} axle beam`, "dark");
    beam.box([-12, 12], [-GB.y0, GB.y0], [drop - 9, drop + 14], 1.5).done();
    for (const s of [1, -1]) {
      const y = s > 0 ? [GB.y0, GB.y1] : [-GB.y1, -GB.y0];
      const mid = (s * (GB.y0 + GB.y1)) / 2;
      const gearbox = part(g, "Worm gearbox", "steel");
      gearbox.box([-GB.x, GB.x], y, [drop - GB.z, drop + GB.z], 2);
      for (const px of [-17, 17]) for (const pz of [-10, 10]) gearbox.bolt([px, s * GB.y1, drop + pz], [0, s, 0], 1.8);
      gearbox.done();
      part(g, "Drive motor", "alu").tube([-e * GB.x, mid, drop], [-e * GB.motorX, mid, drop], GB.motorR, 26).done();
      part(g, "Wheel shaft", "steel").tube([0, s * GB.y1, drop], [0, s * (W.y - 4), drop], 3, 12).done();
      const spin = group("wheel", g, [0, s * W.y, drop]);
      wheel(spin, s);
      spinners.push(spin);
    }
    return g;
  });
  for (const e of [1, -1]) {
    const x = e * W.x;
    const lugs = part(body, e > 0 ? "Front axle pivot" : "Rear axle bolts", "steel");
    for (const o of [-16, 16]) lugs.box([x + o - 2, x + o + 2], [-7.5, 7.5], [D.swing.z - 10, B.z0], 0.6);
    lugs.tube([x - 20, 0, D.swing.z], [x + 20, 0, D.swing.z], 4, 16).bolt([x + e * 18, 0, D.swing.z], [e, 0, 0], 5).done();
  }
  const stops = part(body, "Rubber stops", "rubber");
  for (const s of [1, -1]) stops.box([W.x - 8, W.x + 8], s > 0 ? [31, 38] : [-38, -31], [D.swing.z + 20, B.z0], 1);
  stops.done();

  function wheel(g, s) {
    const { r, w } = W;
    const half = w / 2, core = r - 6;
    const tyre = part(g, "Tyre", "rubber");
    const profile = [[31, -half + 3], [core - 6, -half + 1], [core - 1, -half + 4], [core, -half + 8], [core, half - 8], [core - 1, half - 4], [core - 6, half - 1], [31, half - 3]];
    tyre.add(new THREE.LatheGeometry(profile.map((p) => new THREE.Vector2(...p)), 48));
    // Six slabs stand in for the round tyre in the clash check
    for (let i = 0; i < 6; i++) tyre.mark([2 * r, w, 2 * r * Math.tan(Math.PI / 12)], [0, 0, 0], new THREE.Quaternion().setFromAxisAngle(V([0, 1, 0]), (i * Math.PI) / 6));
    tyre.done();
    const lugs = part(g, "Tread blocks", "tread");
    const n = 15;
    for (let i = 0; i < n; i++) for (const e of [-1, 1]) {
      const a = ((i + (e > 0 ? 0.5 : 0)) / n) * Math.PI * 2;
      const m = new THREE.Matrix4().makeRotationY(a)
        .multiply(new THREE.Matrix4().makeTranslation(0, e * 6.6, core + 2))
        .multiply(new THREE.Matrix4().makeRotationZ(e * 0.45));
      lugs.add(bevelBox(THREE, 8, 14, 7.6, 1.2), m);
    }
    lugs.done();
    const rim = part(g, "Wheel hub", "paint");
    const disc = [[4, -4], [28, -4], [28, -half + 3], [32, -half + 3], [32, half - 3], [29, half - 3], [27, 5], [12, 5], [10, 9], [4, 9]];
    rim.add(new THREE.LatheGeometry(disc.map(([q, y]) => new THREE.Vector2(q, s * y)), 40)).done();
    const bolts = part(g, "Hub bolts", "steel");
    for (let i = 0; i < 6; i++) {
      const a = (i / 6) * Math.PI * 2;
      bolts.bolt([Math.cos(a) * 20, s * 5, Math.sin(a) * 20], [0, s, 0], 2.4);
    }
    bolts.bolt([0, s * 8, 0], [0, s, 0], 4).done();
  }

  /** state: { pitch, roll, z, swing, travel, ground, spin } */
  function pose({ pitch = 0, roll = 0, z = 0, swing = 0, travel = 0, ground = 0, spin = 0 } = {}) {
    root.rotation.set(roll, pitch, 0, "YXZ");
    root.position.z = z;
    axles[0].rotation.x = swing;
    probe.position.z = -travel;
    const down = Math.min(travel, tip - ground);
    foot.position.z = -down;
    springs.position.z = tip + 6 - down;
    springs.scale.z = h0 - 1 - travel - (tip + 6 - down);
    // Turns exactly one pitch per pitch of depth, so the coil threads in and does not plough
    for (const a of augers) a.rotation.z = (-2 * Math.PI * (travel - down)) / A.pitch;
    for (const w of spinners) w.rotation.y = spin;
  }
  pose();
  return { root, body, probe, foot, axles, pose, boxes, materials: mats };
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

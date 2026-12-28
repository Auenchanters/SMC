// The 3D page: scene, light, ground, animation and controls. build.mjs packs it into rover-3d.html.
import * as THREE from "three";
import { OrbitControls } from "jsm/controls/OrbitControls.js";
import { EffectComposer } from "jsm/postprocessing/EffectComposer.js";
import { RenderPass } from "jsm/postprocessing/RenderPass.js";
import { GTAOPass } from "jsm/postprocessing/GTAOPass.js";
import { OutputPass } from "jsm/postprocessing/OutputPass.js";
import { SimplexNoise } from "jsm/math/SimplexNoise.js";
import { D, pose as solvePose } from "./model.mjs";
import { buildRover } from "./rover3d.mjs";
import { dustMaterial, lift, ruggedMaterial, soilMaterial } from "./shaders.mjs";

const files = globalThis.FILES;
const $ = (id) => document.getElementById(id);
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const ease = (t) => t * t * (3 - 2 * t);

const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance", preserveDrawingBuffer: true });
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.02;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;
$("stage").append(renderer.domElement);

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(32, 1, 0.5, 400);
const orbit = new OrbitControls(camera, renderer.domElement);
orbit.enableDamping = true;
orbit.minDistance = 4;
orbit.maxDistance = 60;
orbit.maxPolarAngle = 1.53;
orbit.autoRotateSpeed = 0.55;

// Sky: a real photograph, used both as the backdrop and as the light
const [skyW, skyH] = files.skySize;
const sky = new THREE.DataTexture(files.sky, skyW, skyH, THREE.RGBAFormat, THREE.HalfFloatType);
sky.mapping = THREE.EquirectangularReflectionMapping;
sky.colorSpace = THREE.LinearSRGBColorSpace;
sky.minFilter = sky.magFilter = THREE.LinearFilter;
sky.wrapS = THREE.RepeatWrapping;
sky.flipY = true;
sky.needsUpdate = true;
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromEquirectangular(sky).texture;
scene.background = sky;
scene.backgroundBlurriness = 0.03;
scene.backgroundIntensity = 1.0;
scene.environmentIntensity = 0.72;
// The haze takes the colour of the sky just above the horizon, so the land fades into it
const haze = [0, 1, 2].map((c) => {
  const row = Array.from({ length: skyW }, (_, x) => THREE.DataUtils.fromHalfFloat(files.sky[(Math.floor(skyH * 0.47) * skyW + x) * 4 + c]));
  return row.sort((a, b) => a - b)[skyW >> 2];
});
scene.fog = new THREE.Fog(new THREE.Color(...haze), 22, 210);

const sun = new THREE.DirectionalLight(0xffdfb6, 4.6);
sun.position.set(9, 12, 8);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
renderer.shadowMap.autoUpdate = false; // only when something other than the camera moves
sun.shadow.radius = 3;
sun.shadow.bias = -0.0002;
sun.shadow.normalBias = 0.012;
Object.assign(sun.shadow.camera, { left: -7, right: 7, top: 8, bottom: -5, near: 2, far: 36 });
scene.add(sun, sun.target);

// Ground, in millimetres: a crop row each side, one low clod in each wheel line
const noise = new SimplexNoise({ random: mulberry(7) });
const ROW = D.gap / 2 + 30; // middle of the nearest crop row: stems stay outside the clear gap
const SPACING = 260; // between further rows
const MOUNDS = [[300, D.wheel.y, 20, 55], [-300, -D.wheel.y, 20, 55]];
function mulberry(a) {
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
/** Smooth height that the wheels follow. */
function base(x, y) {
  let h = 0;
  for (const [mx, my, top, wide] of MOUNDS) h += top * Math.exp(-((x - mx) ** 2) / (2 * wide * wide * 0.55) - (y - my) ** 2 / (2 * 34 * 34));
  return h;
}
/** What is drawn: the same, plus roughness that stays below the wheels, and the beds. */
function ground(x, y) {
  const off = Math.abs(Math.abs(y) - D.wheel.y);
  const loose = clamp((off - 15) / 30, 0, 1);
  const edge = 1 - ease(clamp((Math.max(Math.abs(x), Math.abs(y)) - 750) / 300, 0, 1)); // the rows sink into the plain
  const row = Math.abs(((Math.abs(y) - ROW) % SPACING + SPACING) % SPACING);
  const ridge = Math.abs(y) < 100 ? 0 : 16 * edge * Math.exp(-(Math.min(row, SPACING - row) ** 2) / (2 * 26 * 26));
  const n = noise.noise(x * 0.012, y * 0.012) * 4 + noise.noise(x * 0.042, y * 0.042) * 3 + noise.noise(x * 0.1, y * 0.1) * 0.8;
  const flatten = Math.exp(-(x * x + y * y) / (2 * 50 * 50));
  return base(x, y) + ridge + (loose * (n - 2) + (1 - loose) * -1.5) * (1 - 0.7 * flatten);
}
const G = 0.02;
const loader = new THREE.TextureLoader();
const picture = (url, srgb) => {
  const t = loader.load(url);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.anisotropy = 8;
  if (srgb) t.colorSpace = THREE.SRGBColorSpace;
  return t;
};
const soilMap = { color: picture(files.soilColor, true), normal: picture(files.soilNormal), arh: picture(files.soilArh) };
const soil = soilMaterial(THREE, soilMap);
function terrain(size, cells) {
  const g = new THREE.PlaneGeometry(size, size, cells, cells).rotateX(-Math.PI / 2);
  const p = g.attributes.position, uv = g.attributes.uv;
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), z = p.getZ(i);
    p.setY(i, ground(x / G, -z / G) * G);
    uv.setXY(i, x / 11, -z / 11);
  }
  g.computeVertexNormals();
  const m = new THREE.Mesh(g, soil);
  m.receiveShadow = true;
  return m;
}
scene.add(terrain(44, 340));
const farSkin = picture(files.soilColor, true);
farSkin.repeat.set(16, 16);
const far = new THREE.Mesh(new THREE.RingGeometry(14, 86, 64, 1).rotateX(-Math.PI / 2), new THREE.MeshStandardMaterial({ map: farSkin, color: 0xb9ada0, roughness: 1 }));
far.position.y = -0.1;
scene.add(far);

// Low hills, so the land does not end in a ruled line
for (const [r, top, tint, seed] of [[118, 5.4, 0.86, 3], [84, 2.4, 0.5, 11]]) {
  const g = new THREE.CylinderGeometry(r, r, 1, 220, 1, true);
  const p = g.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const a = Math.atan2(p.getZ(i), p.getX(i));
    const h = 0.55 + 0.45 * noise.noise(Math.cos(a) * 2.3 + seed, Math.sin(a) * 2.3) + 0.12 * noise.noise(Math.cos(a) * 16 + seed, Math.sin(a) * 16);
    p.setY(i, p.getY(i) > 0 ? 0.2 + top * Math.max(0.12, h) : -2);
  }
  const colour = new THREE.Color(0x4a4436).lerp(new THREE.Color(...haze), tint * 0.8);
  scene.add(new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: colour, side: THREE.BackSide, fog: false })));
}

function scatter(geometry, material, count, shades, place) {
  const mesh = new THREE.InstancedMesh(geometry, material, count);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(), c = new THREE.Color();
  for (let i = 0; i < count; i++) {
    const { at, turn, size, colour } = place(i);
    m.compose(new THREE.Vector3(...at), q.setFromEuler(e.set(...turn)), new THREE.Vector3(...size));
    mesh.setMatrixAt(i, m);
    mesh.setColorAt(i, c.set(colour[0]).lerp(new THREE.Color(colour[1]), colour[2]));
  }
  mesh.receiveShadow = true;
  mesh.castShadow = shades;
  scene.add(mesh);
}
const rnd = mulberry(21);
const spot = (clear) => {
  for (;;) {
    const x = (rnd() - 0.5) * 1700, y = (rnd() - 0.5) * 1300;
    if (Math.abs(Math.abs(y) - D.wheel.y) > clear && Math.hypot(x, y) > 62) return [x, y];
  }
};
const lump = new THREE.IcosahedronGeometry(1, 1);
{
  const p = lump.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const v = new THREE.Vector3().fromBufferAttribute(p, i);
    v.multiplyScalar(0.8 + 0.34 * noise.noise3d(v.x * 1.3, v.y * 1.3, v.z * 1.3));
    p.setXYZ(i, v.x, v.y, v.z);
  }
  lump.computeVertexNormals();
}
const clodSkin = new THREE.MeshStandardMaterial({ roughness: 1, normalMap: soilMap.normal });
scatter(lump, clodSkin, 2400, false, () => {
  const [x, y] = spot(24);
  const s = (1.2 + 6 * rnd() ** 3.2 + (Math.abs(y) > 110 ? 5 * rnd() ** 4 : 0)) * G;
  return { at: [x * G, ground(x, y) * G + s * 0.25, -y * G], turn: [rnd() * 6, rnd() * 6, rnd() * 6], size: [s * 1.3, s * 0.8, s], colour: [0x4c3524, 0x8a6a4b, rnd()] };
});
const blade = new THREE.ConeGeometry(0.018, 1, 4, 4, true).translate(0, 0.5, 0);
{
  const p = blade.attributes.position;
  for (let i = 0; i < p.count; i++) p.setX(i, p.getX(i) + 0.32 * p.getY(i) ** 2);
  blade.computeVertexNormals();
}
// Crop rows: grassy plants on one side, low leafy ones on the other so the rover stays in view
const crops = [];
const crop = (...args) => { scatter(...args); crops.push(scene.children.at(-1)); };
const rowAt = (i, rows) => ROW + SPACING * (i % rows);
const STEMS = 90;
const stem = Array.from({ length: STEMS }, (_, i) => [-1000 + (2000 / STEMS) * (i + 0.5) + (rnd() - 0.5) * 10, (rnd() - 0.5) * 14]);
crop(blade, new THREE.MeshStandardMaterial({ roughness: 0.8, side: THREE.DoubleSide }), 4200, true, (i) => {
  const [sx, sy] = stem[i % STEMS];
  const x = sx + (rnd() - 0.5) * 16, y = rowAt(Math.floor(i / STEMS), 3) + sy + (rnd() - 0.5) * 12;
  const tall = 2.6 + rnd() * 2.6;
  return { at: [x * G, ground(x, y) * G - 0.03, -y * G], turn: [(rnd() - 0.5) * 0.35, rnd() * 6.3, (rnd() - 0.5) * 0.35], size: [1.7, tall, 1.7], colour: [0x3f6a26, 0x93a044, rnd()] };
});
const leaf = new THREE.SphereGeometry(1, 8, 5).scale(0.5, 0.05, 0.27).translate(0.5, 0, 0);
crop(leaf, new THREE.MeshStandardMaterial({ roughness: 0.75 }), 2600, true, (i) => {
  const [sx, sy] = stem[i % STEMS];
  const y = -rowAt(Math.floor(i / STEMS), 2) + sy;
  const up = rnd();
  return { at: [sx * G, (ground(sx, y) + 4 + up * 26) * G, -y * G], turn: [(rnd() - 0.5) * 0.5, rnd() * 6.3, 0.15 + rnd() * 0.6], size: [0.34 + 0.2 * rnd(), 0.5, 0.42 + 0.2 * rnd()], colour: [0x2f5c22, 0x6f9a3c, rnd()] };
});

// The rover
const rover = buildRover(THREE, ruggedMaterial);
const holder = new THREE.Group(); // turns z-up millimetres into the scene
holder.rotation.x = -Math.PI / 2;
holder.scale.setScalar(G);
holder.add(rover.root);
scene.add(holder);
const meshes = [];
rover.root.traverse((o) => o.isMesh && meshes.push(o));
const panels = meshes.filter((m) => m.userData.tag === "panel");
const glass = new THREE.MeshPhysicalMaterial({ color: 0xe0a020, transparent: true, opacity: 0.1, roughness: 0.25, depthWrite: false, side: THREE.DoubleSide });
for (const p of panels) p.userData.solid = p.material;

// How far each part moves in the exploded view, in millimetres
const APART = [
  [/^Belt cover/, [0, 0, 150]], [/^Drive belt|^Belt pulleys/, [0, 0, 110]], [/^Tower top/, [0, 0, 80]],
  [/^(Lift motor|Top switch)/, [0, 0, 55]], [/^(Lead screws|Screw bearings)/, [0, 0, 0]],
  [/^Tower (frame|bolts)/, [0, 130, 0]], [/^Clear/, [0, 165, 0]], [/^Tower end/, [0, 100, 0]],
  [/^Front batt.*box|^Front box|^Front grab/, [200, 0, 40]], [/^Rear batt.*box|^Rear box|^Rear grab/, [-200, 0, 40]],
  [/^Front battery/, [95, 0, 40]], [/^Rear battery/, [-95, 0, 40]],
  [/^(Motor drivers|Driver cooling)/, [150, 0, 100]], [/^(ESP32|Kill)/, [-150, 0, 100]],
  [/^(Front axle|Rubber stops)/, [110, 0, -5]], [/^Rear axle/, [-110, 0, -5]],
];
const bodyParts = rover.body.children.filter((o) => o.isMesh).map((m) => [m, APART.find(([r]) => r.test(m.name))?.[1] ?? [0, 0, 60]]);
const homes = rover.axles.map((g) => g.position.clone());
let apart = 0;
function explode(e) {
  for (const [m, [x, y, z]] of bodyParts) m.position.set(x * e, y * e, z * e);
  rover.axles.forEach((g, i) => { g.position.copy(homes[i]).x += (i ? -110 : 110) * e; g.position.z -= 45 * e; });
}

// Wheels resting on the ground: the highest contact under the round of each wheel
function under(x, y) {
  let top = -1e9;
  for (let d = -50; d <= 50; d += 5) top = Math.max(top, base(x + d, y) + Math.sqrt(D.wheel.r ** 2 - d * d) - D.wheel.r);
  return top;
}
const heights = (x) => [[1, 1], [-1, 1], [1, -1], [-1, -1]].map(([f, s]) => under(x + f * D.wheel.x, s * D.wheel.y));

// Dust
const PUFFS = 220;
const dustG = new THREE.BufferGeometry();
const puffs = { at: new Float32Array(PUFFS * 3), life: new Float32Array(PUFFS), size: new Float32Array(PUFFS), v: new Float32Array(PUFFS * 3), next: 0 };
dustG.setAttribute("position", new THREE.BufferAttribute(puffs.at, 3));
dustG.setAttribute("life", new THREE.BufferAttribute(puffs.life, 1));
dustG.setAttribute("size", new THREE.BufferAttribute(puffs.size, 1));
const dust = new THREE.Points(dustG, dustMaterial(THREE));
dust.frustumCulled = false;
scene.add(dust);
function moveDust(dt, speed) {
  if (Math.abs(speed) > 40) for (let k = 0; k < 2; k++) {
    const i = puffs.next++ % PUFFS;
    const wx = state.x + (Math.random() < 0.5 ? 1 : -1) * D.wheel.x - Math.sign(speed) * 40;
    const wy = (Math.random() < 0.5 ? 1 : -1) * D.wheel.y + (Math.random() - 0.5) * 25;
    puffs.at.set([wx * G, (base(wx, wy) + 10) * G, -wy * G], i * 3);
    puffs.v.set([(-speed * 0.0022 + (Math.random() - 0.5) * 0.5), 0.25 + Math.random() * 0.4, (Math.random() - 0.5) * 0.7], i * 3);
    puffs.life[i] = 1;
    puffs.size[i] = 0.5 + Math.random() * 0.8;
  }
  for (let i = 0; i < PUFFS; i++) {
    if (puffs.life[i] <= 0) continue;
    puffs.life[i] -= dt * 0.75;
    for (let a = 0; a < 3; a++) {
      puffs.at[i * 3 + a] += puffs.v[i * 3 + a] * dt;
      puffs.v[i * 3 + a] *= 1 - 1.4 * dt;
    }
  }
  for (const n of ["position", "life", "size"]) dustG.attributes[n].needsUpdate = true;
}

// The rods below ground, drawn through the soil
const buried = new THREE.Group();
const glow = new THREE.MeshBasicMaterial({ color: 0xff9d1e, transparent: true, opacity: 0.92, depthTest: false, toneMapped: false });
for (const y of [-12, 0, 12]) {
  const rod = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.02, 1, 10).translate(0, -0.5, 0), glow);
  rod.position.z = y * G;
  rod.renderOrder = 10;
  buried.add(rod);
}
scene.add(buried);
const coils = [1, -1].map((e) => {
  const c = rover.probe.children.filter((g) => g.name === "anchor")[e > 0 ? 0 : 1].children[0];
  const m = new THREE.Mesh(c.geometry, new THREE.MeshBasicMaterial({ color: 0xffc35e, transparent: true, opacity: 0.8, depthTest: false, toneMapped: false, clippingPlanes: [new THREE.Plane(new THREE.Vector3(0, -1, 0), 0)] }));
  m.renderOrder = 9;
  c.parent.add(m);
  return m;
});
renderer.localClippingEnabled = true;

let flight = null; // the camera moving between views

// What it is doing
const state = { mode: "still", t: 0, x: 0, travel: 0, spin: 0, open: false, bare: false, apart: false, labels: false };
const DRIVE_S = 13;
function drive(t) {
  const u = (t % DRIVE_S) / DRIVE_S; // out to +420, back to -420, home
  return 420 * Math.sin(u * Math.PI * 2);
}
// One probe cycle: [seconds, travel at the end, words]
const { tip, depth } = D.probe;
const STEPS = [
  [2.0, tip, "Lowering to the soil"],
  [3.6, tip + depth, "Corkscrews pull the rover down while the rods go in"],
  [2.0, tip + depth, "Reading moisture"],
  [2.8, tip, "Unscrewing, rods wiped clean on the way out"],
  [1.6, 0, "Parking the probe"],
  [1.2, 0, "Probe up: safe to drive"],
];
function probeAt(t) {
  let from = 0;
  for (const [s, to, words] of STEPS) {
    if (t < s) return { travel: from + (to - from) * ease(t / s), words };
    t -= s;
    from = to;
  }
  return null;
}
const say = (text) => { if ($("say").textContent !== text) $("say").textContent = text; };

function advance(dt) {
  state.t += dt;
  const was = state.x;
  if (state.mode === "drive") {
    state.x = drive(state.t);
    const p = solvePose(heights(state.x));
    say(`Driving over 20 mm clods in a ${D.gap} mm gap: front axle tilts ${Math.abs((p.swing * 180) / Math.PI).toFixed(1)}°, all four wheels stay down`);
  } else if (Math.abs(state.x) > 0.5) state.x *= Math.exp(-dt * 4);
  else state.x = 0;
  if (state.mode === "probe" && Math.abs(state.x) <= 0.5) {
    const p = probeAt(state.t);
    if (p) {
      state.travel = p.travel;
      const inSoil = Math.max(0, p.travel - tip);
      say(inSoil > 0.5 ? `${p.words}: ${inSoil.toFixed(0)} mm in the soil` : p.words);
    } else state.t = 0;
  } else if (state.mode !== "probe" && state.travel > 0) state.travel = Math.max(0, state.travel - dt * 110);
  else if (state.mode === "probe") state.t = 0;
  state.spin += (state.x - was) / D.wheel.r;
  const goal = state.apart ? 1 : 0;
  apart += (goal - apart) * (calm ? 1 : 1 - Math.exp(-dt * 5));
  if (Math.abs(goal - apart) < 0.001) apart = goal;
  place();
  moveDust(dt, dt ? (state.x - was) / dt : 0);
}
function place() {
  rover.pose({ ...solvePose(heights(state.x)), travel: state.travel, spin: state.spin });
  explode(ease(apart));
  holder.position.set(state.x * G, apart * 2.2, 0);
  lift.value = holder.position.y;
  const u = soil.userData.shader?.uniforms.uHole.value;
  if (u) u.w = Math.max(u.w, clamp((state.travel - tip) / depth, 0, 1));
  const deep = Math.max(0, state.travel - tip) * G;
  buried.visible = deep > 0.02;
  for (const c of coils) c.visible = buried.visible;
  buried.position.set(holder.position.x, 0, 0);
  buried.scale.y = Math.max(deep, 0.001);
  const moved = holder.position.x - sun.target.position.x; // the camera goes with it
  camera.position.x += moved;
  orbit.target.x += moved;
  if (flight) for (const v of [...flight.from, ...flight.to]) v.x += moved;
  sun.target.position.x = holder.position.x;
  sun.position.x = 9 + holder.position.x;
}

// Views
const VIEWS = {
  hero: [[9.2, 6.4, 9.6], [0, 2.3, 0]],
  side: [[0, 4.6, 14.2], [0, 2.4, 0]],
  front: [[14.5, 4.0, 0.02], [0, 2.5, 0]],
  top: [[0.02, 17, 0.02], [0, 0, 0]],
  probe: [[2.2, 2.4, 9.4], [0, 0.35, 0]],
  apart: [[17, 11.5, 20.5], [0, 5.3, 0]],
};
function look(name, now = false) {
  const [p, t] = VIEWS[name];
  const narrow = clamp(1.3 / camera.aspect, 1, 2.5);
  const at = holder.position.x;
  const to = [new THREE.Vector3(...p).sub(new THREE.Vector3(...t)).multiplyScalar(narrow).add(new THREE.Vector3(...t)), new THREE.Vector3(...t)];
  for (const v of to) v.x += at;
  if (now || calm) {
    camera.position.copy(to[0]);
    orbit.target.copy(to[1]);
    flight = null;
  } else flight = { from: [camera.position.clone(), orbit.target.clone()], to, t: 0 };
}
renderer.domElement.addEventListener("pointerdown", () => { orbit.autoRotate = false; flight = null; });
renderer.domElement.addEventListener("wheel", () => { orbit.autoRotate = false; }, { passive: true });

// Labels: only parts that face the camera and are not hidden
const LABELS = [
  ["Belt cover", [20, -20, 260], "Motor and two lead screws: push the probe down"],
  ["Motor drivers, in a metal box", [106, -30, 214], "Motor drivers"],
  ["ESP32, gyro and radio, in a plastic box", [-90, -36, 206], "ESP32 brain and radio"],
  ["Front battery box", [130, -39, 160], "Battery, one each end: weight for pushing"],
  ["Kill plug", [-118, -20, 236], "Kill plug and pull-cord"],
  ["Corkscrew ground anchor", [0, -10, 80], "Corkscrews: hold it down in dry soil"],
  ["Soil probe", [6, -20, 145], "Soil probe"],
  ["Front, pivoting axle beam", [0, 0, 10], "Front axle pivots: all wheels stay down"],
  ["Rear grab bar", [-166, -30, 135], "Grab bar"],
];
const lines = $("lines");
const tags = LABELS.map(([part, at, text]) => {
  const el = document.createElement("span");
  el.className = "tag";
  el.textContent = text;
  $("tags").append(el);
  const line = document.createElementNS("http://www.w3.org/2000/svg", "path");
  lines.append(line);
  return { el, line, mesh: meshes.find((m) => m.name === part), at: new THREE.Vector3(...at) };
});
const ray = new THREE.Raycaster();
/** Labels stand in a column each side, in the order of the parts, so their lines never cross. */
function placeTags() {
  $("tags").hidden = !state.labels || apart > 0.01;
  if ($("tags").hidden) return;
  const { clientWidth: w, clientHeight: h } = renderer.domElement;
  const seen = [];
  for (const t of tags) {
    const p = t.at.clone();
    const v = (t.mesh.parent === rover.body ? rover.root : t.mesh.parent).localToWorld(p).project(camera);
    t.x = (v.x * 0.5 + 0.5) * w;
    t.y = (-v.y * 0.5 + 0.5) * h;
    t.el.hidden = !t.mesh.visible || v.z > 1 || t.x < 0 || t.x > w || t.y < 0 || t.y > h;
    t.line.style.display = t.el.hidden ? "none" : "";
    if (!t.el.hidden) seen.push(t);
  }
  const middle = seen.reduce((sum, t) => sum + t.x, 0) / (seen.length || 1);
  const floor = h - document.querySelector("nav").offsetHeight - 26;
  const roof = document.querySelector("header").offsetHeight + 34;
  for (const side of [-1, 1]) {
    const col = seen.filter((t) => (t.x < middle ? -1 : 1) === side).sort((p, q) => p.y - q.y);
    const reach = Math.max(...col.map((t) => side * (t.x - middle)), 0) + 46;
    let y = side < 0 ? roof : 16;
    const step = 32;
    col.forEach((t, i) => {
      y = Math.max(y, Math.min(t.y - 13, floor - step * (col.length - i)));
      const wide = t.el.offsetWidth;
      const x = side < 0 ? Math.max(8, middle - reach - wide) : Math.min(w - wide - 8, middle + reach);
      t.el.style.transform = `translate(${x.toFixed(0)}px, ${y.toFixed(0)}px)`;
      const from = side < 0 ? x + wide : x;
      t.line.setAttribute("d", `M${from.toFixed(1)} ${(y + 13).toFixed(1)} L${t.x.toFixed(1)} ${t.y.toFixed(1)}`);
      y += step;
    });
  }
}
const pointer = new THREE.Vector2();
renderer.domElement.addEventListener("pointermove", (e) => {
  const tip2 = $("tip");
  if (e.buttons || state.labels) return void (tip2.hidden = true);
  const b = renderer.domElement.getBoundingClientRect();
  pointer.set(((e.clientX - b.left) / b.width) * 2 - 1, 1 - ((e.clientY - b.top) / b.height) * 2);
  ray.setFromCamera(pointer, camera);
  const hit = ray.intersectObjects(meshes.filter((m) => m.visible && m.material !== glass), false)[0];
  tip2.hidden = !hit;
  if (hit) {
    tip2.textContent = hit.object.name;
    tip2.style.transform = `translate(${Math.min(e.clientX + 14, innerWidth - 230)}px, ${e.clientY + 14}px)`;
  }
});

// Buttons
const WORDS = "Drag to turn it, scroll to zoom, point at a part for its name";
function mode(name) {
  state.mode = state.mode === name ? "still" : name;
  state.t = 0;
  orbit.autoRotate = false;
  if (state.mode === "probe") look("probe");
  if (state.mode === "drive") look("hero");
  if (state.mode === "still") say(WORDS);
  show();
}
function flip(name) {
  state[name] = !state[name];
  if (name === "apart" && state.apart) {
    state.mode = "still";
    look("apart");
    say("Taken apart: every group you build or buy");
  }
  if (name === "apart" && !state.apart) {
    look("hero");
    say(WORDS);
  }
  show();
}
function show() {
  for (const p of panels) p.material = state.open ? glass : p.userData.solid;
  for (const p of panels) {
    p.castShadow = !state.open;
    p.visible = !(state.open && /box bolts/.test(p.name));
  }
  for (const c of crops) c.visible = !state.bare && !state.apart;
  for (const [id, on] of [["drive", state.mode === "drive"], ["probe", state.mode === "probe"], ["open", state.open], ["bare", state.bare], ["apart", state.apart], ["labels", state.labels]])
    $(id).setAttribute("aria-pressed", on);
}
$("drive").onclick = () => mode("drive");
$("probe").onclick = () => mode("probe");
for (const n of ["open", "bare", "apart", "labels"]) $(n).onclick = () => flip(n);
$("view").onchange = (e) => { orbit.autoRotate = false; look(e.target.value); };
say(WORDS);

// Drawing. Starts at a level any computer can manage and climbs while it stays smooth.
const composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: 4 }));
composer.addPass(new RenderPass(scene, camera));
const ao = new GTAOPass(scene, camera, 1, 1); // soft shadows in the corners
ao.updateGtaoMaterial({ radius: 0.55, distanceExponent: 1.4, thickness: 0.6, scale: 1.25, samples: 8 });
composer.addPass(ao);
composer.addPass(new OutputPass());
const sharp = Math.min(devicePixelRatio, 2);
const LEVELS = [
  { ratio: 1, ao: false }, { ratio: Math.min(sharp, 1.35), ao: false },
  { ratio: Math.min(sharp, 1.35), ao: true }, { ratio: sharp, ao: true },
];
let level = 0, ceiling = LEVELS.length - 1;
let fine = false; // showing the full-quality still
function resize(at = LEVELS[level]) {
  const w = innerWidth, h = innerHeight;
  const { ratio } = at;
  fine = at === LEVELS.at(-1);
  ao.enabled = at.ao;
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  const bar = document.querySelector("nav").offsetHeight;
  camera.setViewOffset(w, h, w > 900 ? -w * 0.05 : 0, bar * 0.42, w, h); // keep the rover clear of the panels
  renderer.setPixelRatio(ratio);
  renderer.setSize(w, h);
  composer.setPixelRatio(ratio);
  composer.setSize(w, h);
  dust.material.uniforms.uScale.value = h * ratio * 1.6;
}
let still = 0; // frames since anything changed
addEventListener("resize", () => { resize(); still = 0; });
resize();
look("hero", true);
orbit.autoRotate = !calm; // a slow turn to begin with, then it settles
setTimeout(() => { orbit.autoRotate = false; }, 14000);

let last = 0, pressed = "", drawn = 0;
const before = new THREE.Matrix4();
function frame(now) {
  const gap = now - last;
  const dt = Math.min(0.12, gap / 1000);
  last = now;
  const was = [state.x, state.travel, apart].join();
  advance(dt);
  if (flight) {
    flight.t = Math.min(1, flight.t + dt / 1.3);
    camera.position.lerpVectors(flight.from[0], flight.to[0], ease(flight.t));
    orbit.target.lerpVectors(flight.from[1], flight.to[1], ease(flight.t));
    if (flight.t === 1) flight = null;
  }
  orbit.update();
  camera.updateMatrixWorld();
  const buttons = [state.open, state.bare, state.labels].join();
  const moved = was !== [state.x, state.travel, apart].join() || buttons !== pressed;
  if (moved || still < 3) renderer.shadowMap.needsUpdate = true;
  const dusty = puffs.life.some((l) => l > 0);
  still = moved || dusty || !before.equals(camera.matrixWorld) ? 0 : still + 1;
  pressed = buttons;
  before.copy(camera.matrixWorld);
  if (still > 6) return; // nothing to draw: leave the computer alone
  if (still === 6) {
    if (!fine) resize(LEVELS.at(-1)); // everything has stopped: one frame at full quality
    composer.render(dt);
    placeTags();
    return;
  }
  if (fine && level < LEVELS.length - 1) resize();
  if (++drawn % 30 === 8) judge(dt);
  else composer.render(dt);
  placeTags();
}
const gl = renderer.getContext();
/** Times one real frame, start to finish, and moves the quality down or up to suit. */
function judge(dt) {
  const pixel = new Uint8Array(4);
  gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel); // wait for earlier frames
  const start = performance.now();
  composer.render(dt);
  gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
  const cost = performance.now() - start;
  if (drawn < 30) return; // the first frames include one-off setting up
  if (cost > 30 && level > 0) {
    ceiling = --level;
    resize();
  } else if (cost < 15 && level < ceiling) {
    level++;
    resize();
  }
}
await Promise.all(Object.values(soilMap).map((t) => new Promise((ok) => {
  const wait = () => (t.image?.complete ? ok() : setTimeout(wait, 20));
  wait();
})));
renderer.setAnimationLoop(frame);
document.body.classList.add("ready");
globalThis.rover3d = { state, look, show, advance, draw: () => { orbit.update(); renderer.shadowMap.needsUpdate = true; composer.render(0); placeTags(); }, stop: () => renderer.setAnimationLoop(null), info: () => ({ level, ceiling, ...LEVELS[level], size: [renderer.domElement.width, renderer.domElement.height] }) };

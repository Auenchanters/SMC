// Checks the model, then writes rover-3d.html (one file, opens by double-click) and rover.glb
// (for Blender or Windows 3D Viewer). Run: node hardware/rover-mini/model/build.mjs
// With --check it writes nothing, and fails if the saved files are out of date.
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join, posix } from "node:path";
import { fileURLToPath } from "node:url";
import { gunzipSync, gzipSync } from "node:zlib";
import * as THREE from "../../../src/agrisim/viewer3d/vendor/three.module.js";
import { check } from "./check.mjs";
import { D } from "./model.mjs";
import { buildRover, COLOURS } from "./rover3d.mjs";

const checking = process.argv.includes("--check");
const here = dirname(fileURLToPath(import.meta.url));
const viewer = join(here, "../../../src/agrisim/viewer3d");
const rover = buildRover(THREE);
const report = check(THREE, rover);
if (report.problems.length) {
  console.error(`MODEL CHECK FAILED\n${report.problems.join("\n")}`);
  process.exit(1);
}
const { size, balance: b, anchors: a, lift: l } = report;
console.log(`model check passed: ${report.poses} poses, no clashes; ${size.x.toFixed(0)} x ${size.y.toFixed(0)} x ${size.z.toFixed(0)} mm (${report.swungWidth.toFixed(0)} mm wide at full axle swing), ${b.kg.toFixed(1)} kg`);
console.log(`push from weight ${b.weightPushN.toFixed(0)} N, anchors add ${a.needN.toFixed(0)} N in dry soil (${a.needKPa.toFixed(1)} kPa); tips sideways from ${b.sideTipDeg.toFixed(0)} to ${b.sideTipOnStopsDeg.toFixed(0)} degrees, lengthways at ${b.foreAftTipDeg.toFixed(0)}; probe cycle ${l.cycleS.toFixed(0)} s; lift torque ${l.torqueNm.toFixed(2)} Nm`);

// --- rover-3d.html
const modules = new Map();
function addModule(id, path) {
  if (modules.has(id)) return;
  modules.set(id, "");
  const folder = posix.dirname(id);
  const text = readFileSync(path, "utf8").replace(/(\bfrom\s*|\bimport\s*)(['"])([^'"]+)\2/g, (all, word, q, spec) => {
    if (spec === "three") addModule("three", join(viewer, "vendor/three.module.js"));
    else if (spec === "./three.core.js") {
      addModule("three-core", join(viewer, "vendor/three.core.js"));
      return `${word}${q}three-core${q}`;
    } else if (spec.startsWith("jsm/")) addModule(spec, join(viewer, "vendor", spec));
    else if (spec.startsWith(".")) {
      const next = posix.join(folder, spec);
      addModule(next, next.startsWith("app/") ? join(here, next.slice(4)) : join(viewer, "vendor", next));
      return `${word}${q}${next}${q}`;
    }
    return all;
  });
  modules.set(id, text);
}
addModule("app/viewer.mjs", join(here, "viewer.mjs"));

/** Reads a run-length coded .hdr photo and shrinks it to half floats. */
function readSky(path, width) {
  const buf = readFileSync(path);
  let at = 0;
  const line = () => {
    const end = buf.indexOf(10, at);
    const s = buf.toString("latin1", at, end);
    at = end + 1;
    return s;
  };
  while (line() !== "");
  const [, h, , w] = line().split(" ").map(Number);
  const full = new Float32Array(w * h * 3);
  const row = new Uint8Array(w * 4);
  for (let y = 0; y < h; y++) {
    at += 4;
    for (let c = 0; c < 4; c++) for (let x = 0; x < w; ) {
      let n = buf[at++];
      if (n > 128) row.fill(buf[at++], c * w + x, c * w + x + (n &= 127));
      else for (let i = 0; i < n; i++) row[c * w + x + i] = buf[at++];
      x += n;
    }
    for (let x = 0; x < w; x++) {
      const f = 2 ** (row[3 * w + x] - 136);
      for (let c = 0; c < 3; c++) full[(y * w + x) * 3 + c] = row[c * w + x] * f;
    }
  }
  const k = w / width, height = h / k;
  const out = new Uint16Array(width * height * 4);
  for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) {
    const sum = [0, 0, 0];
    for (let j = 0; j < k; j++) for (let i = 0; i < k; i++) for (let c = 0; c < 3; c++) sum[c] += full[((y * k + j) * w + x * k + i) * 3 + c];
    // The sun itself is a separate light, so its disc is capped here
    for (let c = 0; c < 3; c++) out[(y * width + x) * 4 + c] = THREE.DataUtils.toHalfFloat(Math.min(60, sum[c] / (k * k)));
    out[(y * width + x) * 4 + 3] = THREE.DataUtils.toHalfFloat(1);
  }
  return { size: [width, height], bytes: Buffer.from(out.buffer) };
}
const sky = readSky(join(viewer, "assets/sky/kloofendal_48d_partly_cloudy_puresky_2k.hdr"), 1024);
const photo = (name, file) => ({ kind: "image", name, type: "image/jpeg", bytes: readFileSync(join(viewer, "assets/soil", file)) });
const files = [
  ...[...modules].map(([name, text]) => ({ kind: "module", name, type: "text/javascript", bytes: Buffer.from(text) })),
  photo("soilColor", "farm_soil_color.jpg"),
  photo("soilNormal", "farm_soil_normal.jpg"),
  photo("soilArh", "farm_soil_arh.jpg"),
  { kind: "sky", name: "sky", type: "", bytes: sky.bytes },
];
const list = Buffer.from(JSON.stringify({ skySize: sky.size, files: files.map((f) => ({ kind: f.kind, name: f.name, type: f.type, size: f.bytes.length })) }));
const head = Buffer.alloc(4);
head.writeUInt32LE(list.length);
const contents = Buffer.concat([head, list, ...files.map((f) => f.bytes)]);
const pack = gzipSync(contents, { level: 9 });
pack[9] = 255; // same bytes on every system
const facts = [
  ["Size", `${size.x.toFixed(0)} x ${size.y.toFixed(0)} x ${size.z.toFixed(0)} mm`],
  ["Weight", `about ${b.kg.toFixed(1)} kg`],
  ["Fits rows with", `${D.gap} mm of clear gap`],
  ["Probe depth", `${D.probe.depth} mm`],
];
const page = readFileSync(join(here, "page.html"), "utf8")
  .replace("__FACTS__", facts.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join(""))
  .replace("__PACK__", () => pack.toString("base64"));
if (checking) {
  // Compare what is packed, not the packing: compression differs between systems
  const saved = readFileSync(join(here, "rover-3d.html"), "utf8");
  const packed = /(id="pack">)([^<]*)/;
  const same = gunzipSync(Buffer.from(saved.match(packed)[2], "base64")).equals(contents);
  if (!same || saved.replace(packed, "$1") !== page.replace(packed, "$1")) {
    console.error("rover-3d.html is out of date: run node hardware/rover-mini/model/build.mjs");
    process.exit(1);
  }
  console.log("rover-3d.html is up to date");
  process.exit(0);
}
writeFileSync(join(here, "rover-3d.html"), page);
console.log(`wrote rover-3d.html ${(page.length / 1e6).toFixed(1)} MB`);

// --- rover.glb: plain colours, metres, y up, parts keep their names
const gltf = { asset: { version: "2.0", generator: "rover-mini build.mjs" }, scene: 0, scenes: [{ nodes: [0] }], nodes: [], meshes: [], materials: [], accessors: [], bufferViews: [], buffers: [] };
const chunks = [];
let offset = 0;
const materialOf = {};
const linear = (hex) => new THREE.Color(hex).toArray().map((v) => +v.toFixed(5));
function accessor(array, ranged) {
  const bytes = Buffer.from(array.buffer, array.byteOffset, array.byteLength);
  gltf.bufferViews.push({ buffer: 0, byteOffset: offset, byteLength: bytes.length, target: 34962 });
  chunks.push(bytes);
  offset += bytes.length;
  const a = { bufferView: gltf.bufferViews.length - 1, componentType: 5126, count: array.length / 3, type: "VEC3" };
  if (ranged) {
    a.min = [Infinity, Infinity, Infinity];
    a.max = [-Infinity, -Infinity, -Infinity];
    array.forEach((v, i) => { a.min[i % 3] = Math.min(a.min[i % 3], v); a.max[i % 3] = Math.max(a.max[i % 3], v); });
  }
  gltf.accessors.push(a);
  return gltf.accessors.length - 1;
}
function node(o) {
  const n = { name: o.name || "rover" };
  const id = gltf.nodes.push(n) - 1;
  if (o.isMesh) {
    const m = o.material;
    materialOf[m.name] ??= gltf.materials.push({ name: m.name, doubleSided: true, pbrMetallicRoughness: { baseColorFactor: [...linear(COLOURS[m.name]), 1], metallicFactor: m.metalness, roughnessFactor: m.roughness } }) - 1;
    n.mesh = gltf.meshes.push({ name: o.name, primitives: [{ attributes: { POSITION: accessor(o.geometry.attributes.position.array, true), NORMAL: accessor(o.geometry.attributes.normal.array) }, material: materialOf[m.name] }] }) - 1;
  }
  n.translation = o.position.toArray();
  n.rotation = o.quaternion.toArray();
  n.scale = o.scale.toArray();
  if (o.children.length) n.children = o.children.map(node);
  return id;
}
rover.pose();
node(rover.root);
gltf.nodes[0].rotation = [-Math.SQRT1_2, 0, 0, Math.SQRT1_2];
gltf.nodes[0].scale = [0.001, 0.001, 0.001];
gltf.buffers.push({ byteLength: offset });
const pad = (buf, fill) => Buffer.concat([buf, Buffer.alloc((4 - (buf.length % 4)) % 4, fill)]);
const chunk = (buf, type) => {
  const h = Buffer.alloc(8);
  h.writeUInt32LE(buf.length, 0);
  h.writeUInt32LE(type, 4);
  return Buffer.concat([h, buf]);
};
const inside = Buffer.concat([chunk(pad(Buffer.from(JSON.stringify(gltf)), 0x20), 0x4e4f534a), chunk(pad(Buffer.concat(chunks), 0), 0x004e4942)]);
const top = Buffer.alloc(12);
top.writeUInt32LE(0x46546c67, 0);
top.writeUInt32LE(2, 4);
top.writeUInt32LE(inside.length + 12, 8);
writeFileSync(join(here, "rover.glb"), Buffer.concat([top, inside]));
console.log(`wrote rover.glb ${((inside.length + 12) / 1e6).toFixed(1)} MB, ${gltf.meshes.length} parts`);

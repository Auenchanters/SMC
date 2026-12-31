// The rover (AgriRover v3), built strictly from the hardware model's parts list (rover-model.mjs:
// mm, x forward, y left, z up). Upgraded with procedural PBR surface grain (brushed aluminum,
// powder-coated frame, anodized rail, deep-chevron agricultural tyres), live environmental
// weathering (desert dust vs wet mud on tyres & lower chassis, rain-slicked clearcoat sheen),
// slotted-yoke differential motion, and lateral side-sliding cleaning cartridge animation.
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { DIM, parts, rockerPose } from "../rover-model.mjs";
import { at, mulberry } from "./data.js";

const MM = 0.001;
const WHEEL_R = DIM.wheel.r * MM;
const HALF_BASE = (DIM.wheel.base / 2) * MM;
const HALF_TRACK = (DIM.wheel.track / 2) * MM;

/** Procedural brushed aluminum texture pair (albedo modulation + bump/roughness streaks). */
function brushedMaps() {
  const c = document.createElement("canvas");
  c.width = c.height = 256;
  const g = c.getContext("2d");
  const rand = mulberry(101);
  g.fillStyle = "#c8cfd6";
  g.fillRect(0, 0, 256, 256);
  for (let i = 0; i < 650; i++) {
    const y = rand() * 256;
    const v = Math.floor(172 + rand() * 68);
    g.strokeStyle = `rgba(${v},${v + 2},${v + 5},0.28)`;
    g.lineWidth = 0.6 + rand() * 1.4;
    g.beginPath();
    g.moveTo(0, y);
    g.lineTo(256, y + (rand() - 0.5) * 1.5);
    g.stroke();
  }
  const map = new THREE.CanvasTexture(c);
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  map.colorSpace = THREE.SRGBColorSpace;
  const bump = new THREE.CanvasTexture(c);
  bump.wrapS = bump.wrapT = THREE.RepeatWrapping;
  return { map, bump };
}

/** Procedural matte micro-pebble powder-coat bump/roughness map (eliminates plastic smooth look). */
function powderCoatBump() {
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const g = c.getContext("2d");
  const img = g.createImageData(128, 128);
  const rand = mulberry(303);
  for (let i = 0; i < img.data.length; i += 4) {
    const v = 112 + Math.floor(rand() * 34);
    img.data[i] = img.data[i + 1] = img.data[i + 2] = v;
    img.data[i + 3] = 255;
  }
  g.putImageData(img, 0, 0);
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(4, 4);
  return tex;
}

/** Deep agricultural chevron rubber tread maps (diffuse + high-contrast lug bump + mud groove mask). */
function tyreTextures() {
  const w = 512;
  const h = 128;
  const cCol = document.createElement("canvas");
  const cBump = document.createElement("canvas");
  cCol.width = cBump.width = w;
  cCol.height = cBump.height = h;
  const gc = cCol.getContext("2d");
  const gb = cBump.getContext("2d");
  const rand = mulberry(505);

  // Recessed tread valley (darker rubber with subtle grime)
  gc.fillStyle = "#181715";
  gc.fillRect(0, 0, w, h);
  gb.fillStyle = "#222222";
  gb.fillRect(0, 0, w, h);

  // Fine rubber vulcanized micro-grain
  for (let i = 0; i < 4000; i++) {
    const v = 20 + Math.floor(rand() * 18);
    gc.fillStyle = `rgb(${v},${v},${v})`;
    gc.fillRect(rand() * w, rand() * h, 2, 2);
  }

  // Deep staggered agricultural chevron lugs (tractor/field-rover grip profile)
  const lugs = 16;
  const step = w / lugs;
  for (let i = -1; i <= lugs; i++) {
    const x0 = i * step;
    for (const [ctx, fill] of [[gc, "#292a2c"], [gb, "#e8e8e8"]]) {
      ctx.fillStyle = fill;
      // Left chevron bar
      ctx.beginPath();
      ctx.moveTo(x0, 6);
      ctx.lineTo(x0 + step * 0.62, h * 0.47);
      ctx.lineTo(x0 + step * 0.94, h * 0.47);
      ctx.lineTo(x0 + step * 0.34, 6);
      ctx.closePath();
      ctx.fill();
      // Right staggered chevron bar
      const xr = x0 + step * 0.48;
      ctx.beginPath();
      ctx.moveTo(xr, h - 6);
      ctx.lineTo(xr + step * 0.62, h * 0.53);
      ctx.lineTo(xr + step * 0.94, h * 0.53);
      ctx.lineTo(xr + step * 0.34, h - 6);
      ctx.closePath();
      ctx.fill();
    }
  }
  // Subtle rubber tread-wear highlights on lug crowns
  gc.strokeStyle = "rgba(95, 92, 86, 0.25)";
  gc.lineWidth = 2;
  for (let i = 0; i < lugs; i++) {
    gc.beginPath();
    gc.moveTo(i * step + 4, 12);
    gc.lineTo(i * step + step * 0.66, h * 0.45);
    gc.stroke();
  }

  const map = new THREE.CanvasTexture(cCol);
  map.wrapS = THREE.RepeatWrapping;
  map.repeat.set(2, 1);
  map.colorSpace = THREE.SRGBColorSpace;
  const bump = new THREE.CanvasTexture(cBump);
  bump.wrapS = THREE.RepeatWrapping;
  bump.repeat.set(2, 1);
  return { map, bump };
}

/** Attach live rain wetness + lower-chassis soil dust weathering to a rover material. */
function attachWeathering(mat, envUniforms, { isTyre = false, baseClearcoat = 0.2, baseCoatRough = 0.35 } = {}) {
  mat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, envUniforms);
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec3 vRoverWorldPos;")
      .replace("#include <worldpos_vertex>", "#include <worldpos_vertex>\nvRoverWorldPos = (modelMatrix * vec4(transformed, 1.0)).xyz;");
    shader.fragmentShader = shader.fragmentShader
      .replace(
        "#include <common>",
        `#include <common>
        uniform float uRoverRainWet, uRoverSoilWet, uRoverDust, uRoverGroundY;
        varying vec3 vRoverWorldPos;`,
      )
      .replace(
        "#include <color_fragment>",
        `#include <color_fragment>
        {
          float hAbove = max(0.0, vRoverWorldPos.y - uRoverGroundY);
          // Warm ochre dust when soil is dry, dark mud splatter when soil is wet
          vec3 dirtCol = mix(vec3(0.48, 0.36, 0.24), vec3(0.14, 0.09, 0.06), uRoverSoilWet);
          ${
            isTyre
              ? `// Tyre tread valleys collect heavy desert dust or dark clinging mud
              float groove = clamp(1.0 - dot(diffuseColor.rgb, vec3(3.0)), 0.0, 1.0);
              float coatAmt = clamp((0.28 + 0.52 * groove) * (0.35 + 0.65 * uRoverDust), 0.0, 0.85);
              diffuseColor.rgb = mix(diffuseColor.rgb, dirtCol, coatAmt);`
              : `// Lower chassis & rocker beams pick up light field dust spray near the ground
              float lowDust = (1.0 - smoothstep(0.06, 0.32, hAbove)) * uRoverDust * 0.28;
              diffuseColor.rgb = mix(diffuseColor.rgb, dirtCol, lowDust);`
          }
          // Wet rain darkening on dusty/rubber surfaces
          diffuseColor.rgb *= 1.0 - uRoverRainWet * ${isTyre ? "0.28" : "0.10"};
        }`,
      )
      .replace(
        "#include <roughnessmap_fragment>",
        `#include <roughnessmap_fragment>
        roughnessFactor = clamp(roughnessFactor * mix(1.0, ${isTyre ? "0.45" : "0.62"}, max(uRoverRainWet, uRoverSoilWet * ${isTyre ? "0.7" : "0.0"})), 0.08, 0.98);`,
      );
    if (mat.isMeshPhysicalMaterial) {
      shader.fragmentShader = shader.fragmentShader.replace(
        "#include <lights_physical_fragment>",
        `#include <lights_physical_fragment>
        #ifdef USE_CLEARCOAT
          material.clearcoat = clamp(mix(${baseClearcoat.toFixed(2)}, 0.94, uRoverRainWet), 0.0, 1.0);
          material.clearcoatRoughness = clamp(mix(${baseCoatRough.toFixed(2)}, 0.08, uRoverRainWet), 0.05, 0.6);
        #endif`,
      );
    }
  };
  return mat;
}

const v3 = (x, y, z) => new THREE.Vector3(x * MM, z * MM, -y * MM);

export function buildRover(view) {
  const brushed = brushedMaps();
  const pebble = powderCoatBump();
  const tyreTex = tyreTextures();
  const aniso = view.renderer.capabilities.getMaxAnisotropy();
  for (const t of [brushed.map, brushed.bump, pebble, tyreTex.map, tyreTex.bump]) t.anisotropy = aniso;

  const envUniforms = {
    uRoverRainWet: { value: 0 },
    uRoverSoilWet: { value: 0.3 },
    uRoverDust: { value: 0.35 },
    uRoverGroundY: { value: 0 },
  };

  const coat = (color, metalness, roughness, clearcoat, clearcoatRoughness, extra = {}) =>
    attachWeathering(
      new THREE.MeshPhysicalMaterial({ color, metalness, roughness, clearcoat, clearcoatRoughness, bumpMap: pebble, bumpScale: 0.0007, ...extra }),
      envUniforms,
      { baseClearcoat: clearcoat, baseCoatRough: clearcoatRoughness },
    );

  const metal = (color, metalness, roughness, extra = {}) =>
    attachWeathering(
      new THREE.MeshPhysicalMaterial({ color, metalness, roughness, clearcoat: 0.1, clearcoatRoughness: 0.4, ...extra }),
      envUniforms,
      { baseClearcoat: 0.08, baseCoatRough: 0.38 },
    );

  const M = {
    body: coat(0x282d33, 0.32, 0.56, 0.25, 0.42),
    dark: coat(0x1c1f23, 0.36, 0.58, 0.15, 0.48),
    alu: metal(0xc8cfd6, 0.88, 0.30, { map: brushed.map, bumpMap: brushed.bump, bumpScale: 0.0009 }),
    blue: coat(0x27589c, 0.62, 0.32, 0.32, 0.25, { bumpMap: brushed.bump, bumpScale: 0.0006 }),
    teal: coat(0x2d7f9b, 0.22, 0.44, 0.34, 0.30),
    chrome: metal(0xe4e8ec, 0.98, 0.16),
    brass: metal(0xb89254, 0.96, 0.32),
    orange: coat(0xdc721e, 0.14, 0.44, 0.38, 0.28),
    white: coat(0xe8e4dc, 0.04, 0.44, 0.48, 0.30),
    yellow: coat(0xebb928, 0.1, 0.48, 0.3, 0.32),
    red: coat(0xcc261c, 0.1, 0.36, 0.45, 0.24),
    black: coat(0x17181a, 0.18, 0.62, 0.1, 0.5),
    rim: metal(0xa4abb2, 0.84, 0.34, { map: brushed.map, side: THREE.DoubleSide }),
  };

  const tyreMat = attachWeathering(
    new THREE.MeshPhysicalMaterial({
      map: tyreTex.map,
      bumpMap: tyreTex.bump,
      bumpScale: 0.0075,
      roughness: 0.92,
      metalness: 0.02,
      clearcoat: 0.05,
      clearcoatRoughness: 0.45,
    }),
    envUniforms,
    { isTyre: true, baseClearcoat: 0.04, baseCoatRough: 0.42 },
  );

  function partMaterial(name) {
    if (/e-stop/.test(name)) return M.red;
    if (/stepper|lidar IP65|probe head/.test(name)) return M.black;
    if (/pivot|differential bar|extension|needle/.test(name)) return M.chrome;
    if (/ballscrew tower|carriage|rear battery/.test(name)) return M.blue;
    if (/wet tank/.test(name)) return M.teal;
    if (/rocker beam|axle bracket|diff yoke|diff pivot|rail|sled|hanger|scan beam|scan strut|mast|canopy post|bumper|air reservoir/.test(name)) return M.alu;
    if (/cleaning cartridge/.test(name)) return M.orange;
    if (/solar shade canopy|gnss antenna/.test(name)) return M.white;
    if (/compute box|dry FOC/.test(name)) return M.dark;
    return M.body;
  }

  function partMesh(p) {
    let mesh;
    if (p.kind === "box") {
      const [x0, y0, z0] = p.a;
      const [x1, y1, z1] = p.b;
      const size = [(x1 - x0) * MM, (z1 - z0) * MM, (y1 - y0) * MM];
      const radius = Math.min(0.004, Math.min(...size) * 0.22);
      mesh = new THREE.Mesh(new RoundedBoxGeometry(...size, 2, radius), partMaterial(p.name));
      mesh.position.copy(v3((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2));
    } else {
      const geo = new THREE.CylinderGeometry(p.r * MM, p.r * MM, p.len * MM, p.r > 10 ? 32 : 12);
      if (p.axis === "y") geo.rotateX(Math.PI / 2);
      if (p.axis === "x") geo.rotateZ(Math.PI / 2);
      mesh = new THREE.Mesh(geo, partMaterial(p.name));
      mesh.position.copy(v3(...p.c));
    }
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    return mesh;
  }

  function wheelAssembly(p) {
    const spin = new THREE.Group();
    const r = p.r * MM;
    const w = p.len * MM;
    const hr = DIM.hub.r * MM;
    const hw = DIM.hub.w * MM;
    const tyre = new THREE.Mesh(new THREE.CylinderGeometry(r, r, w, 44, 1, true), tyreMat);
    const side = new THREE.Mesh(new THREE.RingGeometry(hr, r, 44), M.black);
    const hub = new THREE.Mesh(new THREE.CylinderGeometry(hr, hr, hw, 32), M.rim);
    const cap = new THREE.Mesh(new THREE.CylinderGeometry(hr * 0.3, hr * 0.3, hw * 1.08, 16), M.dark);
    for (const m of [tyre, hub, cap]) m.rotation.x = Math.PI / 2;
    for (const s of [1, -1]) {
      const face = side.clone();
      face.position.z = (s * w) / 2;
      if (s < 0) face.rotation.y = Math.PI;
      spin.add(face);
      for (let k = 0; k < 5; k++) {
        const a = (k * 2 * Math.PI) / 5;
        const bolt = new THREE.Mesh(new THREE.CylinderGeometry(hr * 0.09, hr * 0.09, hw * 0.06, 8), M.dark);
        bolt.rotation.x = Math.PI / 2;
        bolt.position.set(Math.cos(a) * hr * 0.65, Math.sin(a) * hr * 0.65, (s * hw) / 2);
        spin.add(bolt);
      }
    }
    spin.add(tyre, hub, cap);
    for (const m of spin.children) {
      m.castShadow = true;
      m.receiveShadow = true;
    }
    spin.position.copy(v3(...p.c));
    spin.userData.left = p.c[1] > 0;
    return spin;
  }

  const BEAM = /^(wheel|axle bracket|rocker beam|diff yoke)\b/;
  const DIFF = /^differential bar$/;
  const MOVING = /^(carriage|extension rod|probe head|needle)\b/;
  const CARTRIDGE = /^cleaning cartridge$/;

  const root = new THREE.Group();
  const probe = new THREE.Group();
  const cartridge = new THREE.Group();
  const diff = new THREE.Group();
  const beams = { left: new THREE.Group(), right: new THREE.Group() };
  const wheels = [];
  diff.position.copy(v3(DIM.diff.x, 0, DIM.diff.z));
  for (const [side, sy] of [["left", 1], ["right", -1]]) beams[side].position.copy(v3(0, sy * DIM.beam.y, DIM.pivot.z));
  const into = (group, mesh) => {
    mesh.position.sub(group.position);
    group.add(mesh);
  };
  for (const p of parts(0)) {
    const at3 = p.kind === "box" ? p.a : p.c;
    if (BEAM.test(p.name)) {
      const beam = p.group === "left" || at3[1] > 0 ? beams.left : beams.right;
      if (p.name.startsWith("wheel")) {
        const w = wheelAssembly(p);
        wheels.push(w);
        into(beam, w);
      } else into(beam, partMesh(p));
    } else if (DIFF.test(p.name)) into(diff, partMesh(p));
    else if (CARTRIDGE.test(p.name)) cartridge.add(partMesh(p));
    else (MOVING.test(p.name) ? probe : root).add(partMesh(p));
  }
  root.add(probe, cartridge, diff, beams.left, beams.right);
  view.scene.add(root);

  return poseAssembly({ root, beams, diff, wheels, probe, cartridge, envUniforms });
}

// V3 and V5 share the ground plane, pivot, wheel centres and parked probe geometry.
export function poseAssembly({ root, beams, diff, wheels, probe, cartridge, envUniforms, middle }) {
  const lift = new THREE.Vector3();
  return {
    root,
    /** Place the rover on the ground and update live tire/chassis dust, weathering & cartridge slide. */
    pose(here, travel, ground, { vwc = 0.22, rainWet = 0, cartridgeOpen = 0 } = {}) {
      const c = Math.cos(here.th);
      const s = Math.sin(here.th);
      // Slight tire sinkage into soft wet soil matches the GPU rut displacement!
      const sinkMm = (6 + 13 * THREE.MathUtils.clamp((vwc - 0.12) / 0.28, 0, 1));
      const tyre = (u, v) => {
        let h = -Infinity;
        for (const du of [-0.04, 0, 0.04]) h = Math.max(h, ground(here.x + c * (u + du) - s * v, here.y + s * (u + du) + c * v));
        return h / MM - sinkMm;
      };
      const r = rockerPose({ fl: tyre(HALF_BASE, HALF_TRACK), fr: tyre(HALF_BASE, -HALF_TRACK), rl: tyre(-HALF_BASE, HALF_TRACK), rr: tyre(-HALF_BASE, -HALF_TRACK) });
      root.rotation.set(r.roll, here.th, r.pitch, "YZX");
      lift.set(0, DIM.pivot.z * MM, 0).applyEuler(root.rotation);
      root.position.copy(at(here.x, here.y, (r.z + DIM.pivot.z) * MM)).sub(lift);
      beams.left.rotation.z = r.left.rel;
      beams.right.rotation.z = r.right.rel;
      diff.rotation.x = Math.atan2(DIM.diff.x * Math.sin(r.left.rel), DIM.diff.yBar);
      for (const w of wheels) w.rotation.z = -(w.userData.left ? here.rollL : here.rollR) / WHEEL_R;
      probe.position.y = -travel * MM;
      if (middle) middle.position.y = probe.position.y / 2;
      // Lateral rod-only cartridge slides +Y in rover coords (-Z in Three.js) clear of the probe head.
      cartridge.position.z = -cartridgeOpen * DIM.cartridge.slideStrokeMm * MM;

      if (!envUniforms) return;
      envUniforms.uRoverRainWet.value = rainWet;
      envUniforms.uRoverSoilWet.value = THREE.MathUtils.clamp((vwc - 0.15) / 0.24 + rainWet * 0.45, 0, 1);
      envUniforms.uRoverDust.value = THREE.MathUtils.clamp(0.25 + here.dist / 80, 0.25, 1.0);
      envUniforms.uRoverGroundY.value = r.z * MM;
    },
  };
}

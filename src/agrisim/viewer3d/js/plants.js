// Botanical tomato plants (Solanum lycopersicum): branching fuzzy stems, arched compound
// serrated leaves with veined normals, backlit subsurface scattering, trichome sheen, dynamic
// rain wetness, GPU wind sway with synchronized swaying shadows, sculpted ribbed tomatoes with
// 5-point green calyxes on trusses, yellow star tomato blossoms, and bark-textured stakes.
// Every plant stays strictly inside the canopy radius the simulator uses for plant contact.
import * as THREE from "three";
import { at as atField } from "./data.js";
import { WIND_GLSL } from "./wind.js";

function mergeGeometries(list) {
  const pos = [];
  const norm = [];
  const uv = [];
  const hasUv = list.every((g) => g.attributes.uv);
  for (const src of list) {
    const g = src.index ? src.toNonIndexed() : src;
    if (!g.attributes.normal) g.computeVertexNormals();
    pos.push(...g.attributes.position.array);
    norm.push(...g.attributes.normal.array);
    if (hasUv) uv.push(...g.attributes.uv.array);
  }
  const out = new THREE.BufferGeometry();
  out.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  out.setAttribute("normal", new THREE.Float32BufferAttribute(norm, 3));
  if (hasUv) out.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  return out;
}

/** Arched, V-cupped 3D multi-segment compound tomato frond mapped to tomato_leaf_albedo.png.
 *  Origin (0,0,0) is the petiole attachment at the stem; frond extends along +X to length 1. */
function compoundFrondGeometry(arch = 0.30, cup = 0.08) {
  const segX = 6;
  const segZ = 4;
  const W = 1.06;
  const pos = [];
  const uvs = [];
  const flex = [];
  const idx = [];
  for (let ix = 0; ix <= segX; ix++) {
    const v = ix / segX; // 0 = petiole base, 1 = terminal leaflet tip
    // Natural arching petiole rise followed by graceful gravity droop toward the tip
    const baseY = Math.sin(v * Math.PI * 0.85) * 0.095 - arch * v * v;
    for (let iz = 0; iz <= segZ; iz++) {
      const u = iz / segZ; // 0..1 across width
      const s = u - 0.5; // -0.5..0.5
      // Slight V-fold along central rachis + gentle outer leaflet roll-down
      const z = s * W;
      const y = baseY + Math.abs(s) * cup - s * s * 0.14 * (0.4 + 0.6 * v) + Math.sin(v * 9.0 + s * 4.0) * 0.014;
      const x = v * (1.0 - Math.abs(s) * 0.08);
      pos.push(x, y, z);
      uvs.push(u, v);
      // Flex weight: 0 at stem attachment, smoothly rising to 1 at outer leaf tips & margins
      flex.push(Math.min(1, v * 0.85 + Math.abs(s) * 0.45));
    }
  }
  const stride = segZ + 1;
  for (let ix = 0; ix < segX; ix++) {
    for (let iz = 0; iz < segZ; iz++) {
      const a = ix * stride + iz;
      const b = a + 1;
      const c = a + stride;
      const d = c + 1;
      idx.push(a, c, b, b, c, d);
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  geo.setAttribute("uv", new THREE.Float32BufferAttribute(uvs, 2));
  geo.setAttribute("aFlex", new THREE.Float32BufferAttribute(flex, 1));
  geo.setIndex(idx);
  geo.computeVertexNormals();
  return geo;
}

/** Branching crooked tomato main stem + 3 lateral side shoots (unit height). */
function branchingStemGeometry() {
  const pieces = [];
  const main = new THREE.CylinderGeometry(0.006, 0.014, 1.0, 7, 6).translate(0, 0.5, 0);
  const p = main.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const y = p.getY(i);
    p.setX(i, p.getX(i) + Math.sin(y * 5.2) * 0.018);
    p.setZ(i, p.getZ(i) + Math.cos(y * 4.1) * 0.015);
  }
  main.computeVertexNormals();
  pieces.push(main);
  // 3 short woody-green side shoots branching outward from the main stem
  const shoots = [
    [0.24, 0.5, 0.52, 0.22],
    [0.48, 2.6, 0.56, 0.20],
    [0.68, 4.7, 0.48, 0.16],
  ];
  for (const [h, yaw, tilt, len] of shoots) {
    const branch = new THREE.CylinderGeometry(0.0035, 0.0065, len, 5, 2).translate(0, len * 0.5, 0);
    branch.rotateZ(-tilt);
    branch.rotateY(yaw);
    branch.translate(0, h, 0);
    pieces.push(branch);
  }
  return mergeGeometries(pieces);
}

/** Sculpted ribbed oblate tomato fruit geometry (unit radius, indented stem shoulder & slight lobes). */
export function tomatoFruitGeometry(detail = 16) {
  const geo = new THREE.SphereGeometry(1, detail, Math.max(10, Math.round(detail * 0.72)));
  const p = geo.attributes.position;
  for (let i = 0; i < p.count; i++) {
    let x = p.getX(i);
    let y = p.getY(i);
    let z = p.getZ(i);
    const phi = Math.atan2(z, x);
    const rHor = Math.hypot(x, z);
    // Natural oblate tomato profile with gentle 5-lobe organic ribbing
    const rib = 1.0 + 0.048 * Math.cos(phi * 5.0 + 0.3) * rHor * rHor + 0.022 * Math.sin(phi * 3.0);
    x *= rib;
    z *= rib;
    y *= 0.84;
    // Depressed stem cavity at top pole + slight blossom dimple at bottom
    if (y > 0.45) {
      const top = (y - 0.45) / 0.39;
      y -= Math.exp(-rHor * rHor * 7.5) * 0.22 * top;
    } else if (y < -0.55) {
      y += Math.exp(-rHor * rHor * 9.0) * 0.06;
    }
    p.setXYZ(i, x, y, z);
  }
  geo.computeVertexNormals();
  return geo;
}

/** 5-pointed star green tomato calyx (sepals) + short curved pedicel stalk sitting on top of each fruit. */
function calyxGeometry() {
  const pieces = [];
  const stalk = new THREE.CylinderGeometry(0.06, 0.09, 0.48, 5).translate(0, 0.92, 0);
  pieces.push(stalk);
  for (let k = 0; k < 5; k++) {
    const ang = (k * Math.PI * 2) / 5 + 0.2;
    const sep = new THREE.ConeGeometry(0.11, 0.62, 4);
    sep.scale(1.0, 1.0, 0.35);
    sep.translate(0, 0.31, 0);
    sep.rotateZ(-1.26); // arch outward hugging the tomato shoulder
    sep.rotateY(ang);
    sep.translate(0, 0.74, 0);
    pieces.push(sep);
  }
  return mergeGeometries(pieces);
}

/** Delicate 5-petaled reflexed yellow tomato flower cluster. */
function flowerGeometry() {
  const pieces = [];
  for (let k = 0; k < 5; k++) {
    const ang = (k * Math.PI * 2) / 5;
    const petal = new THREE.ConeGeometry(0.0045, 0.015, 3);
    petal.scale(1.0, 1.0, 0.28);
    petal.translate(0, 0.0075, 0);
    petal.rotateZ(-1.18);
    petal.rotateY(ang);
    pieces.push(petal);
  }
  const cone = new THREE.ConeGeometry(0.0026, 0.009, 5).translate(0, -0.004, 0).rotateX(Math.PI);
  pieces.push(cone);
  return mergeGeometries(pieces);
}

/** Apply hierarchical GPU wind sway + backlit SSS + rain clearcoat wetness to tomato leaves. */
function createLeafMaterials(renderer, wind) {
  const load = new THREE.TextureLoader();
  const aniso = renderer.capabilities.getMaxAnisotropy();
  const albedo = load.load("assets/foliage/tomato_leaf_albedo.png");
  albedo.colorSpace = THREE.SRGBColorSpace;
  albedo.anisotropy = aniso;
  const normal = load.load("assets/foliage/tomato_leaf_normal.jpg");
  normal.anisotropy = aniso;
  const rtt = load.load("assets/foliage/tomato_leaf_rtt.jpg");
  rtt.anisotropy = aniso;

  const windVertexPatch = (shader) => {
    Object.assign(shader.uniforms, wind.uniforms);
    shader.vertexShader = shader.vertexShader
      .replace(
        "#include <common>",
        `#include <common>
        attribute float aFlex;
        ${WIND_GLSL}`,
      )
      .replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>
        #ifdef USE_INSTANCING
          vec3 instOrigin = vec3(instanceMatrix[3].x, instanceMatrix[3].y, instanceMatrix[3].z);
          float phase = instOrigin.x * 1.7 + instOrigin.z * 2.3 + instOrigin.y * 4.1;
          vec2 g = windGust(instOrigin.xz, phase);
          // Hierarchical bending: whole-canopy push + high-frequency leaflet tip flutter
          float hWeight = clamp(instOrigin.y * 0.95, 0.08, 1.15);
          float flex = 0.22 + 0.78 * aFlex * aFlex;
          vec3 worldOffset = vec3(g.x, -length(g) * 0.28, g.y) * hWeight * flex * 0.075;
          float flutter = sin(uWindTime * (5.2 + uWindStrength * 2.8) + phase * 3.1 + position.x * 7.0) * 0.011 * aFlex * uWindStrength;
          worldOffset.y += flutter;
          // Transform world displacement into instance local space
          mat3 invInst = transpose(mat3(instanceMatrix));
          float invScale2 = 1.0 / max(dot(instanceMatrix[0].xyz, instanceMatrix[0].xyz), 0.001);
          transformed += (invInst * worldOffset) * invScale2;
        #endif`,
      );
  };

  const material = new THREE.MeshPhysicalMaterial({
    map: albedo,
    normalMap: normal,
    normalScale: new THREE.Vector2(1.25, 1.25),
    side: THREE.DoubleSide,
    alphaTest: 0.48,
    alphaToCoverage: false,
    roughness: 0.68,
    metalness: 0.0,
    // Subtle velvety glandular trichome sheen without washing out sunlit chlorophyll
    sheen: 0.14,
    sheenRoughness: 0.78,
    sheenColor: new THREE.Color(0x7aa04c),
    clearcoat: 1.0,
    clearcoatRoughness: 0.16,
  });

  material.onBeforeCompile = (shader) => {
    windVertexPatch(shader);
    shader.uniforms.uLeafRtt = { value: rtt };
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec2 vLeafUv;")
      .replace("#include <uv_vertex>", "#include <uv_vertex>\nvLeafUv = uv;");
    shader.fragmentShader = shader.fragmentShader
      .replace(
        "#include <common>",
        `#include <common>
        uniform sampler2D uLeafRtt;
        uniform float uSurfaceWetness;
        varying vec2 vLeafUv;`,
      )
      .replace(
        "#include <roughnessmap_fragment>",
        `vec3 leafRtt = texture2D(uLeafRtt, vLeafUv).rgb;
        float roughnessFactor = clamp(leafRtt.r * mix(1.0, 0.42, uSurfaceWetness), 0.14, 0.96);`,
      )
      .replace(
        "#include <lights_physical_fragment>",
        `#include <lights_physical_fragment>
        #ifdef USE_CLEARCOAT
          // Dry tomato leaves have subtle waxy cuticle; rain creates a glistening water sheen
          material.clearcoat = mix(0.05, 0.76, uSurfaceWetness);
          material.clearcoatRoughness = mix(0.42, 0.08, uSurfaceWetness);
          material.clearcoatF0 = vec3(0.025);
        #endif`,
      )
      .replace(
        "#include <lights_fragment_end>",
        `#include <lights_fragment_end>
        // Barré-Brisebois backlit subsurface scattering (thin interveinal tissue glows warm yellow-green)
        #if NUM_DIR_LIGHTS > 0
        {
          vec3 lDir = normalize(directionalLights[0].direction);
          vec3 lCol = directionalLights[0].color;
          vec3 vDir = normalize(vViewPosition);
          vec3 nDist = normalize(lDir + normal * 0.42);
          float backLit = pow(saturate(dot(vDir, -nDist)), 2.6);
          float wrap = saturate(dot(normal, lDir) * 0.5 + 0.5);
          float trans = leafRtt.g;
          vec3 sssCol = diffuseColor.rgb * vec3(1.15, 1.55, 0.35);
          reflectedLight.directDiffuse += lCol * sssCol * trans * (backLit * 0.48 + wrap * 0.08) * (1.0 - 0.3 * uSurfaceWetness);
        }
        #endif`,
      )
      .replace(
        "#include <aomap_fragment>",
        `reflectedLight.indirectDiffuse *= mix(1.0, leafRtt.b, 0.75);
        reflectedLight.directDiffuse *= mix(1.0, leafRtt.b, 0.32);`,
      );
  };

  // Synchronized alpha-tested wind-swaying depth material for serrated dappled shadows!
  const depthMaterial = new THREE.MeshDepthMaterial({
    depthPacking: THREE.RGBADepthPacking,
    map: albedo,
    alphaTest: 0.48,
    side: THREE.DoubleSide,
  });
  depthMaterial.onBeforeCompile = windVertexPatch;

  return { material, depthMaterial };
}

/** Realistic waxy ribbed tomato skin with stem-shoulder gradient, rain sheen & backlit crimson SSS. */
function createFruitMaterial(wind) {
  const mat = new THREE.MeshPhysicalMaterial({
    roughness: 0.28,
    metalness: 0.0,
    clearcoat: 0.82,
    clearcoatRoughness: 0.14,
    sheen: 0.1,
    sheenColor: new THREE.Color(0xffb89a),
  });
  mat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, wind.uniforms);
    shader.vertexShader = shader.vertexShader
      .replace(
        "#include <common>",
        `#include <common>
        varying float vFruitY;
        varying vec3 vFruitLocal;
        ${WIND_GLSL}`,
      )
      .replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>
        vFruitY = position.y;
        vFruitLocal = position;
        #ifdef USE_INSTANCING
          vec3 fOrg = vec3(instanceMatrix[3].x, instanceMatrix[3].y, instanceMatrix[3].z);
          vec2 fg = windGust(fOrg.xz, fOrg.x * 1.7 + fOrg.z * 2.3);
          float fw = clamp(fOrg.y * 0.85, 0.05, 0.9) * 0.045;
          mat3 fInv = transpose(mat3(instanceMatrix));
          float fS2 = 1.0 / max(dot(instanceMatrix[0].xyz, instanceMatrix[0].xyz), 0.0001);
          transformed += (fInv * vec3(fg.x * fw, 0.0, fg.y * fw)) * fS2;
        #endif`,
      );
    shader.fragmentShader = shader.fragmentShader
      .replace(
        "#include <common>",
        `#include <common>
        uniform float uSurfaceWetness;
        varying float vFruitY;
        varying vec3 vFruitLocal;`,
      )
      .replace(
        "#include <color_fragment>",
        `#include <color_fragment>
        // Subtle natural stem-shoulder tint (slightly greener/amber near calyx, deeper rich red below)
        float shoulder = smoothstep(0.18, 0.72, vFruitY);
        vec3 shoulderTint = mix(diffuseColor.rgb, vec3(0.36, 0.44, 0.12), 0.36);
        diffuseColor.rgb = mix(diffuseColor.rgb, shoulderTint, shoulder * 0.65);
        // Subtle radial speckle variation in tomato skin
        float sp = fract(sin(dot(floor(vFruitLocal * 28.0), vec3(12.9898, 78.233, 37.719))) * 43758.5453);
        diffuseColor.rgb *= 0.94 + 0.10 * sp;`,
      )
      .replace(
        "#include <lights_physical_fragment>",
        `#include <lights_physical_fragment>
        #ifdef USE_CLEARCOAT
          material.clearcoat = mix(0.75, 0.98, uSurfaceWetness);
          material.clearcoatRoughness = mix(0.16, 0.05, uSurfaceWetness);
        #endif`,
      )
      .replace(
        "#include <lights_fragment_end>",
        `#include <lights_fragment_end>
        // Warm juicy subsurface glow through tomato skin when sun hits from behind
        #if NUM_DIR_LIGHTS > 0
        {
          vec3 lDir = normalize(directionalLights[0].direction);
          vec3 vDir = normalize(vViewPosition);
          float sss = pow(saturate(dot(vDir, -normalize(lDir + normal * 0.55))), 2.2);
          reflectedLight.directDiffuse += directionalLights[0].color * diffuseColor.rgb * vec3(1.25, 0.45, 0.2) * sss * 0.28;
        }
        #endif`,
      );
  };
  return mat;
}

/** Apply gentle wind sway to stems, calyxes, and blossoms so everything moves as one plant. */
function attachPlantWind(mat, wind, amp = 0.048) {
  mat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, wind.uniforms);
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", `#include <common>\n${WIND_GLSL}`)
      .replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>
        #ifdef USE_INSTANCING
          vec3 pOrg = vec3(instanceMatrix[3].x, instanceMatrix[3].y, instanceMatrix[3].z);
          vec2 pg = windGust(pOrg.xz, pOrg.x * 1.7 + pOrg.z * 2.3);
          float h = clamp((instanceMatrix * vec4(position, 1.0)).y - pOrg.y, 0.0, 1.2);
          float w = (h > 0.01 ? h * h : clamp(pOrg.y * 0.85, 0.05, 0.9)) * ${amp.toFixed(4)};
          mat3 pInv = transpose(mat3(instanceMatrix));
          float pS2 = 1.0 / max(dot(instanceMatrix[0].xyz, instanceMatrix[0].xyz), 0.0001);
          transformed += (pInv * vec3(pg.x * w, 0.0, pg.y * w)) * pS2;
        #endif`,
      );
  };
  return mat;
}

export function buildPlants(view, D, wind, { low = false } = {}) {
  const { S, rand } = D;
  const stems = S.stems;
  const FRONDS = low ? 15 : 28;

  const { material: leafMat, depthMaterial: leafDepthMat } = createLeafMaterials(view.renderer, wind);
  const leaves = new THREE.InstancedMesh(compoundFrondGeometry(), leafMat, stems.length * FRONDS);
  leaves.customDepthMaterial = leafDepthMat;
  view.skipGtao?.(leaves);

  const stemMat = attachPlantWind(
    new THREE.MeshPhysicalMaterial({
      color: 0x4b6333,
      roughness: 0.82,
      sheen: 0.42,
      sheenRoughness: 0.78,
      sheenColor: new THREE.Color(0xc8d8a8),
    }),
    wind,
    0.052,
  );
  const stemMesh = new THREE.InstancedMesh(branchingStemGeometry(), stemMat, stems.length);

  // Stakes: real Poly Haven bark-textured wooden poles, uneven heights & natural lean.
  const load = new THREE.TextureLoader();
  const barkCol = load.load("assets/wood/bark_brown_02_color.jpg");
  barkCol.colorSpace = THREE.SRGBColorSpace;
  barkCol.wrapS = barkCol.wrapT = THREE.RepeatWrapping;
  barkCol.repeat.set(1, 4);
  const barkNor = load.load("assets/wood/bark_brown_02_normal.jpg");
  barkNor.wrapS = barkNor.wrapT = THREE.RepeatWrapping;
  barkNor.repeat.set(1, 4);
  const stakeGeo = new THREE.CylinderGeometry(0.009, 0.0135, 1, 7, 5).translate(0, 0.5, 0);
  {
    const p = stakeGeo.attributes.position;
    for (let i = 0; i < p.count; i++) {
      p.setX(i, p.getX(i) + Math.sin(p.getY(i) * 5.3) * 0.011);
      p.setZ(i, p.getZ(i) + Math.cos(p.getY(i) * 4.1) * 0.007);
    }
    stakeGeo.computeVertexNormals();
  }
  const stakeMat = new THREE.MeshStandardMaterial({
    map: barkCol,
    normalMap: barkNor,
    normalScale: new THREE.Vector2(1.2, 1.2),
    roughness: 0.92,
  });
  const stakes = new THREE.InstancedMesh(stakeGeo, stakeMat, stems.length);
  const woods = [0xd8c2a4, 0xc9b08e, 0xe0cfa8, 0xb8a082, 0xc4b898].map((c) => new THREE.Color(c));

  const fruitCounts = stems.map(() => 3 + Math.floor(rand() * 4));
  const totalFruits = fruitCounts.reduce((a, b) => a + b, 0);
  const fruits = new THREE.InstancedMesh(tomatoFruitGeometry(low ? 12 : 18), createFruitMaterial(wind), totalFruits);
  const calyxMat = attachPlantWind(new THREE.MeshStandardMaterial({ color: 0x385822, roughness: 0.72 }), wind, 0.045);
  const calyxes = new THREE.InstancedMesh(calyxGeometry(), calyxMat, totalFruits);

  const flowerCounts = stems.map(() => (low ? 1 : 2 + Math.floor(rand() * 3)));
  const totalFlowers = flowerCounts.reduce((a, b) => a + b, 0);
  const flowerMat = attachPlantWind(
    new THREE.MeshStandardMaterial({ color: 0xf4ca2a, roughness: 0.55, emissive: 0x261d03, emissiveIntensity: 0.25 }),
    wind,
    0.06,
  );
  const flowers = new THREE.InstancedMesh(flowerGeometry(), flowerMat, totalFlowers);

  const tops = new Map();
  const o = new THREE.Object3D();
  const colour = new THREE.Color();
  // Rich natural botanical chlorophyll multipliers over the veined leaf atlas
  const healthyTints = [0xa8c690, 0x9abc82, 0xb8d29c, 0x90b278, 0xb0ca92].map((c) => new THREE.Color(c));
  const dryStressTint = new THREE.Color(0xa89e5a);
  const ripeness = [
    0xbe1f16, // deep vine-ripe crimson
    0xd02e19, // bright scarlet
    0xde561a, // breaker orange-red
    0xc47b20, // amber-turning
    0x6a8f28, // mature green
  ].map((c) => new THREE.Color(c));

  const GOLDEN = 2.3999632; // 137.5° golden phyllotaxis spiral
  let li = 0;
  let fi = 0;
  let bli = 0;
  let nStakes = 0;

  stems.forEach(([x, y], k) => {
    const r = S.canopy[k];
    const vwc0 = D.moistureAt(x, y, 0);
    // Subtle agronomic feedback: plants in parched dry patches look slightly drier & droopier
    const dryStress = THREE.MathUtils.clamp((D.DRY - vwc0) / 0.09, 0, 1);
    const h = (0.78 + rand() * 0.28) * (1 - dryStress * 0.08);
    const g0 = D.ground(x, y);
    const at = (px, py, ph = 0) => atField(px, py, g0 + ph);

    o.position.copy(at(x, y));
    o.rotation.set((rand() - 0.5) * 0.09, rand() * Math.PI * 2, (rand() - 0.5) * 0.09);
    o.scale.set(1, h, 1);
    o.updateMatrix();
    stemMesh.setMatrixAt(k, o.matrix);

    if (rand() < 0.58) {
      const sh = 1.04 + rand() * 0.56;
      const sx = x + 0.042;
      const sy = y + (rand() - 0.5) * 0.055;
      o.position.copy(at(sx, sy, -0.05));
      o.rotation.set((rand() - 0.5) * 0.12, rand() * 6.3, (rand() - 0.5) * 0.12);
      const thick = 0.85 + rand() * 0.5;
      o.scale.set(thick, sh, thick);
      o.updateMatrix();
      stakes.setMatrixAt(nStakes, o.matrix);
      stakes.setColorAt(nStakes++, woods[Math.floor(rand() * woods.length)]);
      const row = Math.round(y * 100);
      if (!tops.has(row)) tops.set(row, []);
      tops.get(row).push([sx, sy, g0]);
    }

    // Layered golden-angle compound fronds filling both core and outer canopy with zero blobs!
    const az0 = rand() * Math.PI * 2;
    for (let j = 0; j < FRONDS; j++) {
      const f = j / (FRONDS - 1); // 0 = lower older leaves .. 1 = upper crown shoots
      const az = az0 + j * GOLDEN + (rand() - 0.5) * 0.35;
      const elevation = 0.11 + (h - 0.12) * Math.pow(f, 0.86);
      // Slight inward stem offset so inner canopy feels naturally dense
      const offsetR = r * 0.08 * (1 - f * 0.5);
      o.position.copy(at(x + Math.cos(az) * offsetR, y + Math.sin(az) * offsetR, elevation));
      // Lower fronds droop slightly downward; upper apex shoots angle upward toward the sun
      const pitch = -0.42 + f * 0.88 - dryStress * 0.18 + (rand() - 0.5) * 0.32;
      const roll = (rand() - 0.5) * 0.72;
      o.rotation.set(roll, az, pitch, "YZX");
      // Strictly inside the simulator's canopy radius r, fuller around core & mid-height!
      const bell = 0.76 + 0.24 * Math.sin(f * Math.PI * 0.9 + 0.18);
      const reach = r * bell * (0.80 + rand() * 0.16);
      o.scale.set(reach, reach * (0.95 + rand() * 0.25), reach * (0.92 + rand() * 0.28));
      o.updateMatrix();
      leaves.setMatrixAt(li, o.matrix);
      // Natural vertical gradient: darker aged lower foliage -> lush mid -> fresh bright apex
      colour.copy(healthyTints[Math.floor(rand() * healthyTints.length)]);
      colour.offsetHSL((f - 0.5) * 0.025, 0.04 * (f - 0.3), -0.07 + f * 0.11 + (rand() - 0.5) * 0.04);
      if (dryStress > 0.05) colour.lerp(dryStressTint, dryStress * (0.35 + (1 - f) * 0.22));
      leaves.setColorAt(li++, colour);
    }

    // Fruits grouped into 1-2 realistic hanging trusses nestled under the mid-lower canopy
    const nF = fruitCounts[k];
    const trussA = rand() * Math.PI * 2;
    const trussB = trussA + Math.PI * (0.75 + rand() * 0.5);
    for (let j = 0; j < nF; j++) {
      const useB = j >= Math.ceil(nF / 2);
      const baseA = useB ? trussB : trussA;
      const a = baseA + (rand() - 0.5) * 0.65;
      const d = r * (0.32 + rand() * 0.34);
      const fy = (useB ? 0.24 : 0.40) + (rand() - 0.5) * 0.13;
      const s = 0.025 + rand() * 0.013;
      o.position.copy(at(x + Math.cos(a) * d, y + Math.sin(a) * d, fy));
      o.rotation.set((rand() - 0.5) * 0.35, rand() * Math.PI * 2, (rand() - 0.5) * 0.35);
      o.scale.set(s, s, s);
      o.updateMatrix();
      fruits.setMatrixAt(fi, o.matrix);
      calyxes.setMatrixAt(fi, o.matrix);
      const ripeIdx = Math.min(ripeness.length - 1, Math.floor(Math.pow(rand(), 1.15) * ripeness.length));
      fruits.setColorAt(fi++, colour.copy(ripeness[ripeIdx]).offsetHSL((rand() - 0.5) * 0.02, 0, (rand() - 0.5) * 0.05));
    }

    // Yellow 5-petal tomato blossom clusters on upper shoots
    for (let j = 0; j < flowerCounts[k]; j++) {
      const a = rand() * Math.PI * 2;
      const d = r * (0.28 + rand() * 0.35);
      const fy = h * (0.64 + rand() * 0.28);
      o.position.copy(at(x + Math.cos(a) * d, y + Math.sin(a) * d, fy));
      o.rotation.set((rand() - 0.5) * 0.8, rand() * Math.PI * 2, (rand() - 0.5) * 0.8);
      o.scale.setScalar(0.85 + rand() * 0.45);
      o.updateMatrix();
      flowers.setMatrixAt(bli++, o.matrix);
    }
  });
  stakes.count = nStakes;

  // Braided hemp twine running along each row between wooden stakes at two heights, gently sagging.
  const segs = [];
  for (const list of tops.values()) {
    list.sort((a, b) => a[0] - b[0]);
    for (let i = 1; i < list.length; i++) {
      const [ax, ay, ag] = list[i - 1];
      const [bx, by, bg] = list[i];
      for (const hgt of [0.44, 0.82]) {
        const sag = 0.016 + 0.011 * (bx - ax);
        const a = atField(ax, ay, ag + hgt);
        const b = atField(bx, by, bg + hgt);
        const m = a.clone().lerp(b, 0.5);
        m.y -= sag;
        segs.push([a, m], [m, b]);
      }
    }
  }
  const twine = new THREE.InstancedMesh(
    new THREE.CylinderGeometry(0.0014, 0.0014, 1, 4).translate(0, 0.5, 0),
    new THREE.MeshStandardMaterial({ color: 0xc2b08a, roughness: 0.94 }),
    segs.length,
  );
  const up = new THREE.Vector3(0, 1, 0);
  segs.forEach(([a, b], i) => {
    const d = b.clone().sub(a);
    o.position.copy(a);
    o.quaternion.setFromUnitVectors(up, d.clone().normalize());
    o.scale.set(1, d.length(), 1);
    o.updateMatrix();
    twine.setMatrixAt(i, o.matrix);
  });
  o.quaternion.identity();
  view.scene.add(twine);

  for (const m of [leaves, stemMesh, stakes, fruits, calyxes, flowers]) {
    m.castShadow = true;
    m.receiveShadow = true;
    view.scene.add(m);
  }
  flowers.castShadow = false; // tiny blossoms don't need shadow cost
  return [leaves, stemMesh, stakes, fruits, calyxes, flowers, twine];
}

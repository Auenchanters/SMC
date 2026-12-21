// The field & semi-arid surroundings: shaped tilled soil (terrain.js), seamless rolling desert /
// dryland surrounding terrain (replacing the flat green square), drip tape with emitter collars,
// weathered farm perimeter posts, and multi-branch dryland trees with feathery alpha-tested foliage.
import * as THREE from "three";
import { at } from "./data.js";
import { makeNoise } from "./noise.js";
import { createTerrain, soilMaterial } from "./terrain.js";
import { WIND_GLSL } from "./wind.js";

/** Continuous rolling semi-arid terrain skirt surrounding the tilled field out to the horizon. */
function buildAridSurroundings(view, D, terrain, soilUniforms) {
  const { LX, LY, S } = D;
  const n = makeNoise(S.seed * 43 + 17);
  const M = terrain.MARGIN - 0.25;
  const OUTER = 260;
  const RINGS = 44;
  const SEGS = 64;

  // Build concentric ring skirt expanding smoothly from the field's earthen bund to rolling desert hills
  const pos = [];
  const idx = [];
  const cx = LX * 0.5;
  const cy = LY * 0.5;
  const hx0 = LX * 0.5 + M;
  const hy0 = LY * 0.5 + M;

  function ringPoint(rFrac, a) {
    // Inner boundary hugs the exact rounded-rect field margin; outer rings ease to a circle
    const ca = Math.cos(a);
    const sa = Math.sin(a);
    const sqScale = 1 / Math.max(Math.abs(ca), Math.abs(sa), 1e-4);
    const rxInner = hx0 * ca * sqScale;
    const ryInner = hy0 * sa * sqScale;
    const rad = Math.pow(rFrac, 1.85) * OUTER;
    const blend = Math.min(1, rFrac * 2.4);
    const x = cx + rxInner + (ca * rad - rxInner * 0) * blend + ca * rad * (1 - blend);
    const y = cy + ryInner + sa * rad;
    // Rolling dryland hills & dunes rising naturally far from the farm plot
    const distOut = Math.max(0, Math.max(-x - M, x - (LX + M), -y - M, y - (LY + M)));
    const hillMask = THREE.MathUtils.smoothstep(distOut, 3.0, 42.0);
    const ridge = n.fbm(x * 0.016, y * 0.016, 4) * 5.8 + n.fbm(x * 0.055, y * 0.055, 3) * 1.1;
    const h = hillMask * Math.max(-0.4, ridge + 1.2) - 0.005;
    return [x, h, -y];
  }

  for (let r = 0; r <= RINGS; r++) {
    const f = r / RINGS;
    for (let s = 0; s < SEGS; s++) {
      const a = (s / SEGS) * Math.PI * 2;
      pos.push(...ringPoint(f, a));
    }
  }
  for (let r = 0; r < RINGS; r++) {
    for (let s = 0; s < SEGS; s++) {
      const sNext = (s + 1) % SEGS;
      const a = r * SEGS + s;
      const b = r * SEGS + sNext;
      const c = (r + 1) * SEGS + s;
      const d = (r + 1) * SEGS + sNext;
      idx.push(a, c, b, b, c, d);
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  geo.setIndex(idx);
  geo.computeVertexNormals();

  // Multi-scale anti-tiled desert/dryland shader loading dry_ground_01 directly + sharing cracked_red_ground
  const load = new THREE.TextureLoader();
  const aniso = view.renderer.capabilities.getMaxAnisotropy();
  const dryCol = load.load("assets/soil/dry_ground_01_color.jpg");
  dryCol.wrapS = dryCol.wrapT = THREE.RepeatWrapping;
  dryCol.colorSpace = THREE.SRGBColorSpace;
  dryCol.anisotropy = aniso;
  const mat = new THREE.MeshStandardMaterial({ roughness: 0.94, metalness: 0 });
  mat.onBeforeCompile = (shader) => {
    shader.uniforms.uDryCol = { value: dryCol };
    shader.uniforms.uCrackCol = soilUniforms.uColC;
    shader.uniforms.uRainWetness = soilUniforms.uRainWetness;
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec3 vEnvWPos;\nvarying vec3 vEnvWNorm;")
      .replace(
        "#include <worldpos_vertex>",
        `#include <worldpos_vertex>
        vEnvWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;
        vEnvWNorm = normalize(mat3(modelMatrix) * objectNormal);`,
      );
    shader.fragmentShader = shader.fragmentShader
      .replace(
        "#include <common>",
        `#include <common>
        uniform sampler2D uDryCol, uCrackCol;
        uniform float uRainWetness;
        varying vec3 vEnvWPos, vEnvWNorm;
        float eHash(vec2 p) { vec3 p3 = fract(vec3(p.xyx) * 0.1031); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.x + p3.y) * p3.z); }
        float eNoise(vec2 p) {
          vec2 i = floor(p), f = fract(p), u = f * f * (3.0 - 2.0 * f);
          return mix(mix(eHash(i), eHash(i + vec2(1, 0)), u.x), mix(eHash(i + vec2(0, 1)), eHash(i + vec2(1, 1)), u.x), u.y);
        }`,
      )
      .replace(
        "#include <map_fragment>",
        `vec2 wxy = vec2(vEnvWPos.x, -vEnvWPos.z);
        const mat2 eTurn = mat2(0.8, -0.6, 0.6, 0.8);
        vec2 uv1 = wxy / 3.4;
        vec2 uv2 = eTurn * wxy / 11.5;
        float nMacro = eNoise(wxy * 0.045) * 0.6 + eNoise(wxy * 0.16) * 0.4;
        float nPatch = smoothstep(0.32, 0.72, eNoise(wxy * 0.11 + vec2(5.2, 1.7)));
        vec3 baseA = mix(texture2D(uDryCol, uv1).rgb, texture2D(uDryCol, uv2).rgb, 0.48) * vec3(0.96, 0.86, 0.72);
        vec3 baseB = texture2D(uCrackCol, uv1 * 0.75).rgb * vec3(1.04, 0.90, 0.75);
        vec3 col = mix(baseA, baseB, nPatch * 0.52);
        // Sparse dry olive-ochre semi-arid savanna scrub patches (never neon green!)
        float scrub = smoothstep(0.54, 0.82, nMacro) * (1.0 - smoothstep(1.2, 4.5, vEnvWPos.y));
        col = mix(col, col * vec3(0.78, 0.84, 0.56), scrub * 0.55);
        col *= mix(0.86, 1.12, nMacro);
        // Darken smoothly during rain
        vec3 wetCol = pow(max(col, vec3(0.002)), vec3(1.0 + 0.55 * uRainWetness)) * (1.0 - 0.30 * uRainWetness);
        diffuseColor.rgb = mix(col, wetCol, uRainWetness * 0.75);`,
      )
      .replace(
        "#include <roughnessmap_fragment>",
        `float roughnessFactor = mix(0.95, 0.52, uRainWetness * 0.7);`,
      );
  };
  const skirt = new THREE.Mesh(geo, mat);
  skirt.receiveShadow = true;
  view.scene.add(skirt);
}

/** Ground, semi-arid surroundings, drip tape with emitters, and weathered perimeter posts. */
export function buildField(view, D, tracks, { low = false } = {}) {
  const { scene, renderer } = view;
  const { S, F, LX, LY } = D;
  const terrain = createTerrain(D, { low });
  D.ground = terrain.height;
  D.ridge = terrain.ridge;

  const soil = soilMaterial(D, renderer, tracks);
  const ground = new THREE.Mesh(terrain.geometry, soil.material);
  ground.receiveShadow = true;
  ground.castShadow = true;
  scene.add(ground);

  buildAridSurroundings(view, D, terrain, soil.uniforms);

  // Drip tape lying along the top of every ridge, plus emitter collars and west headland manifold.
  const tapeMat = new THREE.MeshPhysicalMaterial({
    color: 0x161618,
    roughness: 0.48,
    clearcoat: 0.25,
    clearcoatRoughness: 0.35,
  });
  const x0 = F.headland - 0.3;
  const x1 = LX - F.headland + 0.3;
  const emitterSpacing = D.PHYS?.irrigation?.[0]?.emitter_spacing ?? 0.4;
  const emitterPositions = [];
  for (const y of S.rows_y) {
    const pts = [];
    for (let x = x0; x <= x1 + 1e-6; x += 0.25) {
      const yy = y + Math.sin(x * 1.7 + y) * 0.028;
      pts.push(at(x, yy, D.ground(x, yy) + 0.008));
    }
    const tape = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), pts.length * 2, 0.0075, 6), tapeMat);
    tape.receiveShadow = true;
    scene.add(tape);
    if (!low) {
      for (let x = F.headland; x <= LX - F.headland; x += emitterSpacing) {
        const yy = y + Math.sin(x * 1.7 + y) * 0.028;
        emitterPositions.push(at(x, yy, D.ground(x, yy) + 0.009));
      }
    }
  }
  if (emitterPositions.length) {
    const collarGeo = new THREE.CylinderGeometry(0.011, 0.011, 0.018, 6).rotateZ(Math.PI / 2);
    const collars = new THREE.InstancedMesh(collarGeo, new THREE.MeshStandardMaterial({ color: 0x26292e, roughness: 0.5 }), emitterPositions.length);
    const o = new THREE.Object3D();
    emitterPositions.forEach((p, i) => {
      o.position.copy(p);
      o.updateMatrix();
      collars.setMatrixAt(i, o.matrix);
    });
    scene.add(collars);
  }

  // Main HDPE irrigation manifold pipe along west headland
  const mainPts = [];
  for (let y = -0.3; y <= LY + 0.3; y += 0.5) mainPts.push(at(F.headland - 0.55, y, D.ground(F.headland - 0.55, y) + 0.025));
  const main = new THREE.Mesh(
    new THREE.TubeGeometry(new THREE.CatmullRomCurve3(mainPts), mainPts.length * 2, 0.024, 10),
    new THREE.MeshPhysicalMaterial({ color: 0x1e4a82, roughness: 0.42, clearcoat: 0.35, clearcoatRoughness: 0.3 }),
  );
  main.castShadow = true;
  main.receiveShadow = true;
  scene.add(main);

  // Weathered wooden corner/boundary fence posts around the field bund for authentic farm scale
  const load = new THREE.TextureLoader();
  const barkCol = load.load("assets/wood/bark_brown_02_color.jpg");
  barkCol.colorSpace = THREE.SRGBColorSpace;
  barkCol.wrapS = barkCol.wrapT = THREE.RepeatWrapping;
  const postMat = new THREE.MeshStandardMaterial({ map: barkCol, roughness: 0.94, color: 0xc9b498 });
  const postGeo = new THREE.CylinderGeometry(0.036, 0.044, 1.05, 7).translate(0, 0.48, 0);
  const postSpots = [];
  for (let x = -1.2; x <= LX + 1.25; x += 6.0) {
    postSpots.push([x, -1.3], [x, LY + 1.3]);
  }
  for (let y = 3.5; y < LY - 1.5; y += 5.5) {
    postSpots.push([-1.3, y], [LX + 1.3, y]);
  }
  const posts = new THREE.InstancedMesh(postGeo, postMat, postSpots.length);
  const po = new THREE.Object3D();
  postSpots.forEach(([px, py], i) => {
    po.position.copy(at(px, py, D.ground(px, py)));
    po.rotation.set((D.rand() - 0.5) * 0.09, D.rand() * 6.3, (D.rand() - 0.5) * 0.09);
    po.scale.set(0.9 + D.rand() * 0.25, 0.85 + D.rand() * 0.3, 0.9 + D.rand() * 0.25);
    po.updateMatrix();
    posts.setMatrixAt(i, po.matrix);
  });
  posts.castShadow = true;
  posts.receiveShadow = true;
  scene.add(posts);

  return {
    tintData: soil.tintData,
    tintTex: soil.tintTex,
    soilUniforms: soil.uniforms,
    syncMoisture: soil.syncMoisture,
  };
}

/** Multi-branch dryland tree geometry (trunk + 4 crooked spreading boughs, zero blob spheres!). */
function drylandTrunkGeometry() {
  const parts = [];
  const main = new THREE.CylinderGeometry(0.085, 0.17, 1.0, 8, 5).translate(0, 0.5, 0);
  const p = main.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const y = p.getY(i);
    p.setX(i, p.getX(i) + Math.sin(y * 3.8) * 0.06);
    p.setZ(i, p.getZ(i) + Math.cos(y * 3.1) * 0.05);
  }
  main.computeVertexNormals();
  parts.push(main);

  const boughs = [
    [0.62, 0.4, 0.62, 0.62],
    [0.70, 2.0, 0.58, 0.58],
    [0.75, 3.6, 0.65, 0.56],
    [0.82, 5.1, 0.55, 0.52],
  ];
  for (const [h, yaw, tilt, len] of boughs) {
    const b = new THREE.CylinderGeometry(0.025, 0.065, len, 6, 3).translate(0, len * 0.5, 0);
    b.rotateZ(-tilt);
    b.rotateY(yaw);
    b.translate(0, h, 0);
    parts.push(b);
  }

  const pos = [];
  const norm = [];
  const uv = [];
  for (const src of parts) {
    const g = src.index ? src.toNonIndexed() : src;
    g.computeVertexNormals();
    pos.push(...g.attributes.position.array);
    norm.push(...g.attributes.normal.array);
    uv.push(...g.attributes.uv.array);
  }
  const out = new THREE.BufferGeometry();
  out.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  out.setAttribute("normal", new THREE.Float32BufferAttribute(norm, 3));
  out.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  return out;
}

/** Crossed curved branchlet foliage card cluster for airy, sunlit dryland tree crowns. */
function treeClusterGeometry() {
  const planes = [];
  const tilts = [
    [0, 0, 0.25],
    [Math.PI / 3, 0.2, -0.2],
    [(2 * Math.PI) / 3, -0.22, 0.18],
  ];
  for (const [ry, rx, rz] of tilts) {
    const g = new THREE.PlaneGeometry(1.0, 1.0, 2, 2);
    const p = g.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const x = p.getX(i);
      const y = p.getY(i);
      p.setZ(i, -(x * x + y * y) * 0.24);
    }
    g.rotateX(rx);
    g.rotateZ(rz);
    g.rotateY(ry);
    g.computeVertexNormals();
    planes.push(g);
  }
  const pos = [];
  const norm = [];
  const uv = [];
  for (const src of planes) {
    const g = src.toNonIndexed();
    pos.push(...g.attributes.position.array);
    norm.push(...g.attributes.normal.array);
    uv.push(...g.attributes.uv.array);
  }
  const out = new THREE.BufferGeometry();
  out.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  out.setAttribute("normal", new THREE.Float32BufferAttribute(norm, 3));
  out.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  return out;
}

/** Realistic branching dryland trees (neem / acacia silhouette) framing the distant desert farmland. */
export function buildTrees(view, D, wind, { low = false } = {}) {
  const { LX, LY, rand } = D;
  const TREES = low ? 26 : 44;
  const CLUSTERS = low ? 7 : 11;

  const load = new THREE.TextureLoader();
  const barkCol = load.load("assets/wood/bark_brown_02_color.jpg");
  barkCol.colorSpace = THREE.SRGBColorSpace;
  barkCol.wrapS = barkCol.wrapT = THREE.RepeatWrapping;
  barkCol.repeat.set(1, 3);
  const barkNor = load.load("assets/wood/bark_brown_02_normal.jpg");
  barkNor.wrapS = barkNor.wrapT = THREE.RepeatWrapping;
  barkNor.repeat.set(1, 3);

  const leafCol = load.load("assets/foliage/tree_leaf_albedo.png");
  leafCol.colorSpace = THREE.SRGBColorSpace;
  const leafNor = load.load("assets/foliage/tree_leaf_normal.jpg");

  const trunkMat = new THREE.MeshStandardMaterial({
    map: barkCol,
    normalMap: barkNor,
    roughness: 0.94,
    color: 0xa68e74,
  });
  const crownMat = new THREE.MeshStandardMaterial({
    map: leafCol,
    normalMap: leafNor,
    alphaTest: 0.45,
    alphaToCoverage: false,
    side: THREE.DoubleSide,
    roughness: 0.78,
  });
  crownMat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, wind.uniforms);
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", `#include <common>\n${WIND_GLSL}`)
      .replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>
        #ifdef USE_INSTANCING
          vec3 tOrg = vec3(instanceMatrix[3].x, instanceMatrix[3].y, instanceMatrix[3].z);
          vec2 tg = windGust(tOrg.xz, tOrg.x * 0.4 + tOrg.z * 0.4);
          transformed.x += tg.x * 0.08 * (position.y + 0.5);
          transformed.z += tg.y * 0.08 * (position.y + 0.5);
        #endif`,
      );
  };

  const trunks = new THREE.InstancedMesh(drylandTrunkGeometry(), trunkMat, TREES);
  const crowns = new THREE.InstancedMesh(treeClusterGeometry(), crownMat, TREES * CLUSTERS);
  view.skipGtao?.(crowns);
  const o = new THREE.Object3D();
  const colour = new THREE.Color();
  const tones = [0xd8e0b8, 0xe8ebc4, 0xc8d4a6, 0xded8ac, 0xc0ce9c].map((c) => new THREE.Color(c));

  let ci = 0;
  for (let i = 0; i < TREES; i++) {
    const a = rand() * Math.PI * 2;
    const d = Math.max(LX, LY) / 2 + 12 + rand() * 52;
    const x = LX / 2 + Math.cos(a) * d * 1.18;
    const y = LY / 2 + Math.sin(a) * d;
    const h = 3.2 + rand() * 3.8;
    o.position.copy(at(x, y, -0.05));
    o.rotation.set((rand() - 0.5) * 0.08, rand() * Math.PI * 2, (rand() - 0.5) * 0.08);
    o.scale.set(h * 0.34, h * 0.62, h * 0.34);
    o.updateMatrix();
    trunks.setMatrixAt(i, o.matrix);

    // Wide spreading umbrella-like dryland crown built from airy layered leaf clusters
    for (let j = 0; j < CLUSTERS; j++) {
      const ang = (j / CLUSTERS) * Math.PI * 2 + rand() * 0.6;
      const rad = (j === 0 ? 0.05 : 0.25 + rand() * 0.42) * h;
      const s = h * (0.30 + rand() * 0.16);
      o.position.copy(at(x + Math.cos(ang) * rad, y + Math.sin(ang) * rad, h * (0.58 + rand() * 0.28)));
      o.rotation.set((rand() - 0.5) * 0.5, rand() * Math.PI * 2, (rand() - 0.5) * 0.5);
      o.scale.set(s * 1.15, s * 0.85, s * 1.15);
      o.updateMatrix();
      crowns.setMatrixAt(ci, o.matrix);
      crowns.setColorAt(ci++, colour.copy(tones[Math.floor(rand() * tones.length)]).offsetHSL(0, 0, (rand() - 0.5) * 0.08));
    }
  }
  for (const m of [trunks, crowns]) {
    m.castShadow = true;
    m.receiveShadow = true;
    view.scene.add(m);
  }
}

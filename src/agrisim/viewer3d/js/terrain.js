// The ground: a height field shaped like a worked semi-arid tomato field, and its physically
// based soil shader with continuous moisture absorption, arid desiccation cracks, Lagarde wet
// darkening, clearcoat standing puddles, Voronoi raindrop ripples, drip wetting bulbs, and
// real-time rover tire-track deformation.
// Fits strictly within 14 fragment texture units (<= WebGL2 guaranteed MAX_TEXTURE_IMAGE_UNITS 16).
import * as THREE from "three";
import { makeNoise } from "./noise.js";

export const RIDGE = { top: 0.14, base: 0.36, height: 0.1 }; // m: half-width of flat top, base, height
const TILE = 1.65; // m covered by one repeat of the soil photos
const MARGIN = 3.2; // m of shaped ground around the field

export function createTerrain(D, { low = false } = {}) {
  const { S, F, LX, LY } = D;
  const n = makeNoise(S.seed * 31 + 7);
  const rows = S.rows_y;
  const ridgeX0 = F.headland - 0.45;
  const ridgeX1 = LX - F.headland + 0.45;

  // Natural soil depressions, washouts, and micro-basins (kept off ridge tops).
  const pits = [];
  const bucket = new Map();
  const key = (x, y) => `${Math.floor(x)},${Math.floor(y)}`;
  const count = Math.round((LX + 2) * (LY + 2) * 0.42);
  for (let i = 0; i < count; i++) {
    const x = -1 + n.rand() * (LX + 2);
    const y = -1 + n.rand() * (LY + 2);
    const big = n.rand() < 0.16;
    const p = {
      x,
      y,
      r: big ? 0.19 + n.rand() * 0.22 : 0.06 + n.rand() * 0.1,
      d: big ? 0.026 + n.rand() * 0.03 : 0.011 + n.rand() * 0.022,
    };
    if (nearestRow(y) < RIDGE.top) continue;
    pits.push(p);
    for (let bx = Math.floor(x - p.r); bx <= Math.floor(x + p.r); bx++)
      for (let by = Math.floor(y - p.r); by <= Math.floor(y + p.r); by++) {
        const k = `${bx},${by}`;
        if (!bucket.has(k)) bucket.set(k, []);
        bucket.get(k).push(p);
      }
  }

  function nearestRow(y) {
    let d = Infinity;
    for (const r of rows) d = Math.min(d, Math.abs(y - r));
    return d;
  }
  const smooth = (a, b, v) => {
    const t = Math.min(1, Math.max(0, (v - a) / (b - a)));
    return t * t * (3 - 2 * t);
  };

  /** 1 on a ridge top, 0 in a furrow or headland. */
  function ridge(x, y) {
    const wobble = n.value2(x * 0.8, y * 0.8 + 31) * 0.032;
    const across = 1 - smooth(RIDGE.top + wobble, RIDGE.base + wobble * 0.6, nearestRow(y));
    const along = smooth(ridgeX0, ridgeX0 + 0.6, x) * (1 - smooth(ridgeX1 - 0.6, ridgeX1, x));
    return across * along;
  }

  /** Ground height in metres at field point (x, y). Dynamic tire ruts are added on the GPU. */
  function height(x, y) {
    const r = ridge(x, y);
    const out = Math.max(-x, x - LX, -y, y - LY);
    const edge = 1 - smooth(1.6, MARGIN, out);
    let h = n.fbm(x * 0.085, y * 0.085, 2) * 0.065 * edge;
    h += RIDGE.height * (0.82 + 0.36 * (n.value2(x * 0.45, y * 2.2 + 7) * 0.5 + 0.5)) * r;
    h += n.fbm(x * 5.5, y * 5.5, 3) * (0.011 + 0.012 * r);
    h += Math.max(0, n.fbm(x * 17 + 3, y * 17, 2)) * 0.011;
    for (const p of bucket.get(key(x, y)) ?? []) {
      const d2 = (x - p.x) ** 2 + (y - p.y) ** 2;
      if (d2 < p.r * p.r) h -= p.d * (1 - d2 / (p.r * p.r)) ** 2;
    }
    if (out > 0.35) h += 0.16 * smooth(0.35, 1.35, out) - 0.16 * smooth(1.35, MARGIN, out);
    return h;
  }

  const step = low ? 0.1 : 0.05;
  const nx = Math.round((LX + 2 * MARGIN) / step) + 1;
  const ny = Math.round((LY + 2 * MARGIN) / step) + 1;
  const pos = new Float32Array(nx * ny * 3);
  const furrow = new Float32Array(nx * ny);
  const depression = new Float32Array(nx * ny);
  for (let j = 0; j < ny; j++) {
    const y = -MARGIN + j * step;
    for (let i = 0; i < nx; i++) {
      const x = -MARGIN + i * step;
      const k = j * nx + i;
      const hy = height(x, y);
      pos[k * 3] = x;
      pos[k * 3 + 1] = hy;
      pos[k * 3 + 2] = -y;
      const out = Math.max(-x, x - LX, -y, y - LY);
      const rg = ridge(x, y);
      furrow[k] = out > 0.35 ? 2 : 1 - rg;
      let pitSum = 0;
      for (const p of bucket.get(key(x, y)) ?? []) {
        const d2 = (x - p.x) ** 2 + (y - p.y) ** 2;
        if (d2 < p.r * p.r) pitSum += (1 - d2 / (p.r * p.r)) ** 2 * (p.d / 0.03);
      }
      depression[k] = Math.min(1, (1 - rg) * 0.35 + pitSum * 0.85 + Math.max(0, -hy * 4.5));
    }
  }
  const index = new Uint32Array((nx - 1) * (ny - 1) * 6);
  let q = 0;
  for (let j = 0; j < ny - 1; j++) {
    for (let i = 0; i < nx - 1; i++) {
      const a = j * nx + i;
      const b = a + 1;
      const c = a + nx;
      const d = c + 1;
      index.set([a, b, c, b, d, c], q);
      q += 6;
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  geo.setAttribute("furrow", new THREE.BufferAttribute(furrow, 1));
  geo.setAttribute("depression", new THREE.BufferAttribute(depression, 1));
  geo.setIndex(new THREE.BufferAttribute(index, 1));
  geo.computeVertexNormals();
  return { height, ridge, geometry: geo, MARGIN };
}

/** Write VWC channel (0 = R for frame A, 1 = G for frame B) into packed RGBA moisture DataTexture. */
export function setWetness(tex, values, channel = 0) {
  const dst = tex.image.data;
  for (let i = 0; i < values.length; i++) {
    dst[i * 4 + channel] = Math.min(255, Math.max(0, Math.round(((values[i] ?? 250) / 1000 / 0.5) * 255)));
  }
  tex.needsUpdate = true;
}

/** Physically based 3-biome soil shader with Lagarde wetness, puddles, Voronoi rain ripples, drip bulbs & tracks. */
export function soilMaterial(D, renderer, tracks) {
  const load = new THREE.TextureLoader();
  const aniso = renderer.capabilities.getMaxAnisotropy();
  const tex = (path, srgb) => {
    const t = load.load(`assets/${path}.jpg`);
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.anisotropy = aniso;
    if (srgb) t.colorSpace = THREE.SRGBColorSpace;
    return t;
  };

  // Packed RGBA field-state texture (saves 2 texture units!):
  //   R = moisture frame A (VWC / 0.5), G = moisture frame B (VWC / 0.5),
  //   B = normalized distance to nearest plant row (for drip emitter wetting bulbs), A = 255.
  const G = D.S.grid;
  const fieldData = new Uint8Array(G.nx * G.ny * 4);
  const maxRowD = Math.max(0.5, D.F.row_spacing * 0.5);
  for (let iy = 0; iy < G.ny; iy++) {
    const wy = (iy + 0.5) * G.res;
    let dRow = Infinity;
    for (const r of D.S.rows_y) dRow = Math.min(dRow, Math.abs(wy - r));
    const dByte = Math.min(255, Math.round((dRow / maxRowD) * 255));
    for (let ix = 0; ix < G.nx; ix++) {
      const o = (iy * G.nx + ix) * 4;
      fieldData[o + 2] = dByte;
      fieldData[o + 3] = 255;
    }
  }
  const moistTex = new THREE.DataTexture(fieldData, G.nx, G.ny, THREE.RGBAFormat);
  moistTex.magFilter = moistTex.minFilter = THREE.LinearFilter;
  moistTex.wrapS = moistTex.wrapT = THREE.ClampToEdgeWrapping;
  setWetness(moistTex, D.truthAt(0), 0);
  setWetness(moistTex, D.truthAt(0), 1);

  // Data overlay colours painted by layers.js (linear RGB + strength in alpha).
  const tintData = new Uint8Array(G.nx * G.ny * 4);
  const tintTex = new THREE.DataTexture(tintData, G.nx, G.ny);
  tintTex.magFilter = tintTex.minFilter = THREE.LinearFilter;
  tintTex.colorSpace = THREE.LinearSRGBColorSpace;

  const emitterSpacing = D.PHYS?.irrigation?.[0]?.emitter_spacing ?? 0.4;
  // Fragment texture unit budget: 9 soil PBR + 1 moist + 1 tracks + 1 tint + envMap + shadowMap = 14 <= 16.
  const uniforms = {
    uColA: { value: tex("soil/farm_soil_color", true) },
    uNorA: { value: tex("soil/farm_soil_normal", false) },
    uArhA: { value: tex("soil/farm_soil_arh", false) },
    uColB: { value: tex("soil/brown_mud_02_color", true) },
    uNorB: { value: tex("soil/brown_mud_02_normal", false) },
    uArhB: { value: tex("soil/brown_mud_02_arh", false) },
    uColC: { value: tex("soil/cracked_red_ground_color", true) },
    uNorC: { value: tex("soil/cracked_red_ground_normal", false) },
    uArhC: { value: tex("soil/cracked_red_ground_arh", false) },
    uMoist: { value: moistTex },
    uMoistMix: { value: 0 },
    uTracks: { value: tracks.texture },
    uTrackTexel: { value: tracks.texelSize },
    uTint: { value: tintTex },
    uTintAmount: { value: 1 },
    uGridSize: { value: new THREE.Vector2(G.nx * G.res, G.ny * G.res) },
    uFieldSize: { value: new THREE.Vector2(D.LX, D.LY) },
    uHeadland: { value: D.F.headland },
    uEmitterSpacing: { value: emitterSpacing },
    uDryThresh: { value: D.DRY },
    uDryTint: { value: new THREE.Color(1.14, 0.94, 0.76) },
    uTime: { value: 0 },
    uRainRate: { value: 0 },
    uRainWetness: { value: 0 },
    uPonding: { value: 0 },
    uDripWet: { value: 0 },
  };

  const material = new THREE.MeshPhysicalMaterial({
    roughness: 1,
    metalness: 0,
    clearcoat: 1,
    clearcoatRoughness: 0.08,
    ior: 1.333,
  });

  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = shader.vertexShader
      .replace(
        "#include <common>",
        `#include <common>
        attribute float furrow;
        attribute float depression;
        uniform sampler2D uTracks;
        uniform vec2 uFieldSize;
        varying float vFurrow;
        varying float vDepression;
        varying vec3 vWPos;
        varying vec3 vWNormal;`,
      )
      .replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>
        vec2 tUvV = vec2(transformed.x, -transformed.z) / uFieldSize;
        float tIn = step(0.0, tUvV.x) * step(tUvV.x, 1.0) * step(0.0, tUvV.y) * step(tUvV.y, 1.0);
        if (tIn > 0.5) {
          vec4 trkV = texture2D(uTracks, tUvV);
          transformed.y += -trkV.r * 0.025 + trkV.g * 0.010 - trkV.a * 0.016;
        }`,
      )
      .replace(
        "#include <worldpos_vertex>",
        `#include <worldpos_vertex>
        vFurrow = furrow;
        vDepression = depression;
        vWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;
        vWNormal = normalize(mat3(modelMatrix) * objectNormal);`,
      );

    shader.fragmentShader = shader.fragmentShader
      .replace(
        "#include <common>",
        `#include <common>
        uniform sampler2D uColA, uNorA, uArhA;
        uniform sampler2D uColB, uNorB, uArhB;
        uniform sampler2D uColC, uNorC, uArhC;
        uniform sampler2D uMoist, uTracks, uTint;
        uniform float uMoistMix, uTintAmount, uHeadland, uEmitterSpacing, uDryThresh;
        uniform float uTime, uRainRate, uRainWetness, uPonding, uDripWet;
        uniform vec2 uGridSize, uFieldSize, uTrackTexel;
        uniform vec3 uDryTint;
        varying float vFurrow;
        varying float vDepression;
        varying vec3 vWPos;
        varying vec3 vWNormal;

        float sHash(vec2 p) {
          vec3 p3 = fract(vec3(p.xyx) * 0.1031);
          p3 += dot(p3, p3.yzx + 33.33);
          return fract((p3.x + p3.y) * p3.z);
        }
        vec2 sHash2(vec2 p) {
          vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
          p3 += dot(p3, p3.yzx + 33.33);
          return fract((p3.xx + p3.yz) * p3.zy);
        }
        float sNoise(vec2 p) {
          vec2 i = floor(p); vec2 f = fract(p); vec2 u = f * f * (3.0 - 2.0 * f);
          return mix(mix(sHash(i), sHash(i + vec2(1, 0)), u.x), mix(sHash(i + vec2(0, 1)), sHash(i + vec2(1, 1)), u.x), u.y);
        }
        const mat2 sTurn = mat2(0.8, -0.6, 0.6, 0.8);
        float sMixK(vec2 uv) { return smoothstep(0.28, 0.72, sNoise(uv * 0.37)); }
        vec4 sTex(sampler2D t, vec2 uv) {
          return mix(texture2D(t, uv), texture2D(t, sTurn * uv * 0.83 + vec2(0.37, 0.11)), sMixK(uv));
        }
        vec3 sNormal(sampler2D t, vec2 uv) {
          vec3 a = texture2D(t, uv).xyz * 2.0 - 1.0;
          vec3 b = texture2D(t, sTurn * uv * 0.83 + vec2(0.37, 0.11)).xyz * 2.0 - 1.0;
          b.xy = transpose(sTurn) * b.xy;
          return normalize(mix(a, b, sMixK(uv)));
        }
        vec2 rainRipples(vec2 pos, float time, float rateNorm) {
          vec2 grad = vec2(0.0);
          float scale = 3.6;
          for (int oct = 0; oct < 2; oct++) {
            vec2 st = pos * scale;
            vec2 cell = floor(st);
            vec2 f = fract(st);
            for (int y = -1; y <= 1; y++) {
              for (int x = -1; x <= 1; x++) {
                vec2 nb = vec2(float(x), float(y));
                vec2 rnd = sHash2(cell + nb + float(oct) * 19.7);
                float t = fract(time * (0.95 + 0.45 * rnd.x) + rnd.y * 7.3);
                float activeDrop = step(rnd.x, 0.35 + 0.65 * rateNorm);
                vec2 dp = nb + 0.15 + 0.7 * rnd - f;
                float dist = length(dp);
                float front = dist - t * 0.65;
                float ring = exp(-front * front * 55.0) * sin(front * 34.0);
                float env = (1.0 - t) * (1.0 - t) * smoothstep(0.68, 0.05, dist) * activeDrop;
                grad += (dp / max(dist, 0.002)) * ring * env;
              }
            }
            scale *= 1.85;
          }
          return grad * 0.44;
        }`,
      )
      .replace(
        "#include <map_fragment>",
        `vec2 worldXY = vec2(vWPos.x, -vWPos.z);
        vec2 sUv = worldXY / ${TILE.toFixed(2)};
        vec2 fUv = worldXY / uGridSize;
        vec2 trkUv = worldXY / uFieldSize;
        float inside = step(0.0, trkUv.x) * step(trkUv.x, 1.0) * step(0.0, trkUv.y) * step(trkUv.y, 1.0);
        float margin = step(1.5, vFurrow);
        float low = min(vFurrow, 1.0);

        // Packed field state: R=vwcA, G=vwcB, B=normalized distance to nearest plant row
        vec2 cFUv = clamp(fUv, 0.0, 1.0);
        vec4 fState = texture2D(uMoist, cFUv);
        float vwc = mix(fState.r, fState.g, uMoistMix) * 0.5;
        float rowDistN = fState.b;

        // Dynamic rover tire tracks, raised berms, compaction, and probe craters
        vec4 trk = texture2D(uTracks, clamp(trkUv, 0.0, 1.0)) * inside;
        float rut = trk.r;
        float berm = trk.g;
        float passWet = trk.b;
        float crater = trk.a;

        // Analytical drip-emitter capillary wetting bulbs along every planted ridge
        float plantedX = smoothstep(uHeadland - 0.35, uHeadland + 0.05, worldXY.x) * (1.0 - smoothstep(uFieldSize.x - uHeadland - 0.05, uFieldSize.x - uHeadland + 0.35, worldXY.x));
        float emitterPhase = abs(fract(worldXY.x / max(uEmitterSpacing, 0.1) + 0.5) - 0.5) * uEmitterSpacing;
        float dripR = length(vec2(emitterPhase * 0.85, rowDistN * 0.58));
        float dripRadius = mix(0.07, 0.25, uDripWet);
        float dripBulb = uDripWet * plantedX * smoothstep(dripRadius, dripRadius * 0.12, dripR);

        // 3 CC0 soil PBR sets: farm_soil (A), brown_mud_02 (B), cracked_red_ground (C)
        vec4 arhA = sTex(uArhA, sUv);
        vec4 arhB = sTex(uArhB, sUv * 1.25);
        vec4 arhC = sTex(uArhC, sUv * 1.12);
        float macro = sNoise(sUv * 0.22) * 0.58 + sNoise(sUv * 0.85) * 0.42;

        float effVwc = clamp(vwc + dripBulb * 0.16 + uRainWetness * 0.08, 0.0, 0.5);
        float dryMask = smoothstep(uDryThresh + 0.055, uDryThresh - 0.065, effVwc) * (1.0 - uRainWetness * 0.75) * (1.0 - dripBulb * 0.85) * inside;
        float wetSlope = smoothstep(0.16, 0.39, effVwc);
        float mudMix = smoothstep(
          0.35,
          0.66,
          clamp(low * 0.55 - 0.28 + (arhB.b - arhA.b) * 0.75 + (macro - 0.5) * 0.55 + wetSlope * 0.85 + dripBulb * 0.65 + rut * passWet * 0.65, 0.0, 1.0)
        ) * (1.0 - dryMask * 0.85);

        vec3 colLoam = sTex(uColA, sUv).rgb * uDryTint;
        vec3 colMud = sTex(uColB, sUv * 1.25).rgb * vec3(0.95, 0.89, 0.82);
        vec3 colCrack = sTex(uColC, sUv * 1.12).rgb * vec3(1.12, 0.96, 0.84);

        vec3 albedo = mix(colLoam, colMud, mudMix);
        float crackBlend = smoothstep(0.25, 0.78, dryMask + (arhC.b - arhA.b) * 0.35 * dryMask);
        albedo = mix(albedo, colCrack, crackBlend);
        float dryDust = dryMask * (1.0 - low * 0.45) * smoothstep(0.45, 0.85, arhC.b) * 0.16;
        albedo = mix(albedo, vec3(0.68, 0.56, 0.43), dryDust);

        // Seamless arid bund margin feathering smoothly into outer desert earth tone
        float outDist = max(max(-worldXY.x, worldXY.x - uFieldSize.x), max(-worldXY.y, worldXY.y - uFieldSize.y));
        float marginMix = smoothstep(0.15, 0.85, margin * (0.65 + 0.5 * macro));
        float outerFade = smoothstep(1.4, ${(MARGIN - 0.15).toFixed(2)}, outDist + (macro - 0.5) * 0.9);
        vec3 colMargin = mix(mix(colCrack, colLoam, 0.45) * vec3(1.06, 0.98, 0.84), vec3(0.24, 0.175, 0.115) * mix(0.85, 1.15, arhC.b), outerFade);
        albedo = mix(albedo, colMargin, max(marginMix, outerFade));
        albedo *= mix(0.86, 1.12, macro);

        // Rover tire tracks & probe borehole disturbance
        float lugWave = 0.5 + 0.5 * sin(worldXY.x * 72.0 + abs(fract(worldXY.y * 8.0) - 0.5) * 14.0);
        albedo *= 1.0 - rut * (0.14 + 0.18 * passWet) * (0.85 + 0.15 * lugWave);
        albedo = mix(albedo, albedo * vec3(1.08, 1.04, 0.98), berm * (1.0 - passWet) * 0.25);
        albedo *= 1.0 - crater * 0.48;

        // Sébastien Lagarde porous wetting: darkens AND deepens chroma saturation
        float surfWet = clamp(
          (wetSlope * (0.45 + 0.55 * low) + uRainWetness * 0.52 + dripBulb * 0.68 + rut * passWet * 0.32) * inside
          + uRainWetness * 0.42 * margin,
          0.0,
          1.0
        );
        vec3 porousDark = pow(max(albedo, vec3(0.002)), vec3(1.0 + 0.68 * surfWet)) * (1.0 - 0.34 * surfWet);
        albedo = mix(albedo, porousDark, surfWet);

        // Standing puddles pooling in low depressions, pits, furrows, AND depressed rover tire ruts
        float soilH = mix(mix(arhA.b, arhB.b, mudMix), arhC.b, crackBlend);
        float basin = clamp(vDepression * 0.65 + rut * 0.85 + (1.0 - soilH) * 0.48, 0.0, 1.3);
        float waterBudget = clamp(smoothstep(0.32, 0.44, effVwc) * 0.85 + uPonding * 0.95 + dripBulb * 0.45, 0.0, 1.25);
        float sPuddle = smoothstep(0.62, 0.84, basin * waterBudget) * inside;
        albedo = mix(albedo, albedo * vec3(0.46, 0.50, 0.54), sPuddle * 0.72);

        // Translucent scientific data overlay tint
        vec4 tint = texture2D(uTint, cFUv);
        float lum = dot(albedo, vec3(0.3, 0.59, 0.11));
        vec3 tinted = tint.rgb * clamp(lum / 0.15, 0.55, 1.55);
        albedo = mix(albedo, tinted, tint.a * uTintAmount * inside);
        diffuseColor.rgb = albedo;

        float sRough = mix(mix(arhA.g, arhB.g, mudMix), arhC.g, crackBlend);
        sRough = mix(sRough, 0.94, dryMask * 0.45 + marginMix * 0.35);
        sRough = mix(sRough, 0.34, rut * passWet * 0.72);
        float sAO = mix(mix(arhA.r, arhB.r, mudMix), arhC.r, crackBlend);
        sAO *= 1.0 - rut * 0.28 - crater * 0.45;`,
      )
      .replace(
        "#include <roughnessmap_fragment>",
        `float roughnessFactor = clamp(mix(sRough * mix(1.0, 0.38, surfWet), 0.06, sPuddle), 0.05, 0.98);`,
      )
      .replace(
        "#include <normal_fragment_maps>",
        `{
          vec3 nLoam = sNormal(uNorA, sUv);
          vec3 nMud = sNormal(uNorB, sUv * 1.25);
          vec3 nCrack = sNormal(uNorC, sUv * 1.12);
          vec3 tn = normalize(mix(mix(nLoam, nMud, mudMix), nCrack, max(crackBlend, marginMix * 0.55)));
          tn.xy *= mix(1.45, 0.22, sPuddle);

          if (inside > 0.5) {
            vec2 du = vec2(uTrackTexel.x, 0.0);
            vec2 dv = vec2(0.0, uTrackTexel.y);
            vec4 tL = texture2D(uTracks, clamp(trkUv - du, 0.0, 1.0));
            vec4 tR = texture2D(uTracks, clamp(trkUv + du, 0.0, 1.0));
            vec4 tD = texture2D(uTracks, clamp(trkUv - dv, 0.0, 1.0));
            vec4 tU = texture2D(uTracks, clamp(trkUv + dv, 0.0, 1.0));
            float hL = -tL.r * 1.0 + tL.g * 0.48 - tL.a * 0.7;
            float hR = -tR.r * 1.0 + tR.g * 0.48 - tR.a * 0.7;
            float hD = -tD.r * 1.0 + tD.g * 0.48 - tD.a * 0.7;
            float hU = -tU.r * 1.0 + tU.g * 0.48 - tU.a * 0.7;
            tn.x += (hL - hR) * 2.1;
            tn.y += (hD - hU) * 2.1;
            float lugSlope = cos(worldXY.x * 72.0 + abs(fract(worldXY.y * 8.0) - 0.5) * 14.0);
            tn.x += lugSlope * rut * (1.0 - sPuddle) * 0.26;
          }

          float camD = length(cameraPosition - vWPos);
          float closeFade = 1.0 - smoothstep(1.8, 7.5, camD);
          if (closeFade > 0.01 && sPuddle < 0.8) {
            float g0 = sNoise(worldXY * 42.0);
            float gx = sNoise((worldXY + vec2(0.01, 0.0)) * 42.0) - g0;
            float gy = sNoise((worldXY + vec2(0.0, 0.01)) * 42.0) - g0;
            tn.xy += vec2(-gx, -gy) * 1.45 * closeFade * (1.0 - sPuddle);
          }

          tn = normalize(tn);
          vec3 gN = normalize(vWNormal);
          vec3 T = normalize(vec3(1.0, 0.0, 0.0) - gN * gN.x);
          vec3 B = cross(gN, T);
          vec3 wSoilN = normalize(T * tn.x + B * tn.y + gN * tn.z);
          vec3 wFlatN = normalize(mix(wSoilN, vec3(0.0, 1.0, 0.0), sPuddle * 0.85));
          normal = normalize((viewMatrix * vec4(wFlatN, 0.0)).xyz);
        }`,
      )
      .replace(
        "#include <clearcoat_normal_fragment_maps>",
        `#include <clearcoat_normal_fragment_maps>
        {
          vec3 ccWorld = vec3(0.0, 1.0, 0.0);
          if (uRainRate > 0.01 && (sPuddle > 0.02 || surfWet > 0.55)) {
            float rNorm = clamp(uRainRate / 28.0, 0.0, 1.0);
            vec2 rip = rainRipples(worldXY, uTime, rNorm);
            float ripAmp = mix(0.22, 1.0, sPuddle) * smoothstep(0.0, 0.2, rNorm);
            ccWorld = normalize(vec3(rip.x * ripAmp, 1.0, -rip.y * ripAmp));
          }
          clearcoatNormal = normalize(mix(normal, normalize((viewMatrix * vec4(ccWorld, 0.0)).xyz), clamp(sPuddle * 0.95 + surfWet * 0.25, 0.0, 1.0)));
        }`,
      )
      .replace(
        "#include <lights_physical_fragment>",
        `#include <lights_physical_fragment>
        #ifdef USE_CLEARCOAT
          material.clearcoatF0 = vec3(0.02);
          material.clearcoat = clamp(max(surfWet * 0.42 + rut * passWet * 0.28, sPuddle * 0.98) * (1.0 - tint.a * uTintAmount * 0.5), 0.0, 1.0);
          material.clearcoatRoughness = clamp(mix(0.32, 0.04, clamp(sPuddle + surfWet * 0.25, 0.0, 1.0)), 0.04, 0.45);
        #endif`,
      )
      .replace(
        "#include <aomap_fragment>",
        `reflectedLight.indirectDiffuse *= mix(1.0, sAO, 0.88);
        reflectedLight.directDiffuse *= mix(1.0, sAO, 0.36);
        reflectedLight.indirectSpecular *= mix(1.0, sAO, 0.85);`,
      );
  };

  let cachedA = -1;
  let cachedB = -1;
  function syncMoisture(t) {
    const br = D.moistureBracket(t);
    if (br.idxA !== cachedA) {
      setWetness(moistTex, br.a, 0);
      cachedA = br.idxA;
    }
    if (br.idxB !== cachedB) {
      setWetness(moistTex, br.b, 1);
      cachedB = br.idxB;
    }
    uniforms.uMoistMix.value = br.f;
  }

  return { material, tintData, tintTex, uniforms, syncMoisture };
}

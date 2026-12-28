// Ground micro-details that ground the desert tomato field in reality: moisture-aware soil clods
// and desert pebbles (darkening & glossing with local soil wetness), sculpted fallen tomatoes,
// dry crop straw, and wind-swept semi-arid grass & furrow weeds synced to the unified WindField.
import * as THREE from "three";
import { at } from "./data.js";
import { makeNoise } from "./noise.js";
import { tomatoFruitGeometry } from "./plants.js";
import { RIDGE } from "./terrain.js";
import { WIND_GLSL } from "./wind.js";

/** A tuft of curved, tapering dryland grass blades, 1 unit tall; vertex colours run dark to golden tip. */
function tuftGeometry(rand, blades) {
  const pos = [];
  const col = [];
  const base = new THREE.Color(0x3a3d1e);
  const tip = new THREE.Color(0xb8a868);
  const c = new THREE.Color();
  for (let b = 0; b < blades; b++) {
    const a = rand() * Math.PI * 2;
    const lean = 0.28 + rand() * 0.5;
    const w = 0.032 + rand() * 0.024;
    const h = 0.55 + rand() * 0.45;
    const dx = Math.cos(a);
    const dz = Math.sin(a);
    const px = -dz;
    const pz = dx;
    const pt = (t, side) => {
      const bend = lean * t * t;
      const half = w * (1 - t) * 0.5;
      return [dx * bend + px * half * side, h * t, dz * bend + pz * half * side];
    };
    const steps = 3;
    for (let s = 0; s < steps; s++) {
      const t0 = s / steps;
      const t1 = (s + 1) / steps;
      const quad = [pt(t0, -1), pt(t0, 1), pt(t1, 1), pt(t0, -1), pt(t1, 1), pt(t1, -1)];
      for (const v of quad) {
        pos.push(...v);
        c.copy(base).lerp(tip, v[1] / h);
        col.push(c.r, c.g, c.b);
      }
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  geo.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
  geo.computeVertexNormals();
  return geo;
}

/** An angular organic soil clod or desert pebble. */
function lumpGeometry(rand) {
  const geo = new THREE.IcosahedronGeometry(1, 1);
  const p = geo.attributes.position;
  const bump = new Map();
  for (let i = 0; i < p.count; i++) {
    const k = `${p.getX(i).toFixed(3)},${p.getY(i).toFixed(3)},${p.getZ(i).toFixed(3)}`;
    if (!bump.has(k)) bump.set(k, 0.65 + rand() * 0.55);
    const f = bump.get(k);
    p.setXYZ(i, p.getX(i) * f, p.getY(i) * f * 0.55, p.getZ(i) * f);
  }
  geo.computeVertexNormals();
  return geo;
}

export function buildScatter(view, D, field, wind, { low = false } = {}) {
  const { S, F, LX, LY } = D;
  const n = makeNoise(S.seed * 13 + 5);
  const rand = n.rand;
  const density = low ? 0.35 : 1;
  const o = new THREE.Object3D();
  const colour = new THREE.Color();
  const nearest = (list, y) => list.reduce((d, v) => Math.min(d, Math.abs(y - v)), Infinity);
  const inTrack = (x, y) =>
    (x > 0.2 && x < LX - 0.2 && nearest(S.lanes_y, y) < 0.27) || Math.abs(x - F.headland / 2) < 0.45 || Math.abs(x - (LX - F.headland / 2)) < 0.45;
  const g = (x, y) => D.ground(x, y);
  const add = (mesh) => {
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    view.scene.add(mesh);
  };

  // Clods and desert pebbles that darken and gloss realistically with the live local soil moisture!
  {
    const want = Math.round(LX * LY * 14 * density);
    const clodMat = new THREE.MeshStandardMaterial({ roughness: 0.94 });
    clodMat.onBeforeCompile = (shader) => {
      shader.uniforms.uMoist = field.soilUniforms.uMoist;
      shader.uniforms.uMoistMix = field.soilUniforms.uMoistMix;
      shader.uniforms.uGridSize = field.soilUniforms.uGridSize;
      shader.uniforms.uRainWetness = field.soilUniforms.uRainWetness;
      shader.vertexShader = shader.vertexShader
        .replace("#include <common>", "#include <common>\nvarying vec2 vClodXY;")
        .replace(
          "#include <worldpos_vertex>",
          `#include <worldpos_vertex>
          vec3 cw = (modelMatrix * instanceMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
          vClodXY = vec2(cw.x, -cw.z);`,
        );
      shader.fragmentShader = shader.fragmentShader
        .replace(
          "#include <common>",
          `#include <common>
          uniform sampler2D uMoist;
          uniform float uMoistMix, uRainWetness;
          uniform vec2 uGridSize;
          varying vec2 vClodXY;`,
        )
        .replace(
          "#include <color_fragment>",
          `#include <color_fragment>
          vec2 cUv = clamp(vClodXY / uGridSize, 0.0, 1.0);
          vec2 cM = texture2D(uMoist, cUv).rg;
          float cVwc = mix(cM.x, cM.y, uMoistMix) * 0.5;
          float cWet = clamp(smoothstep(0.18, 0.40, cVwc) + uRainWetness * 0.55, 0.0, 1.0);
          vec3 cDark = pow(max(diffuseColor.rgb, vec3(0.002)), vec3(1.0 + 0.65 * cWet)) * (1.0 - 0.34 * cWet);
          diffuseColor.rgb = mix(diffuseColor.rgb, cDark, cWet);`,
        )
        .replace(
          "#include <roughnessmap_fragment>",
          `float roughnessFactor = mix(0.94, 0.36, clamp(uRainWetness * 0.8 + 0.25, 0.0, 1.0) * smoothstep(0.16, 0.38, cVwc + uRainWetness * 0.25));`,
        );
    };
    const lumps = new THREE.InstancedMesh(lumpGeometry(rand), clodMat, want);
    const pale = [0xd4c4a8, 0xc2b092, 0xdccfba, 0xb29e80].map((c) => new THREE.Color(c));
    const brown = [0x785338, 0x66452e, 0x876042, 0x583c28].map((c) => new THREE.Color(c));
    let i = 0;
    for (let tries = 0; i < want && tries < want * 6; tries++) {
      const x = 0.3 + rand() * (LX - 0.6);
      const y = 0.3 + rand() * (LY - 0.6);
      const dr = nearest(S.rows_y, y);
      const shoulder = dr > RIDGE.top - 0.05 && dr < RIDGE.base + 0.08;
      if (inTrack(x, y) || rand() > (shoulder ? 1 : 0.28)) continue;
      const stone = rand() < 0.36;
      const s = stone ? 0.008 + rand() * 0.02 : 0.012 + rand() * 0.03;
      o.position.copy(at(x, y, g(x, y) + s * 0.16));
      o.rotation.set(rand() * 3, rand() * 3, rand() * 3);
      o.scale.set(s, s, s);
      o.updateMatrix();
      lumps.setMatrixAt(i, o.matrix);
      const list = stone ? pale : brown;
      lumps.setColorAt(i++, colour.copy(list[Math.floor(rand() * list.length)]));
    }
    lumps.count = i;
    add(lumps);
  }

  // Fallen sculpted tomatoes on the ridge shoulders, gently squashed.
  {
    const want = Math.round(S.stems.length * 0.3);
    const fallen = new THREE.InstancedMesh(
      tomatoFruitGeometry(12),
      new THREE.MeshPhysicalMaterial({ roughness: 0.34, clearcoat: 0.6, clearcoatRoughness: 0.22 }),
      want,
    );
    const tones = [0xa82318, 0xc2381a, 0xd2641c, 0x872616, 0x8d9434].map((c) => new THREE.Color(c));
    for (let i = 0; i < want; i++) {
      const [sx, sy] = S.stems[Math.floor(rand() * S.stems.length)];
      const side = rand() < 0.5 ? -1 : 1;
      const x = sx + (rand() - 0.5) * 0.4;
      const y = sy + side * (RIDGE.top + rand() * 0.12);
      const s = 0.022 + rand() * 0.013;
      const squash = 0.6 + rand() * 0.32;
      o.position.copy(at(x, y, g(x, y) + s * squash * 0.65));
      o.rotation.set((rand() - 0.5) * 0.5, rand() * 6.28, (rand() - 0.5) * 0.5);
      o.scale.set(s, s * squash, s);
      o.updateMatrix();
      fallen.setMatrixAt(i, o.matrix);
      fallen.setColorAt(i, colour.copy(tones[Math.floor(rand() * tones.length)]).offsetHSL(0, -0.08 * rand(), -0.1 * rand()));
    }
    add(fallen);
  }

  // Sun-bleached dry straw and crop twigs on the ground.
  {
    const want = Math.round(LX * LY * 3.2 * density);
    const straw = new THREE.InstancedMesh(
      new THREE.CylinderGeometry(0.0024, 0.0024, 1, 3).rotateZ(Math.PI / 2),
      new THREE.MeshStandardMaterial({ color: 0xc5ae7e, roughness: 0.96 }),
      want,
    );
    let i = 0;
    for (let tries = 0; i < want && tries < want * 4; tries++) {
      const x = rand() * LX;
      const y = rand() * LY;
      if (inTrack(x, y)) continue;
      o.position.copy(at(x, y, g(x, y) + 0.004));
      o.rotation.set(0, rand() * 6.3, (rand() - 0.5) * 0.2);
      o.scale.set(0.06 + rand() * 0.16, 1, 1);
      o.updateMatrix();
      straw.setMatrixAt(i++, o.matrix);
    }
    straw.count = i;
    add(straw);
  }

  // Arid scrub grass & furrow weeds swaying synchronously with the unified WindField!
  const grassMat = new THREE.MeshPhysicalMaterial({
    vertexColors: true,
    side: THREE.DoubleSide,
    roughness: 0.84,
    sheen: 0.22,
    sheenColor: new THREE.Color(0xdcc894),
    sheenRoughness: 0.8,
  });
  grassMat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, wind.uniforms);
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", `#include <common>\n${WIND_GLSL}`)
      .replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>
        #ifdef USE_INSTANCING
          vec2 wp = vec2(instanceMatrix[3].x, instanceMatrix[3].z);
          vec2 wg = windGust(wp, wp.x * 1.1 + wp.y * 0.9);
          float bend = transformed.y * transformed.y;
          mat3 gInv = transpose(mat3(instanceMatrix));
          float gS2 = 1.0 / max(dot(instanceMatrix[0].xyz, instanceMatrix[0].xyz), 0.0001);
          vec3 wDisp = vec3(wg.x, -length(wg) * 0.25, wg.y) * 0.14 * bend;
          transformed += (gInv * wDisp) * gS2;
        #endif`,
      );
  };
  {
    const spots = [];
    const tryAdd = (x, y, scale) => {
      if (!inTrack(x, y)) spots.push([x, y, scale]);
    };
    // Semi-arid bunchgrass & dry weeds around the earthen bund and desert margins
    const outer = 7.5;
    const marginArea = (LX + 2 * outer) * (LY + 2 * outer) - LX * LY;
    for (let i = 0; i < marginArea * 18 * density; i++) {
      const x = -outer + rand() * (LX + 2 * outer);
      const y = -outer + rand() * (LY + 2 * outer);
      const out = Math.max(-x, x - LX, -y, y - LY);
      if (out < 0.25 || rand() > Math.min(0.85, out / 1.5)) continue;
      const patch = n.value2(x * 0.35, y * 0.35);
      if (patch < -0.15) continue; // clumpy natural semi-arid bunchgrass distribution
      tryAdd(x, y, 0.14 + rand() * 0.24 + 0.08 * Math.min(1, out / 4));
    }
    // Sparse hardy weeds on headlands and moist ridge shoulders
    for (let i = 0; i < LX * LY * 8 * density; i++) {
      const x = rand() * LX;
      const y = rand() * LY;
      const headland = x < F.headland || x > LX - F.headland;
      const dr = nearest(S.rows_y, y);
      const shoulder = dr > RIDGE.base - 0.08 && dr < RIDGE.base + 0.06;
      const clump = n.value2(x * 0.6, y * 0.6) > 0.18;
      if ((headland && clump && rand() < 0.45) || (shoulder && clump && rand() < 0.35)) tryAdd(x, y, 0.06 + rand() * 0.11);
    }
    const tufts = new THREE.InstancedMesh(tuftGeometry(rand, low ? 4 : 6), grassMat, spots.length);
    // Natural semi-arid olive, golden straw, and dusty green palette
    const tones = [0xe8dcac, 0xd8c88c, 0xc8cc94, 0xdfe2b4, 0xcab67c].map((c) => new THREE.Color(c));
    spots.forEach(([x, y, s], i) => {
      const out = Math.max(-x, x - LX, -y, y - LY);
      const h = out > 3.1 ? 0.0 : g(x, y);
      o.position.copy(at(x, y, h - 0.01));
      o.rotation.set(0, rand() * 6.3, 0);
      o.scale.set(s * 1.15, s, s * 1.15);
      o.updateMatrix();
      tufts.setMatrixAt(i, o.matrix);
      tufts.setColorAt(i, tones[Math.floor(rand() * tones.length)]);
    });
    add(tufts);
  }
  return {
    update() {
      // Wind is driven directly by shared wind.uniforms; kept for API compatibility.
    },
  };
}

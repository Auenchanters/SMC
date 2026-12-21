// Photorealistic GPU-animated rain streaks, ground/canopy splash crowns, continuous soil
// moisture updates, and scrub-safe surface wetness/ponding/atmosphere synchronization.
import * as THREE from "three";
import { mulberry } from "./data.js";

const BOX = 24; // m horizontal wrap box around the camera target
const TOP = 11; // m vertical wrap height

/** Create GPU-instanced velocity-stretched translucent rain streaks (1 draw call, zero CPU loop). */
function buildRainStreaks(count) {
  // Base vertical ribbon quad: x in [-0.5, 0.5] (width), y in [0, 1] (along velocity streak)
  const base = new THREE.PlaneGeometry(1, 1);
  base.translate(0, 0.5, 0);
  const geo = new THREE.InstancedBufferGeometry();
  geo.index = base.index;
  geo.attributes.position = base.attributes.position;
  geo.attributes.uv = base.attributes.uv;

  const rand = mulberry(421);
  const seeds = new Float32Array(count * 4); // x, y, z initial offsets + w speed/length seed
  for (let i = 0; i < count; i++) {
    seeds[i * 4] = (rand() - 0.5) * BOX;
    seeds[i * 4 + 1] = rand() * TOP;
    seeds[i * 4 + 2] = (rand() - 0.5) * BOX;
    seeds[i * 4 + 3] = 0.72 + rand() * 0.56;
  }
  geo.setAttribute("aSeed", new THREE.InstancedBufferAttribute(seeds, 4));
  geo.instanceCount = count;

  const uniforms = {
    uTime: { value: 0 },
    uCentre: { value: new THREE.Vector3() },
    uWindDir: { value: new THREE.Vector2(0.8, 0.5) },
    uWindSpeed: { value: 3.0 },
    uRateNorm: { value: 0 },
    uSunDir: { value: new THREE.Vector3(0.4, 0.8, 0.4) },
  };

  const mat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    uniforms,
    vertexShader: /* glsl */ `
      attribute vec4 aSeed;
      uniform float uTime, uWindSpeed, uRateNorm;
      uniform vec3 uCentre;
      uniform vec2 uWindDir;
      varying vec2 vUv;
      varying float vFade;
      varying float vGlint;

      void main() {
        vUv = uv;
        float spd = (10.5 + 3.2 * aSeed.w) * (0.85 + 0.35 * uRateNorm);
        // Wind-tilted fall velocity vector
        vec3 vel = vec3(uWindDir.x * uWindSpeed * 0.42, -spd, uWindDir.y * uWindSpeed * 0.42);
        vec3 dir = normalize(vel);
        // Seamless world-locked modulo wrap around camera target so camera motion feels physical
        vec3 raw = aSeed.xyz + vel * uTime;
        vec3 rel = vec3(
          mod(raw.x - uCentre.x + ${(BOX * 0.5).toFixed(1)}, ${BOX.toFixed(1)}) - ${(BOX * 0.5).toFixed(1)},
          mod(raw.y, ${TOP.toFixed(1)}),
          mod(raw.z - uCentre.z + ${(BOX * 0.5).toFixed(1)}, ${BOX.toFixed(1)}) - ${(BOX * 0.5).toFixed(1)}
        );
        vec3 worldPos = vec3(uCentre.x + rel.x, rel.y, uCentre.z + rel.z);
        // Billboard quad width perpendicular to both view direction and fall axis
        vec3 toCam = normalize(cameraPosition - worldPos);
        vec3 right = normalize(cross(toCam, dir));
        float streakLen = (0.28 + 0.24 * aSeed.w) * (0.75 + 0.55 * uRateNorm);
        float streakW = 0.0048 + 0.0028 * aSeed.w;
        vec3 finalPos = worldPos + right * (position.x * streakW) - dir * (position.y * streakLen);

        // Fade softly at top/bottom bounds and far camera edges
        float edgeH = smoothstep(0.05, 0.8, rel.y) * smoothstep(${TOP.toFixed(1)}, ${(TOP - 1.5).toFixed(1)}, rel.y);
        float camD = length(cameraPosition - worldPos);
        vFade = edgeH * smoothstep(0.35, 1.3, camD) * (1.0 - smoothstep(14.0, 22.0, camD));
        vGlint = 0.5 + 0.5 * abs(dot(toCam, dir));
        gl_Position = projectionMatrix * viewMatrix * vec4(finalPos, 1.0);
      }`,
    fragmentShader: /* glsl */ `
      uniform float uRateNorm;
      varying vec2 vUv;
      varying float vFade;
      varying float vGlint;
      void main() {
        // Soft radial width taper + bright leading droplet tip fading upward into motion blur
        float wx = 1.0 - abs(vUv.x - 0.5) * 2.0;
        float across = wx * wx;
        float along = smoothstep(0.0, 0.14, vUv.y) * smoothstep(1.0, 0.12, vUv.y);
        float tip = exp(-vUv.y * 5.5) * 0.65;
        float alpha = across * (along * 0.42 + tip * 0.55) * vFade * (0.35 + 0.45 * uRateNorm);
        if (alpha < 0.008) discard;
        vec3 col = mix(vec3(0.68, 0.74, 0.80), vec3(0.92, 0.96, 1.0), vGlint * 0.65 + tip * 0.5);
        gl_FragColor = vec4(col, alpha);
      }`,
  });

  const mesh = new THREE.Mesh(geo, mat);
  mesh.frustumCulled = false;
  mesh.visible = false;
  return { mesh, geo, uniforms, maxCount: count };
}

/** GPU-instanced raindrop splash crowns popping across ground & canopy around the camera. */
function buildRainSplashes(count, D) {
  const base = new THREE.PlaneGeometry(1, 1);
  base.rotateX(-Math.PI / 2);
  const geo = new THREE.InstancedBufferGeometry();
  geo.index = base.index;
  geo.attributes.position = base.attributes.position;
  geo.attributes.uv = base.attributes.uv;

  const rand = mulberry(883);
  const seeds = new Float32Array(count * 4);
  for (let i = 0; i < count; i++) {
    seeds[i * 4] = (rand() - 0.5) * 18;
    seeds[i * 4 + 1] = (rand() - 0.5) * 18;
    seeds[i * 4 + 2] = rand(); // phase offset
    seeds[i * 4 + 3] = 0.008 + rand() * 0.012; // strictly ground-hugging surface splash crowns
  }
  geo.setAttribute("aSplash", new THREE.InstancedBufferAttribute(seeds, 4));
  geo.instanceCount = count;

  const uniforms = {
    uTime: { value: 0 },
    uCentre: { value: new THREE.Vector3() },
    uRateNorm: { value: 0 },
    uGroundY: { value: 0.02 },
  };
  const mat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    uniforms,
    vertexShader: /* glsl */ `
      attribute vec4 aSplash;
      uniform float uTime, uRateNorm, uGroundY;
      uniform vec3 uCentre;
      varying vec2 vUv;
      varying float vLife;
      varying float vCamFade;
      void main() {
        vUv = uv;
        float life = fract(uTime * (3.2 + aSplash.z * 1.6) + aSplash.z * 9.7);
        vLife = life;
        float cycle = floor(uTime * (3.2 + aSplash.z * 1.6) + aSplash.z * 9.7);
        vec2 hop = vec2(fract(sin(cycle * 12.989 + aSplash.x) * 43758.5) - 0.5, fract(sin(cycle * 78.233 + aSplash.y) * 28461.3) - 0.5) * 16.0;
        vec3 org = vec3(uCentre.x + hop.x, uGroundY + aSplash.w, uCentre.z + hop.y);
        float camD = length(cameraPosition - org);
        vCamFade = smoothstep(1.15, 2.2, camD) * (1.0 - smoothstep(12.0, 18.0, camD));
        float radius = (0.016 + 0.048 * life) * (0.75 + 0.45 * uRateNorm);
        vec3 pos = org + vec3(position.x * radius, sin(life * 3.14159) * 0.014, position.z * radius);
        gl_Position = projectionMatrix * viewMatrix * vec4(pos, 1.0);
      }`,
    fragmentShader: /* glsl */ `
      uniform float uRateNorm;
      varying vec2 vUv;
      varying float vLife;
      varying float vCamFade;
      void main() {
        vec2 d = vUv * 2.0 - 1.0;
        float r = length(d);
        float ring = exp(-pow((r - (0.32 + 0.58 * vLife)) * 9.0, 2.0));
        float burst = (1.0 - vLife) * (1.0 - vLife);
        float alpha = ring * burst * vCamFade * (0.20 + 0.28 * uRateNorm) * smoothstep(1.0, 0.78, r);
        if (alpha < 0.008) discard;
        gl_FragColor = vec4(0.84, 0.90, 0.96, alpha);
      }`,
  });
  const mesh = new THREE.Mesh(geo, mat);
  mesh.frustumCulled = false;
  mesh.visible = false;
  return { mesh, geo, uniforms, maxCount: count };
}

export function createRain(view, D, field, wind, { low = false } = {}) {
  const streaks = buildRainStreaks(low ? 2400 : 7500);
  const splashes = buildRainSplashes(low ? 360 : 1200, D);
  view.skipGtao?.(streaks.mesh);
  view.skipGtao?.(splashes.mesh);
  view.scene.add(streaks.mesh, splashes.mesh);

  return {
    update(t, k, centre, simAnimSeconds) {
      const rs = D.rainStateAt(t);
      const dripWet = D.dripWetAt(t);
      const rateNorm = Math.min(1, rs.rate / 32);

      // Update continuous GPU soil moisture & wetness/puddle/ripple/drip uniforms
      field.syncMoisture(t);
      const u = field.soilUniforms;
      u.uTime.value = simAnimSeconds;
      u.uRainRate.value = rs.rate;
      u.uRainWetness.value = rs.wetness;
      u.uPonding.value = rs.ponding;
      u.uDripWet.value = dripWet;

      // Update diurnal sky, overcast storm clouds, fog, and arid dust haze
      const dryHaze = D.aridity * (1 - rs.cloud * 0.9) * (1 - rs.wetness * 0.7);
      view.setAtmosphere({
        t,
        cloud: rs.cloud,
        dryHaze,
        wallSeconds: simAnimSeconds,
        windDir: wind.dir,
      });

      // Rain streaks & ground/canopy splash crowns
      const raining = rs.rate > 0.05;
      streaks.mesh.visible = raining;
      splashes.mesh.visible = raining;
      if (raining) {
        const activeDrops = Math.max(400, Math.round(streaks.maxCount * Math.min(1, 0.22 + rateNorm * 0.85)));
        streaks.geo.instanceCount = activeDrops;
        streaks.uniforms.uTime.value = simAnimSeconds;
        streaks.uniforms.uCentre.value.copy(centre);
        streaks.uniforms.uWindDir.value.copy(wind.dir);
        streaks.uniforms.uWindSpeed.value = wind.speed;
        streaks.uniforms.uRateNorm.value = rateNorm;
        streaks.uniforms.uSunDir.value.copy(view.sunDir);

        splashes.geo.instanceCount = Math.max(120, Math.round(splashes.maxCount * Math.min(1, 0.25 + rateNorm * 0.8)));
        splashes.uniforms.uTime.value = simAnimSeconds;
        splashes.uniforms.uCentre.value.copy(centre);
        splashes.uniforms.uRateNorm.value = rateNorm;
        splashes.uniforms.uGroundY.value = D.ground ? D.ground(centre.x, -centre.z) + 0.015 : 0.02;
      }

      return { ...rs, dripWet };
    },
  };
}

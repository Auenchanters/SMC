// Atmospheric air-flow dust motes/ground wisps, rover wheel dry-dust plumes & wet mud flecks,
// probe borehole soil-crumb ejection, pressurized air-blast cleaning jet, and drip-tape droplets.
// Zero per-frame allocations: all pools use pre-allocated typed arrays and GPU point shaders.
import * as THREE from "three";
import { DIM } from "../rover-model.mjs";
import { at, mulberry } from "./data.js";
import { WIND_GLSL } from "./wind.js";

const MM = 0.001;
const HALF_BASE = (DIM.wheel.base / 2) * MM;
const HALF_TRACK = (DIM.wheel.track / 2) * MM;

/** System A: GPU-animated sunlit airborne desert dust motes & low-skimming ground wind wisps. */
function buildAirflowMotes(D, wind, count) {
  const rand = mulberry(D.S.seed * 53 + 19);
  const pos = new Float32Array(count * 3);
  const meta = new Float32Array(count * 3); // x = size, y = height band (0=ground wisp, 1=airborne), z = phase
  const spanX = D.LX + 10;
  const spanZ = D.LY + 10;
  for (let i = 0; i < count; i++) {
    pos[i * 3] = -5 + rand() * spanX;
    const isWisp = rand() < 0.35;
    pos[i * 3 + 1] = isWisp ? 0.06 + rand() * 0.25 : 0.25 + rand() * 2.6;
    pos[i * 3 + 2] = 5 - rand() * spanZ;
    meta[i * 3] = isWisp ? 26 + rand() * 34 : 5 + rand() * 8;
    meta[i * 3 + 1] = isWisp ? 0.0 : 1.0;
    meta[i * 3 + 2] = rand() * 6.283;
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  geo.setAttribute("aMeta", new THREE.BufferAttribute(meta, 3));

  const uniforms = {
    ...wind.uniforms,
    uBoxMin: { value: new THREE.Vector2(-5, -(D.LY + 5)) },
    uBoxSize: { value: new THREE.Vector2(spanX, spanZ) },
    uDustOpacity: { value: 0.45 },
    uPixelRatio: { value: Math.min(devicePixelRatio, 2) },
  };

  const mat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    uniforms,
    vertexShader: /* glsl */ `
      attribute vec3 aMeta;
      uniform vec2 uBoxMin, uBoxSize;
      uniform float uDustOpacity, uPixelRatio;
      varying float vIsWisp;
      varying float vAlpha;
      ${WIND_GLSL}
      void main() {
        vIsWisp = 1.0 - aMeta.y;
        // Advect particles continuously downwind with turbulent swirling eddies
        float driftSpd = mix(2.2, 1.35, aMeta.y) * (0.4 + 0.9 * uWindStrength);
        vec2 moved = position.xz + uWindDir * (uWindTime * driftSpd);
        moved.x = uBoxMin.x + mod(moved.x - uBoxMin.x, uBoxSize.x);
        moved.y = uBoxMin.y + mod(moved.y - uBoxMin.y, uBoxSize.y);
        vec2 eddy = windGust(moved, aMeta.z);
        float lift = sin(uWindTime * (1.2 + aMeta.y) + aMeta.z) * mix(0.06, 0.22, aMeta.y);
        vec3 wp = vec3(moved.x + eddy.x * 0.25, max(0.05, position.y + lift), moved.y + eddy.y * 0.25);

        vec4 mv = viewMatrix * vec4(wp, 1.0);
        float dist = max(0.8, -mv.z);
        gl_PointSize = clamp((aMeta.x * uPixelRatio) / (dist * 0.55), 1.5, 52.0);
        // Subtle sunlit presence: fade near camera & far horizon
        float distFade = smoothstep(0.6, 2.2, dist) * (1.0 - smoothstep(14.0, 28.0, dist));
        vAlpha = distFade * uDustOpacity * mix(0.16, 0.52, aMeta.y);
        gl_Position = projectionMatrix * mv;
      }`,
    fragmentShader: /* glsl */ `
      varying float vIsWisp;
      varying float vAlpha;
      void main() {
        vec2 c = gl_PointCoord * 2.0 - 1.0;
        float r2 = dot(c, c);
        if (r2 > 1.0) discard;
        // Ground wisps are ultra-soft misty puffs; sunlit dust motes have crisp warm cores
        float soft = pow(1.0 - r2, mix(2.0, 2.8, vIsWisp));
        vec3 col = mix(vec3(0.95, 0.87, 0.72), vec3(0.76, 0.62, 0.46), vIsWisp);
        gl_FragColor = vec4(col, soft * vAlpha);
      }`,
  });

  const pts = new THREE.Points(geo, mat);
  pts.frustumCulled = false;
  return { pts, uniforms };
}

/** System B: Pooled dynamic particle emitter (wheel dust, wet mud flecks, probe crumbs, air-blast jet). */
function buildInteractionPool(maxParticles) {
  const pos = new Float32Array(maxParticles * 3);
  const vel = new Float32Array(maxParticles * 3);
  const col = new Float32Array(maxParticles * 3);
  const size = new Float32Array(maxParticles);
  const alpha = new Float32Array(maxParticles);
  const age = new Float32Array(maxParticles);
  const life = new Float32Array(maxParticles);
  const drag = new Float32Array(maxParticles);
  const grav = new Float32Array(maxParticles);
  const grow = new Float32Array(maxParticles);
  age.fill(999);

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  geo.setAttribute("aColor", new THREE.BufferAttribute(col, 3));
  geo.setAttribute("aSize", new THREE.BufferAttribute(size, 1));
  geo.setAttribute("aAlpha", new THREE.BufferAttribute(alpha, 1));

  const uniforms = { uPixelRatio: { value: Math.min(devicePixelRatio, 2) } };
  const mat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    uniforms,
    vertexShader: /* glsl */ `
      attribute vec3 aColor;
      attribute float aSize, aAlpha;
      uniform float uPixelRatio;
      varying vec3 vColor;
      varying float vAlpha;
      void main() {
        vColor = aColor;
        vAlpha = aAlpha;
        vec4 mv = modelViewMatrix * vec4(position, 1.0);
        gl_PointSize = aAlpha > 0.004 ? clamp((aSize * uPixelRatio * 180.0) / max(0.5, -mv.z), 1.0, 96.0) : 0.0;
        gl_Position = projectionMatrix * mv;
      }`,
    fragmentShader: /* glsl */ `
      varying vec3 vColor;
      varying float vAlpha;
      void main() {
        if (vAlpha <= 0.004) discard;
        vec2 c = gl_PointCoord * 2.0 - 1.0;
        float r2 = dot(c, c);
        if (r2 > 1.0) discard;
        float falloff = pow(1.0 - r2, 1.9);
        gl_FragColor = vec4(vColor, falloff * vAlpha);
      }`,
  });

  const pts = new THREE.Points(geo, mat);
  pts.frustumCulled = false;
  let cursor = 0;

  function spawn(x, y, z, vx, vy, vz, r, g, b, sz, lt, a0, gr, dr, gw) {
    const i = cursor;
    cursor = (cursor + 1) % maxParticles;
    pos[i * 3] = x;
    pos[i * 3 + 1] = y;
    pos[i * 3 + 2] = z;
    vel[i * 3] = vx;
    vel[i * 3 + 1] = vy;
    vel[i * 3 + 2] = vz;
    col[i * 3] = r;
    col[i * 3 + 1] = g;
    col[i * 3 + 2] = b;
    size[i] = sz;
    alpha[i] = a0;
    age[i] = 0;
    life[i] = lt;
    grav[i] = gr;
    drag[i] = dr;
    grow[i] = gw;
  }

  function step(dt, wind, wallSeconds) {
    let any = false;
    for (let i = 0; i < maxParticles; i++) {
      if (age[i] >= life[i]) {
        if (alpha[i] > 0) {
          alpha[i] = 0;
          any = true;
        }
        continue;
      }
      any = true;
      age[i] += dt;
      const frac = Math.min(1, age[i] / life[i]);
      const o = i * 3;
      // Advect light dust/air particles with local wind; ballistic crumbs follow gravity
      const wv = wind.velocityAt(pos[o], pos[o + 2], wallSeconds);
      const airCouple = Math.max(0, 1 - Math.abs(grav[i]) * 0.2);
      vel[o] += (wv.vx * 0.45 - vel[o]) * Math.min(1, drag[i] * dt) * airCouple;
      vel[o + 2] += (wv.vz * 0.45 - vel[o + 2]) * Math.min(1, drag[i] * dt) * airCouple;
      vel[o + 1] += grav[i] * dt;
      pos[o] += vel[o] * dt;
      pos[o + 1] += vel[o + 1] * dt;
      pos[o + 2] += vel[o + 2] * dt;
      size[i] += grow[i] * dt;
      const fadeIn = Math.min(1, frac * 6);
      const fadeOut = (1 - frac) * (1 - frac);
      alpha[i] = fadeIn * fadeOut * (grav[i] < -3 ? 0.85 : 0.42);
    }
    if (any) {
      geo.attributes.position.needsUpdate = true;
      geo.attributes.aColor.needsUpdate = true;
      geo.attributes.aSize.needsUpdate = true;
      geo.attributes.aAlpha.needsUpdate = true;
    }
  }

  function reset() {
    age.fill(999);
    alpha.fill(0);
    cursor = 0;
    geo.attributes.aAlpha.needsUpdate = true;
  }

  return { pts, spawn, step, reset, uniforms };
}

/** System C: Glistening water droplets pulsing off drip-tape emitters during active irrigation. */
function buildDripDroplets(D) {
  const spacing = D.PHYS?.irrigation?.[0]?.emitter_spacing ?? 0.4;
  const x0 = D.F.headland - 0.1;
  const x1 = D.LX - D.F.headland + 0.1;
  const coords = [];
  for (const y of D.S.rows_y) {
    for (let x = x0; x <= x1; x += spacing) {
      const yy = y + Math.sin(x * 1.7 + y) * 0.03;
      const gy = D.ground(x, yy);
      coords.push(x, gy + 0.012, -yy);
    }
  }
  const count = coords.length / 3;
  const phase = new Float32Array(count);
  const rand = mulberry(D.S.seed * 71 + 3);
  for (let i = 0; i < count; i++) phase[i] = rand();

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(coords, 3));
  geo.setAttribute("aPhase", new THREE.BufferAttribute(phase, 1));
  const uniforms = {
    uTime: { value: 0 },
    uPixelRatio: { value: Math.min(devicePixelRatio, 2) },
  };
  const mat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    uniforms,
    vertexShader: /* glsl */ `
      attribute float aPhase;
      uniform float uTime, uPixelRatio;
      varying float vPulse;
      void main() {
        float cyc = fract(uTime * 1.35 + aPhase * 7.1);
        float drop = cyc * cyc * 0.014;
        vPulse = sin(cyc * 3.14159);
        vec3 wp = position - vec3(0.0, drop, 0.0);
        vec4 mv = modelViewMatrix * vec4(wp, 1.0);
        gl_PointSize = clamp((4.5 * uPixelRatio) / max(0.35, -mv.z), 1.5, 11.0);
        gl_Position = projectionMatrix * mv;
      }`,
    fragmentShader: /* glsl */ `
      varying float vPulse;
      void main() {
        vec2 c = gl_PointCoord * 2.0 - 1.0;
        float r2 = dot(c, c);
        if (r2 > 1.0) discard;
        float spec = pow(1.0 - r2, 1.8);
        gl_FragColor = vec4(0.82, 0.92, 1.0, spec * (0.3 + 0.65 * vPulse));
      }`,
  });
  const pts = new THREE.Points(geo, mat);
  pts.visible = false;
  return { pts, uniforms };
}

export function createParticles(view, D, wind, { low = false } = {}) {
  const motes = buildAirflowMotes(D, wind, low ? 180 : 560);
  const pool = buildInteractionPool(low ? 180 : 480);
  const drips = buildDripDroplets(D);
  view.scene.add(motes.pts, pool.pts, drips.pts);

  const rand = mulberry(D.S.seed * 97 + 41);
  let wheelAccum = 0;
  let probeAccum = 0;

  return {
    reset() {
      wheelAccum = 0;
      probeAccum = 0;
      pool.reset();
    },
    update({ t, dt, simAnimSeconds, here, state, rainState, roverVisible }) {
      const pr = view.renderer.getPixelRatio();
      motes.uniforms.uPixelRatio.value = pr;
      pool.uniforms.uPixelRatio.value = pr;
      drips.uniforms.uPixelRatio.value = pr;

      // Ambient wind-borne dust & desert wisps: strongest in arid windy air, washed down by rain
      const wetSuppress = 1 - Math.min(1, (rainState?.wetness ?? 0) * 1.25);
      motes.uniforms.uDustOpacity.value = (0.28 + D.aridity * 0.45) * wetSuppress * Math.min(1.4, 0.55 + wind.strength * 0.7);
      motes.pts.visible = motes.uniforms.uDustOpacity.value > 0.02;

      // Active drip emitter water droplets (coupled to envTime so pause freezes droplets)
      const dripping = D.dripAt(t);
      drips.pts.visible = dripping;
      if (dripping) drips.uniforms.uTime.value = simAnimSeconds;

      // Emit wheel dust / mud spray when rover is rolling
      const spd = Math.abs(here.speed ?? 0);
      if (roverVisible && spd > 0.05 && dt > 0) {
        const vwc = D.moistureAt(here.x, here.y, t);
        const wet = Math.min(1, Math.max(0, (vwc - 0.16) / 0.20 + (rainState?.wetness ?? 0) * 0.5));
        wheelAccum = Math.min(8, wheelAccum + dt * spd * (low ? 18 : 42));
        const c = Math.cos(here.th);
        const s = Math.sin(here.th);
        const dirSign = here.speed >= 0 ? -1 : 1; // dust trails behind direction of travel
        let spawned = 0;
        while (wheelAccum >= 1 && spawned < 8) {
          wheelAccum -= 1;
          spawned++;
          const side = rand() < 0.5 ? 1 : -1;
          const axle = rand() < 0.65 ? -HALF_BASE : HALF_BASE;
          const wx = here.x + c * axle - s * side * HALF_TRACK;
          const wy = here.y + s * axle + c * side * HALF_TRACK;
          const gh = D.ground(wx, wy);
          const p3 = at(wx, wy, gh + 0.025);
          if (wet < 0.52) {
            // Warm sunlit dry desert dust puff rising & drifting downwind
            const puffSpd = (0.18 + rand() * 0.35) * spd;
            const vx = c * dirSign * puffSpd + (rand() - 0.5) * 0.25;
            const vz = -s * dirSign * puffSpd + (rand() - 0.5) * 0.25;
            const vy = 0.12 + rand() * 0.24;
            pool.spawn(p3.x, p3.y, p3.z, vx, vy, vz, 0.72, 0.58, 0.44, 0.055 + rand() * 0.04, 0.75 + rand() * 0.7, 0.38, 0.08, 2.2, 0.22);
          } else {
            // Wet soil dark mud flecks arcing ballistically off spinning chevron treads
            const kick = (0.55 + rand() * 0.75) * Math.max(0.4, spd);
            const vx = c * dirSign * kick + (rand() - 0.5) * 0.3;
            const vz = -s * dirSign * kick + (rand() - 0.5) * 0.3;
            const vy = 0.42 + rand() * 0.45;
            pool.spawn(p3.x, p3.y, p3.z, vx, vy, vz, 0.22, 0.15, 0.10, 0.016 + rand() * 0.012, 0.28 + rand() * 0.18, 0.85, -7.8, 0.4, 0.0);
          }
        }
      }

      // Emit probe insertion soil crumbs & air-blast cleaning jet
      if (roverVisible && state && dt > 0) {
        const sx = state.stop.x;
        const sy = state.stop.y;
        const gh = D.ground(sx, sy);
        if (state.phase === "inserting") {
          probeAccum = Math.min(8, probeAccum + dt * (low ? 16 : 36));
          let spawned = 0;
          while (probeAccum >= 1 && spawned < 8) {
            probeAccum -= 1;
            spawned++;
            const a = rand() * Math.PI * 2;
            const p3 = at(sx + Math.cos(a) * 0.025, sy + Math.sin(a) * 0.025, gh + 0.015);
            const vRad = 0.16 + rand() * 0.28;
            pool.spawn(p3.x, p3.y, p3.z, Math.cos(a) * vRad, 0.32 + rand() * 0.35, -Math.sin(a) * vRad, 0.34, 0.24, 0.16, 0.015 + rand() * 0.012, 0.28 + rand() * 0.16, 0.85, -8.5, 0.5, 0.0);
          }
        } else if (state.phase === "air blast") {
          probeAccum = Math.min(10, probeAccum + dt * (low ? 28 : 65));
          const p3 = at(sx, sy, gh + 0.24);
          let spawned = 0;
          while (probeAccum >= 1 && spawned < 10) {
            probeAccum -= 1;
            spawned++;
            const a = rand() * Math.PI * 2;
            const jet = 0.9 + rand() * 1.1;
            pool.spawn(p3.x, p3.y, p3.z, Math.cos(a) * jet, (rand() - 0.5) * 0.35, -Math.sin(a) * jet, 0.78, 0.72, 0.62, 0.032 + rand() * 0.025, 0.38 + rand() * 0.28, 0.42, 0.1, 3.2, 0.26);
          }
        } else {
          probeAccum = 0;
        }
      } else if (!state) {
        probeAccum = 0;
      }

      if (dt > 0) pool.step(Math.min(0.05, dt), wind, simAnimSeconds);
    },
  };
}

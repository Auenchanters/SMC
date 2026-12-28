// Single-source-of-truth spatio-temporal Wind & Air Flow controller.
// Drives tomato canopies, leaf shadows, grass tufts, fluttering survey flags, distant trees,
// slanted rain streaks, and wind-borne desert dust motes/plumes synchronously via shared uniforms.
import * as THREE from "three";

export const WIND_GLSL = /* glsl */ `
uniform float uWindTime;
uniform float uWindStrength;
uniform vec2 uWindDir;

// Coherent rolling spatial gust front traveling downwind across the field + cross-wind eddy.
vec2 windGust(vec2 xz, float phase) {
  float proj = dot(xz, uWindDir);
  float crossP = dot(xz, vec2(-uWindDir.y, uWindDir.x));
  float t = uWindTime;
  float front = sin(proj * 0.28 - t * (0.72 + uWindStrength * 0.32) + phase) * 0.58
              + sin(proj * 0.62 - t * 1.28 + crossP * 0.35 + phase * 0.6) * 0.28
              + sin(crossP * 1.05 + t * 1.75 + phase * 1.4) * 0.14;
  float push = (0.30 + 0.70 * front) * uWindStrength;
  vec2 perp = vec2(-uWindDir.y, uWindDir.x) * sin(t * 1.05 + proj * 0.45 + phase) * 0.14 * uWindStrength;
  return uWindDir * push + perp;
}
`;

export function createWind(D) {
  // Deterministic prevailing wind direction from the survey seed (raking slightly across rows)
  const baseAngle = 0.42 + ((D.S.seed * 137) % 100) * 0.012;
  const dir = new THREE.Vector2(Math.cos(baseAngle), Math.sin(baseAngle)).normalize();
  const baseSpeed = 1.8 + D.aridity * 2.2; // m/s: ~2.1 m/s calm demo, ~4.0 m/s hot arid afternoon

  const uniforms = {
    uWindTime: { value: 0 },
    uWindDir: { value: dir },
    uWindStrength: { value: 0.35 },
    uSurfaceWetness: { value: 0 },
  };

  let curSpeed = baseSpeed;
  let curStrength = 0.35;

  function update(simAnimSeconds, rainState) {
    const cloud = rainState?.cloud ?? 0;
    const rate = rainState?.rate ?? 0;
    // Slight organic wind-direction meander over playback-coupled environment time
    const drift = Math.sin(simAnimSeconds * 0.06) * 0.16 + Math.sin(simAnimSeconds * 0.14) * 0.06;
    const ang = baseAngle + drift;
    dir.set(Math.cos(ang), Math.sin(ang));

    // Storm gusts ramp wind speed cleanly during rain/monsoon
    const stormBoost = cloud * 2.6 + Math.min(2.8, rate * 0.06);
    const gustPulse = 0.84 + 0.24 * Math.sin(simAnimSeconds * 0.28) + 0.12 * Math.sin(simAnimSeconds * 0.68 + 1.4);
    curSpeed = (baseSpeed + stormBoost) * gustPulse;
    curStrength = THREE.MathUtils.clamp(curSpeed / 5.4, 0.18, 1.35);

    uniforms.uWindTime.value = simAnimSeconds;
    uniforms.uWindStrength.value = curStrength;
    uniforms.uSurfaceWetness.value = rainState?.wetness ?? 0;
  }

  /** CPU-side wind velocity (m/s in three.js XZ plane) at world (x, z) for dust & splash physics. */
  function velocityAt(x, z, simAnimSeconds) {
    const proj = x * dir.x + z * dir.y;
    const g = 0.72 + 0.34 * Math.sin(proj * 0.28 - simAnimSeconds * (0.72 + curStrength * 0.32));
    const spd = curSpeed * g;
    return { vx: dir.x * spd, vz: dir.y * spd, speed: spd };
  }

  return {
    uniforms,
    dir,
    update,
    velocityAt,
    get speed() {
      return curSpeed;
    },
    get strength() {
      return curStrength;
    },
  };
}

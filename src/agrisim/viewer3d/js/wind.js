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
  float front = sin(proj * 0.32 - t * (1.45 + uWindStrength * 0.75) + phase) * 0.54
              + sin(proj * 0.74 - t * 2.65 + crossP * 0.42 + phase * 0.6) * 0.30
              + sin(crossP * 1.35 + t * 3.8 + phase * 1.4) * 0.16;
  float push = (0.36 + 0.64 * front) * uWindStrength;
  vec2 perp = vec2(-uWindDir.y, uWindDir.x) * sin(t * 2.15 + proj * 0.55 + phase) * 0.18 * uWindStrength;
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

  function update(wallSeconds, rainState) {
    const cloud = rainState?.cloud ?? 0;
    const rate = rainState?.rate ?? 0;
    // Slight organic wind-direction meander over time
    const drift = Math.sin(wallSeconds * 0.11) * 0.18 + Math.sin(wallSeconds * 0.27) * 0.08;
    const ang = baseAngle + drift;
    dir.set(Math.cos(ang), Math.sin(ang));

    // Storm gusts ramp wind speed cleanly during rain/monsoon
    const stormBoost = cloud * 3.4 + Math.min(4.0, rate * 0.08);
    const gustPulse = 0.82 + 0.32 * Math.sin(wallSeconds * 0.52) + 0.18 * Math.sin(wallSeconds * 1.29 + 1.4);
    curSpeed = (baseSpeed + stormBoost) * gustPulse;
    curStrength = THREE.MathUtils.clamp(curSpeed / 5.2, 0.22, 1.85);

    uniforms.uWindTime.value = wallSeconds;
    uniforms.uWindStrength.value = curStrength;
    uniforms.uSurfaceWetness.value = rainState?.wetness ?? 0;
  }

  /** CPU-side wind velocity (m/s in three.js XZ plane) at world (x, z) for dust & splash physics. */
  function velocityAt(x, z, wallSeconds) {
    const proj = x * dir.x + z * dir.y;
    const g = 0.72 + 0.38 * Math.sin(proj * 0.32 - wallSeconds * (1.45 + curStrength * 0.75));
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

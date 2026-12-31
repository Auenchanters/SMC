// The survey being replayed: scene.json (written by `agrisim run --view`) plus everything derived
// from it that the other modules share. Nothing here draws.
// World frame: agrisim x along the rows, y across, metres. three.js: x = x, y = up, z = -y.
import * as THREE from "three";
import { DIM, cycle, probeAt } from "../rover-model.mjs";

export const at = (x, y, h = 0) => new THREE.Vector3(x, h, -y);
export const pct = (v) => `${(v * 100).toFixed(1)}%`;
export const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a));

const sharedLoader = new THREE.TextureLoader();
const baseTextures = new Map();
/** Cached TextureLoader wrapper: one HTTP fetch and decoded image per path, independent repeat/wrap. */
export function loadTex(renderer, path, { srgb = false, repeat = null } = {}) {
  let base = baseTextures.get(path);
  if (!base) {
    base = sharedLoader.load(path);
    baseTextures.set(path, base);
  }
  const tex = repeat ? base.clone() : base;
  if (repeat) {
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(repeat[0], repeat[1]);
    tex.needsUpdate = true;
  }
  if (srgb) tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = renderer.capabilities.getMaxAnisotropy();
  return tex;
}

/** A seeded random stream, so the scenery looks the same on every load. */
export function mulberry(seed) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export async function loadSurvey(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const S = await res.json();
  const F = S.field;

  // Path: times, poses, distance driven, signed ground speed and how far each wheel side has rolled.
  const P = S.path;
  const track = DIM.wheel.track / 1000;
  const dist = new Float64Array(P.t.length);
  const rollL = new Float64Array(P.t.length);
  const rollR = new Float64Array(P.t.length);
  const speed = new Float32Array(P.t.length);
  for (let i = 1; i < P.t.length; i++) {
    const dx = P.x[i] - P.x[i - 1];
    const dy = P.y[i] - P.y[i - 1];
    const dt = P.t[i] - P.t[i - 1];
    const dth = wrap(P.th[i] - P.th[i - 1]);
    const mid = P.th[i - 1] + dth / 2;
    const ds = dx * Math.cos(mid) + dy * Math.sin(mid); // negative when reversing
    dist[i] = dist[i - 1] + Math.hypot(dx, dy);
    rollL[i] = rollL[i - 1] + ds - (dth * track) / 2;
    rollR[i] = rollR[i - 1] + ds + (dth * track) / 2;
    speed[i] = dt > 1e-4 && dt < 1.0 ? ds / dt : 0;
  }
  function pathAt(t) {
    let lo = 0;
    let hi = P.t.length - 1;
    if (t <= P.t[0]) hi = 0;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (P.t[mid] <= t) lo = mid;
      else hi = mid;
    }
    const span = P.t[hi] - P.t[lo];
    const f = span > 0 ? Math.min(1, Math.max(0, (t - P.t[lo]) / span)) : 0;
    const mix = (a) => a[lo] + (a[hi] - a[lo]) * f;
    const moving = span > 1e-4 && span < 1.0;
    return {
      x: mix(P.x),
      y: mix(P.y),
      th: P.th[lo] + wrap(P.th[hi] - P.th[lo]) * f,
      dist: mix(dist),
      rollL: mix(rollL),
      rollR: mix(rollR),
      speed: moving ? speed[hi] : 0,
      index: hi,
    };
  }

  // Probe stops: the rover stands still for `ins` seconds and the reading is final at probe.t.
  // One dry cycle of the hardware model (21.3 s in rover-v3) is played over that window.
  const ins = S.probe_time_s;
  const v5 = S.rover?.visual_model === "v5" ? await import("./v5-cycle.js") : null;
  const C = v5?.timing ?? cycle();
  const probePosition = v5?.probePosition ?? probeAt;
  const stops = S.probes.map((p, i) => ({ ...p, i, start: p.t - ins, reveal: p.t - ins + (ins * C.t3) / C.t6 }));
  function stopAt(t) {
    for (const s of stops) if (t >= s.start && t < s.t) return { stop: s, ...probePosition(((t - s.start) / ins) * C.t6) };
    return null;
  }

  // Continuous moisture timeline: prefer weather_t / weather_vwc (every weather step), else truth_k, else static truth.
  let mTimes;
  let mGrids;
  if (S.weather_t?.length && S.weather_vwc?.length) {
    mTimes = S.weather_t;
    mGrids = S.weather_vwc;
  } else if (S.truth_k?.length) {
    mTimes = [0, ...S.probes.map((p) => p.t)];
    mGrids = S.truth_k;
  } else {
    mTimes = [0];
    mGrids = [S.truth];
  }

  function moistureBracket(t) {
    const n = mTimes.length;
    if (n <= 1 || t <= mTimes[0]) return { idxA: 0, idxB: 0, a: mGrids[0], b: mGrids[0], f: 0 };
    if (t >= mTimes[n - 1]) return { idxA: n - 1, idxB: n - 1, a: mGrids[n - 1], b: mGrids[n - 1], f: 0 };
    let lo = 0;
    let hi = n - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (mTimes[mid] <= t) lo = mid;
      else hi = mid;
    }
    const span = mTimes[hi] - mTimes[lo];
    const f = span > 1e-6 ? Math.min(1, Math.max(0, (t - mTimes[lo]) / span)) : 0;
    return { idxA: lo, idxB: hi, a: mGrids[lo], b: mGrids[hi], f };
  }

  const G = S.grid;
  function sampleGrid(grid, x, y) {
    const fx = Math.min(G.nx - 1, Math.max(0, x / G.res - 0.5));
    const fy = Math.min(G.ny - 1, Math.max(0, y / G.res - 0.5));
    const x0 = Math.min(G.nx - 2, Math.floor(fx));
    const y0 = Math.min(G.ny - 2, Math.floor(fy));
    const tx = fx - x0;
    const ty = fy - y0;
    const g00 = (grid[y0 * G.nx + x0] ?? 250) / 1000;
    const g10 = (grid[y0 * G.nx + x0 + 1] ?? 250) / 1000;
    const g01 = (grid[(y0 + 1) * G.nx + x0] ?? 250) / 1000;
    const g11 = (grid[(y0 + 1) * G.nx + x0 + 1] ?? 250) / 1000;
    return (g00 * (1 - tx) + g10 * tx) * (1 - ty) + (g01 * (1 - tx) + g11 * tx) * ty;
  }

  function moistureAt(x, y, t) {
    const br = moistureBracket(t);
    const va = sampleGrid(br.a, x, y);
    if (br.f <= 1e-4 || br.idxA === br.idxB) return va;
    return va + (sampleGrid(br.b, x, y) - va) * br.f;
  }

  const rainAt = (t) => (S.rain ?? []).reduce((r, e) => r + (t >= e.start_s && t < e.start_s + e.duration_s ? e.rate_mm_per_h : 0), 0);
  const dripAt = (t) => (S.physics?.irrigation ?? []).some((e) => t >= e.start_s && t < e.start_s + e.duration_s);
  const hourAt = (t) => ((S.physics?.start_hour ?? 0) + t / 3600) % 24;
  function et0At(t) {
    const P = S.physics;
    if (!P) return S.evap_mm_per_h ?? 0.3;
    if (!P.diurnal) return (P.et0_mm_per_day * P.kc) / 24;
    const h = ((P.start_hour + t / 3600) % 24) - 6;
    return h > 0 && h < 12 ? ((P.et0_mm_per_day * P.kc * Math.PI) / 24) * Math.sin((Math.PI * h) / 12) : 0;
  }

  /** Scrub-safe analytical drip wetting strength (0..1): ramps up during irrigation, decays slowly after. */
  function dripWetAt(t) {
    const list = S.physics?.irrigation ?? [];
    let best = 0;
    for (const e of list) {
      if (t < e.start_s) continue;
      const end = e.start_s + e.duration_s;
      if (t <= end) {
        best = Math.max(best, Math.min(1, (t - e.start_s) / 90 + 0.15));
      } else {
        best = Math.max(best, Math.exp(-(t - end) / 1200));
      }
    }
    return best;
  }

  /** Scrub-safe analytical rain surface wetness (0..1), ponding (0..1), and storm cloud cover (0..1). */
  function rainStateAt(t) {
    const events = S.rain ?? [];
    if (!events.length) return { rate: 0, wetness: 0, ponding: 0, cloud: 0 };
    const rate = rainAt(t);
    const evap = Math.max(0.2, et0At(t));
    // Drying half-life scales inversely with evapotranspiration rate
    const dryTau = 900 / Math.max(0.4, evap * 1.4);
    const drainTau = 420;
    let wetness = 0;
    let ponding = 0;
    let cloud = 0;
    for (const e of events) {
      const start = e.start_s;
      const end = e.start_s + e.duration_s;
      // Cloud builds 180s before shower starts and clears 240s after
      const cIn = THREE.MathUtils.smoothstep(t, start - 180, start + 35);
      const cOut = 1 - THREE.MathUtils.smoothstep(t, end - 20, end + 240);
      const cPeak = Math.min(1, 0.45 + e.rate_mm_per_h / 35);
      cloud = Math.max(cloud, cIn * cOut * cPeak);

      if (t <= start) continue;
      const elapsed = Math.min(t, end) - start;
      const after = Math.max(0, t - end);
      const gain = 1 - Math.exp(-(elapsed * Math.max(6, e.rate_mm_per_h)) / 1800);
      const w = gain * Math.exp(-after / dryTau);
      const pondRate = Math.max(0, e.rate_mm_per_h - 6) / 30;
      const pGain = Math.min(1, (1 - Math.exp(-(elapsed * (0.4 + pondRate)) / 240)) * Math.min(1, 0.35 + pondRate * 0.8));
      const p = pGain * Math.exp(-after / drainTau);
      wetness = Math.min(1, wetness + w * (1 - wetness * 0.5));
      ponding = Math.min(1, ponding + p * (1 - ponding * 0.5));
    }
    return { rate, wetness, ponding, cloud };
  }

  // Scenario dryness / arid-heat indicator (higher on hot_afternoon or very dry fields)
  const meanTruth = S.truth.reduce((s, v) => s + (v ?? 250), 0) / Math.max(1, S.truth.length) / 1000;
  const evapHint = S.evap_mm_per_h ?? (S.physics ? S.physics.et0_mm_per_day / 12 : 0.35);
  const aridity = THREE.MathUtils.clamp((0.28 - meanTruth) * 3.0 + (evapHint - 0.35) * 0.85, 0.12, 1.0);

  return {
    S,
    F,
    LX: F.length_x,
    LY: F.width_y,
    N: S.probes.length,
    DRY: S.dry_threshold,
    T_END: P.t[P.t.length - 1],
    CENTRE: at(F.length_x / 2, F.width_y / 2),
    path: P,
    dist,
    pathAt,
    stops,
    stopAt,
    readingsBy: (t) => {
      let c = 0;
      for (let i = 0; i < stops.length; i++) if (stops[i].reveal <= t) c++;
      return c;
    },
    truthAt: (k) => (S.truth_k ? S.truth_k[k] : S.truth),
    moistureBracket,
    moistureAt,
    rainAt,
    rainStateAt,
    PHYS: S.physics ?? null,
    dripAt,
    dripWetAt,
    hourAt,
    et0At,
    aridity,
    rand: mulberry(S.seed * 7919 + 11),
  };
}

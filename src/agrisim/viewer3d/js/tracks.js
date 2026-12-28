// Dynamic terramechanics deformation buffer: real-time progressive wheel ruts, raised lateral
// displaced soil berms, moisture-dependent sinkage & compaction, and probe insertion boreholes.
//
// Synced cleanly to mission time `t` (scrub-safe): moving forward stamps only newly driven wheel
// segments (< 0.1 ms/frame); scrubbing backward rebuilds cleanly from 0..here.index (< 1.5 ms).
//
// RGBA DataTexture channels (field-aligned [0..LX, 0..LY]):
//   R = rut sinkage depth (0..1 -> up to 2.6 cm depression)
//   G = displaced lateral soil berm height (0..1 -> up to 1.1 cm ridge along tire edges)
//   B = compaction & soil wetness at pass time (wet passes compress glossy dark mud; dry crumbles)
//   A = probe borehole crater & disturbed spoil zone
import * as THREE from "three";
import { DIM } from "../rover-model.mjs";

const MM = 0.001;
const HALF_BASE = (DIM.wheel.base / 2) * MM;
const HALF_TRACK = (DIM.wheel.track / 2) * MM;
const TYRE_HALF_W = (DIM.wheel.w / 2) * MM;

export function createTracks(D, { low = false } = {}) {
  const { LX, LY, path: P, stops } = D;
  // ~4 cm/px on Medium/High, ~10 cm/px on Low — sharp enough for distinct tyre treads & berms.
  const ppu = low ? 10 : 24;
  const W = Math.min(1024, Math.max(128, Math.round(LX * ppu)));
  const H = Math.min(1024, Math.max(128, Math.round(LY * ppu)));
  const data = new Uint8Array(W * H * 4);
  const texture = new THREE.DataTexture(data, W, H, THREE.RGBAFormat);
  texture.magFilter = THREE.LinearFilter;
  texture.minFilter = THREE.LinearFilter;
  texture.wrapS = THREE.ClampToEdgeWrapping;
  texture.wrapT = THREE.ClampToEdgeWrapping;
  texture.flipY = false;

  const invX = (W - 1) / LX;
  const invY = (H - 1) / LY;
  const pxPerM = Math.max(invX, invY);
  const wheelR = TYRE_HALF_W + 0.012; // contact footprint half-width
  const bermOuter = wheelR + 0.055; // raised displaced soil shoulders outside the tyre

  /** Stamp one wheel contact disc at field (wx, wy) with moisture-dependent depth & berm. */
  function stampWheel(wx, wy, vwc) {
    if (wx < -0.2 || wx > LX + 0.2 || wy < -0.2 || wy > LY + 0.2) return;
    // Bekker-Wong terramechanics intuition: moist/wet loam yields ~2x deeper than hard dry soil.
    const wetNorm = Math.min(1, Math.max(0, (vwc - 0.10) / 0.30));
    const sinkStrength = 0.42 + 0.56 * wetNorm; // 0.42 dry .. 0.98 wet mud
    const bermStrength = 0.52 + 0.42 * wetNorm;
    const compByte = Math.round((0.18 + 0.82 * wetNorm) * 255);

    const cx = wx * invX;
    const cy = wy * invY;
    const radPx = Math.ceil(bermOuter * pxPerM) + 1;
    const x0 = Math.max(0, Math.floor(cx - radPx));
    const x1 = Math.min(W - 1, Math.ceil(cx + radPx));
    const y0 = Math.max(0, Math.floor(cy - radPx));
    const y1 = Math.min(H - 1, Math.ceil(cy + radPx));

    for (let py = y0; py <= y1; py++) {
      const dy = py / invY - wy;
      const dy2 = dy * dy;
      const row = py * W;
      for (let px = x0; px <= x1; px++) {
        const dx = px / invX - wx;
        const d = Math.sqrt(dx * dx + dy2);
        if (d >= bermOuter) continue;
        const o = (row + px) * 4;
        if (d < wheelR) {
          // Smooth flat-bottomed tyre trough profile
          const u = d / wheelR;
          const profile = 1 - u * u * u * u;
          const targetR = Math.min(255, Math.round(profile * sinkStrength * 255));
          // Repeated passes compress soil slightly deeper asymptotically
          const curR = data[o];
          data[o] = curR < targetR ? targetR : Math.min(255, curR + Math.round((targetR - curR * 0.72) * 0.18));
          // Compaction flattens any existing berm directly under the tyre
          data[o + 1] = Math.round(data[o + 1] * (1 - profile * 0.85));
          if (compByte > data[o + 2]) data[o + 2] = compByte;
        } else {
          // Displaced lateral soil berm peaking right outside the tyre sidewall
          const u = (d - wheelR) / (bermOuter - wheelR);
          const ridge = Math.sin(u * Math.PI) * bermStrength;
          const bVal = Math.min(255, Math.round(ridge * 255));
          // Do not raise berm inside an already deep rut
          if (data[o] < 60 && bVal > data[o + 1]) data[o + 1] = bVal;
        }
      }
    }
  }

  /** Stamp all 4 rover wheels along path segment (i-1 -> i). */
  function stampSegment(i) {
    const x0 = P.x[i - 1];
    const y0 = P.y[i - 1];
    const th0 = P.th[i - 1];
    const x1 = P.x[i];
    const y1 = P.y[i];
    const th1 = P.th[i];
    const dist = Math.hypot(x1 - x0, y1 - y0);
    if (dist < 1e-4) return false;
    const tMid = 0.5 * (P.t[i - 1] + P.t[i]);
    const vwc = D.moistureAt(0.5 * (x0 + x1), 0.5 * (y0 + y1), tMid);
    const steps = Math.max(1, Math.ceil(dist / 0.032));
    const dth = Math.atan2(Math.sin(th1 - th0), Math.cos(th1 - th0));
    for (let s = 1; s <= steps; s++) {
      const f = s / steps;
      const x = x0 + (x1 - x0) * f;
      const y = y0 + (y1 - y0) * f;
      const th = th0 + dth * f;
      const c = Math.cos(th);
      const sn = Math.sin(th);
      // Front-left, front-right, rear-left, rear-right wheel footprints
      stampWheel(x + c * HALF_BASE - sn * HALF_TRACK, y + sn * HALF_BASE + c * HALF_TRACK, vwc);
      stampWheel(x + c * HALF_BASE + sn * HALF_TRACK, y + sn * HALF_BASE - c * HALF_TRACK, vwc);
      stampWheel(x - c * HALF_BASE - sn * HALF_TRACK, y - sn * HALF_BASE + c * HALF_TRACK, vwc);
      stampWheel(x - c * HALF_BASE + sn * HALF_TRACK, y - sn * HALF_BASE - c * HALF_TRACK, vwc);
    }
    return true;
  }

  /** Stamp one probe borehole crater & displaced spoil ring at stop s with strength 0..1. */
  function stampProbe(s, frac) {
    if (frac <= 0) return;
    const cx = s.x * invX;
    const cy = s.y * invY;
    const rHole = 0.045;
    const rSpoil = 0.11;
    const radPx = Math.ceil(rSpoil * pxPerM) + 1;
    const x0 = Math.max(0, Math.floor(cx - radPx));
    const x1 = Math.min(W - 1, Math.ceil(cx + radPx));
    const y0 = Math.max(0, Math.floor(cy - radPx));
    const y1 = Math.min(H - 1, Math.ceil(cy + radPx));
    for (let py = y0; py <= y1; py++) {
      const dy = py / invY - s.y;
      const row = py * W;
      for (let px = x0; px <= x1; px++) {
        const dx = px / invX - s.x;
        const d = Math.hypot(dx, dy);
        if (d >= rSpoil) continue;
        const o = (row + px) * 4;
        if (d < rHole) {
          const val = Math.round((1 - (d / rHole) ** 2) * frac * 255);
          if (val > data[o + 3]) data[o + 3] = val;
        } else {
          const u = (d - rHole) / (rSpoil - rHole);
          const spoil = Math.round(Math.sin(u * Math.PI) * frac * 170);
          if (spoil > data[o + 1]) data[o + 1] = spoil;
        }
      }
    }
  }

  let lastIdx = 0;
  let lastT = -1;
  let stampedStops = 0;

  // Stamp the rover's initial resting wheel footprints at t = 0
  function stampStart() {
    const vwc = D.moistureAt(P.x[0], P.y[0], 0);
    const c = Math.cos(P.th[0]);
    const sn = Math.sin(P.th[0]);
    stampWheel(P.x[0] + c * HALF_BASE - sn * HALF_TRACK, P.y[0] + sn * HALF_BASE + c * HALF_TRACK, vwc);
    stampWheel(P.x[0] + c * HALF_BASE + sn * HALF_TRACK, P.y[0] + sn * HALF_BASE - c * HALF_TRACK, vwc);
    stampWheel(P.x[0] - c * HALF_BASE - sn * HALF_TRACK, P.y[0] - sn * HALF_BASE + c * HALF_TRACK, vwc);
    stampWheel(P.x[0] - c * HALF_BASE + sn * HALF_TRACK, P.y[0] - sn * HALF_BASE - c * HALF_TRACK, vwc);
  }
  stampStart();
  texture.needsUpdate = true;

  function update(t, here, state) {
    let dirty = false;
    if (t < lastT - 1e-4) {
      // User scrubbed backward: clear and deterministically rebuild up to `t`
      data.fill(0);
      stampStart();
      lastIdx = 0;
      stampedStops = 0;
      dirty = true;
    }
    const targetIdx = Math.min(P.t.length - 1, here.index);
    while (lastIdx < targetIdx) {
      lastIdx++;
      if (stampSegment(lastIdx)) dirty = true;
    }
    // Stamp completed probe boreholes
    while (stampedStops < stops.length && stops[stampedStops].reveal <= t) {
      stampProbe(stops[stampedStops], 1.0);
      stampedStops++;
      dirty = true;
    }
    // Smoothly deepen current active borehole during insertion
    if (state && state.phase === "inserting") {
      const f = Math.min(1, Math.max(0, (state.travel - DIM.probe.tip0) / DIM.probe.depth));
      stampProbe(state.stop, f);
      dirty = true;
    }
    lastT = t;
    if (dirty) texture.needsUpdate = true;
  }

  return {
    texture,
    texelSize: new THREE.Vector2(1 / W, 1 / H),
    update,
  };
}

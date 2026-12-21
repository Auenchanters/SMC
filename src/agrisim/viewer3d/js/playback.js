// Mission time: play, pause, speed, jumping between stops, and the time bar. The bar shows the
// whole mission at once: a tick for every reading (coloured like its flag), rain as blue
// stretches and any plant contact as a red line; pointing at it previews that moment.
import { clock, pct } from "./data.js";
import { swatch } from "./layers.js";

const $ = (id) => document.getElementById(id);
const SPEEDS = [1, 5, 20, 60, 200, 600];
const AT_STOPS = 4; // the most "Slow at stops" allows while the probe works
const MAX_ENV_RATE = 10; // prevents wind/rain strobing & aliasing at 200x-600x
/** Smooth perceptual multiplier for wind, rain, ripples & particles: 0 when paused, 1x at 1x. */
export function envRate(effSpeed) {
  if (effSpeed <= 0) return 0;
  if (effSpeed <= 1) return effSpeed;
  return Math.min(MAX_ENV_RATE, 1 + 0.42 * Math.sqrt(effSpeed - 1));
}
const ICON = {
  play: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 2v12l10-6z"/></svg>',
  pause: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 2h4v12H3zM9 2h4v12H9z"/></svg>',
};

export function createPlayback(D, { playing = true, speed = 20 } = {}) {
  const slider = $("time");
  slider.max = String(D.T_END);
  const at = (t) => `${(t / D.T_END) * 100}%`;

  // The time bar's marks.
  const track = $("tlTrack");
  new ResizeObserver(() => {
    const count = Math.max(2, Math.floor(track.clientWidth / 95));
    $("ruler").replaceChildren(...Array.from({ length: count + 1 }, (_, i) => {
      const label = document.createElement("span");
      label.textContent = clock(D.T_END * i / count);
      return label;
    }));
  }).observe(track);
  for (const r of D.S.rain ?? []) {
    const band = document.createElement("div");
    band.className = "rain";
    band.style.left = at(r.start_s);
    band.style.width = at(Math.min(r.duration_s, D.T_END - r.start_s));
    track.appendChild(band);
  }
  for (const r of D.PHYS?.irrigation ?? []) {
    const band = document.createElement("div");
    band.className = "drip";
    band.style.left = at(r.start_s);
    band.style.width = at(Math.min(r.duration_s, D.T_END - r.start_s));
    track.appendChild(band);
  }
  const ticks = D.stops.map((s) => {
    const tick = document.createElement("div");
    tick.className = s.v == null ? "tick fail" : "tick";
    tick.style.left = at(s.reveal);
    if (s.v != null) tick.style.background = swatch(s.v);
    track.appendChild(tick);
    return tick;
  });
  for (const c of D.S.contacts) {
    const line = document.createElement("div");
    line.className = "touch";
    line.style.left = at(c.t);
    track.appendChild(line);
  }
  let seen = -1;

  const p = {
    t: 0,
    envTime: 0, // playback-coupled clock for wind, rain, ripples, flags, drips & dust
    envScale: 0, // current perceptual animation rate (0 when paused)
    envDt: 0, // envTime delta applied on the last step()
    lastScrub: false,
    playing,
    speed,
    onPreview: null, // (text | null, x, y) => void, set by app.js
    setTime(v) {
      const next = Math.min(D.T_END, Math.max(0, v));
      if (Math.abs(next - p.t) > 1e-6) p.lastScrub = true;
      p.t = next;
    },
    setPlaying(on) {
      if (on && p.t >= D.T_END) {
        p.t = 0;
        p.lastScrub = true;
      }
      p.playing = on;
      if (!on) {
        p.envScale = 0;
        p.envDt = 0;
      }
      $("playBtn").innerHTML = `${on ? ICON.pause : ICON.play}<span>${on ? "Pause" : "Play"}</span>`;
      $("playBtn").setAttribute("aria-label", on ? "Pause" : "Play");
    },
    setSpeed(s) {
      p.speed = s;
      $("speeds").value = String(s);
    },
    jump(dir) {
      const starts = D.stops.map((s) => s.start);
      const target = dir > 0 ? starts.find((s) => s > p.t + 0.01) : [...starts].reverse().find((s) => s < p.t - 0.5);
      p.setPlaying(false);
      p.setTime(target ?? (dir > 0 ? D.T_END : 0));
    },
    /** Go to stop i, when its reading becomes visible. */
    goTo(i) {
      p.setPlaying(false);
      p.setTime(D.stops[i].reveal);
    },
    /** Advance by dt seconds of wall time. */
    step(dt) {
      p.envDt = 0;
      if (!p.playing) {
        p.envScale = 0;
        return;
      }
      const slow = $("slow").checked && p.speed > AT_STOPS;
      const probing = slow && D.stopAt(p.t);
      const effSpeed = probing ? AT_STOPS : p.speed;
      let next = p.t + dt * effSpeed;
      // Even at 600× a single frame must not skip over a stop in slow mode.
      if (slow && !probing) {
        const stop = D.stops.find(s => s.start > p.t && s.start < next);
        if (stop) next = stop.start;
      }
      const applied = Math.min(D.T_END, next) - p.t;
      p.t = Math.min(D.T_END, next);
      // Advance ambient clock strictly by simulation-coupled effective rate so pause freezes
      // everything cleanly and switching 60x -> 5x visibly scales wind, rain & particles.
      const scale = applied > 0 ? envRate(effSpeed) : 0;
      p.envScale = scale;
      p.envDt = dt * scale;
      p.envTime += p.envDt;
      if (p.t >= D.T_END) p.setPlaying(false);
    },
    consumeScrub() {
      const s = p.lastScrub;
      p.lastScrub = false;
      return s;
    },
    show(k) {
      slider.value = String(p.t);
      slider.setAttribute("aria-valuetext", `${clock(p.t)} of ${clock(D.T_END)}, ${k} readings taken`);
      $("tlFill").style.width = at(p.t);
      $("clock").textContent = `${clock(p.t)} / ${clock(D.T_END)}`;
      if (k !== seen) {
        ticks.forEach((tick, i) => tick.classList.toggle("seen", i < k));
        seen = k;
      }
    },
  };
  for (const s of SPEEDS) $("speeds").add(new Option(`${s}×`, String(s)));
  $("speeds").onchange = () => p.setSpeed(Number($("speeds").value));
  const seek = t => {
    p.setPlaying(false);
    p.setTime(t);
  };
  $("start").onclick = () => seek(0);
  $("end").onclick = () => seek(D.T_END);
  $("playBtn").onclick = () => p.setPlaying(!p.playing);
  $("prevStop").onclick = () => p.jump(-1);
  $("nextStop").onclick = () => p.jump(1);
  slider.oninput = () => seek(Number(slider.value));

  // Point at the bar: which moment and which reading is there.
  slider.addEventListener("pointermove", (e) => {
    const r = slider.getBoundingClientRect();
    const t = Math.min(1, Math.max(0, (e.clientX - r.left - 4) / (r.width - 8))) * D.T_END;
    const near = D.stops.reduce((best, s) => (Math.abs(s.reveal - t) < Math.abs((best?.reveal ?? Infinity) - t) ? s : best), null);
    const close = near && Math.abs(near.reveal - t) < D.T_END / 120;
    const what = close ? `<b>Stop ${near.i + 1}</b><br>${near.v == null ? "probe failed" : `${pct(near.v)} water`}` : "";
    const rain = D.rainAt(t) ? "<br><span class=\"dim\">raining</span>" : D.dripAt(t) ? "<br><span class=\"dim\">drip irrigation running</span>" : "";
    p.onPreview?.(`${what}${what ? "<br>" : ""}<span class="dim">${clock(t)} into the mission</span>${rain}`, e.clientX, Math.max(8, r.top - 74));
  });
  slider.addEventListener("pointerleave", () => p.onPreview?.(null));
  p.setSpeed(speed);
  p.setPlaying(playing);
  return p;
}

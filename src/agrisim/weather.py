"""Weather during a mission: rain and evapotranspiration change the soil while the rover works.

The soil layer the probe reads is a bucket per grid cell. Each `step_s`:
    rain soaks in (more in some places than others: runoff, crusting),
    evapotranspiration (sun, heat, the plants) takes water out,
    water above field capacity drains down out of the layer.
`SoilDynamics` is the hidden truth over time (only the probe model and metrics read it).
`current_view` is the rover's side: it knows the rain gauge and the same bucket model, but not how
much rain soaked in at each spot, so readings taken before rain become less certain.

With `weather.physical` set, the bucket is replaced by soil physics (`water_balance`):
    intake is limited by a Green-Ampt capacity, so a downpour on wet or sealed soil runs off;
    drainage follows Campbell's K(theta), fast near saturation and almost nil below field capacity;
    evapotranspiration follows the sun and slows as the soil dries (FAO-56 stress coefficient);
    drip irrigation wets a strip along each plant row, and water spreads sideways.
The form is checked against two years of field data (scripts/calibrate_cookfarm.py).
"""

import dataclasses
import math
from collections.abc import Iterable, Sequence
from itertools import combinations

import numpy as np
import numpy.typing as npt
from scipy.spatial import KDTree

from agrisim.config import PhysicalSoilConfig, WeatherConfig
from agrisim.field import FieldLayout
from agrisim.sensor import ProbeReading
from agrisim.soil import SoilTruth, gaussian_random_field

FloatArray = npt.NDArray[np.float64]
SUPERSEDE_RADIUS = 0.3  # m: a newer valid reading this close replaces an older one


def rain_mm(cfg: WeatherConfig, t0: float, t1: float) -> float:
    """Rain that fell between mission times t0 and t1 (rain-gauge reading, mm)."""
    total = 0.0
    for e in cfg.rain:
        overlap = min(t1, e.start_s + e.duration_s) - max(t0, e.start_s)
        total += max(0.0, overlap) * e.rate_mm_per_h / 3600
    return total


def et0_rate(p: PhysicalSoilConfig, t: float) -> float:
    """Reference evapotranspiration at mission time t, mm/h. With `diurnal`, a half sine from
    06:00 to 18:00 solar time whose area is the day's total; otherwise the daily mean."""
    if not p.diurnal:
        return p.et0_mm_per_day / 24
    hour = (p.start_hour + t / 3600) % 24
    if not 6.0 < hour < 18.0:
        return 0.0
    return p.et0_mm_per_day * math.pi / 24 * math.sin(math.pi * (hour - 6.0) / 12)


def water_balance(
    theta: FloatArray,
    supply_mm_per_h: FloatArray | float,
    et0_mm_per_h: float,
    dt_h: float,
    depth: float,
    p: PhysicalSoilConfig,
) -> FloatArray:
    """One step of the soil layer's water balance. Pure: the same function runs the hidden truth,
    the rover's own forecast and the calibration against field data.

    1. Intake: water arriving at `supply_mm_per_h` soaks in up to a Green-Ampt-style capacity
       Ks (1 + psi_f (theta_s - theta) / depth); dry soil takes water faster. The rest, and
       anything above porosity, runs off. (Green and Ampt divide by the depth of water already
       infiltrated, which a one-layer model does not track. Dividing by the layer depth gives a
       lower capacity, so run-off is over-estimated, not under-estimated.)
    2. Drainage: gravity flow at K(theta) = Ks (theta / theta_s)^(2b + 3) (Campbell 1974),
       integrated exactly over the step, so it is stable for any step length.
    3. Evapotranspiration: Kc ET0, cut back in proportion once the soil is drier than the readily
       available water, down to zero at the wilting point (FAO-56, Allen et al. 1998, eq. 84).
    """
    ts, ks, psi_s, b = p.hydraulics()
    wp, fc = p.limits()
    layer_mm = 1000 * depth
    v = np.minimum(np.asarray(theta, dtype=np.float64), ts)
    # 1. intake
    psi_f = psi_s / 100 * (2 * b + 3) / (2 * b + 6)  # wetting-front suction, m (Rawls et al.)
    capacity = ks * p.crust_factor * (1 + psi_f * np.maximum(ts - v, 0.0) / depth)
    v = np.minimum(v + np.minimum(supply_mm_per_h, capacity) * dt_h / layer_mm, ts)
    # 2. drainage: d(theta)/dt = -a theta^n factored to avoid overflow for large b
    n = 2 * b + 3
    a = ks / layer_mm / ts**n
    v0 = np.maximum(v, 1e-6)
    v = v0 * (1.0 + (n - 1) * a * dt_h * v0 ** (n - 1)) ** (1.0 / (1 - n))
    # 3. evapotranspiration
    stress = np.clip((v - wp) / ((1 - p.depletion_fraction) * (fc - wp)), 0.0, 1.0)
    v = v - p.crop_coefficient * et0_mm_per_h * stress * dt_h / layer_mm
    return np.asarray(np.maximum(v, 0.0), dtype=np.float64)


@dataclasses.dataclass
class LowerLayer:
    vwc: FloatArray
    cracks: FloatArray

    @classmethod
    def initial(cls, cfg: WeatherConfig, v: FloatArray) -> "LowerLayer|None":
        sub = cfg.physical.subsurface if cfg.physical else None
        if not sub:
            return None
        threshold = sub.vertisol.crack_threshold_vwc if sub.vertisol else 0.0
        return cls(
            np.full_like(v, sub.initial_vwc, dtype=float), np.asarray(v < threshold, dtype=float)
        )


@dataclasses.dataclass(frozen=True)
class Balance:
    top: FloatArray
    bottom: FloatArray
    cracks: FloatArray
    runoff_mm: FloatArray
    et_mm: FloatArray
    drainage_mm: FloatArray


def water_balance_2layer(
    theta: FloatArray,
    lower: LowerLayer,
    supply_mm_per_h: FloatArray | float,
    et0_mm_per_h: float,
    dt_h: float,
    depth: float,
    p: PhysicalSoilConfig,
) -> Balance:
    """Conservative two-cell Campbell/Darcy step in mm. Positive flux moves down."""
    sub = p.subsurface
    if (
        not sub
        or dt_h <= 0
        or depth <= 0
        or et0_mm_per_h < 0
        or np.any(np.asarray(supply_mm_per_h) < 0)
    ):
        raise ValueError("need subsurface, positive depths and time, non-negative forcing")
    ts, ks, psi, b = p.hydraulics()
    wp, fc = p.limits()
    a, d = depth * 1000, sub.depth_m * 1000
    v, w = theta, lower.vwc
    if np.any((v < 0) | (v > ts + 1e-7) | (w < 0) | (w > ts + 1e-7)):
        raise ValueError("initial storage outside porosity")
    rain = np.asarray(supply_mm_per_h) * dt_h
    cracks = lower.cracks
    bypass = np.zeros_like(v, dtype=float)
    if c := sub.vertisol:
        threshold = c.crack_threshold_vwc
        # Drying opens cracks immediately. Rewetting closes them with a swelling delay.
        cracks = np.where(v < threshold, 1.0, cracks * math.exp(-dt_h / c.swell_tau_h))
        fraction = (
            c.max_bypass_fraction * cracks * np.clip((ts - v) / (ts - threshold), 0, 1) ** c.gamma
        )
        bypass = np.minimum(fraction * rain, np.maximum(0, (ts - w) * d))
    suction = psi / 100 * (2 * b + 3) / (2 * b + 6)
    capacity = ks * p.crust_factor * (1 + suction * np.maximum(0, ts - v) / depth) * dt_h
    intake = np.minimum(np.minimum(rain - bypass, capacity), np.maximum(0, (ts - v) * a))
    v = v + intake / a
    w = w + bypass / d
    # Combine the geometric conductivity and suction powers algebraically to avoid
    # overflowing matric heads at low moisture.
    x, y = np.minimum(v / ts, 1.0), np.minimum(w / ts, 1.0)
    k = ks * (x * y) ** 1.5
    flux = dt_h * k * ((x * y) ** b + psi / 100 * 2 / (depth + sub.depth_m) * (x**b - y**b))
    flux = np.clip(
        flux,
        -np.minimum(w * d, np.maximum(0, (ts - v) * a)),
        np.minimum(v * a, np.maximum(0, (ts - w) * d)),
    )
    v = v - flux / a
    w = w + flux / d
    drainage = (
        np.minimum(w * d, dt_h * ks * (w / ts) ** (2 * b + 3))
        if sub.free_drainage
        else np.zeros_like(w)
    )
    w = w - drainage / d

    def uptake(level: FloatArray, share: float, size: float) -> FloatArray:
        stress = np.clip((level - wp) / ((1 - p.depletion_fraction) * (fc - wp)), 0, 1)
        return np.asarray(
            np.minimum(
                np.maximum(level - wp, 0) * size,
                share * stress * p.crop_coefficient * et0_mm_per_h * dt_h,
            )
        )

    e1 = uptake(v, sub.root_fraction_top, a)
    e2 = uptake(w, 1 - sub.root_fraction_top, d)
    return Balance(v - e1 / a, w - e2 / d, cracks, rain - intake - bypass, e1 + e2, drainage)


def _spread(v: FloatArray, diffusivity: float, dt_h: float, resolution: float) -> FloatArray:
    """Sideways movement of water: explicit diffusion, sub-stepped to stay stable; no flow
    through the field edge."""
    number = diffusivity * dt_h / resolution**2
    steps = max(1, math.ceil(number / 0.2))
    for _ in range(steps):
        q = np.pad(v, 1, mode="edge")
        v = v + number / steps * (q[:-2, 1:-1] + q[2:, 1:-1] + q[1:-1, :-2] + q[1:-1, 2:] - 4 * v)
    return v


@dataclasses.dataclass(frozen=True)
class DripRows:
    """Where the drip lines lie on the soil grid."""

    offset: FloatArray  # (ny, rows): each cell centre's signed distance across to each row, m
    planted: FloatArray  # (nx,): share of each cell's length that lies between the headlands
    cell: float  # grid resolution, m


def irrigation_rate(
    p: PhysicalSoilConfig, t0: float, t1: float, rows: DripRows | None
) -> FloatArray | float:
    """Drip water arriving between t0 and t1, mm/h per cell (the mean over the step)."""
    if rows is None or not p.irrigation:
        return 0.0
    span = t1 - t0
    if span <= 0:
        return 0.0
    total: FloatArray | float = 0.0
    for e in p.irrigation:
        on = max(0.0, min(t1, e.start_s + e.duration_s) - max(t0, e.start_s)) / span
        if on > 0:
            # one emitter's flow over its share of the strip; `_strip` averages 1 across it
            mean_rate = e.emitter_l_per_h / (e.emitter_spacing * 2 * e.strip_half_width)
            across = _strip(rows.offset, e.strip_half_width, rows.cell).sum(axis=1)
            total = total + on * mean_rate * across[:, None] * rows.planted[None, :]
    return total


def _strip(offset: FloatArray, half_width: float, cell: float) -> FloatArray:
    """Cross-row profile of a drip strip, a cos^2 bump that averages 1 over its width, as its
    mean over a cell `cell` wide centred `offset` from the row. Integrated, not sampled at the
    cell centre: a strip narrower than a cell would otherwise give each row a different volume."""

    def area(u: FloatArray) -> FloatArray:  # integral of 2 cos^2(pi u / (2 half_width)) from 0
        u = np.clip(u, -half_width, half_width)
        return np.asarray(u + half_width / np.pi * np.sin(np.pi * u / half_width))

    return np.asarray((area(offset + cell / 2) - area(offset - cell / 2)) / cell, dtype=np.float64)


def _step(
    cfg: WeatherConfig,
    vwc: FloatArray,
    k: int,
    infiltration: FloatArray | float,
    clip: tuple[float, float],
    drip: FloatArray | float = 0.0,
    resolution: float | None = None,
    lower: LowerLayer | None = None,
) -> FloatArray:
    """The soil layer over step k (from k * step_s to (k + 1) * step_s): the physical model when
    configured, else the bucket. `drip` is the drip water for this step, mm/h per cell."""
    t0 = k * cfg.step_s
    if cfg.physical is not None:
        dt_h = cfg.step_s / 3600
        supply = rain_mm(cfg, t0, t0 + cfg.step_s) / dt_h * infiltration + drip
        et0 = et0_rate(cfg.physical, t0 + cfg.step_s / 2)
        if cfg.physical.subsurface:
            if lower is None:
                raise ValueError("subsurface requires persistent lower-layer state")
            result = water_balance_2layer(
                vwc, lower, supply, et0, dt_h, cfg.layer_depth, cfg.physical
            )
            v = result.top
            lower.vwc, lower.cracks = result.bottom, result.cracks
        else:
            v = water_balance(vwc, supply, et0, dt_h, cfg.layer_depth, cfg.physical)
        if resolution is not None and cfg.physical.lateral_diffusivity_m2_per_h > 0:
            v = _spread(v, cfg.physical.lateral_diffusivity_m2_per_h, dt_h, resolution)
        return np.asarray(np.clip(v, *clip), dtype=np.float64)
    fc, drain, et = cfg.field_capacity, cfg.drainage_per_h, cfg.evapotranspiration_mm_per_h
    assert fc is not None and drain is not None and et is not None  # WeatherConfig checks
    gain = rain_mm(cfg, t0, t0 + cfg.step_s) * infiltration
    loss = et * cfg.step_s / 3600
    # ponytail: constant evapotranspiration even in very dry soil; the clip floor stops it.
    v = vwc + (gain - loss) / 1000 / cfg.layer_depth
    drained = 1 - math.exp(-drain * cfg.step_s / 3600)
    v = v - np.maximum(v - fc, 0.0) * drained
    return np.asarray(np.clip(v, *clip), dtype=np.float64)


class SoilDynamics:
    """Hidden soil truth through the mission, stepped on demand and cached."""

    def __init__(
        self,
        start: SoilTruth,
        cfg: WeatherConfig,
        clip: tuple[float, float],
        rng: np.random.Generator,
        layout: FieldLayout | None = None,
    ) -> None:
        self.cfg, self.clip = cfg, clip
        self._rows: DripRows | None = None  # drip irrigation only
        if cfg.physical is not None and cfg.physical.irrigation:
            if layout is None:
                raise ValueError("drip irrigation needs the field layout (the plant rows)")
            f, res, x = layout.cfg, start.resolution, start.x_centres
            inside = np.minimum(x + res / 2, f.length_x - f.headland) - np.maximum(
                x - res / 2, f.headland
            )
            self._rows = DripRows(
                offset=start.y_centres[:, None] - np.asarray(layout.row_y)[None, :],
                planted=np.clip(inside / res, 0.0, 1.0),
                cell=res,
            )
        z = gaussian_random_field(
            start.grid.shape, start.resolution, cfg.infiltration_corr_length, "gaussian", rng
        )
        self.infiltration = np.maximum(1 + cfg.infiltration_cv * z, 0.0)
        self._lower = LowerLayer.initial(cfg, start.grid.astype(float))
        self._states = [start]

    def at(self, t: float) -> SoilTruth:
        k = max(0, int(t // self.cfg.step_s))
        while len(self._states) <= k:
            prev = self._states[-1]
            j = len(self._states) - 1
            drip: FloatArray | float = 0.0
            if self.cfg.physical is not None:
                t0 = j * self.cfg.step_s
                drip = irrigation_rate(self.cfg.physical, t0, t0 + self.cfg.step_s, self._rows)
            grid = _step(
                self.cfg,
                prev.grid.astype(np.float64),
                j,
                self.infiltration,
                self.clip,
                drip,
                prev.resolution,
                self._lower,
            )
            self._states.append(dataclasses.replace(prev, grid=grid.astype(np.float32)))
        return self._states[k]


def bring_forward(
    cfg: WeatherConfig, value: float, t0: float, t1: float, clip: tuple[float, float]
) -> float:
    """What a reading of `value` at t0 should read at t1 by the water-balance model, with average
    soak-in. The rover probes lane centres, outside the drip strips, so it leaves irrigation out."""
    v = np.array(value)
    lower = LowerLayer.initial(cfg, v)
    for k in range(int(t0 // cfg.step_s), int(t1 // cfg.step_s)):
        v = _step(cfg, v, k, 1.0, clip, lower=lower)
    return float(v)


def _advance_readings(
    readings: list[ProbeReading],
    cfg: WeatherConfig,
    now: float,
    clip: tuple[float, float],
) -> list[ProbeReading]:
    """Step all active measurements together. Never apply weather before a probe was taken."""
    if not readings:
        return []
    # Each lower layer has its own initial state and crack history. Keep that path scalar.
    if cfg.physical and cfg.physical.subsurface:
        return [
            dataclasses.replace(r, value=bring_forward(cfg, r.value, r.t, now, clip))
            for r in readings
            if r.value is not None
        ]
    # Most callers supply chronological readings. Sort indices to support unordered CSVs
    # without changing the mapper's input order or the handling of simultaneous readings.
    steps = np.array([int(r.t // cfg.step_s) for r in readings], dtype=np.int64)
    order = np.argsort(steps, kind="stable")
    starts = steps[order]
    values = np.array([r.value for r in readings], dtype=np.float64)[order]
    count = 0
    for k in range(int(starts[0]), int(now // cfg.step_s)):
        while count < len(starts) and starts[count] <= k:
            count += 1
        values[:count] = _step(cfg, values[:count], k, 1.0, clip)
    restored = np.empty_like(values)
    restored[order] = values
    return [dataclasses.replace(r, value=float(v)) for r, v in zip(readings, restored, strict=True)]


def current_view(
    readings: Sequence[ProbeReading],
    cfg: WeatherConfig | None,
    now: float,
    clip: tuple[float, float],
    *,
    keep_failed: bool = False,
) -> list[ProbeReading]:
    """The readings as the rover uses them at time `now`: each one replaced by a newer valid
    reading within SUPERSEDE_RADIUS, the rest brought forward to `now`.

    Failed readings are dropped unless `keep_failed`, which mappers need: a failed insertion is
    a censored sample ("drier than the threshold"), not an absence of information. Anything that
    counts probes must leave the flag off. Valid readings come first, in the order taken.
    """
    if not readings:
        return []
    superseded: set[int] = set()
    if len(readings) > 1:
        # Avoid constructing a spatial index for the early frames of each replay.
        pairs: Iterable[tuple[int, int]]
        if len(readings) <= 16:
            pairs = combinations(range(len(readings)), 2)
        else:
            tree = KDTree([(r.x, r.y) for r in readings])
            pairs = tree.query_pairs(SUPERSEDE_RADIUS)
        # The KD-tree includes points exactly on the radius. The original rule is strict.
        for i, j in pairs:
            a, b = readings[i], readings[j]
            if math.hypot(a.x - b.x, a.y - b.y) >= SUPERSEDE_RADIUS:
                continue
            if a.valid and a.value is not None and a.t >= b.t:
                superseded.add(j)
            if b.valid and b.value is not None and b.t >= a.t:
                superseded.add(i)
    out, failed = [], []
    for index, reading in enumerate(readings):
        if index not in superseded:
            if reading.valid and reading.value is not None:
                out.append(reading)
            elif keep_failed:
                failed.append(reading)
    if cfg is not None:
        out = _advance_readings(out, cfg, now, clip)
    return out + failed

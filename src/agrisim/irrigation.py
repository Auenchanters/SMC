"""Per-zone drip irrigation plan, valve schedules, and asymmetric water regret (Phase 6).

Turns a reconstructed moisture map (mean + kriging variance) into what a farmer actually uses:
litres of water per drip row/segment using a conservative lower quantile where uncertainty is
high, plus valve run-times and offline asymmetric water-regret evaluation against hidden truth.
"""

import csv
import json
import math
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import numpy.typing as npt

from agrisim.config import SimConfig
from agrisim.field import FieldLayout
from agrisim.mapping import GridSpec

FloatArray = npt.NDArray[np.float64]


@dataclass(frozen=True)
class ZoneRecommendation:
    zone_id: str
    row_index: int
    segment_index: int
    x_start_m: float
    x_end_m: float
    y_center_m: float
    area_m2: float
    mean_vwc: float
    sd_vwc: float
    conservative_vwc: float
    target_vwc: float
    deficit_vwc: float
    litres: float
    confidence: float
    status: Literal["IRRIGATE", "OK", "OVERWET"]


@dataclass(frozen=True)
class IrrigationPlan:
    root_depth_m: float
    target_vwc: float
    trigger_vwc: float
    z_alpha: float
    total_litres: float
    zones_to_irrigate: int
    zones: tuple[ZoneRecommendation, ...]


@dataclass(frozen=True)
class WaterRegretMetrics:
    under_weight: float
    over_weight: float
    plan_total_litres: float
    true_total_litres: float
    uniform_total_litres: float
    under_litres: float
    over_litres: float
    asymmetric_regret_l: float
    uniform_regret_l: float
    water_saved_vs_uniform_l: float
    water_saved_pct: float


def _zone_masks(
    layout: FieldLayout,
    grid: GridSpec,
    segments_per_row: int = 1,
) -> list[tuple[str, int, int, float, float, float, float, npt.NDArray[np.bool_]]]:
    """Partition the planted field into (row x segment) drip-irrigation zones on `grid`."""
    if segments_per_row < 1:
        raise ValueError("segments_per_row must be >= 1")
    f = layout.cfg
    x0 = f.headland
    x1 = f.length_x - f.headland
    planted_len = max(x1 - x0, 0.0)
    seg_len = planted_len / segments_per_row
    half_row = f.row_spacing / 2.0
    gx, gy = np.meshgrid(grid.x_centres, grid.y_centres)
    zones: list[tuple[str, int, int, float, float, float, float, npt.NDArray[np.bool_]]] = []
    for r_idx, ry in enumerate(layout.row_y):
        ry_f = float(ry)
        for s_idx in range(segments_per_row):
            sx0 = x0 + s_idx * seg_len
            sx1 = x0 + (s_idx + 1) * seg_len
            x_ok = (gx >= sx0) & (gx <= sx1 if s_idx == segments_per_row - 1 else gx < sx1)
            y_ok = np.abs(gy - ry_f) <= half_row
            mask = x_ok & y_ok
            area_m2 = seg_len * f.row_spacing
            zid = f"R{r_idx + 1:02d}" if segments_per_row == 1 else f"R{r_idx + 1:02d}S{s_idx + 1}"
            zones.append((zid, r_idx, s_idx, sx0, sx1, ry_f, area_m2, mask))
    return zones


def build_irrigation_plan(
    cfg: SimConfig,
    layout: FieldLayout,
    grid: GridSpec,
    mean: FloatArray,
    var: FloatArray,
    *,
    root_depth_m: float = 0.15,
    target_vwc: float | None = None,
    trigger_vwc: float | None = None,
    overwet_vwc: float = 0.40,
    z_alpha: float = 1.0,
    segments_per_row: int = 1,
) -> IrrigationPlan:
    """Compute conservative per-zone irrigation volumes from kriging mean and variance only."""
    if root_depth_m <= 0:
        raise ValueError("root_depth_m must be > 0")
    if z_alpha < 0:
        raise ValueError("z_alpha must be >= 0")
    trigger = cfg.mapping.dry_threshold if trigger_vwc is None else trigger_vwc
    target = max(trigger + 0.06, cfg.soil.mean_vwc) if target_vwc is None else target_vwc
    target = min(target, cfg.soil.vwc_clip[1])
    sd_grid = np.sqrt(np.where(np.isfinite(var), np.maximum(var, 0.0), np.nan))
    ref_sd = max(cfg.soil.std_vwc, 0.01)
    recs: list[ZoneRecommendation] = []
    for zid, r_idx, s_idx, sx0, sx1, ry, area_m2, mask in _zone_masks(
        layout, grid, segments_per_row
    ):
        vals = mean[mask]
        finite_m = vals[np.isfinite(vals)]
        z_mean = float(finite_m.mean()) if finite_m.size else cfg.soil.mean_vwc
        sds = sd_grid[mask]
        finite_s = sds[np.isfinite(sds)]
        z_sd = float(finite_s.mean()) if finite_s.size else cfg.soil.std_vwc
        # Spatial 20th percentile of conservative VWC catches localized dry/clogged patches
        # along a drip lateral instead of averaging them away across an entire row.
        cell_sd = np.where(np.isfinite(sds), sds, z_sd)
        cell_m = np.where(np.isfinite(vals), vals, z_mean)
        cell_cons = np.maximum(0.0, cell_m - z_alpha * cell_sd)
        conservative = (
            float(np.percentile(cell_cons, 20))
            if cell_cons.size
            else max(0.0, z_mean - z_alpha * z_sd)
        )
        if conservative < trigger:
            deficit = max(0.0, target - conservative)
            status: Literal["IRRIGATE", "OK", "OVERWET"] = "IRRIGATE"
        elif z_mean > overwet_vwc:
            deficit = 0.0
            status = "OVERWET"
        else:
            deficit = 0.0
            status = "OK"
        litres = deficit * root_depth_m * area_m2 * 1000.0
        conf = float(np.clip(1.0 - z_sd / (2.0 * ref_sd), 0.0, 1.0))
        recs.append(
            ZoneRecommendation(
                zone_id=zid,
                row_index=r_idx,
                segment_index=s_idx,
                x_start_m=round(sx0, 2),
                x_end_m=round(sx1, 2),
                y_center_m=round(ry, 2),
                area_m2=round(area_m2, 2),
                mean_vwc=round(z_mean, 4),
                sd_vwc=round(z_sd, 4),
                conservative_vwc=round(conservative, 4),
                target_vwc=round(target, 4),
                deficit_vwc=round(deficit, 4),
                litres=round(litres, 1),
                confidence=round(conf, 3),
                status=status,
            )
        )
    total_l = round(sum(z.litres for z in recs), 1)
    n_irr = sum(1 for z in recs if z.status == "IRRIGATE")
    return IrrigationPlan(
        root_depth_m=root_depth_m,
        target_vwc=round(target, 4),
        trigger_vwc=round(trigger, 4),
        z_alpha=z_alpha,
        total_litres=total_l,
        zones_to_irrigate=n_irr,
        zones=tuple(recs),
    )


def evaluate_water_regret(
    plan: IrrigationPlan,
    layout: FieldLayout,
    grid: GridSpec,
    truth_grid: FloatArray,
    *,
    under_weight: float = 3.0,
    over_weight: float = 1.0,
    uniform_depth_mm: float | None = None,
    segments_per_row: int = 1,
) -> WaterRegretMetrics:
    """Offline evaluation of asymmetric water regret (under-watering penalised > over-watering).

    Compare with uniform irrigation at the largest planned depth by default. A benchmark
    may instead specify a common, fixed depth independent of the policy being evaluated.
    """
    if uniform_depth_mm is not None and (
        not math.isfinite(uniform_depth_mm) or uniform_depth_mm < 0
    ):
        raise ValueError("uniform_depth_mm must be finite and nonnegative")
    if not all(math.isfinite(w) and w > 0 for w in (under_weight, over_weight)):
        raise ValueError("regret weights must be > 0")
    masks = _zone_masks(layout, grid, segments_per_row)
    if len(masks) != len(plan.zones):
        raise ValueError("segments_per_row does not match plan zone count")
    true_l: list[float] = []
    plan_l: list[float] = []
    areas: list[float] = []
    for rec, (_, _, _, _, _, _, area_m2, mask) in zip(plan.zones, masks, strict=True):
        vals = truth_grid[mask]
        finite_t = vals[np.isfinite(vals)]
        t_q20 = float(np.percentile(finite_t, 20)) if finite_t.size else rec.mean_vwc
        t_def = max(0.0, plan.target_vwc - t_q20) if t_q20 < plan.trigger_vwc else 0.0
        true_l.append(t_def * plan.root_depth_m * area_m2 * 1000.0)
        plan_l.append(rec.litres)
        areas.append(area_m2)
    true_arr = np.array(true_l, dtype=np.float64)
    plan_arr = np.array(plan_l, dtype=np.float64)
    area_arr = np.array(areas, dtype=np.float64)
    under = float(np.maximum(true_arr - plan_arr, 0.0).sum())
    over = float(np.maximum(plan_arr - true_arr, 0.0).sum())
    regret = under_weight * under + over_weight * over

    # Uniform baseline: irrigate every zone to the worst planned zone's mm depth (what farmers
    # must do to prevent crop stress in the driest row without zone-level mapping).
    depths_mm = plan_arr / np.maximum(area_arr, 1e-6)
    max_depth_mm = float(depths_mm.max()) if depths_mm.size else 0.0
    unif_arr = (max_depth_mm if uniform_depth_mm is None else uniform_depth_mm) * area_arr
    u_under = float(np.maximum(true_arr - unif_arr, 0.0).sum())
    u_over = float(np.maximum(unif_arr - true_arr, 0.0).sum())
    unif_regret = under_weight * u_under + over_weight * u_over

    plan_tot = float(plan_arr.sum())
    unif_tot = float(unif_arr.sum())
    saved = unif_tot - plan_tot
    saved_pct = (100.0 * saved / unif_tot) if unif_tot > 1e-6 else 0.0
    return WaterRegretMetrics(
        under_weight=under_weight,
        over_weight=over_weight,
        plan_total_litres=round(plan_tot, 1),
        true_total_litres=round(float(true_arr.sum()), 1),
        uniform_total_litres=round(unif_tot, 1),
        under_litres=round(under, 1),
        over_litres=round(over, 1),
        asymmetric_regret_l=round(regret, 1),
        uniform_regret_l=round(unif_regret, 1),
        water_saved_vs_uniform_l=round(saved, 1),
        water_saved_pct=round(saved_pct, 1),
    )


def write_irrigation_plan_csv(plan: IrrigationPlan, path: Path) -> Path:
    """Write per-zone irrigation recommendations as irrigation_plan.csv."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".csv.tmp")
    with tmp.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(
            [
                "zone_id",
                "row_index",
                "segment_index",
                "x_start_m",
                "x_end_m",
                "y_center_m",
                "area_m2",
                "mean_vwc",
                "sd_vwc",
                "conservative_vwc",
                "target_vwc",
                "deficit_vwc",
                "litres",
                "confidence",
                "status",
            ]
        )
        for z in plan.zones:
            w.writerow(
                [
                    z.zone_id,
                    z.row_index,
                    z.segment_index,
                    z.x_start_m,
                    z.x_end_m,
                    z.y_center_m,
                    z.area_m2,
                    z.mean_vwc,
                    z.sd_vwc,
                    z.conservative_vwc,
                    z.target_vwc,
                    z.deficit_vwc,
                    z.litres,
                    z.confidence,
                    z.status,
                ]
            )
    os.replace(tmp, path)
    return path


def emitter_faults(path: Path) -> list[dict[str, Any]]:
    """Flag an unusually weak response against adjacent, equally watered emitters.

    The operator supplies matched pre/post observations on one irrigation cycle.
    sigma_vwc is the measured uncertainty of the *change* for that emitter.
    """
    rows: dict[tuple[str, int], tuple[float, float]] = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = row["row_id"], int(row["emitter"])
            before, after, sigma = (float(row[k]) for k in ("before_vwc", "after_vwc", "sigma_vwc"))
            if (
                key in rows
                or not key[0]
                or key[1] < 1
                or not 0 <= before <= 1
                or not 0 <= after <= 1
                or not 0 < sigma <= 1
            ):
                raise ValueError("duplicate emitter, invalid VWC or invalid uncertainty")
            rows[key] = after - before, sigma
    if not rows:
        raise ValueError("no paired measurements")
    tickets = []
    for (lane, i), (delta, sd) in sorted(rows.items()):
        a, b = rows.get((lane, i - 1)), rows.get((lane, i + 1))
        if a is None or b is None:
            continue
        expected = 0.5 * (a[0] + b[0])
        z = (expected - delta) / math.sqrt(sd**2 + 0.25 * (a[1] ** 2 + b[1] ** 2))
        if expected > 0 and z > 2:
            tickets.append(
                dict(
                    row_id=lane,
                    emitter=i,
                    delta_vwc=delta,
                    expected_vwc=expected,
                    z_score=z,
                    action="inspect emitter",
                )
            )
    return tickets


def write_valve_schedule_json(
    plan: IrrigationPlan,
    path: Path,
    *,
    cfg: SimConfig | None = None,
    emitter_l_per_h: float | None = None,
    emitter_spacing_m: float | None = None,
) -> Path:
    """Export controller-agnostic drip valve schedule JSON (run minutes per lateral)."""
    physical = cfg.weather.physical if cfg and cfg.weather else None
    events = physical.irrigation if physical else ()
    # One installed drip line per row. The first event describes its rated hardware.
    if emitter_l_per_h is None:
        emitter_l_per_h = events[0].emitter_l_per_h if events else 1.0
    if emitter_spacing_m is None:
        emitter_spacing_m = events[0].emitter_spacing if events else 0.5
    if not all(math.isfinite(x) and x > 0 for x in (emitter_l_per_h, emitter_spacing_m)):
        raise ValueError("emitter_l_per_h and emitter_spacing_m must be > 0")
    path.parent.mkdir(parents=True, exist_ok=True)
    valves: list[dict[str, Any]] = []
    for z in plan.zones:
        span = max(z.x_end_m - z.x_start_m, 0.0)
        n_emitters = max(1, round(span / emitter_spacing_m))
        flow_l_per_h = n_emitters * emitter_l_per_h
        run_min = (z.litres / flow_l_per_h) * 60.0 if z.litres > 0 else 0.0
        valves.append(
            {
                "zone_id": z.zone_id,
                "status": z.status,
                "litres": z.litres,
                "emitters": n_emitters,
                "flow_l_per_h": round(flow_l_per_h, 2),
                "run_minutes": round(run_min, 1),
                "confidence": z.confidence,
            }
        )
    doc = {
        "schema": "agrisim.valve_schedule.v1",
        "root_depth_m": plan.root_depth_m,
        "target_vwc": plan.target_vwc,
        "trigger_vwc": plan.trigger_vwc,
        "total_litres": plan.total_litres,
        "zones_to_irrigate": plan.zones_to_irrigate,
        "emitter_l_per_h": emitter_l_per_h,
        "emitter_spacing_m": emitter_spacing_m,
        "valves": valves,
    }
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return path


def plan_summary_dict(plan: IrrigationPlan) -> dict[str, Any]:
    """Compact JSON-safe summary dict for API responses and console views."""
    out: dict[str, Any] = asdict(plan)
    out["zones"] = [asdict(z) for z in plan.zones]
    for z in out["zones"]:
        for k, v in list(z.items()):
            if isinstance(v, float) and not math.isfinite(v):
                z[k] = None
    return out

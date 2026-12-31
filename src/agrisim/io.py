"""Run-folder naming and writing. Names are Windows-safe (no ':'); runs are never overwritten."""

import csv
import dataclasses
import json
import math
from datetime import UTC, datetime
from io import BytesIO, StringIO
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import yaml
from matplotlib.figure import Figure

if TYPE_CHECKING:
    from agrisim.config import SimConfig
    from agrisim.sim import RunResult


def run_dir_name(seed: int, now: datetime | None = None) -> str:
    """Return e.g. '20261013T101500Z_seed7' for a UTC timestamp."""
    now = now or datetime.now(UTC)
    return f"{now.astimezone(UTC):%Y%m%dT%H%M%SZ}_seed{seed}"


def new_dir(root: Path, name: str) -> Path:
    """Create root/name, or root/name_1, name_2, ... if it already exists."""
    root.mkdir(parents=True, exist_ok=True)
    for i in range(1000):
        path = root / (name if i == 0 else f"{name}_{i}")
        try:
            path.mkdir()
            return path
        except FileExistsError:
            continue
    raise FileExistsError(f"could not create a new folder for {name} under {root}")


def _jsonable(obj: Any) -> Any:
    """NaN/inf -> None so the output is strict JSON."""
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_jsonable(v) for v in obj]
    return obj


def metrics_dict(result: "RunResult") -> dict[str, Any]:
    out: dict[str, Any] = _jsonable(
        {
            "seed": result.seed,
            "policy": result.policy,
            "map": dataclasses.asdict(result.map_metrics),
            "run": dataclasses.asdict(result.run_metrics),
            "soil": {
                "corr_length_m": result.corr_length,
                "anomalies": [dataclasses.asdict(a) for a in result.anomalies],
            },
        }
    )
    return out


def map_ranges(cfg: "SimConfig") -> dict[str, tuple[str, float, float]]:
    """Fixed colour map and value range per map image, so frames and runs are comparable."""
    lo, hi = cfg.soil.vwc_clip
    if hi <= lo:  # equal clip bounds: still a usable colour range
        lo, hi = lo - 0.01, hi + 0.01
    s = cfg.soil.std_vwc or 0.01  # a flat field (std_vwc 0) still needs an error scale
    return {
        "truth": ("viridis", lo, hi),
        "estimate": ("viridis", lo, hi),
        "abs_error": ("magma", 0.0, 2 * s),
        "variance": ("cividis", 0.0, (2 * s) ** 2),
    }


def save_figure(result: "RunResult", path: Path | BytesIO) -> None:
    f = result.cfg.field
    fig = Figure(figsize=(12, 8), layout="constrained")
    axes = fig.subplots(2, 2)
    maps = result.maps()
    for ax, (name, (cmap, lo, hi)) in zip(axes.flat, map_ranges(result.cfg).items(), strict=True):
        im = ax.imshow(
            maps[name],
            origin="lower",
            extent=(0, f.length_x, 0, f.width_y),
            cmap=cmap,
            vmin=lo,
            vmax=hi,
        )
        fig.colorbar(im, ax=ax, shrink=0.8)
        ax.set_title(name)
        ax.set_xlabel("x (m)")
        ax.set_ylabel("y (m)")
    xy = np.array([(r.x, r.y) for r in result.readings]).reshape(-1, 2)
    axes[0, 1].scatter(xy[:, 0], xy[:, 1], s=6, c="white", edgecolors="black", linewidths=0.3)
    m = result.map_metrics
    fig.suptitle(
        f"seed {result.seed}, {result.policy}: RMSE {m.rmse:.4f}, R2 {m.r2:.3f}, "
        f"probes {result.run_metrics.valid_probes}/{result.run_metrics.probes_used}, "
        f"contacts {result.run_metrics.plant_contacts} (soil parameters are placeholders)"
    )
    fig.savefig(path, dpi=110)


def save_run(
    result: "RunResult", out_dir: Path, *, capture: dict[str, bytes] | None = None
) -> None:
    """Save the complete run, optionally retaining large web exports as they are written.

    The CLI keeps streaming to disk. Capturing avoids reopening newly written files on
    the web server. Skip buffering unusually large tracks and grids.
    """
    from shutil import copyfile

    from agrisim.irrigation import (
        build_irrigation_plan,
        write_irrigation_plan_csv,
        write_valve_schedule_json,
    )

    snapshot = result.cfg.model_dump(mode="json")
    for section, key, name in [
        ("field", "geometry_path", "geometry.geojson"),
        ("soil", "initial_grid_path", "initial.npy"),
        ("mapping", "covariates_path", "covariates.npz"),
    ]:
        if source := snapshot[section][key]:
            copyfile(source, out_dir / name)
            snapshot[section][key] = name
    with (out_dir / "config.yaml").open("w", encoding="utf-8") as fh:
        yaml.safe_dump(snapshot, fh, sort_keys=False)
    with (out_dir / "metrics.json").open("w", encoding="utf-8") as fh:
        json.dump(metrics_dict(result), fh, indent=2)
    for name, grid in (
        ("truth.npy", result.truth_grid),
        ("estimate.npy", result.mean),
        ("variance.npy", result.var),
    ):
        if capture is None or grid.nbytes > 2 * 1024 * 1024:
            np.save(out_dir / name, grid)
        else:
            buf = BytesIO()
            np.save(buf, grid)
            capture[name] = buf.getvalue()
            (out_dir / name).write_bytes(capture[name])
    with (out_dir / "probes.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["t_s", "x_m", "y_m", "value_vwc", "valid", "sensor_id"])
        for r in result.readings:
            w.writerow([r.t, r.x, r.y, "" if r.value is None else r.value, r.valid, r.sensor_id])
    track = StringIO(newline="") if capture is not None and len(result.times) <= 100_000 else None
    with track or (out_dir / "path.csv").open("w", encoding="utf-8", newline="") as stream:
        w = csv.writer(stream)
        w.writerow(["t_s", "x_m", "y_m", "theta_rad"])
        w.writerows(np.column_stack([result.times, result.poses]).tolist())
        if track is not None and capture is not None:
            capture["path.csv"] = track.getvalue().encode("utf-8")
            (out_dir / "path.csv").write_bytes(capture["path.csv"])
    plan = build_irrigation_plan(result.cfg, result.layout, result.grid, result.mean, result.var)
    write_irrigation_plan_csv(plan, out_dir / "irrigation_plan.csv")
    write_valve_schedule_json(plan, out_dir / "valve_schedule.json", cfg=result.cfg)
    if capture is None:
        save_figure(result, out_dir / "maps.png")
    else:
        image = BytesIO()
        save_figure(result, image)
        capture["maps.png"] = image.getvalue()
        (out_dir / "maps.png").write_bytes(capture["maps.png"])

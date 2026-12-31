"""Compile a rectangular RGB plot. Derived planting positions remain simulation priors."""

import hashlib
import json
import math
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from PIL import Image
from shapely.geometry import LineString, Point, box, mapping

from agrisim import __version__
from agrisim.config import SimConfig, load
from agrisim.farm2sim.rows import detect
from agrisim.field import FieldLayout
from agrisim.mapping import CovariateStack
from agrisim.planning import LaneGraph

SCHEMA = "agrisim.world_manifest.v1"
FILES = {
    "geometry.geojson",
    "audit_report.json",
    "georef.json",
    "preview.png",
    "world.yaml",
    "covariates.npz",
}


def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def check(folder: Path) -> SimConfig:
    """Verify the closed package before loading its assets."""
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
    if (
        manifest["schema_version"] != SCHEMA
        or set(manifest["files_sha256"]) != FILES
        or not re.fullmatch("[a-z0-9_-]{2,64}", manifest["farm_id"])
    ):
        raise ValueError("invalid world manifest")
    for name, expected in manifest["files_sha256"].items():
        path = folder / name
        if path.is_symlink() or digest(path) != expected:
            raise ValueError(f"checksum mismatch for {name}")
    raw = yaml.safe_load((folder / "world.yaml").read_text(encoding="utf8"))
    if (
        "extends" in raw
        or raw["field"]["geometry_path"] != "geometry.geojson"
        or raw["mapping"]["covariates_path"] != "covariates.npz"
        or raw["soil"].get("initial_grid_path")
    ):
        raise ValueError("external world references")
    cfg = load(folder / "world.yaml")
    geo = json.loads((folder / "geometry.geojson").read_text(encoding="utf8"))
    if not (
        geo["georef"]
        == manifest["georef"]
        == json.loads((folder / "georef.json").read_text(encoding="utf8"))
        and json.loads((folder / "audit_report.json").read_text(encoding="utf8"))
        == manifest["v3_audit"]
    ):
        raise ValueError("inconsistent georeference or audit")
    layout = FieldLayout.from_geometry(cfg.field, folder / "geometry.geojson")
    LaneGraph.from_layout(layout)
    CovariateStack.from_npz(folder / "covariates.npz")
    return cfg


def build(
    cfg: SimConfig,
    image: Path,
    out: Path,
    gsd: float,
    epsg: int,
    east: float,
    north: float,
    terrain: Path | None = None,
) -> Path:
    """Use a north-up, row-aligned crop and optional co-registered bare-earth heights."""
    if not re.fullmatch("[a-z0-9_-]{2,64}", out.name) or not 32642 <= epsg <= 32647:
        raise ValueError("need lower-case farm ID and Indian UTM zone")
    if not math.isfinite(east) or not math.isfinite(north):
        raise ValueError("invalid origin")
    exg, rows, radii = detect(image, gsd)
    width, length = np.array(exg.shape) * gsd
    h = cfg.field.headland
    spacing = float(np.median(np.diff(rows)))
    radius = float(radii.max())
    raw = cfg.model_dump(mode="json", exclude_none=True)
    raw["field"].update(
        geometry_path="geometry.geojson",
        length_x=float(length),
        width_y=float(width),
        row_spacing=spacing,
        canopy_radius_max=radius,
        canopy_radius_min=float(radii.min()),
    )
    raw["soil"].pop("initial_grid_path", None)
    raw["mapping"]["covariates_path"] = "covariates.npz"
    SimConfig.model_validate(raw)
    georef = dict(
        epsg=epsg, origin_easting=east, origin_northing=north, rotation_rad=0.0, gsd_m=gsd
    )
    features: list[dict[str, Any]] = []

    def add(role: str, g: Any, **props: Any) -> None:
        features.append(
            dict(type="Feature", geometry=mapping(g), properties=dict(role=role, **props))
        )

    add("boundary", box(0.0, 0.0, length, width))
    for y, r in zip(rows, radii, strict=True):
        add("row", LineString([(h, y), (length - h, y)]))
        for x in np.arange(h, length - h, cfg.field.plant_spacing):
            add("stem", Point(x, y), canopy_radius=float(r))
    for y in (rows[:-1] + rows[1:]) / 2:
        add("lane", LineString([(h / 2, y), (length - h / 2, y)]))
    clear = np.diff(rows) - 2 * np.maximum(radii[:-1], radii[1:])
    blocked = np.flatnonzero(clear < 0.5958).tolist()
    slope = step = 0.0
    if terrain:
        z = np.asarray(np.load(terrain, allow_pickle=False), dtype=float)
        if z.shape != exg.shape or not np.isfinite(z).all():
            raise ValueError("terrain must be aligned with the image in metres")
        slope = float(np.degrees(np.arctan(np.hypot(*np.gradient(z, gsd)))).max())
        step = 1000 * max(float(np.abs(np.diff(z, axis=ax)).max()) for ax in (0, 1))
    audit = dict(
        pass_all=terrain is not None
        and not blocked
        and h >= 0.9543 + 2 * radius
        and slope <= 16.2
        and step <= 88,
        min_clear_lane_m=float(min(clear)),
        min_headland_m=h,
        max_slope_deg=slope,
        max_step_mm=step,
        impassable_lanes=blocked,
        terrain_supplied=bool(terrain),
        note="Headlands and stem spacing are assumed. Inspect obstacles on site. "
        "Ignore terrain metrics when terrain_supplied is false.",
    )
    out.mkdir(parents=True, exist_ok=False)

    def write(name: str, obj: Any) -> None:
        (out / name).write_text(json.dumps(obj, indent=2, allow_nan=False), encoding="utf8")

    write("geometry.geojson", dict(type="FeatureCollection", georef=georef, features=features))
    write("audit_report.json", audit)
    write("georef.json", georef)
    np.savez_compressed(out / "covariates.npz", resolution=gsd, origin=[0.0, 0.0], exg=exg)
    with Image.open(image) as original:
        original.thumbnail((1200, 1200))
        original.convert("RGB").save(out / "preview.png")
    header = (
        "# PRIOR: scale and origin supplied by operator. Row centres from ExG.\n"
        "# PLACEHOLDER: calibrate planting, headlands, weather and soil on site.\n"
    )
    (out / "world.yaml").write_text(header + yaml.safe_dump(raw, sort_keys=False), encoding="utf8")
    write(
        "manifest.json",
        dict(
            schema_version=SCHEMA,
            farm_id=out.name,
            created_utc=datetime.now(UTC).isoformat(),
            agrisim_version=__version__,
            georef=georef,
            provenance=dict(
                geometry_source="row-aligned RGB " + digest(image),
                soil_source="profile",
                weather_source="profile",
                commercial_safe=False,
            ),
            v3_audit=audit,
            files_sha256={key: digest(out / key) for key in sorted(FILES)},
        ),
    )
    check(out)
    return out / "world.yaml"

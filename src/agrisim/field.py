"""Procedural tomato-field layout: rows, plants, lanes, headlands and free space.

World frame: origin at the south-west corner, x along rows, y across rows.
Rows are centred in y so the outer lanes (beyond the first and last rows) are full-width lanes.
"""

import json
import math
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import numpy as np
import numpy.typing as npt
import shapely
from scipy.spatial import KDTree
from shapely.geometry import LineString, Polygon, box

from agrisim.config import FieldConfig

FloatArray = npt.NDArray[np.float64]
_EPS = 1e-9


@dataclass(frozen=True)
class GeoReference:
    epsg: int
    origin_easting: float
    origin_northing: float
    rotation_rad: float
    gsd_m: float


@dataclass(frozen=True)
class Obstacle:
    kind: str
    polygon: Polygon


@dataclass(frozen=True)
class ProbeSite:
    """A candidate probe location on a lane centreline."""

    x: float
    y: float
    lane: int


@dataclass(frozen=True, eq=False)
class FieldLayout:
    cfg: FieldConfig
    row_y: FloatArray  # (R,) row y-positions
    stems: FloatArray  # (P, 2) stem x, y
    canopy_radius: FloatArray  # (P,)
    lane_y: FloatArray  # (R + 1,) lane centreline y-positions, south to north
    lanes: tuple[LineString, ...]  # lane centrelines, x from headland/2 to length_x - headland/2
    headlands: tuple[Polygon, Polygon]  # west, east
    boundary: Polygon
    obstacles: tuple[Obstacle, ...] = ()
    georef: GeoReference | None = None
    imported: bool = False

    @classmethod
    def from_geometry(cls, cfg: FieldConfig, path: Path) -> "FieldLayout":
        """Read south-west local metres. Lanes are ordered from south to north."""
        from shapely.geometry import Point, shape

        data = json.loads(path.read_text(encoding="utf-8"))
        boundary = None
        obstacles: list[Obstacle] = []
        rows: list[float] = []
        lanes: list[LineString] = []
        stems: list[tuple[float, float]] = []
        radii: list[float] = []
        for feature in data["features"]:
            prop = feature["properties"]
            role = prop.get("role", prop.get("kind"))
            g = shape(feature["geometry"])
            if g.is_empty or not g.is_valid or g.has_z:
                raise ValueError(f"invalid local geometry for {role}")
            if role == "boundary" and isinstance(g, Polygon) and boundary is None:
                boundary = g
            elif role == "obstacle" and isinstance(g, Polygon):
                obstacles.append(Obstacle(prop.get("type", "obstacle"), g))
            elif role == "row" and isinstance(g, LineString):
                rows.append(g.centroid.y)
            elif role == "lane" and isinstance(g, LineString) and g.is_simple:
                lanes.append(g if g.coords[0][0] < g.coords[-1][0] else g.reverse())
            elif role == "stem" and isinstance(g, Point):
                radius = float(prop["canopy_radius"])
                if not 0 < radius <= cfg.canopy_radius_max:
                    raise ValueError("stem canopy radius exceeds field configuration")
                stems.append((g.x, g.y))
                radii.append(radius)
            else:
                raise ValueError(f"unknown or invalid geometry role {role}")
        envelope = box(0, 0, cfg.length_x, cfg.width_y)
        if boundary is None or not envelope.covers(boundary) or not rows:
            raise ValueError("geometry requires a local boundary within field limits and rows")
        if any(not boundary.covers(o.polygon) for o in obstacles):
            raise ValueError("obstacle outside field")
        # Drop blocked lanes entirely. Reconnecting across a pond would be unsafe.
        free = boundary.difference(shapely.union_all([o.polygon for o in obstacles]))
        lanes = sorted(
            (
                line
                for line in lanes
                if free.contains(line) and free.boundary.distance(line) >= cfg.stem_keepout
            ),
            key=lambda line: line.coords[0][1],
        )
        if not lanes:
            raise ValueError("no accessible lanes")
        h = cfg.headland
        ref = GeoReference(**data["georef"]) if data.get("georef") else None
        return cls(
            cfg,
            np.asarray(sorted(rows)),
            np.asarray(stems).reshape(-1, 2),
            np.asarray(radii),
            np.asarray([line.coords[0][1] for line in lanes]),
            tuple(lanes),
            (box(0, 0, h, cfg.width_y), box(cfg.length_x - h, 0, cfg.length_x, cfg.width_y)),
            boundary,
            tuple(obstacles),
            ref,
            True,
        )

    @classmethod
    def generate(cls, cfg: FieldConfig, rng: np.random.Generator) -> "FieldLayout":
        if cfg.geometry_path:
            return cls.from_geometry(cfg, Path(cfg.geometry_path))
        rs, h = cfg.row_spacing, cfg.headland
        n_rows = math.floor(cfg.width_y / rs + _EPS) - 1
        offset = (cfg.width_y - (n_rows + 1) * rs) / 2
        row_y = offset + rs * np.arange(1, n_rows + 1, dtype=np.float64)
        lane_y = offset + rs * (np.arange(n_rows + 1, dtype=np.float64) + 0.5)

        n_per_row = math.floor((cfg.length_x - 2 * h) / cfg.plant_spacing + _EPS) + 1
        xs = h + cfg.plant_spacing * np.arange(n_per_row)
        gx, gy = np.meshgrid(xs, row_y)
        stems_all = np.column_stack([gx.ravel(), gy.ravel()])
        keep = rng.random(len(stems_all)) >= cfg.plant_dropout_prob
        stems = stems_all[keep]
        radii = rng.uniform(cfg.canopy_radius_min, cfg.canopy_radius_max, len(stems))

        x0, x1 = h / 2, cfg.length_x - h / 2
        lanes = tuple(LineString([(x0, y), (x1, y)]) for y in lane_y)
        return cls(
            cfg=cfg,
            row_y=row_y,
            stems=stems,
            canopy_radius=radii,
            lane_y=lane_y,
            lanes=lanes,
            headlands=(
                box(0.0, 0.0, h, cfg.width_y),
                box(cfg.length_x - h, 0.0, cfg.length_x, cfg.width_y),
            ),
            boundary=box(0.0, 0.0, cfg.length_x, cfg.width_y),
        )

    @cached_property
    def free_space(self) -> shapely.Geometry:
        """Field minus canopy discs. Lazy: the union of ~900 discs is the slowest step here."""
        canopies = shapely.buffer(shapely.points(self.stems), self.canopy_radius)
        free = self.boundary.difference(shapely.union_all(canopies))
        for obs in self.obstacles:
            free = free.difference(obs.polygon.buffer(self.cfg.stem_keepout))
        return free

    def lane_sites(self, spacing: float) -> list[ProbeSite]:
        """Points every `spacing` m along each lane centreline (the same list for every field
        with this config)."""
        if self.imported:
            return [
                ProbeSite(pt.x, pt.y, i)
                for i, line in enumerate(self.lanes)
                for pt in (
                    line.interpolate(float(d)) for d in np.arange(0, line.length + _EPS, spacing)
                )
            ]
        (x0, _), (x1, _) = self.lanes[0].coords
        return lane_sites(self.lane_y, x0, x1, spacing)

    @cached_property
    def _stem_tree(self) -> KDTree:
        return KDTree(self.stems)

    def site_ok(self, sites: list[ProbeSite]) -> npt.NDArray[np.bool_]:
        """True where a site is at least stem_keepout from every stem."""
        if self.imported and sites:
            pts = shapely.points([(s.x, s.y) for s in sites])
            ok = np.asarray(shapely.contains(self.free_space, pts), dtype=bool)
            if len(self.stems):
                d, _ = self._stem_tree.query(np.array([(s.x, s.y) for s in sites]))
                ok &= d >= self.cfg.stem_keepout
            return ok
        if not sites or len(self.stems) == 0:
            return np.ones(len(sites), dtype=bool)
        d, _ = self._stem_tree.query(np.array([(s.x, s.y) for s in sites]))
        return np.asarray(d >= self.cfg.stem_keepout)

    def candidate_probe_sites(self, spacing: float) -> list[ProbeSite]:
        """Points every `spacing` m along each lane centreline, at least stem_keepout from stems."""
        sites = self.lane_sites(spacing)
        return [s for s, ok in zip(sites, self.site_ok(sites), strict=True) if ok]


def lane_sites(lane_y: FloatArray, x0: float, x1: float, spacing: float) -> list[ProbeSite]:
    """Every `spacing` m from x0 to x1 on each lane centreline y."""
    xs = np.arange(x0, x1 + _EPS, spacing)
    return [ProbeSite(float(x), float(y), lane) for lane, y in enumerate(lane_y) for x in xs]

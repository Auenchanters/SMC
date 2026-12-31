import json
from pathlib import Path

import numpy as np
import pytest
import yaml
from shapely.geometry import LineString, Point, Polygon, box, mapping

from agrisim.config import load
from agrisim.mapping import CovariateStack, GridSpec, KEDMapper, KrigingMapper
from agrisim.safety import ObstacleContact, contacts
from agrisim.sensor import ProbeReading
from agrisim.sim import run_survey
from agrisim.soil import SoilTruth
from agrisim.view3d import scene_dict
from agrisim.weather import LowerLayer, water_balance_2layer

ROOT = Path(__file__).resolve().parents[1] / "configs"
KOLAR = ROOT / "scenarios/india_kolar_tomato_v3.yaml"


def feature(role, g, **props):
    return dict(type="Feature", properties=dict(role=role, **props), geometry=mapping(g))


@pytest.mark.parametrize("policy", ["fixed_spacing", "planned_survey"])
def test_imported_run(tmp_path, policy):
    cfg = load(KOLAR)
    shapes = [
        feature("boundary", Polygon([(0, 0), (40, 0), (39.9, 24), (0.1, 24)])),
        feature("obstacle", box(12, 4, 15, 6), type="pond"),
        feature("row", LineString([(2.5, 3), (37.5, 3)])),
        feature("stem", Point(20, 3), canopy_radius=0.25),
    ]
    for y in (1, 5, 9):
        shapes.append(feature("lane", LineString([(1.25, y), (18, y + 0.25), (38.5, y)])))
    (tmp_path / "geometry.geojson").write_text(
        json.dumps(dict(type="FeatureCollection", features=shapes)), encoding="utf8"
    )
    np.save(tmp_path / "start.npy", np.full((96, 160), 0.2))
    np.savez(
        tmp_path / "obs.npz",
        ndvi=np.arange(96 * 160).reshape(96, 160),
        resolution=0.25,
        origin=[0, 0],
    )
    raw = cfg.model_dump(mode="json")
    raw["field"]["geometry_path"] = "geometry.geojson"
    raw["soil"]["initial_grid_path"] = "start.npy"
    raw["mapping"].update(covariates_path="obs.npz", method="ked")
    path = tmp_path / "world.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf8")
    result = run_survey(load(path), 7, policy, budget=8)
    assert len(result.layout.lanes) == 2 and not result.contacts and len(result.readings) == 8
    assert np.isfinite(result.mean).all()
    scene = scene_dict(result)
    assert scene["version"] == 2 and len(scene["lanes_xy"][0]) == 3
    bad = contacts([[13, 5, 0], [0.05, 2, 0]], cfg.rover, result.layout)
    assert len(bad) == 2 and all(isinstance(h, ObstacleContact) for h in bad)
    raw["soil"]["initial_grid_path"] = "../outside.npy"
    path.write_text(yaml.safe_dump(raw), encoding="utf8")
    with pytest.raises(ValueError, match="escapes"):
        load(path)


def test_bad_rasters():
    for a in [np.ones((1, 2)), np.full((2, 2), np.nan), np.full((2, 2), 1.01)]:
        with pytest.raises(ValueError):
            SoilTruth.from_array(a, 1)
    with pytest.raises(ValueError):
        CovariateStack({"truth": np.ones((4, 4))}, 1)
    a = np.arange(4.0).reshape(2, 2)
    stack = CovariateStack({"ndvi": a}, 1.0)
    a[:] = 0
    assert stack.sample(1.0, 1.0)[0] == 1.5
    with pytest.raises(ValueError):
        stack.layers["ndvi"][0, 0] = 1


@pytest.mark.parametrize("use_raster", [True, False])
def test_drift_on_observable_signal(use_raster):
    cfg = load(KOLAR)
    grid = GridSpec(24, 24, 0.25)
    xx, yy = np.meshgrid(grid.x_centres, grid.y_centres)
    diffs = []
    for seed in range(30):
        rng = np.random.default_rng(seed)
        signal = (
            np.sin(xx + yy) if use_raster else np.where(xx >= 2.5, np.cos(np.pi * yy / 1.5) ** 2, 0)
        )
        if not use_raster:
            signal[yy < 0.75] = 0
        stack = CovariateStack({"ndvi": signal}, 0.25) if use_raster else None
        actual = 0.18 + 0.09 * signal + rng.normal(0, 0.005, signal.shape)
        k = KEDMapper(
            cfg.mapping.model_copy(update={"anisotropic": True}),
            stack,
            None if use_raster else cfg.field,
        )
        ok = KrigingMapper(cfg.mapping)
        for idx in rng.choice(xx.size, 32, replace=False):
            reading = ProbeReading(xx.flat[idx], yy.flat[idx], 0, actual.flat[idx], True)
            k.update(reading)
            ok.update(reading)
        m, v = k.estimate(grid)
        assert np.isfinite(v).all() and v.min() >= 0
        baseline = ok.estimate(grid)[0]
        diffs.append(np.mean((baseline - actual) ** 2) - np.mean((m - actual) ** 2))
    assert np.count_nonzero(np.array(diffs) > 0) >= 27


def test_storage_and_crack_bypass():
    cfg = load(KOLAR)
    p = cfg.weather.physical
    from agrisim.config import SubsurfaceLayerConfig, VertisolConfig

    cracks = VertisolConfig(
        crack_threshold_vwc=0.2, gamma=1, max_bypass_fraction=0.65, swell_tau_h=5
    )
    sub = SubsurfaceLayerConfig(
        depth_m=0.3, initial_vwc=0.29, root_fraction_top=0.6, free_drainage=False
    )
    top = np.array([0.15, 0.21])
    low = LowerLayer(np.full(2, 0.29), np.array([1.0, 0.0]))
    plain = p.model_copy(update={"subsurface": sub})
    wet = water_balance_2layer(top, low, 100.0, 0.0, 0.05, 0.10, plain)
    rise = water_balance_2layer(top, low, 0.0, 0.0, 0.05, 0.10, plain)
    assert rise.top[0] > top[0]
    clay = p.model_copy(update={"subsurface": sub.model_copy(update={"vertisol": cracks})})
    bypass = water_balance_2layer(top, low, 100.0, 0.0, 0.05, 0.10, clay)
    assert bypass.bottom[0] > wet.bottom[0] and bypass.runoff_mm[0] < wet.runoff_mm[0]
    storage = top * 100 + low.vwc * 300
    for k in range(24 * 12):
        supply = 100 if k < 2 else np.array([0.0, 0.25])
        step = water_balance_2layer(top, low, supply, 0.2, 1 / 12, 0.10, clay)
        storage = storage + supply / 12 - step.runoff_mm - step.et_mm - step.drainage_mm
        top, low = step.top, LowerLayer(step.bottom, step.cracks)
        np.testing.assert_allclose(top * 100 + low.vwc * 300, storage, atol=1e-9, rtol=0)

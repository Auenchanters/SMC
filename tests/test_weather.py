from pathlib import Path

import numpy as np

from agrisim.config import SimConfig, WeatherConfig, load
from agrisim.sensor import ProbeReading
from agrisim.sim import run_survey
from agrisim.weather import bring_forward, current_view, rain_mm

RAIN = Path(__file__).resolve().parents[1] / "configs" / "scenarios" / "rain_shower.yaml"


def test_scenario_extends_the_demo_config(cfg: SimConfig) -> None:
    rain = load(RAIN)
    assert rain.field == cfg.field and rain.rover == cfg.rover
    assert rain.weather is not None and rain.weather.rain
    assert rain.probe.bad_contact_prob > 0 and rain.probe.noise_std == cfg.probe.noise_std


def test_rain_wets_the_soil_and_sun_dries_it() -> None:
    w = load(RAIN).weather
    assert w is not None
    e = w.rain[0]
    assert rain_mm(w, e.start_s, e.start_s + e.duration_s) == e.rate_mm_per_h * e.duration_s / 3600
    clip = (0.05, 0.45)
    wet = bring_forward(w, 0.2, 0, e.start_s + e.duration_s, clip)
    assert wet > 0.2 + 0.5 * rain_mm(w, 0, e.start_s + e.duration_s) / 1000 / w.layer_depth
    dry = WeatherConfig(**{**w.model_dump(), "rain": ()})
    assert bring_forward(dry, 0.2, 0, 3600, clip) < 0.2


def test_truth_changes_with_the_weather_and_is_deterministic() -> None:
    cfg = load(RAIN)
    a = run_survey(cfg, 3, "fixed_spacing", budget=8)
    b = run_survey(cfg, 3, "fixed_spacing", budget=8)
    assert np.array_equal(a.truth_grid, b.truth_grid) and a.readings == b.readings
    before, after = a.truth_at(0).grid, a.truth_at(1300).grid
    assert (after - before).mean() > 0.01  # the shower soaked in
    assert (after - before).std() > 0.001  # but not evenly


def test_current_view_drops_superseded_and_failed_readings() -> None:
    old = ProbeReading(1.0, 1.0, 0.0, 0.20, True)
    failed = ProbeReading(5.0, 1.0, 5.0, None, False)
    new = ProbeReading(1.15, 1.0, 10.0, 0.30, True)
    assert current_view([old, failed, new], None, 10.0, (0.05, 0.45)) == [new]
    assert current_view([new, ProbeReading(1.0, 1.0, 20.0, None, False)], None, 20, (0, 1)) == [new]


def test_rover_rechecks_doubtful_spots_without_touching_plants() -> None:
    cfg = load(RAIN)
    for policy, budget in (("recheck", 30), ("fixed_plus_recheck", 60)):
        res = run_survey(cfg, 7, policy, budget=budget)
        xy = np.array([(r.x, r.y) for r in res.readings])
        again = sum(bool((np.hypot(*(xy[:i] - xy[i]).T) < 0.5).any()) for i in range(len(xy)))
        assert again >= 1, policy
        assert res.run_metrics.probes_used == budget
        assert res.run_metrics.plant_contacts == 0


def test_batched_forecast_matches_individual_probes() -> None:
    from dataclasses import replace

    for path in [RAIN, RAIN.with_name("india_kolar_tomato_v3.yaml")]:
        cfg = load(path)
        w = cfg.weather
        assert w
        rng = np.random.default_rng(19)
        rows = [
            ProbeReading(float(i), 2, float(t), float(rng.uniform(0.08, 0.38)), True)
            for i, t in enumerate(rng.uniform(0, 3600, 50))
        ]
        for now in [0.0, 71.0, 1800.0, 3617.0]:
            expected = [
                replace(r, value=bring_forward(w, r.value, r.t, now, cfg.soil.vwc_clip))
                for r in rows
                if r.value is not None
            ]
            actual = current_view(rows, w, now, cfg.soil.vwc_clip)
            assert [(r.x, r.t) for r in actual] == [(r.x, r.t) for r in expected]
            np.testing.assert_allclose(
                [r.value for r in actual], [r.value for r in expected], rtol=0, atol=1e-14
            )


def test_replacement_ties_radius_and_refusals() -> None:
    a = ProbeReading(0, 0, 1, 0.25, True)
    b = ProbeReading(0.3, 0, 2, 0.2, True)
    fail = ProbeReading(0.39, 0, 0, None, False)
    assert current_view([b, fail, a], None, 2, (0, 1), keep_failed=True) == [b, a]
    assert current_view([a, a], None, 1, (0, 1)) == []
    assert current_view([], None, 0, (0, 1)) == []


def test_large_spatial_index_handles_ties_and_strict_distance() -> None:
    far = [ProbeReading(x, 1, 0, 0.2, True) for x in range(1, 20)]
    tied = ProbeReading(0, 0, 2, 0.2, True)
    edge = ProbeReading(0.3, 0, 3, 0.3, True)
    assert current_view([tied, *far, tied, edge], None, 3, (0, 1)) == [*far, edge]

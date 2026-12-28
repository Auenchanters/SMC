import json
import re
import threading
import urllib.request
from pathlib import Path

from typer.testing import CliRunner

from agrisim.cli import app
from agrisim.config import SimConfig
from agrisim.sim import run_survey
from agrisim.view3d import VIEWER, make_server, scene_dict, write_scene

REPO = Path(__file__).resolve().parents[1]


def test_scene_matches_the_run(cfg: SimConfig) -> None:
    res = run_survey(cfg, 3, budget=6)
    s = scene_dict(res)
    cells = res.grid.nx * res.grid.ny
    assert len(s["probes"]) == len(res.readings) == 6
    # One map per number of readings so far, 0 to 6, each covering the whole grid.
    assert len(s["estimate"]) == len(s["sd"]) == len(s["rmse"]) == 7
    assert all(len(m) == cells for m in s["estimate"]) and len(s["truth"]) == cells
    assert s["estimate"][0] == [None] * cells  # no readings, no map
    t = s["path"]["t"]
    assert t[0] == 0 and t[-1] == round(float(res.times[-1]), 2) and t == sorted(t)
    # The rover stands still while probing: both ends of every stop are kept.
    for p in s["probes"]:
        assert p["t"] in t and round(p["t"] - cfg.probe.insertion_time_s, 2) in t
    assert len(s["stems"]) == len(s["canopy"]) == len(res.layout.stems)
    json.dumps(s, allow_nan=False)  # strict JSON: NaN became null


def test_server_serves_viewer_and_scene(cfg: SimConfig, tmp_path: Path) -> None:
    write_scene(run_survey(cfg, 3, budget=5), tmp_path)
    server = make_server(tmp_path)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        with urllib.request.urlopen(base + "/") as r:
            assert "Soil-moisture survey" in r.read().decode("utf-8")
        for path in ("/app.js", "/rover-model.mjs", "/vendor/three.module.js"):
            with urllib.request.urlopen(base + path) as r:
                assert r.headers["Content-Type"] == "text/javascript"  # module scripts need it
        with urllib.request.urlopen(base + "/run/scene.json") as r:
            assert len(json.loads(r.read())["probes"]) == 5
            assert r.headers["Cache-Control"] == "no-cache"  # never replay a cached older run
        with urllib.request.urlopen(base + "/viewer.css") as r:
            assert r.headers["Content-Type"] == "text/css"
    finally:
        server.shutdown()
        server.server_close()


def test_viewer_rover_model_is_the_hardware_model() -> None:
    copy = (VIEWER / "rover-model.mjs").read_bytes()
    assert copy == (REPO / "hardware" / "rover-v3" / "model.mjs").read_bytes(), (
        "copy hardware/rover-v3/model.mjs to src/agrisim/viewer3d/rover-model.mjs"
    )


def test_view_needs_a_scene(tmp_path: Path) -> None:
    res = CliRunner().invoke(app, ["view", str(tmp_path)])
    assert res.exit_code == 2
    # On CI (GITHUB_ACTIONS) the error box is coloured; compare the plain text.
    assert "--view" in re.sub(r"\x1b\[[0-9;]*m", "", res.output)


def test_scene_carries_the_physical_soil_model(cfg: SimConfig) -> None:
    from agrisim.config import load

    assert scene_dict(run_survey(cfg, 3, budget=5))["physics"] is None  # the simple bucket: nothing
    drip = load(REPO / "configs" / "scenarios" / "drip_irrigation.yaml")
    s = scene_dict(run_survey(drip, 3, budget=5))
    p = s["physics"]
    assert p["texture"] == "sandy loam" and p["wilting_point"] < p["field_capacity"] < p["porosity"]
    assert len(p["irrigation"]) == 1 and len(p["mean_k"]) == len(p["dry_k"]) == 6
    assert all(0 <= d <= 1 for d in p["dry_k"]) and len(s["truth_k"]) == 6
    json.dumps(s, allow_nan=False)
    for name in ("data.js", "hud.js", "playback.js"):  # the page reads what the scene now carries
        assert "PHYS" in (VIEWER / "js" / name).read_text(encoding="utf-8")


def test_scene_weather_timeline_and_overhaul_assets(cfg: SimConfig, tmp_path: Path) -> None:
    from agrisim.config import load

    plain = scene_dict(run_survey(cfg, 3, budget=5))
    assert plain["weather_t"] is None and plain["weather_vwc"] is None

    rain = load(REPO / "configs" / "scenarios" / "rain_shower.yaml")
    res = run_survey(rain, 3, budget=5)
    s = scene_dict(res)
    wt, wv = s["weather_t"], s["weather_vwc"]
    assert wt is not None and wv is not None
    assert len(wt) == len(wv) >= 2 and wt == sorted(wt) and wt[0] == 0.0
    cells = res.grid.nx * res.grid.ny
    assert all(len(grid) == cells for grid in wv)
    json.dumps(s, allow_nan=False)

    for rel in (
        "js/wind.js",
        "js/tracks.js",
        "js/particles.js",
        "assets/soil/cracked_red_ground_color.jpg",
        "assets/soil/dry_ground_01_color.jpg",
        "assets/wood/bark_brown_02_color.jpg",
        "assets/foliage/tomato_leaf_albedo.png",
        "assets/foliage/tomato_leaf_normal.jpg",
        "assets/foliage/tomato_leaf_rtt.jpg",
        "assets/foliage/tree_leaf_albedo.png",
    ):
        assert (VIEWER / rel).is_file(), f"missing 3D viewer asset/module: {rel}"

    write_scene(res, tmp_path)
    server = make_server(tmp_path)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        with urllib.request.urlopen(base + "/assets/foliage/tomato_leaf_albedo.png") as r:
            assert r.headers["Content-Type"] == "image/png"
        with urllib.request.urlopen(base + "/js/tracks.js") as r:
            assert r.headers["Content-Type"] == "text/javascript"
    finally:
        server.shutdown()
        server.server_close()

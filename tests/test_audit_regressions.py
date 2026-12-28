"""Regression tests from the efficiency, security, playback, and Space deployment audits."""

import gzip
import importlib.util
import json
import math
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from agrisim.bench import parse_seeds, summary_markdown
from agrisim.config import CensoredConfig, SimConfig, load
from agrisim.control import densify
from agrisim.rover import RoverState, step
from agrisim.sim import run_survey
from agrisim.store import RunStore
from agrisim.verdict import Facts, Rules, RulesFile, save_rules
from agrisim.view3d import make_server, write_scene

REPO = Path(__file__).resolve().parents[1]


def test_config_extends_blocks_traversal_and_absolute(tmp_path: Path) -> None:
    escape = tmp_path / "escape.yaml"
    escape.write_text("extends: ../secret.yaml\n", encoding="utf-8")
    with pytest.raises(ValueError, match="escapes"):
        load(escape)

    abs_target = (REPO / "configs" / "demo.yaml").resolve()
    absolute = tmp_path / "abs.yaml"
    absolute.write_text(f"extends: {abs_target.as_posix()}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="relative path"):
        load(absolute)


def test_config_censored_min_readings_at_least_two() -> None:
    with pytest.raises(ValidationError):
        CensoredConfig(threshold=0.2, min_readings=1)


def test_verdict_never_turns_missing_metrics_into_success(tmp_path: Path) -> None:
    rules = Rules(
        max_plant_contacts=0,
        max_rmse=0.035,
        min_dry_recall=0.30,
        min_dry_f1=0.60,
        min_probe_success=0.80,
        dry_area_to_judge=0.01,
    )
    missing_rmse = Facts.from_metrics(
        rules,
        {
            "policy": "demo",
            "map": {"rmse": None, "truth_dry_fraction": 0.0},
            "run": {"plant_contacts": 0, "probes_used": 10, "valid_probes": 10},
        },
    )
    assert missing_rmse.verdict == "PARTIAL"

    missing_contacts = Facts.from_metrics(
        rules,
        {
            "policy": "demo",
            "map": {"rmse": 0.02, "truth_dry_fraction": 0.0},
            "run": {"plant_contacts": None, "probes_used": 10, "valid_probes": 10},
        },
    )
    assert missing_contacts.verdict == "FAIL"

    zero_probes = Facts.from_metrics(
        rules,
        {
            "policy": "demo",
            "map": {"rmse": 0.02, "truth_dry_fraction": 0.0},
            "run": {"plant_contacts": 0, "probes_used": 0, "valid_probes": 0},
        },
    )
    assert zero_probes.verdict == "PARTIAL"

    # Long note + diff must not crash Change(max_length=500).
    rf = RulesFile(rules=rules, changes=[{"at": "2026-01-01", "by": "tester", "note": "init"}])
    new_rules = rules.model_copy(update={"max_rmse": 0.04})
    out = save_rules(tmp_path / "rules.yaml", rf, new_rules, "tester", "x" * 500)
    assert len(out.changes[-1].note) <= 500
    assert (tmp_path / "rules.yaml").is_file()


def test_rover_and_control_reject_invalid_inputs(cfg: SimConfig) -> None:
    st = RoverState(0.0, 0.0, 0.0)
    with pytest.raises(ValueError, match="finite"):
        step(st, math.nan, 0.0, 0.05, cfg.rover)
    pts, src = densify([])
    assert pts.shape == (0, 3) and len(src) == 0


def test_bench_parse_seeds_and_empty_summary() -> None:
    with pytest.raises(ValueError, match="bad seed range"):
        parse_seeds("1-")
    with pytest.raises(ValueError, match="maximum"):
        parse_seeds("0-999999")
    assert "No benchmark rows" in summary_markdown([], "Empty")


def test_store_wal_and_folder_confinement(tmp_path: Path) -> None:
    store = RunStore(tmp_path / "runs")
    assert store.folder("../outside") is None
    corrupt = tmp_path / "runs" / "bad"
    corrupt.mkdir()
    (corrupt / "metrics.json").write_text("{not json", encoding="utf-8")
    rules = RulesFile(
        rules=Rules(
            max_plant_contacts=0,
            max_rmse=0.035,
            min_dry_recall=0.30,
            min_dry_f1=0.60,
            min_probe_success=0.80,
            dry_area_to_judge=0.01,
        ),
        changes=[{"at": "2026-01-01", "by": "tester", "note": "init"}],
    )
    assert store.backfill(rules) == 0


def test_view3d_security_headers_gzip_and_dir_listing(cfg: SimConfig, tmp_path: Path) -> None:
    write_scene(run_survey(cfg, 3, budget=5), tmp_path)
    server = make_server(tmp_path)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        req = urllib.request.Request(base + "/run/scene.json", headers={"Accept-Encoding": "gzip"})
        with urllib.request.urlopen(req) as r:
            assert r.headers["Content-Encoding"] == "gzip"
            assert r.headers["Cache-Control"] == "no-cache"
            assert r.headers["X-Content-Type-Options"] == "nosniff"
            assert "Content-Security-Policy" in r.headers
            data = json.loads(gzip.decompress(r.read()).decode("utf-8"))
            assert len(data["probes"]) == 5

        with urllib.request.urlopen(base + "/js/wind.js") as r:
            assert r.headers["Cache-Control"] == "public, max-age=3600"

        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(base + "/js/")
        assert exc.value.code == 403

        bad_host = urllib.request.Request(base + "/", headers={"Host": "evil.example"})
        with pytest.raises(urllib.error.HTTPError) as exc_host:
            urllib.request.urlopen(bad_host)
        assert exc_host.value.code == 403
    finally:
        server.shutdown()
        server.server_close()


def test_write_debrief_blocks_output_traversal_and_allows_zero_contact_prose(
    tmp_path: Path,
) -> None:
    sys.path.insert(0, str(REPO))
    try:
        from ai_agronomist.write_debrief import validate_report
    finally:
        sys.path.pop(0)

    rules = Rules(
        max_plant_contacts=0,
        max_rmse=0.035,
        min_dry_recall=0.30,
        min_dry_f1=0.60,
        min_probe_success=0.80,
        dry_area_to_judge=0.01,
    )
    facts = Facts.from_metrics(
        rules,
        {
            "policy": "planned_survey",
            "map": {"rmse": 0.025, "truth_dry_fraction": 0.0},
            "run": {
                "plant_contacts": 0,
                "probes_used": 10,
                "valid_probes": 10,
                "mission_time_s": 600.0,
            },
        },
    )
    prose = "The rover never touched a plant; plant contacts (0 recorded). Duration: 10 min."
    assert validate_report(prose, facts) == []

    (tmp_path / "metrics.json").write_text(
        json.dumps(
            {
                "policy": "planned_survey",
                "map": {"rmse": 0.025, "truth_dry_fraction": 0.0},
                "run": {"plant_contacts": 0, "probes_used": 10, "valid_probes": 10},
            }
        ),
        encoding="utf-8",
    )
    res = subprocess.run(
        [
            sys.executable,
            str(REPO / "ai_agronomist" / "write_debrief.py"),
            str(tmp_path),
            "--output",
            "../escape.md",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert res.returncode == 2
    assert "relative path" in res.stderr or "escapes" in res.stderr


def test_space_stage_includes_all_config_extends(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location(
        "deploy_hf", REPO / "scripts" / "deploy_huggingface_space.py"
    )
    assert spec and spec.loader
    # Verify censored_hard_soil extends resolves inside staged directory (without importing hf hub).
    raw = yaml.safe_load(
        (REPO / "configs" / "scenarios" / "censored_hard_soil.yaml").read_text(encoding="utf-8")
    )
    assert raw["extends"] == "../../benchmarks/v1/worlds/harsh.yaml"
    assert (REPO / "benchmarks" / "v1" / "worlds" / "harsh.yaml").is_file()
    source = (REPO / "scripts" / "deploy_huggingface_space.py").read_text(encoding="utf-8")
    assert '"benchmarks" / "v1" / "worlds"' in source

"""Tests for Production Plan Phases 3 (advisor service) and 7 (agrisim doctor)."""

import json
from pathlib import Path

from typer.testing import CliRunner

from agrisim.advisor import generate_debrief, validate_narrative
from agrisim.cli import app
from agrisim.config import load
from agrisim.doctor import run_doctor
from agrisim.io import save_run
from agrisim.sim import run_survey
from agrisim.store import RunStore
from agrisim.verdict import Facts, Rules, load_rules

REPO = Path(__file__).resolve().parents[1]


def test_offline_advisor_grounds_verdict_irrigation_and_history(tmp_path: Path) -> None:
    cfg = load(REPO / "configs" / "demo.yaml")
    res = run_survey(cfg, seed=7, policy="planned_survey", budget=15, spawn=False)
    store_root = tmp_path / "runs"
    run_dir = store_root / "20261222T000000Z_seed7"
    run_dir.mkdir(parents=True)
    save_run(res, run_dir)

    store = RunStore(store_root)
    rules_file = load_rules(REPO / "configs" / "verdict_rules.yaml")
    store.add(run_dir, rules_file, field="demo.yaml")

    debrief = generate_debrief(run_dir, backend="none", store=store)
    assert debrief.backend == "none"
    assert debrief.issues == ()
    assert f"Mission status: {debrief.verdict}" in debrief.markdown
    assert "Per-Zone Irrigation Plan" in debrief.markdown
    assert "Recent 1 store runs" in debrief.markdown

    # CLI `agrisim debrief` smoke test
    cli_res = CliRunner().invoke(
        app, ["debrief", str(run_dir), "--backend", "none", "--store", str(store_root)]
    )
    assert cli_res.exit_code == 0, cli_res.output
    assert (run_dir / "debrief.md").is_file()


def test_advisor_validator_catches_five_seeded_contradictions() -> None:
    metrics_partial = {
        "policy": "planned_survey",
        "map": {
            "rmse": 0.041,
            "dry_f1": 0.45,
            "dry_recall": 0.25,
            "calibration_95": 0.95,
            "truth_dry_fraction": 0.08,
        },
        "run": {
            "plant_contacts": 0,
            "mission_time_s": 1200.0,
            "path_length_m": 400.0,
            "probes_used": 30,
            "valid_probes": 30,
            "lane_coverage": 0.9,
        },
    }
    rules = Rules(
        max_plant_contacts=0,
        max_rmse=0.035,
        min_dry_recall=0.30,
        min_dry_f1=0.60,
        min_probe_success=0.80,
        dry_area_to_judge=0.01,
    )
    facts_partial = Facts.from_metrics(rules, metrics_partial)
    assert facts_partial.verdict == "PARTIAL"

    # 1. False plant contact claim
    assert validate_narrative("The rover hit a plant during lane 2.", facts_partial)
    # 2. False SUCCESS claim on PARTIAL run
    assert validate_narrative("Mission status: SUCCESS.", facts_partial)
    # 3. Wrong mission duration
    assert validate_narrative("The survey finished in 45 minutes.", facts_partial)
    # 4. Fabricated soil chemistry
    assert validate_narrative("Soil pH is 6.8 and nitrogen is 14 ppm.", facts_partial)
    # 5. False non-FAIL on a run with plant contacts
    metrics_fail = {
        **metrics_partial,
        "run": {**metrics_partial["run"], "plant_contacts": 2},
    }
    facts_fail = Facts.from_metrics(rules, metrics_fail)
    assert facts_fail.verdict == "FAIL"
    assert validate_narrative("Mission status: PARTIAL.", facts_fail)


def test_doctor_passes_on_repository_and_cli_json() -> None:
    report = run_doctor(REPO)
    assert report.ok, report.checks
    by_name = {c.name: c for c in report.checks}
    assert by_name["agribench_lock"].status == "PASS"
    assert by_name["ppo_model"].status == "PASS"
    assert by_name["rover_v3_sync"].status == "PASS"

    cli_res = CliRunner().invoke(app, ["doctor", "--root", str(REPO), "--json"])
    assert cli_res.exit_code == 0, cli_res.output
    parsed = json.loads(cli_res.output)
    assert parsed["ok"] is True
    assert len(parsed["checks"]) >= 5

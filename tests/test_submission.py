"""Submission regression cases for the current field suite and the shared gate."""

import csv
import dataclasses
import json
import math
import shutil
from pathlib import Path

import numpy as np
import pytest
import yaml
from typer.testing import CliRunner

from agrisim import suite
from agrisim.cli import app
from agrisim.config import load
from agrisim.field_score import summarise_field
from agrisim.irrigation import build_irrigation_plan, evaluate_water_regret
from agrisim.sim import run_survey
from agrisim.verdict import Facts, load_rules

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "benchmarks/v2"
RULES = load_rules(ROOT / "configs/verdict_rules.yaml").rules
DEMO = ROOT / "configs/demo.yaml"


def test_all_current_presets_and_draft_rules_have_frozen_equivalents():
    spec = suite.load_suite(V2)
    assert spec.version == 2 and not suite.lock_problems(V2)
    assert spec.field_protocol.rules == RULES
    live = [DEMO, *sorted((ROOT / "configs/scenarios").glob("*.yaml"))]
    assert {t.world for t in spec.tasks} == {f"worlds/{f.name}" for f in live}
    for path in live:
        assert load(path) == load(V2 / "worlds" / path.name)
    assert {t.budget for t in spec.tasks if t.world.endswith("rover_v5.yaml")} == {10, 30, 60, 100}


@pytest.mark.parametrize(
    "changes",
    [
        {"baselines": ["random", "random"]},
        {"oracles": ["oracle_dry", "oracle_dry"]},
        {"metrics": {}},
        {"tasks": []},
        {"fresh_seeds": {"full": 1}},
        {"public_seeds": {"quick": "200,200", "full": "200-210"}},
        {"public_seeds": {"quick": "0-1", "full": "2147483648"}},
    ],
)
def test_invalid_suites_cannot_be_scored(changes):
    with pytest.raises(ValueError):
        suite.SuiteSpec.model_validate(suite.load_suite(V2).model_dump() | changes)


@pytest.mark.parametrize("tasks", ["demo_b30,demo_b30", "demo_b30,hot_b30", ",", "demo_b30,"])
def test_ambiguous_task_selection_is_not_silently_ignored(tmp_path, tasks):
    result = CliRunner().invoke(
        app, ["suite", "--suite", str(V2), "--tasks", tasks, "--out", str(tmp_path)]
    )
    assert result.exit_code == 2
    assert not list(tmp_path.iterdir())


def test_bench_alias_is_not_counted_twice(tmp_path):
    result = CliRunner().invoke(
        app,
        [
            "bench",
            "--config",
            str(DEMO),
            "--out",
            str(tmp_path),
            "--strategies",
            "full_coverage,fixed_spacing",
        ],
    )
    assert result.exit_code == 2 and "duplicate strategies" in result.output


@pytest.mark.parametrize(
    "key,value",
    [
        ("plant_contacts", float("nan")),
        ("plant_contacts", False),
        ("plant_contacts", 0.8),
        ("valid_probes", 11),
        ("probes_used", None),
        ("valid_probes", float("inf")),
        ("probes_used", 4.5),
        ("valid_probes", True),
        ("valid_probes", -1),
    ],
)
def test_bad_telemetry_never_earns_success(key, value):
    metrics = {
        "map": {"rmse": 0.01, "truth_dry_fraction": 0},
        "run": {"plant_contacts": 0, "probes_used": 10, "valid_probes": 10, key: value},
    }
    facts = Facts.from_metrics(RULES, metrics)
    assert facts.verdict == ("FAIL" if key == "plant_contacts" else "PARTIAL")


@pytest.mark.parametrize(
    "key,value",
    [
        ("truth_dry_fraction", None),
        ("truth_dry_fraction", -0.1),
        ("rmse", -1),
        ("dry_f1", 2),
        ("dry_recall", 1.01),
        ("dry_f1", "inf"),
    ],
)
def test_bad_scores_never_earn_success(key, value):
    metrics = {
        "map": {
            "rmse": 0.01,
            "truth_dry_fraction": 0.5,
            "dry_f1": 0.8,
            "dry_recall": 0.6,
            key: value,
        },
        "run": {"plant_contacts": 0, "probes_used": 10, "valid_probes": 10},
    }
    assert Facts.from_metrics(RULES, metrics).verdict == "PARTIAL"


def test_deadline_excludes_later_readings_from_water_and_accuracy():
    cfg = load(V2 / "worlds/rover_v5.yaml")
    protocol = suite.load_suite(V2).field_protocol
    res = run_survey(cfg, 7, "planned_survey", budget=10)
    d = res.readings[3].t

    def score(result, at):
        return suite.score_at_deadline(result, at, cfg.mapping.dry_threshold, protocol)

    early = score(res, d)
    assert early["probes_by_deadline"] == 4
    assert early["finished_on_time"] == 0
    late = tuple(
        dataclasses.replace(r, value=0.55, valid=True) if r.t > d else r for r in res.readings
    )
    assert score(dataclasses.replace(res, readings=late, mean=np.zeros_like(res.mean)), d) == early
    empty = score(res, 0)
    assert empty["probes_by_deadline"] == empty["meets_targets"] == 0
    assert early["uniform_loss_l"] == empty["uniform_loss_l"]
    assert math.isfinite(empty["loss_l"])


def test_unjudged_dry_fields_are_excluded_from_recall_and_not_misses():
    cfg = load(DEMO)
    res = run_survey(cfg, 12, budget=4)
    wet = dataclasses.replace(res, truth_grid=np.full_like(res.truth_grid, 0.5))
    s = suite.score_at_deadline(
        wet, res.times[-1], cfg.mapping.dry_threshold, suite.load_suite(V2).field_protocol
    )
    assert math.isnan(s["dry_recall"])
    data = summarise_field([s], [1.5])
    assert data["mean_recall"] is None and data["zero_recall"] == data["dry_judged"] == 0
    assert data["compute_p95_s"] == 1.5


def test_fixed_uniform_treatment_is_independent_of_reconstruction():
    cfg = load(DEMO)
    run = run_survey(cfg, 9, budget=5)
    plans = [
        build_irrigation_plan(
            cfg, run.layout, run.grid, np.full_like(run.mean, m), np.zeros_like(run.var)
        )
        for m in (0.02, 0.45)
    ]

    def evaluate(plan, depth):
        return evaluate_water_regret(
            plan, run.layout, run.grid, run.truth_grid, uniform_depth_mm=depth
        )

    dry, wet = (evaluate(p, 5.0) for p in plans)
    assert dry.plan_total_litres > wet.plan_total_litres
    assert dry.uniform_total_litres == wet.uniform_total_litres > 0
    assert dry.uniform_regret_l == wet.uniform_regret_l
    for bad in (-1, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            evaluate(plans[0], bad)


def test_corrupted_reference_and_lock_are_handled(tmp_path):
    root = tmp_path / "bad"
    shutil.copytree(V2, root)
    (root / "LOCK.json").write_text("[]", encoding="utf8")
    result = CliRunner().invoke(app, ["suite", "--suite", str(root), "--update-baseline"])
    assert result.exit_code == 1 and "HARD FAIL" in result.output
    spec = suite.load_suite(V2)
    for bad in (
        None,
        {},
        {"suite_version": 2, "tasks": {"demo_b30": {"seeds": [200, 200]}}},
        {"suite_version": 2, "tasks": {"demo_b30": {"seeds": [200], "rmse": [float("nan")]}}},
    ):
        (root / "baseline.json").write_text(json.dumps(bad))
        with pytest.raises(ValueError):
            suite.read_baseline(root / "baseline.json", spec)


def test_small_field_suite_parallel_gate_and_csv(tmp_path):
    root = tmp_path / "test"
    shutil.copytree(V2, root)
    (root / "baseline.json").unlink(missing_ok=True)
    spec = suite.load_suite(root).model_dump(mode="json")
    spec.update(
        tasks=[dict(name="test", world="worlds/demo.yaml", budget=3, deadline_s=400, quick=True)],
        public_seeds={"full": "200-205", "quick": "200-204"},
        fresh_seeds={"quick": 2, "full": 2},
        baselines=["random", "fixed_spacing"],
        oracles=["oracle_rmse"],
        bootstrap=64,
    )
    (root / "suite.yaml").write_text(yaml.safe_dump(spec), encoding="utf8")
    suite.write_lock(root)
    cli = CliRunner()
    base = [
        "suite",
        "--suite",
        str(root),
        "--fresh-key",
        "check",
        "--fail-on",
        "hard",
        "--out",
        str(tmp_path / "out"),
        "--update-baseline",
    ]
    result = cli.invoke(app, [*base, "--tier", "full", "--workers", "2"])
    assert result.exit_code == 0, (result.output, result.exception)
    folder = next((tmp_path / "out").glob("suite*"))
    with (folder / "rows.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 32 and all(r["uniform_loss_l"] and not r["error"] for r in rows)
    path = folder / "report.json"
    raw = path.read_text(encoding="utf8")
    assert "NaN" not in raw and "Infinity" not in raw
    report = json.loads(raw)
    assert report["tasks"]["test"]["splits"]["fresh"]["field"]["candidate"]["runs"] == 2
    assert cli.invoke(app, ["gate", str(path), "--fail-on", "hard"]).exit_code == 0
    baseline = (root / "baseline.json").read_bytes()
    assert cli.invoke(app, base).exit_code == 2
    assert (root / "baseline.json").read_bytes() == baseline
    gates = report["gates"]
    for key, change in (
        ("hard", {"plant_contacts": ["test/seed 1"]}),
        ("regression", {"checked": True}),
        ("sota", {"total": 999}),
    ):
        corrupted = gates | {key: gates[key] | change}
        path.write_text(json.dumps(report | {"gates": corrupted}), encoding="utf8")
        assert cli.invoke(app, ["gate", str(path), "--fail-on", "hard"]).exit_code == 2
    saved = json.loads(baseline)
    saved["tasks"]["test"] = {k: v[:4] for k, v in saved["tasks"]["test"].items()}
    (root / "baseline.json").write_text(json.dumps(saved))
    result = cli.invoke(app, base[:-1])
    assert result.exit_code == 2 and "five paired seeds" in result.output
    for bad in ({"status": "saturated"}, report | {"status": "hard_fail"}):
        path.write_text(json.dumps(bad), encoding="utf8")
        assert cli.invoke(app, ["gate", str(path), "--fail-on", "hard"]).exit_code == 2

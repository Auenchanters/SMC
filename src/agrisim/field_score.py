"""Deadline diagnostics for AgriBench v2, independent of the normalised research score."""

from collections.abc import Sequence
from typing import Any

import numpy as np
import numpy.typing as npt
from pydantic import BaseModel, ConfigDict, PositiveFloat

from agrisim.irrigation import build_irrigation_plan, evaluate_water_regret
from agrisim.metrics import map_metrics
from agrisim.sim import RunResult
from agrisim.verdict import Facts, Rules

Grid = npt.NDArray[np.float64]


class FieldProtocol(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    uniform_mm: PositiveFloat
    rules: Rules


def field_scores(
    protocol: FieldProtocol,
    run: RunResult,
    scores: dict[str, float],
    mean: Grid,
    var: Grid,
    truth: Grid,
    deadline: float,
) -> dict[str, float]:
    """Plan only from the deadline map. Use truth exclusively for retrospective scoring."""
    plan = build_irrigation_plan(run.cfg, run.layout, run.grid, mean, var)
    loss = evaluate_water_regret(
        plan, run.layout, run.grid, truth, uniform_depth_mm=protocol.uniform_mm
    )
    metrics = map_metrics(truth, mean, var, run.cfg.mapping.dry_threshold)
    actual = run.run_metrics
    facts = Facts(
        rules=protocol.rules,
        policy=run.policy,
        minutes=actual.mission_time_s / 60,
        path_m=actual.path_length_m,
        plant_contacts=actual.plant_contacts,
        rmse=metrics.rmse,
        dry_f1=metrics.dry_f1,
        dry_recall=metrics.dry_recall,
        calibration_95=metrics.calibration_95,
        truth_dry_fraction=metrics.truth_dry_fraction,
        probes_used=int(scores["probes_by_deadline"]),
        valid_probes=int(scores["valid_by_deadline"]),
        lane_coverage=actual.lane_coverage,
    )
    judged = facts.truth_dry_fraction > protocol.rules.dry_area_to_judge
    return {
        "truth_dry_fraction": facts.truth_dry_fraction,
        "dry_judged": int(judged),
        "dry_recall": facts.dry_recall if judged else float("nan"),
        "probe_success": facts.probe_success,
        "meets_targets": int(facts.verdict == "SUCCESS"),
        "finished_on_time": int(actual.mission_time_s <= deadline),
        "plan_l": loss.plan_total_litres,
        "under_l": loss.under_litres,
        "over_l": loss.over_litres,
        "loss_l": loss.asymmetric_regret_l,
        "uniform_loss_l": loss.uniform_regret_l,
    }


def summarise_field(
    records: Sequence[dict[str, float]], durations: Sequence[float]
) -> dict[str, Any]:
    """One strategy and split. Never treat a field without a dry zone as 100% recall."""
    recall = [r["dry_recall"] for r in records if r["dry_judged"]]
    return {
        "runs": len(records),
        "dry_judged": len(recall),
        "zero_recall": recall.count(0),
        "mean_recall": float(np.mean(recall)) if recall else None,
        "meets_targets": int(sum(r["meets_targets"] for r in records)),
        "finished_on_time": int(sum(r["finished_on_time"] for r in records)),
        "targets_and_on_time": sum(
            bool(r["meets_targets"] and r["finished_on_time"]) for r in records
        ),
        "compute_p50_s": float(np.median(durations)),
        "compute_p95_s": float(np.percentile(durations, 95)),
        **{
            f"mean_{key}": float(np.mean([r[key] for r in records]))
            for key in ("plan_l", "under_l", "over_l", "loss_l", "uniform_loss_l", "probe_success")
        },
    }

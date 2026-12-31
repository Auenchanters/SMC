"""A survey's verdict, decided in code from its metrics and the rules in a verdict_rules.yaml.

A language model is good at explaining a result and bad at deciding one, so the verdict and its
reasons come from here; the debrief (ai_agronomist/) only writes prose under them.
"""

import math
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator


class Rules(BaseModel):
    """The limits a survey must meet. Every value is validated: the app lets an admin edit them."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    max_plant_contacts: int = Field(ge=0)
    max_rmse: float = Field(gt=0, le=1)
    min_dry_recall: float = Field(ge=0, le=1)
    min_dry_f1: float = Field(ge=0, le=1)
    min_probe_success: float = Field(ge=0, le=1)
    dry_area_to_judge: float = Field(ge=0, le=1)


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")

    at: str
    by: str = Field(min_length=1, max_length=80)
    note: str = Field(max_length=500)

    @field_validator("by")
    @classmethod
    def _non_blank(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("author name cannot be blank")
        return s


class RulesFile(BaseModel):
    """The rules plus their change log; the version is the number of changes."""

    model_config = ConfigDict(extra="forbid")

    rules: Rules
    changes: list[Change] = Field(min_length=1)

    @property
    def version(self) -> int:
        return len(self.changes)


def load_rules(path: Path) -> RulesFile:
    return RulesFile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def save_rules(path: Path, current: RulesFile, rules: Rules, by: str, note: str) -> RulesFile:
    """Write `rules` to `path` with one more change-log entry that names every changed value."""
    old, new = current.rules.model_dump(), rules.model_dump()
    diff = ", ".join(f"{k} {old[k]} -> {new[k]}" for k in new if new[k] != old[k])
    suffix = f" ({diff or 'no value changed'})"
    body = note.strip()
    if len(body) + len(suffix) > 500:
        limit = 500 - len(suffix) - 3
        body = body[: max(0, limit)].rstrip() + "..." if limit > 0 else ""
    entry = Change(
        at=datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        by=by,
        note=(body + suffix)[:500].lstrip(),
    )
    saved = RulesFile(rules=rules, changes=[*current.changes, entry])
    text = yaml.safe_dump(saved.model_dump(), sort_keys=False, allow_unicode=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
    return saved


@dataclass(frozen=True)
class Facts:
    """Everything the verdict and the narrative may assert, taken from the run's telemetry."""

    rules: Rules
    policy: str
    minutes: float
    path_m: float
    plant_contacts: int
    rmse: float
    dry_f1: float
    dry_recall: float
    calibration_95: float
    truth_dry_fraction: float
    probes_used: int | None
    valid_probes: int
    lane_coverage: float

    @classmethod
    def from_metrics(cls, rules: Rules, metrics: dict[str, Any]) -> "Facts":
        map_m = metrics.get("map")
        run_m = metrics.get("run")
        if not isinstance(map_m, dict):
            map_m = {}
        if not isinstance(run_m, dict):
            run_m = {}

        def num(source: dict[str, Any], key: str, default: float = 0.0) -> float:
            value = source.get(key)
            if value is None or isinstance(value, bool):
                return default
            try:
                result = float(value)
                return result if math.isfinite(result) else default
            except (TypeError, ValueError, OverflowError):
                return default

        def count(key: str) -> int:
            value = num(run_m, key, -1.0)
            return int(value) if value.is_integer() and value >= 0 else -1

        plant_contacts = count("plant_contacts")
        probes_used = None if run_m.get("probes_used") is None else count("probes_used")
        return cls(
            rules=rules,
            policy=str(metrics.get("policy", "unknown")),
            minutes=num(run_m, "mission_time_s") / 60.0,
            path_m=num(run_m, "path_length_m"),
            plant_contacts=plant_contacts,
            rmse=num(map_m, "rmse", math.nan),
            dry_f1=num(map_m, "dry_f1", math.nan),
            dry_recall=num(map_m, "dry_recall", math.nan),
            calibration_95=num(map_m, "calibration_95", math.nan),
            truth_dry_fraction=num(map_m, "truth_dry_fraction", math.nan),
            probes_used=probes_used,
            valid_probes=count("valid_probes"),
            lane_coverage=num(run_m, "lane_coverage"),
        )

    @property
    def probe_success(self) -> float:
        """Share of probes that returned a value (0.0 when nothing was probed)."""
        return self.valid_probes / self.probes_used if self.probes_used else 0.0

    @property
    def verdict(self) -> str:
        """SUCCESS, PARTIAL or FAIL, decided from the metrics alone.

        Touching plants beyond the limit is a hard FAIL. SUCCESS means no shortfall at all.
        Anything else is PARTIAL.
        """
        if self.plant_contacts < 0:
            return "FAIL"
        if self.plant_contacts > self.rules.max_plant_contacts:
            return "FAIL"
        return "PARTIAL" if self.shortfalls else "SUCCESS"

    @property
    def shortfalls(self) -> list[str]:
        """Why the mission is not a SUCCESS, in plain words (empty for a SUCCESS). The model is
        given these: left to guess, it invents a reason (it once blamed "0 plant contacts")."""
        r = self.rules
        out = []
        if self.plant_contacts < 0:
            out.append("plant contact count is missing from the metrics")
        elif self.plant_contacts > r.max_plant_contacts:
            out.append(
                f"the rover touched plants {self.plant_contacts} time(s); "
                f"the limit is {r.max_plant_contacts}"
            )
        # A field with no dry zone has no dry scores (metrics.json holds null): not a shortfall.
        if not 0 <= self.truth_dry_fraction <= 1:
            out.append("dry-area fraction is missing or invalid")
        elif self.truth_dry_fraction > r.dry_area_to_judge:
            if not 0 <= self.dry_recall <= 1:
                out.append("dry-area recall is missing from the metrics")
            elif self.dry_recall < r.min_dry_recall:
                out.append(
                    f"the map found only {self.dry_recall:.0%} of the truly dry area "
                    f"(at least {r.min_dry_recall:.0%} is needed)"
                )
            elif not 0 <= self.dry_f1 <= 1:
                out.append("dry-zone F1 is missing from the metrics")
            elif self.dry_f1 < r.min_dry_f1:
                out.append(
                    f"dry-zone F1 is {self.dry_f1:.2f} (at least {r.min_dry_f1:.2f} is needed)"
                )
        if self.probes_used is None or self.probes_used < 0:
            out.append("probe count is missing or invalid")
        elif self.probes_used == 0:
            out.append("no probes were taken during the survey")
        elif not 0 <= self.valid_probes <= self.probes_used:
            out.append("valid probe count is missing or inconsistent")
        elif self.probe_success < r.min_probe_success:
            out.append(
                f"only {self.valid_probes} of {self.probes_used} probes returned a value "
                f"(at least {r.min_probe_success:.0%} is needed)"
            )
        if not math.isfinite(self.rmse) or self.rmse < 0:
            out.append("map error (RMSE) is missing or invalid")
        elif self.rmse > r.max_rmse:
            out.append(f"map error (RMSE) is {self.rmse:.4f} VWC (at most {r.max_rmse} is allowed)")
        return out

    @property
    def why(self) -> str:
        """One sentence explaining the verdict."""
        if reasons := self.shortfalls:
            return "; ".join(reasons)
        if self.plant_contacts:
            return "plant contacts stayed within the allowed limit and every target was met"
        return "no plant was touched and every target was met"

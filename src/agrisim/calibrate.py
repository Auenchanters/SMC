"""Real field-reading ingestion and sensor/soil calibration (Production Plan Phase 1).

Loads handheld or rover probe CSV logs plus paired oven-dry/reference lab samples, validates
physical bounds, deduplicates records, and fits:
- probe bias (with 95% Student-t CI), noise std, unbiased RMSE, and linear drift slope;
- hard-soil insertion failure threshold from failed vs valid coordinates;
- spatial variogram (range, partial sill, nugget) via OrdinaryKriging.

Emits calibration.json and a fitted scenario YAML for review before field use.
"""

import csv
import json
import math
import os
import warnings
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import numpy as np
import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator
from pykrige.ok import OrdinaryKriging
from scipy import stats
from scipy.spatial.distance import cdist

if TYPE_CHECKING:
    from agrisim.config import SimConfig


class FieldReading(BaseModel):
    """One validated soil-moisture reading from a handheld probe, rover, lab, or simulator."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    t_s: float = Field(ge=0.0, allow_inf_nan=False)
    x_m: float = Field(allow_inf_nan=False)
    y_m: float = Field(allow_inf_nan=False)
    value_vwc: float | None = Field(default=None, ge=0.0, le=1.0, allow_inf_nan=False)
    valid: bool = True
    depth_m: float = Field(default=0.10, gt=0.0, le=2.0, allow_inf_nan=False)
    source: Literal["handheld", "rover", "lab", "sim"] = "handheld"
    sensor_id: str = Field(default="probe_0", min_length=1, max_length=64)

    @model_validator(mode="after")
    def _valid_has_value(self) -> "FieldReading":
        if self.valid and self.value_vwc is None:
            raise ValueError("valid=True requires a numeric value_vwc")
        return self


class LabPair(BaseModel):
    """One paired probe reading against an oven-dry or reference-meter ground measurement."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    x_m: float = Field(allow_inf_nan=False)
    y_m: float = Field(allow_inf_nan=False)
    probe_vwc: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)
    lab_vwc: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)
    depth_m: float = Field(default=0.10, gt=0.0, le=2.0, allow_inf_nan=False)


@dataclass(frozen=True)
class ProbeCalibration:
    n_pairs: int
    bias_vwc: float
    bias_ci95_half: float
    noise_std_vwc: float
    rmse_raw: float
    ubrmse: float
    slope: float
    intercept: float
    drift_flag: bool


@dataclass(frozen=True)
class HardSoilCalibration:
    n_valid: int
    n_failed: int
    overall_failure_rate: float
    estimated_threshold_vwc: float
    dry_failure_rate: float


@dataclass(frozen=True)
class VariogramCalibration:
    model: str
    n_valid: int
    n_failed: int
    mean_vwc: float
    std_vwc: float
    vwc_min: float
    vwc_max: float
    partial_sill: float | None
    range_m: float | None
    nugget: float | None


@dataclass(frozen=True)
class CalibrationReport:
    n_readings_raw: int
    n_readings_dedup: int
    probe: ProbeCalibration | None
    hard_soil: HardSoilCalibration | None
    variogram: VariogramCalibration


def _parse_bool(raw: str) -> bool:
    norm = raw.strip().lower()
    if norm in ("true", "1", "yes", "y"):
        return True
    if norm in ("false", "0", "no", "n"):
        return False
    raise ValueError(f"cannot parse boolean from {raw!r}")


def load_readings_csv(
    path: Path,
    default_source: Literal["handheld", "rover", "lab", "sim"] = "handheld",
    default_depth_m: float = 0.10,
) -> list[FieldReading]:
    """Load, validate, and deduplicate probe readings from CSV (probes.csv or handheld format)."""
    if not path.is_file():
        raise FileNotFoundError(f"readings CSV not found: {path}")
    dedup: dict[tuple[float, float, float, float, str], FieldReading] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError(f"{path}: empty CSV (missing header)")
        required = {"x_m", "y_m"}
        missing = required - set(reader.fieldnames)
        if missing:
            raise ValueError(f"{path}: missing required columns {sorted(missing)}")
        for line_no, row in enumerate(reader, start=2):
            try:
                raw_val = (row.get("value_vwc") or "").strip()
                raw_valid = (row.get("valid") or "").strip()
                valid = _parse_bool(raw_valid) if raw_valid else bool(raw_val)
                val = float(raw_val) if raw_val else None
                t_raw = (row.get("t_s") or "").strip()
                t_s = float(t_raw) if t_raw else float(line_no - 2)
                depth_raw = (row.get("depth_m") or "").strip()
                depth_m = float(depth_raw) if depth_raw else default_depth_m
                src_raw = (row.get("source") or "").strip().lower()
                source: Any = src_raw if src_raw else default_source
                sensor_id = (row.get("sensor_id") or "").strip() or "probe_0"
                rec = FieldReading(
                    t_s=t_s,
                    x_m=float(row["x_m"]),
                    y_m=float(row["y_m"]),
                    value_vwc=val if valid else None,
                    valid=valid,
                    depth_m=depth_m,
                    source=source,
                    sensor_id=sensor_id,
                )
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError(f"{path}:{line_no}: {exc}") from None
            key = (
                round(rec.x_m, 2),
                round(rec.y_m, 2),
                round(rec.depth_m, 2),
                round(rec.t_s, 1),
                rec.source,
            )
            dedup[key] = rec
    return list(dedup.values())


def load_lab_pairs_csv(path: Path) -> list[LabPair]:
    """Load and validate paired probe vs oven-dry/reference lab measurements."""
    if not path.is_file():
        raise FileNotFoundError(f"lab CSV not found: {path}")
    out: list[LabPair] = []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError(f"{path}: empty CSV (missing header)")
        # Use net soil masses (exclude container) and dry bulk density. Water is
        # approximated at 1 g/cm3. A direct paired reference is also accepted.
        from_masses = "lab_vwc" not in reader.fieldnames
        required = {"probe_vwc"}
        if from_masses:
            required.update(("wet_mass_g", "dry_mass_g", "bulk_density_g_cm3"))
        missing = required - set(reader.fieldnames)
        if missing:
            raise ValueError(f"{path}: missing required columns {sorted(missing)}")
        for line_no, row in enumerate(reader, start=2):
            try:
                depth_raw = (row.get("depth_m") or "").strip()
                if from_masses:
                    wet, dry, rho = (
                        float(row[col])
                        for col in ("wet_mass_g", "dry_mass_g", "bulk_density_g_cm3")
                    )
                    if not (0 < dry <= wet and math.isfinite(wet) and 0 < rho <= 2.65):
                        raise ValueError("invalid net wet/dry soil masses or dry bulk density")
                    theta = ((wet - dry) / dry) * rho
                else:
                    theta = float(row["lab_vwc"])
                out.append(
                    LabPair(
                        x_m=float(row.get("x_m") or 0.0),
                        y_m=float(row.get("y_m") or 0.0),
                        probe_vwc=float(row["probe_vwc"]),
                        lab_vwc=theta,
                        depth_m=float(depth_raw) if depth_raw else 0.10,
                    )
                )
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError(f"{path}:{line_no}: {exc}") from None
    return out


def fit_probe_calibration(pairs: list[LabPair]) -> ProbeCalibration:
    """Fit probe bias, noise std, unbiased RMSE, and linear drift from paired lab samples."""
    if len(pairs) < 2:
        raise ValueError("need at least 2 paired probe/lab samples to calibrate probe error")
    probe = np.array([p.probe_vwc for p in pairs], dtype=np.float64)
    lab = np.array([p.lab_vwc for p in pairs], dtype=np.float64)
    resid = probe - lab
    n = len(pairs)
    bias = float(resid.mean())
    noise_std = float(resid.std(ddof=1))
    t_crit = float(stats.t.ppf(0.975, df=n - 1))
    ci_half = t_crit * noise_std / math.sqrt(n)
    rmse_raw = float(np.sqrt(np.mean(resid**2)))
    ubrmse = float(np.sqrt(np.mean((resid - bias) ** 2)))
    if float(np.ptp(probe)) > 1e-9:
        slope_f, intercept_f = np.polyfit(probe, lab, 1)
        slope, intercept = float(slope_f), float(intercept_f)
    else:
        slope, intercept = 1.0, -bias
    return ProbeCalibration(
        n_pairs=n,
        bias_vwc=round(bias, 5),
        bias_ci95_half=round(ci_half, 5),
        noise_std_vwc=round(noise_std, 5),
        rmse_raw=round(rmse_raw, 5),
        ubrmse=round(ubrmse, 5),
        slope=round(slope, 4),
        intercept=round(intercept, 5),
        drift_flag=abs(slope - 1.0) > 0.15,
    )


def fit_hard_soil_threshold(readings: list[FieldReading]) -> HardSoilCalibration | None:
    """Estimate the dry hard-soil insertion failure threshold from valid & failed field reads."""
    valid = [r for r in readings if r.valid and r.value_vwc is not None]
    failed = [r for r in readings if not r.valid]
    if not failed or len(valid) < 3:
        return None
    v_xy = np.array([(r.x_m, r.y_m) for r in valid], dtype=np.float64)
    v_z = np.array([float(r.value_vwc) for r in valid if r.value_vwc is not None], dtype=np.float64)
    f_xy = np.array([(r.x_m, r.y_m) for r in failed], dtype=np.float64)
    # Estimate moisture at each failed spot from its 3 nearest valid neighbours (IDW).
    d = cdist(f_xy, v_xy)
    k = min(3, len(valid))
    est_at_fail = np.empty(len(failed), dtype=np.float64)
    for i in range(len(failed)):
        idx = np.argsort(d[i])[:k]
        w = 1.0 / np.maximum(d[i, idx], 1e-4) ** 2
        est_at_fail[i] = float((w @ v_z[idx]) / w.sum())
    # Upper 75th percentile of failure-adjacent moisture marks the onset of crusting failures.
    threshold = float(np.clip(np.quantile(est_at_fail, 0.75), 0.05, 0.45))
    dry_valid = int((v_z <= threshold).sum())
    dry_fail = int((est_at_fail <= threshold).sum())
    dry_rate = dry_fail / max(dry_valid + dry_fail, 1)
    return HardSoilCalibration(
        n_valid=len(valid),
        n_failed=len(failed),
        overall_failure_rate=round(len(failed) / len(readings), 4),
        estimated_threshold_vwc=round(threshold, 4),
        dry_failure_rate=round(float(np.clip(dry_rate, 0.0, 1.0)), 4),
    )


def fit_spatial_variogram(
    readings: list[FieldReading],
    variogram_model: Literal["exponential", "spherical", "gaussian"] = "exponential",
) -> VariogramCalibration:
    """Fit mean, spread, and isotropic variogram parameters from valid spatial readings."""
    valid = [r for r in readings if r.valid and r.value_vwc is not None]
    n_failed = len(readings) - len(valid)
    if len(valid) < 2:
        raise ValueError("need at least 2 valid field readings to fit soil statistics")
    xy = np.array([(r.x_m, r.y_m) for r in valid], dtype=np.float64)
    z = np.array([float(r.value_vwc) for r in valid if r.value_vwc is not None], dtype=np.float64)
    psill: float | None = None
    rng_m: float | None = None
    nugget: float | None = None
    if len(valid) >= 5 and float(np.ptp(z)) > 1e-9:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                ok = OrdinaryKriging(
                    xy[:, 0], xy[:, 1], z, variogram_model=variogram_model, pseudo_inv=True
                )
            params = np.asarray(ok.variogram_model_parameters, dtype=np.float64)
            if len(params) >= 3 and np.isfinite(params).all():
                psill = round(max(float(params[0]), 0.0), 6)
                rng_m = round(max(float(params[1]), 0.25), 3)
                nugget = round(max(float(params[2]), 0.0), 6)
        except (ValueError, np.linalg.LinAlgError):
            pass
    return VariogramCalibration(
        model=variogram_model,
        n_valid=len(valid),
        n_failed=n_failed,
        mean_vwc=round(float(z.mean()), 4),
        std_vwc=round(float(z.std(ddof=1)), 4),
        vwc_min=round(float(z.min()), 4),
        vwc_max=round(float(z.max()), 4),
        partial_sill=psill,
        range_m=rng_m,
        nugget=nugget,
    )


def calibrate_field(
    readings_csv: Path,
    lab_csv: Path | None = None,
    variogram_model: Literal["exponential", "spherical", "gaussian"] = "exponential",
) -> CalibrationReport:
    """Run full Phase-1 ingestion and parameter calibration from CSV files."""
    with readings_csv.open("r", encoding="utf-8", newline="") as fh:
        raw_count = max(sum(1 for _ in fh) - 1, 0)
    readings = load_readings_csv(readings_csv)
    pairs = load_lab_pairs_csv(lab_csv) if lab_csv else []
    if len({r.depth_m for r in readings} | {p.depth_m for p in pairs}) > 1:
        raise ValueError("calibrate one sampling depth at a time, including lab pairs")
    probe_cal = fit_probe_calibration(pairs) if lab_csv is not None else None
    hard_cal = fit_hard_soil_threshold(readings)
    vario = fit_spatial_variogram(readings, variogram_model=variogram_model)
    return CalibrationReport(
        n_readings_raw=raw_count,
        n_readings_dedup=len(readings),
        probe=probe_cal,
        hard_soil=hard_cal,
        variogram=vario,
    )


def _clean_json(obj: Any) -> Any:
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: _clean_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_clean_json(v) for v in obj]
    return obj


def write_calibration_json(report: CalibrationReport, path: Path) -> Path:
    """Atomically write strict calibration.json."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(_clean_json(asdict(report)), indent=2, allow_nan=False) + "\n"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(payload, encoding="utf-8")
    os.replace(tmp, path)
    return path


def write_calibrated_scenario_yaml(
    report: CalibrationReport,
    out_yaml: Path,
    extends: str = "../demo.yaml",
    *,
    base: "SimConfig | None" = None,
) -> Path:
    """Embed a validated profile or emit a relative override for use in configs/scenarios."""
    out_yaml.parent.mkdir(parents=True, exist_ok=True)
    v = report.variogram
    lo_clip = round(max(0.02, v.vwc_min - 0.05), 3)
    hi_clip = round(min(0.65, max(v.vwc_max + 0.05, lo_clip + 0.10)), 3)
    r_m = v.range_m if v.range_m is not None else 8.0
    soil: dict[str, Any] = {
        "mean_vwc": v.mean_vwc,
        "std_vwc": max(v.std_vwc, 0.005),
        "corr_length_range": [round(max(0.5, 0.8 * r_m), 2), round(max(1.0, 1.2 * r_m), 2)],
        "vwc_clip": [lo_clip, hi_clip],
    }
    probe: dict[str, Any] = {}
    if report.probe is not None:
        probe["bias"] = report.probe.bias_vwc
        probe["noise_std"] = max(report.probe.noise_std_vwc, 0.001)
    if report.hard_soil is not None:
        probe["failure_prob"] = min(report.hard_soil.overall_failure_rate, 0.2)
        probe["hard_soil"] = {
            "hard_below": report.hard_soil.estimated_threshold_vwc,
            "width": 0.04,
            "fail_prob": max(
                report.hard_soil.dry_failure_rate, report.hard_soil.overall_failure_rate
            ),
            "partial_prob": 0.0,
            "partial_drop": 0.0,
        }
    doc: dict[str, Any] = {"extends": extends, "soil": soil}
    if probe:
        doc["probe"] = probe
    if base is not None:
        from agrisim.config import SimConfig

        if base.field.geometry_path or base.soil.initial_grid_path or base.mapping.covariates_path:
            raise ValueError("use a base profile without external raster or geometry files")
        doc = base.model_dump(mode="json", exclude_none=True)
        doc["soil"].update(soil)
        doc["probe"].update(probe)
        SimConfig.model_validate(doc)
    header = (
        "# FIT: verify input provenance before marking any parameter MEASURED.\n"
        "# Base geometry, weather and uncalibrated parameters remain assumptions.\n"
        f"# Calibration generated by `agrisim calibrate` "
        f"(valid={v.n_valid}, failed={v.n_failed}"
        + (f", lab_pairs={report.probe.n_pairs}" if report.probe else "")
        + ").\n"
    )
    body = yaml.safe_dump(doc, sort_keys=False)
    tmp = out_yaml.with_suffix(".yaml.tmp")
    tmp.write_text(header + body, encoding="utf-8")
    os.replace(tmp, out_yaml)
    return out_yaml

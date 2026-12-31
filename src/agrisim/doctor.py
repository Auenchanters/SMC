"""Repository, store, model, config, and hardware integrity checker (Production Plan Phase 7)."""

import json
import shutil
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

from agrisim.config import load
from agrisim.env import _validate_model_zip
from agrisim.suite import load_suite, lock_problems, read_baseline

CheckStatus = Literal["PASS", "WARN", "FAIL"]


@dataclass(frozen=True)
class DoctorCheck:
    name: str
    status: CheckStatus
    detail: str


@dataclass(frozen=True)
class DoctorReport:
    ok: bool
    checks: tuple[DoctorCheck, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "checks": [asdict(c) for c in self.checks]}


def run_doctor(repo_root: Path, store_root: Path | None = None) -> DoctorReport:
    """Run non-destructive health and integrity checks across configs, locks, models, and store."""
    root = repo_root.resolve()
    checks: list[DoctorCheck] = []

    # 1. Config validation & calibration provenance check
    cfg_dir = root / "configs"
    if cfg_dir.is_dir():
        cfg_files = sorted(p for p in cfg_dir.rglob("*.yaml") if p.name != "verdict_rules.yaml")
        bad: list[str] = []
        measured = 0
        for cf in cfg_files:
            try:
                load(cf)
                text = cf.read_text(encoding="utf-8")
                if "# MEASURED" in text:
                    measured += 1
            except Exception as exc:
                bad.append(f"{cf.relative_to(root)}: {exc}")
        if bad:
            checks.append(DoctorCheck("configs", "FAIL", "; ".join(bad)))
        elif measured == 0:
            checks.append(
                DoctorCheck(
                    "configs",
                    "WARN",
                    f"{len(cfg_files)} configs valid, but 0 contain # MEASURED field calibrations",
                )
            )
        else:
            checks.append(
                DoctorCheck(
                    "configs",
                    "PASS",
                    f"{len(cfg_files)} configs valid ({measured} with # MEASURED calibrations)",
                )
            )
    else:
        checks.append(DoctorCheck("configs", "FAIL", f"missing directory: {cfg_dir}"))

    # 2. Verify both protocols independently from any saved run results.
    for version, label in (("v1", "agribench_lock"), ("v2", "agribench_v2_lock")):
        suite_dir = root / "benchmarks" / version
        issues = lock_problems(suite_dir)
        if not issues:
            try:
                spec = load_suite(suite_dir)
                baseline = read_baseline(suite_dir / "baseline.json", spec)
                if not baseline:
                    issues.append("missing regression baseline")
                else:
                    expected = {task.name for task in spec.tasks}
                    if set(baseline["tasks"]) != expected:
                        issues.append("regression baseline does not cover every task")
            except (OSError, ValueError) as exc:
                issues.append(str(exc))
        checks.append(
            DoctorCheck(
                label,
                "FAIL" if issues else "PASS",
                "; ".join(issues) if issues else f"benchmarks/{version} lock and baseline verified",
            )
        )

    # 3. PPO model archive & SHA-256 integrity
    model_zip = root / "models" / "ppo_v1" / "model.zip"
    if model_zip.is_file():
        try:
            _validate_model_zip(model_zip)
            has_sha = (model_zip.parent / "model.zip.sha256").is_file()
            checks.append(
                DoctorCheck(
                    "ppo_model",
                    "PASS" if has_sha else "WARN",
                    "model.zip passed zip & SHA-256 verification"
                    if has_sha
                    else "model.zip valid zip, missing .sha256 sidecar",
                )
            )
        except ValueError as exc:
            checks.append(DoctorCheck("ppo_model", "FAIL", str(exc)))
    else:
        checks.append(DoctorCheck("ppo_model", "WARN", "models/ppo_v1/model.zip not found"))

    # 4. Rover V3 hardware model <-> 3D viewer sync
    hw_v3 = root / "hardware" / "rover-v3" / "model.mjs"
    viewer_copy = root / "src" / "agrisim" / "viewer3d" / "rover-model.mjs"
    if hw_v3.is_file() and viewer_copy.is_file():
        if hw_v3.read_bytes() == viewer_copy.read_bytes():
            checks.append(
                DoctorCheck("rover_v3_sync", "PASS", "viewer3d/rover-model.mjs matches rover-v3")
            )
        else:
            checks.append(
                DoctorCheck(
                    "rover_v3_sync",
                    "FAIL",
                    "src/agrisim/viewer3d/rover-model.mjs drifted from hardware/rover-v3/model.mjs",
                )
            )
    else:
        checks.append(DoctorCheck("rover_v3_sync", "WARN", "rover-v3 or viewer3d file missing"))

    v5 = root / "hardware/rover-v5"
    viewer = root / "src/agrisim/viewer3d"
    for ext, rel in [("mjs", "model/model.mjs"), ("glb", "blender/agrirover_v5.glb")]:
        label = f"rover_v5_{ext}"
        try:
            same = (v5 / rel).read_bytes() == (viewer / f"rover-v5.{ext}").read_bytes()
            checks.append(
                DoctorCheck(
                    label,
                    "PASS" if same else "FAIL",
                    f"{rel} matches viewer" if same else f"viewer copy of {rel} is stale",
                )
            )
        except OSError as exc:
            checks.append(DoctorCheck(label, "FAIL", str(exc)))

    # 5. Run store SQLite integrity & folder verification
    s_root = (store_root or (root / "runs")).resolve()
    db_file = s_root / "runs.sqlite"
    if db_file.is_file():
        try:
            with closing(sqlite3.connect(db_file, timeout=5.0)) as db:
                row = db.execute("PRAGMA integrity_check").fetchone()
                integrity = str(row[0]) if row else "unknown"
                ids = [str(r[0]) for r in db.execute("SELECT id FROM runs").fetchall()]
            missing = [rid for rid in ids if not (s_root / rid / "metrics.json").is_file()]
            if integrity.lower() != "ok":
                checks.append(DoctorCheck("run_store", "FAIL", f"SQLite integrity: {integrity}"))
            elif missing:
                checks.append(
                    DoctorCheck(
                        "run_store",
                        "WARN",
                        f"SQLite ok ({len(ids)} runs), {len(missing)} missing metrics.json on disk",
                    )
                )
            else:
                checks.append(
                    DoctorCheck(
                        "run_store",
                        "PASS",
                        f"SQLite integrity ok; {len(ids)} indexed run(s) verified on disk",
                    )
                )
        except sqlite3.Error as exc:
            checks.append(DoctorCheck("run_store", "FAIL", f"SQLite error: {exc}"))
    else:
        checks.append(DoctorCheck("run_store", "PASS", f"no store DB yet at {s_root}"))

    for manifest in sorted((root / "worlds").glob("*/manifest.json")):
        from agrisim.farm2sim.package import check

        try:
            check(manifest.parent)
            checks.append(DoctorCheck("world", "PASS", manifest.parent.name))
        except (OSError, KeyError, ValueError, TypeError) as exc:
            checks.append(DoctorCheck("world", "FAIL", f"{manifest.parent.name}: {exc}"))

    # 6. Disk headroom
    try:
        free_gib = shutil.disk_usage(root).free / (1024**3)
        status: CheckStatus = "PASS" if free_gib >= 1.0 else "WARN"
        checks.append(DoctorCheck("disk_space", status, f"{free_gib:.1f} GiB free"))
    except OSError as exc:
        checks.append(DoctorCheck("disk_space", "WARN", str(exc)))

    ok = all(c.status != "FAIL" for c in checks)
    return DoctorReport(ok=ok, checks=tuple(checks))


def format_doctor_report(report: DoctorReport, as_json: bool = False) -> str:
    if as_json:
        return json.dumps(report.to_dict(), indent=2)
    lines = [f"[{c.status:4s}] {c.name:<16s} {c.detail}" for c in report.checks]
    lines.append("OVERALL: OK" if report.ok else "OVERALL: FAILED")
    return "\n".join(lines)

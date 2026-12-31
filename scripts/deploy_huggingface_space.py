"""Upload the Hugging Face Space: huggingface_space/ plus agrisim, configs, and referenced worlds.

Run from the repository root, after `hf auth login`:

    uv run --with huggingface_hub python scripts/deploy_huggingface_space.py
    uv run --with huggingface_hub python scripts/deploy_huggingface_space.py --dry-run
"""

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

import yaml
from huggingface_hub import HfApi

SPACE = "Auenchanters/SMC"
ROOT = Path(__file__).resolve().parents[1]
SKIP = shutil.ignore_patterns(
    "__pycache__", "*.pyc", "*.pyo", ".env", ".env.*", ".DS_Store", "*.bak", "Thumbs.db"
)


def _git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _stage_and_validate(stage: Path) -> list[Path]:
    """Copy runtime files into `stage` and verify every config `extends:` target resolves inside."""
    shutil.copytree(ROOT / "huggingface_space", stage, dirs_exist_ok=True, ignore=SKIP)
    shutil.copytree(ROOT / "src" / "agrisim", stage / "agrisim", ignore=SKIP)
    shutil.copytree(ROOT / "configs", stage / "configs", ignore=SKIP)
    # configs/scenarios/censored_hard_soil.yaml extends ../../benchmarks/v1/worlds/harsh.yaml
    shutil.copytree(
        ROOT / "benchmarks" / "v1" / "worlds",
        stage / "benchmarks" / "v1" / "worlds",
        ignore=SKIP,
    )
    missing: list[Path] = []
    stage_resolved = stage.resolve()
    for cfg_path in (stage / "configs").rglob("*.yaml"):
        if cfg_path.name == "verdict_rules.yaml":
            continue
        raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        base = raw.get("extends") if isinstance(raw, dict) else None
        if base is None:
            continue
        for name in base if isinstance(base, list) else [base]:
            if not isinstance(name, str):
                missing.append(cfg_path.relative_to(stage))
                break
            target = (cfg_path.parent / name).resolve()
            if not target.is_relative_to(stage_resolved) or not target.is_file():
                missing.append(cfg_path.relative_to(stage))
    if missing:
        names = ", ".join(str(p) for p in missing)
        raise SystemExit(f"deploy aborted: unresolved extends: target(s) in {names}")
    return [p for p in stage.rglob("*") if p.is_file()]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Stage and validate without upload.")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        files = _stage_and_validate(stage)
        total_mb = sum(p.stat().st_size for p in files) / (1024 * 1024)
        print(f"staged {len(files)} files ({total_mb:.2f} MiB)")
        if args.dry_run:
            return
        sha = _git_sha()
        HfApi().upload_folder(
            folder_path=stage,
            repo_id=SPACE,
            repo_type="space",
            commit_message=f"Deploy from SMC ({sha})",
            delete_patterns=[
                "agrisim/**/*.py",
                "agrisim/viewer3d/**/*",
                "configs/**/*.yaml",
                "benchmarks/v1/worlds/*.yaml",
                "web/**/*",
            ],
        )
    print(f"deployed: https://huggingface.co/spaces/{SPACE}")


if __name__ == "__main__":
    main()

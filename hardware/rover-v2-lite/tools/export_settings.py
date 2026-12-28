"""Turn configs/rover_v2_lite.yaml into the settings.json that is copied to the rover."""

import json
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent


def export(source: Path, target: Path) -> None:
    settings = yaml.safe_load(source.read_text(encoding="utf-8"))
    target.write_text(json.dumps(settings, indent=1), encoding="utf-8")


if __name__ == "__main__":
    out = HERE.parent / "firmware" / "settings.json"
    export(HERE.parents[2] / "configs" / "rover_v2_lite.yaml", out)
    print(f"wrote {out}")

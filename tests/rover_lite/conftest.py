"""The rover firmware is plain modules copied to an ESP32, not a package, so add it to the path."""

import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
LITE = ROOT / "hardware" / "rover-v2-lite"
for folder in (LITE / "firmware" / "lib", LITE / "firmware", LITE / "laptop", LITE / "tools"):
    sys.path.insert(0, str(folder))


@pytest.fixture
def cfg() -> dict[str, Any]:
    """The real settings file, so the tests also check that it is complete."""
    text = (ROOT / "configs" / "rover_v2_lite.yaml").read_text(encoding="utf-8")
    settings: dict[str, Any] = yaml.safe_load(text)
    return settings

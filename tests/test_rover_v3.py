"""Verification tests for AgriRover V3 specs, scenario sync, model integrity, and mapper caching."""

import csv
import re
import zipfile
from pathlib import Path

import numpy as np
import pytest

from agrisim.config import MappingConfig, load
from agrisim.env import _validate_model_zip
from agrisim.mapping import GridSpec, KrigingMapper
from agrisim.sensor import ProbeReading
from agrisim.sim import run_survey

REPO = Path(__file__).resolve().parents[1]
V3_DIR = REPO / "hardware" / "rover-v3"


def test_rover_v3_scenario_matches_hardware_model_and_has_zero_contacts() -> None:
    cfg = load(REPO / "configs" / "scenarios" / "rover_v3.yaml")
    calc_md = (V3_DIR / "CALCULATIONS.md").read_text(encoding="utf-8")
    assert "640 \u00d7 392 \u00d7 672 mm" in calc_md
    assert "23.9 s" in calc_md
    assert cfg.rover.length == pytest.approx(0.640)
    assert cfg.rover.width == pytest.approx(0.392)
    assert cfg.probe.insertion_time_s == pytest.approx(23.9)

    for seed in (7, 13):
        res_fixed = run_survey(cfg, seed, policy="fixed_spacing", budget=20, spawn=False)
        res_plan = run_survey(cfg, seed, policy="planned_survey", budget=20, spawn=False)
        assert len(res_fixed.contacts) == 0
        assert len(res_plan.contacts) == 0
        assert len(res_fixed.readings) == 20
        assert len(res_plan.readings) == 20


def test_rover_v3_bom_csv_matches_calculations_total() -> None:
    bom_path = V3_DIR / "bom.csv"
    assert bom_path.is_file()
    with bom_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    item_rows = [r for r in rows if r["line"] != "TOTAL"]
    total_row = next(r for r in rows if r["line"] == "TOTAL")
    item_sum = sum(int(r["total_usd"]) for r in item_rows)
    assert item_sum == int(total_row["total_usd"])
    calc_md = (V3_DIR / "CALCULATIONS.md").read_text(encoding="utf-8")
    m = re.search(r"\*\*Total\*\*.*?\*\*\$([0-9,]+)\*\*", calc_md)
    assert m is not None
    assert item_sum == int(m.group(1).replace(",", ""))


def test_kriging_mapper_cache_invalidates_on_update() -> None:
    mapper = KrigingMapper(
        MappingConfig(
            method="ordinary_kriging",
            variogram_model="exponential",
            output_resolution=0.5,
            dry_threshold=0.18,
        )
    )
    grid = GridSpec(nx=8, ny=8, resolution=1.0)
    pts = [
        (1.0, 1.0, 0.20),
        (2.0, 6.0, 0.28),
        (5.0, 2.0, 0.17),
        (6.0, 7.0, 0.31),
        (4.0, 4.0, 0.24),
    ]
    for i, (x, y, v) in enumerate(pts):
        mapper.update(ProbeReading(x=x, y=y, t=float(i), value=v, valid=True, sensor_id="p"))
    m1, v1 = mapper.estimate(grid)
    m2, v2 = mapper.estimate(grid)
    assert np.array_equal(m1, m2)
    assert np.array_equal(v1, v2)
    # Adding a new reading must invalidate the cached fit and change the estimate.
    mapper.update(ProbeReading(x=3.0, y=5.0, t=10.0, value=0.40, valid=True, sensor_id="p"))
    m3, _ = mapper.estimate(grid)
    assert not np.allclose(m1, m3)


def test_validate_model_zip_verifies_sha256_and_rejects_zip_slip(tmp_path: Path) -> None:
    # Shipped model passes its committed sha256 sidecar.
    shipped = REPO / "models" / "ppo_v1" / "model.zip"
    assert (shipped.parent / "model.zip.sha256").is_file()
    _validate_model_zip(shipped)

    # Tampered sha256 sidecar must fail before torch/pickle is touched.
    good_zip = tmp_path / "ok.zip"
    with zipfile.ZipFile(good_zip, "w") as zf:
        zf.writestr("data", b"hello")
    _validate_model_zip(good_zip)
    (tmp_path / "ok.zip.sha256").write_text("0" * 64 + "  ok.zip\n", encoding="utf-8")
    with pytest.raises(ValueError, match="integrity check failed"):
        _validate_model_zip(good_zip)

    # Zip-slip archive entry must fail.
    bad_zip = tmp_path / "slip.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../escape.txt", b"evil")
    with pytest.raises(ValueError, match="unsafe archive entry"):
        _validate_model_zip(bad_zip)

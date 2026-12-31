from pathlib import Path

import pytest
from typer.testing import CliRunner

from agrisim.calibrate import FieldReading
from agrisim.cli import app
from agrisim.config import SimConfig, load
from agrisim.sim import run_survey
from agrisim.walk import next_stop

ROOT = Path(__file__).resolve().parents[1] / "configs"
KOLAR = ROOT / "scenarios/india_kolar_tomato_v3.yaml"
PROFILES = sorted(
    [
        *(ROOT / "crops").glob("*.yaml"),
        *(ROOT / "soils").glob("*.yaml"),
        *(ROOT / "scenarios").glob("india_*.yaml"),
    ]
)


@pytest.mark.parametrize("p", PROFILES, ids=lambda p: p.stem)
def test_profile(p: Path) -> None:
    cfg = load(p)
    assert cfg.weather and cfg.weather.physical
    wp, fc = cfg.weather.physical.limits()
    ts = cfg.weather.physical.hydraulics()[0]
    assert cfg.soil.vwc_clip[0] <= wp < cfg.mapping.dry_threshold < fc < ts <= cfg.soil.vwc_clip[1]
    result = run_survey(cfg, 7, budget=10)
    assert len(result.readings) == 10
    assert not result.contacts


@pytest.mark.parametrize("name", ["capsicum_polyhouse", "onion_bbf_straddle"])
def test_v3_does_not_fit(name: str) -> None:
    cfg = load(ROOT / f"crops/{name}.yaml")
    with pytest.raises(ValueError, match="clear lane"):
        SimConfig(**{**cfg.model_dump(), "rover": load(KOLAR).rover})


def test_composition(tmp_path: Path) -> None:
    assert len(PROFILES) == 20
    for name, data in [
        ("a", "extends: demo.yaml\nprobe: {noise_std: 0.01}"),
        ("b", "extends: demo.yaml\nprobe: {bias: 0.02}"),
        ("both", "extends: [a.yaml, b.yaml]"),
    ]:
        (tmp_path / f"{name}.yaml").write_text(data, encoding="utf8")
    (tmp_path / "demo.yaml").write_bytes((ROOT / "demo.yaml").read_bytes())
    cfg = load(tmp_path / "both.yaml")
    assert cfg.probe.noise_std == 0.01 and cfg.probe.bias == 0.02
    for bad in ["[demo.yaml, ../x.yaml]", "[false]", "[]", "[both.yaml]"]:
        (tmp_path / "both.yaml").write_text("extends: " + bad, encoding="utf8")
        with pytest.raises(ValueError):
            load(tmp_path / "both.yaml")


def test_walk_resume_and_refusal(tmp_path: Path) -> None:
    cfg = load(KOLAR)
    first = next_stop(cfg, [], 10, 7)
    assert first
    refusal = FieldReading(x_m=first.x, y_m=first.y, t_s=0, valid=False)
    assert next_stop(cfg, [refusal], 10, 7) != first
    assert next_stop(cfg, [refusal], 1, 7) is None
    with pytest.raises(ValueError, match="outside"):
        next_stop(cfg, [refusal.model_copy(update={"x_m": -1})], 10, 7)
    path = tmp_path / "walk.csv"
    path.write_text(f"x_m,y_m,valid\n{first.x},{first.y},false\n", encoding="utf8")
    res = CliRunner().invoke(
        app, ["walk", "--config", str(KOLAR), "--readings", str(path), "--budget", "10"]
    )
    assert res.exit_code == 0 and "Stop 2" in res.stdout

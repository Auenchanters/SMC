import json
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from agrisim.config import load
from agrisim.farm2sim.package import build, check
from agrisim.farm2sim.priors import priors
from agrisim.irrigation import emitter_faults
from agrisim.sim import run_survey

KOLAR = Path(__file__).resolve().parents[1] / "configs/scenarios/india_kolar_tomato_v3.yaml"


def test_build_and_tamper(tmp_path):
    rgb = np.zeros((300, 600, 3), dtype=np.uint8)
    rgb[:, :, 0] = 140
    for k in range(1, 6):
        rgb[k * 50 - 9 : k * 50 + 9, 80:-80] = [12, 180, 42]
    image = tmp_path / "rows.png"
    Image.fromarray(rgb).save(image)
    z = np.tile(0.03 * np.arange(600) * np.tan(np.deg2rad(20)), (300, 1))
    np.save(tmp_path / "dem.npy", z)
    out = tmp_path / "farm"
    build(load(KOLAR), image, out, 0.03, 32644, 400000, 1200000, tmp_path / "dem.npy")
    cfg = check(out)
    assert abs(cfg.field.row_spacing - 1.5) < 0.03
    assert abs(cfg.field.canopy_radius_max - 0.27) < 0.04
    audit = json.loads((out / "audit_report.json").read_text(encoding="utf8"))
    assert not audit["pass_all"] and audit["max_slope_deg"] == pytest.approx(20)
    r = run_survey(cfg, 7, budget=10)
    assert len(r.readings) == 10 and not r.contacts
    (out / "world.yaml").write_text("bad", encoding="utf8")
    with pytest.raises(ValueError, match="checksum"):
        check(out)


def test_priors_offline(tmp_path):
    hours = [(datetime(2025, 3, 1) + timedelta(hours=h)).strftime("%Y%m%d%H") for h in range(336)]
    sample = dict(PRECTOTCORR=0.1, T2M=26, RH2M=60, WS2M=2, ALLSKY_SFC_SW_DWN=0.8)
    params = {k: dict.fromkeys(hours, v) for k, v in sample.items()}
    data = {
        "geometry": {"coordinates": [78, 13, 850]},
        "parameters": {"ALLSKY_SFC_SW_DWN": {"units": "MJ/hr"}},
        "properties": {"parameter": params},
    }
    path = priors(load(KOLAR), data, tmp_path / "world")
    assert run_survey(load(path), 7, budget=3).run_metrics.probes_used == 3
    params["T2M"][hours[1]] = -999.0
    with pytest.raises(ValueError, match="missing"):
        priors(load(KOLAR), data, tmp_path / "missing")


def test_fault_requires_matching_neighbors(tmp_path):
    path = tmp_path / "paired.csv"
    head = "row_id,emitter,before_vwc,after_vwc,sigma_vwc\n"
    rows = ["a,1,.2,.24,.005", "a,2,.2,.2,.005", "a,3,.2,.25,.005", "b,1,.2,.2,.005"]
    path.write_text(head + "\n".join(rows), encoding="utf8")
    tickets = emitter_faults(path)
    assert len(tickets) == 1 and tickets[0]["emitter"] == 2
    path.write_text(head + "\n".join([*rows, rows[1]]), encoding="utf8")
    with pytest.raises(ValueError, match="duplicate"):
        emitter_faults(path)


def test_emitters_and_inspection_summary(tmp_path):
    from typer.testing import CliRunner

    from agrisim.advisor import INSPECTION_TEXT, inspection_note
    from agrisim.cli import app
    from agrisim.io import save_run
    from agrisim.irrigation import build_irrigation_plan

    r = run_survey(load(KOLAR), 7, policy="planned_survey", budget=30)
    save_run(r, tmp_path)
    schedule = tmp_path / "valve_schedule.json"
    v = json.loads(schedule.read_text(encoding="utf8"))["valves"][0]
    assert v["emitters"] == 78 and v["flow_l_per_h"] == 156
    assert v["run_minutes"] == round(v["litres"] * 60 / 156, 1)
    responses = tmp_path / "paired.csv"
    responses.write_text(
        "row_id,emitter,before_vwc,after_vwc,sigma_vwc\n"
        "R01,1,.2,.24,.005\nR01,2,.2,.2,.005\nR01,3,.2,.25,.005\n",
        encoding="utf8",
    )
    result = CliRunner().invoke(
        app,
        [
            "irrigate",
            str(tmp_path),
            "--emitter-lph",
            "1.5",
            "--emitter-spacing",
            "0.5",
            "--responses",
            str(responses),
            "--language",
            "kn",
        ],
    )
    assert result.exit_code == 0, result.output
    v = json.loads(schedule.read_text(encoding="utf8"))["valves"][0]
    assert v["emitters"] == 70 and v["flow_l_per_h"] == 105
    assert "R01/2" in (tmp_path / "inspection_kn.txt").read_text(encoding="utf8")
    plan = build_irrigation_plan(r.cfg, r.layout, r.grid, r.mean, r.var)
    probes = tmp_path / "probes.csv"
    for lang, text in INSPECTION_TEXT.items():
        note = inspection_note(lang, plan, probes, None)
        assert text[0] in note and "R01" in note and text[2] not in note
        assert "RMSE" not in note and "F1" not in note
    probes.write_text("valid\nfalse\n", encoding="utf8")
    assert "R01" not in inspection_note("kn", plan, probes, None)

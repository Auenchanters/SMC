"""Tests for Production Plan Phases 1 (calibrate), 2 (robot), and 6 (irrigation)."""

import csv
import io
import json
from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from agrisim.calibrate import (
    LabPair,
    calibrate_field,
    fit_probe_calibration,
    load_lab_pairs_csv,
    load_readings_csv,
    write_calibrated_scenario_yaml,
    write_calibration_json,
)
from agrisim.cli import app
from agrisim.config import load
from agrisim.irrigation import (
    build_irrigation_plan,
    evaluate_water_regret,
    write_irrigation_plan_csv,
    write_valve_schedule_json,
)
from agrisim.robot import (
    MissionExecutor,
    MockTransport,
    RobotCommand,
    SafetyConfig,
    SafetyGuard,
    StreamTransport,
    TransportError,
    decode_frame,
    encode_frame,
    make_loopback_ack_stream,
)
from agrisim.sim import run_survey

REPO = Path(__file__).resolve().parents[1]


def test_phase1_calibration_pipeline_end_to_end(tmp_path: Path) -> None:
    rng = np.random.default_rng(42)
    readings_csv = tmp_path / "field_readings.csv"
    with readings_csv.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["t_s", "x_m", "y_m", "value_vwc", "valid", "depth_m", "source", "sensor_id"])
        for i in range(40):
            x = float(rng.uniform(2.0, 28.0))
            y = float(rng.uniform(1.0, 19.0))
            true_v = 0.24 + 0.04 * np.sin(x / 6.0) - (0.09 if x < 9.0 else 0.0)
            failed = true_v < 0.17 and i % 2 == 0
            w.writerow(
                [
                    float(i * 15),
                    round(x, 3),
                    round(y, 3),
                    "" if failed else round(float(np.clip(true_v + 0.015, 0.05, 0.45)), 4),
                    "False" if failed else "True",
                    0.10,
                    "handheld",
                    "fdr_v3",
                ]
            )
        # Duplicate row should be deduplicated.
        w.writerow([0.0, 5.0, 5.0, 0.22, "True", 0.10, "handheld", "fdr_v3"])
        w.writerow([0.0, 5.0, 5.0, 0.23, "True", 0.10, "handheld", "fdr_v3"])

    lab_csv = tmp_path / "lab_pairs.csv"
    with lab_csv.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["x_m", "y_m", "probe_vwc", "lab_vwc", "depth_m"])
        for i in range(12):
            lab_v = 0.14 + 0.02 * i
            probe_v = lab_v + 0.018 + float(rng.normal(0.0, 0.006))
            w.writerow([float(i * 2), 4.0, round(probe_v, 4), round(lab_v, 4), 0.10])

    dedup = load_readings_csv(readings_csv)
    assert len(dedup) == 41  # 40 + 1 deduplicated pair

    report = calibrate_field(readings_csv, lab_csv)
    assert report.probe is not None
    assert report.probe.n_pairs == 12
    assert report.probe.bias_vwc == pytest.approx(0.018, abs=0.008)
    assert report.probe.noise_std_vwc < 0.015
    assert report.hard_soil is not None
    assert 0.05 <= report.hard_soil.estimated_threshold_vwc <= 0.30
    assert report.variogram.range_m is not None and report.variogram.range_m > 0

    cal_json = write_calibration_json(report, tmp_path / "calibration.json")
    assert json.loads(cal_json.read_text(encoding="utf-8"))["variogram"]["n_valid"] > 0

    # Generated calibrated YAML must load cleanly via agrisim.config.load when extending demo.yaml.
    demo_copy = tmp_path / "demo.yaml"
    demo_copy.write_text(
        (REPO / "configs" / "demo.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    cal_yaml = write_calibrated_scenario_yaml(report, tmp_path / "cal.yaml", extends="demo.yaml")
    loaded = load(cal_yaml)
    assert loaded.probe.bias == pytest.approx(report.probe.bias_vwc)
    assert loaded.soil.mean_vwc == pytest.approx(report.variogram.mean_vwc)

    # CLI smoke test for `agrisim calibrate`
    cli_out = tmp_path / "cli_cal"
    cli_res = CliRunner().invoke(
        app,
        [
            "calibrate",
            "--readings",
            str(readings_csv),
            "--lab",
            str(lab_csv),
            "--extends",
            "demo.yaml",
            "--out",
            str(cli_out),
        ],
    )
    assert cli_res.exit_code == 0, cli_res.output
    assert (cli_out / "calibration.json").is_file()
    assert (cli_out / "calibrated.yaml").is_file()

    embedded = CliRunner().invoke(
        app,
        [
            "calibrate",
            "--readings",
            str(readings_csv),
            "--lab",
            str(lab_csv),
            "--out",
            str(cli_out),
        ],
    )
    assert embedded.exit_code == 0, embedded.output
    assert load(cli_out / "calibrated.yaml").soil.mean_vwc == pytest.approx(
        report.variogram.mean_vwc
    )

    # Probe calibration guard for too few samples
    with pytest.raises(ValueError, match="at least 2"):
        fit_probe_calibration([LabPair(x_m=1.0, y_m=1.0, probe_vwc=0.2, lab_vwc=0.19)])


def test_phase6_irrigation_plan_and_asymmetric_water_regret(tmp_path: Path) -> None:
    cfg = load(REPO / "configs" / "demo.yaml")
    res = run_survey(cfg, seed=7, policy="planned_survey", budget=30, spawn=False)
    plan = build_irrigation_plan(cfg, res.layout, res.grid, res.mean, res.var, segments_per_row=2)
    assert len(plan.zones) == len(res.layout.row_y) * 2
    assert plan.total_litres >= 0.0
    assert plan.zones_to_irrigate >= 1  # seed 7 has dry patches

    regret = evaluate_water_regret(plan, res.layout, res.grid, res.truth_grid, segments_per_row=2)
    assert regret.asymmetric_regret_l >= 0.0
    assert regret.water_saved_vs_uniform_l > 0.0  # targeted zones save water vs uniform worst-row
    assert regret.water_saved_pct > 0.0

    csv_path = write_irrigation_plan_csv(plan, tmp_path / "irrigation_plan.csv")
    json_path = write_valve_schedule_json(plan, tmp_path / "valve_schedule.json")
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == len(plan.zones)
    sched = json.loads(json_path.read_text(encoding="utf-8"))
    assert sched["schema"] == "agrisim.valve_schedule.v1"
    assert len(sched["valves"]) == len(plan.zones)


def test_phase2_protocol_crc32_and_stream_transport() -> None:
    frame = encode_frame({"seq": 1, "kind": "STOP"})
    assert decode_frame(frame)["seq"] == 1
    corrupted = frame.replace('"STOP"', '"MOVE"')
    with pytest.raises(TransportError, match="CRC32 mismatch"):
        decode_frame(corrupted)

    tx = io.StringIO()
    rx = make_loopback_ack_stream(
        [
            {
                "seq": 0,
                "ok": True,
                "telemetry": {
                    "t_s": 0.0,
                    "x_m": 1.0,
                    "y_m": 1.0,
                    "theta_rad": 0.0,
                    "battery_soc": 0.92,
                },
            },
            {
                "seq": 1,
                "ok": True,
                "telemetry": {
                    "t_s": 12.0,
                    "x_m": 2.0,
                    "y_m": 1.0,
                    "theta_rad": 0.0,
                    "battery_soc": 0.91,
                },
                "reading": {
                    "x": 2.0,
                    "y": 1.0,
                    "t": 12.0,
                    "value": 0.245,
                    "valid": True,
                    "sensor_id": "v3_fdr",
                },
            },
        ]
    )
    st = StreamTransport(tx, rx, max_retries=0)
    tel0 = st.connect()
    assert tel0.battery_soc == pytest.approx(0.92)
    ack = st.send(RobotCommand(seq=1, kind="PROBE", x_m=2.0, y_m=1.0))
    assert ack.reading is not None and ack.reading.value == pytest.approx(0.245)


def test_phase2_executor_normal_link_loss_estop_geofence_and_low_battery() -> None:
    cfg = load(REPO / "configs" / "scenarios" / "rover_v3.yaml")

    # 1. Clean mission completes with zero contacts (including weather-active scenario).
    rep_ok = MissionExecutor(cfg, MockTransport(cfg, seed=7)).run(policy="planned_survey", budget=6)
    assert rep_ok.status == "COMPLETED"
    assert rep_ok.result.run_metrics.probes_used == 6
    assert rep_ok.result.run_metrics.plant_contacts == 0
    rain_cfg = load(REPO / "configs" / "scenarios" / "rain_shower.yaml")
    rep_rain = MissionExecutor(rain_cfg, MockTransport(rain_cfg, seed=7)).run(
        policy="planned_survey", budget=4
    )
    assert rep_rain.status == "COMPLETED"
    assert rep_rain.result.run_metrics.plant_contacts == 0

    # 2. Link loss aborts immediately and closes transport.
    t_drop = MockTransport(cfg, seed=7, drop_link_at_seq=3)
    rep_drop = MissionExecutor(cfg, t_drop).run(policy="planned_survey", budget=6)
    assert rep_drop.status == "ABORTED_LINK_LOSS"
    assert t_drop.stopped

    # 3. E-stop aborts safely.
    t_estop = MockTransport(cfg, seed=7, force_estop_at_seq=2)
    rep_estop = MissionExecutor(cfg, t_estop).run(policy="planned_survey", budget=6)
    assert rep_estop.status == "ABORTED_SAFETY"
    assert "E-STOP" in rep_estop.reason

    # 4. Low battery triggers return-to-dock before discharging below 30% SoC.
    t_low = MockTransport(cfg, seed=7, initial_soc=0.305, battery_wh=10.0)
    rep_low = MissionExecutor(cfg, t_low, safety=SafetyConfig(min_battery_soc=0.30)).run(
        policy="planned_survey", budget=10
    )
    assert rep_low.status == "RETURNED_LOW_BATTERY"

    # 5. Geofence rejects out-of-bounds target.
    guard = SafetyGuard(cfg)
    assert guard.check_command(RobotCommand(seq=1, kind="MOVE_TO", x_m=-5.0, y_m=2.0)) is not None


def test_cli_irrigate_and_robot_run(tmp_path: Path) -> None:
    runner = CliRunner()
    res = runner.invoke(
        app,
        [
            "robot-run",
            "--config",
            str(REPO / "configs" / "scenarios" / "rover_v3.yaml"),
            "--seed",
            "7",
            "--budget",
            "6",
            "--out",
            str(tmp_path),
            "--scene",
        ],
    )
    assert res.exit_code == 0, res.output
    run_dirs = [p for p in tmp_path.iterdir() if p.is_dir()]
    assert len(run_dirs) == 1
    rd = run_dirs[0]
    assert (rd / "irrigation_plan.csv").is_file()
    assert (rd / "valve_schedule.json").is_file()
    assert (rd / "scene.json").is_file()

    res_irr = runner.invoke(app, ["irrigate", str(rd), "--segments", "2"])
    assert res_irr.exit_code == 0, res_irr.output
    assert "irrigation" in res_irr.output
    assert "water regret" in res_irr.output


def test_net_mass_pairs_and_depth_guard(tmp_path: Path) -> None:
    lab = tmp_path / "cores.csv"
    head = "probe_vwc,wet_mass_g,dry_mass_g,bulk_density_g_cm3,depth_m\n"
    lab.write_text(head + ".26,120,100,1.25,.1\n", encoding="utf-8-sig")
    assert load_lab_pairs_csv(lab)[0].lab_vwc == pytest.approx(0.25)
    probe = tmp_path / "probe.csv"
    probe.write_text("x_m,y_m,value_vwc,depth_m\n1,1,.25,.2\n", encoding="utf8")
    with pytest.raises(ValueError, match="one sampling depth"):
        calibrate_field(probe, lab)
    for row in ["90,100,1.2", "150,0,1.2", "150,100,nan", "150,100,-1"]:
        lab.write_text(head + f".26,{row},.1\n", encoding="utf8")
        with pytest.raises(ValueError, match="masses"):
            load_lab_pairs_csv(lab)

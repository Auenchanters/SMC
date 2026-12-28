"""The laptop tool against the real firmware logic and a pretend rover: the whole chain."""

import csv
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pytest
import survey
from export_settings import export
from fake_rover import FakeLink, FakeRover
from transport import LITE_SAFETY, LiteTransport, charge

from agrisim.config import load
from agrisim.field import FieldLayout
from agrisim.planning import LanePlanner, Plan, Waypoint
from agrisim.robot import MissionExecutor

ROOT = Path(__file__).resolve().parents[2]
FIELD = load(ROOT / "configs" / "scenarios" / "rover_v2.yaml")
SHORT = Plan((Waypoint(0, 0), Waypoint(1.5, 0, True), Waypoint(3, 0, True), Waypoint(3, 1.2)))


@pytest.fixture
def link(cfg, tmp_path):
    (tmp_path / "flash").mkdir()
    return FakeLink(FakeRover(cfg, tmp_path / "flash"))


def rows(path):
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def test_survey_writes_what_the_software_reads(link, tmp_path):
    out = survey.run(link, FIELD, "m1", tmp_path / "runs", plan=SHORT)
    probes = rows(out / "probes.csv")
    assert list(probes[0]) == ["t_s", "x_m", "y_m", "value_vwc", "valid", "sensor_id"]
    assert [float(p["x_m"]) for p in probes] == pytest.approx([1.5, 3.0], abs=0.1)
    assert all(p["valid"] == "True" for p in probes)
    log = (out / "rover_m1.jsonl").read_bytes()
    assert (out / "rover_m1.jsonl.sha256").read_text("utf-8") == hashlib.sha256(log).hexdigest()
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["finished"] is True and summary["probes"] == 2 and summary["valid_probes"] == 2
    assert summary["path_length_m"] == pytest.approx(4.2, abs=0.3)
    assert len(rows(out / "path.csv")) > 5


def test_survey_survives_a_bad_link(link, tmp_path):
    link.loses = lambda n: n % 4 == 0  # one message in four is lost, both ways
    out = survey.run(link, FIELD, "m1", tmp_path / "runs", plan=SHORT)
    assert len(rows(out / "probes.csv")) == 2


def test_wifi_drop_while_driving_stops_then_carries_on(link, tmp_path):
    seen = []

    def drop(rover):
        link.up = not 15000 < rover.t_ms < 18000
        if 16000 < rover.t_ms < 18000:
            seen.append((rover.left, rover.right))

    link.on_step = drop
    out = survey.run(link, FIELD, "m1", tmp_path / "runs", plan=SHORT)
    assert set(seen) == {(0, 0)} and len(rows(out / "probes.csv")) == 2


def test_flat_battery_ends_early_but_keeps_the_readings(link, tmp_path):
    def drain(rover):
        if rover.x > 2:
            rover.volts = 33.0

    link.on_step = drain
    out = survey.run(link, FIELD, "m1", tmp_path / "runs", plan=SHORT)
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["finished"] is False and summary["stopped_by"] == "battery_low"
    assert len(rows(out / "probes.csv")) == 1


def test_jam_ends_the_survey_and_keeps_the_reading(link, tmp_path):
    link.rover.jam_at_mm = 100
    out = survey.run(link, FIELD, "m1", tmp_path / "runs", plan=SHORT)
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["stopped_by"] == "probe_jammed" and summary["probes"] == 1


def test_failed_probe_has_an_empty_value(link, tmp_path):
    link.rover.hard = lambda x, y: x > 2.5
    out = survey.run(link, FIELD, "m1", tmp_path / "runs", plan=SHORT)
    last = rows(out / "probes.csv")[-1]
    assert last["valid"] == "False" and last["value_vwc"] == ""


def test_no_rover_gives_a_clear_error(link, tmp_path):
    link.up = False
    with pytest.raises(survey.RoverError, match="no answer"):
        survey.run(link, FIELD, "m1", tmp_path / "runs", plan=SHORT)


def test_restarted_rover_is_noticed(link, cfg, tmp_path):
    def reboot(rover):
        if rover.t_ms == 16000:
            fresh = FakeRover(cfg, tmp_path / "flash")
            rover.node = fresh.node

    link.on_step = reboot
    with pytest.raises(survey.RoverError, match="restarted"):
        survey.run(link, FIELD, "m1", tmp_path / "runs", plan=SHORT)


def test_stakes_reset_the_position_at_each_lane(link, tmp_path):
    asked = []

    def put_on_stake(point, heading_deg):
        asked.append(point)
        link.rover.x, link.rover.y = point.x, point.y
        link.rover.heading = math.radians(heading_deg)

    plan = Plan((Waypoint(0, 0), Waypoint(2, 0, True), Waypoint(2, 1.2), Waypoint(0.5, 1.2, True)))
    out = survey.run(link, FIELD, "m1", tmp_path / "runs", plan=plan, at_stake=put_on_stake)
    assert [round(p.y, 1) for p in asked] == [0.0, 1.2]
    assert len(rows(out / "probes.csv")) == 2
    assert link.rover.x == pytest.approx(0.5, abs=0.1)


def test_manual_probing(link, tmp_path):
    answers = iter(["", "", "q"])
    out = survey.run_manual(link, "m1", tmp_path / "runs", ask=lambda text: next(answers))
    assert len(rows(out / "probes.csv")) == 2 and link.rover.x == 0


def test_a_slow_operator_is_not_a_lost_rover(link, tmp_path):
    def slow(text):
        for _ in range(100 * 50):  # 100 s in which the laptop tool does nothing
            link.rover.step()
        sent = link._n
        link.loses = lambda n: sent < n <= sent + 4  # and the first messages after it are lost
        return next(answers)

    answers = iter(["", "q"])
    out = survey.run_manual(link, "m1", tmp_path / "runs", ask=slow)
    assert len(rows(out / "probes.csv")) == 1


def test_a_late_message_from_before_the_mission_is_not_a_restart(link, tmp_path):
    old = dict(link.rover.node.status(0), mission=None)

    def late(rover):
        if rover.t_ms == 14000:
            link._inbox.append(old)

    link.on_step = late
    out = survey.run(link, FIELD, "m1", tmp_path / "runs", plan=SHORT)
    assert len(rows(out / "probes.csv")) == 2


def test_park_notices_a_restarted_rover(link, cfg, tmp_path):
    client = survey.Client(link, lambda text: None)

    def reboot(rover):
        if rover.t_ms == 5100:
            rover.node = FakeRover(cfg, tmp_path / "flash").node

    link.rover.travel = 150.0
    link.on_step = reboot
    with pytest.raises(survey.RoverError, match="restarted"):
        client.job("park")


def test_ctrl_c_waits_for_a_slow_probe_to_come_up(link, tmp_path):
    def press(rover):
        if rover.duty < 0:
            link.on_step = crawl
            raise KeyboardInterrupt

    def crawl(rover):  # the fallback actuator needs about 20 s
        rover.duty = max(rover.duty, -0.07)

    link.on_step = press
    out = survey.run(link, FIELD, "m1", tmp_path / "runs", plan=SHORT)
    assert len(rows(out / "probes.csv")) == 1


def test_ctrl_c_stops_the_rover_and_saves(link, tmp_path):
    def press(rover):
        if rover.t_ms == 14000:
            raise KeyboardInterrupt

    link.on_step = press
    out = survey.run(link, FIELD, "m1", tmp_path / "runs", plan=SHORT)
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["stopped_by"] == "operator" and link.rover.left == 0


def test_full_planned_survey_of_the_demo_field(link, tmp_path):
    plan = LanePlanner.plan_full_coverage(
        FieldLayout.generate(FIELD.field, np.random.default_rng(0)), FIELD, 60
    )
    link.loses = lambda n: n % 50 == 0
    out = survey.run(link, FIELD, "full", tmp_path / "runs", budget=60)
    probes = rows(out / "probes.csv")
    assert len(probes) == 60 and not link.rover.drove_with_probe_down
    for probe, stop in zip(probes, plan.stops, strict=True):
        assert float(probe["x_m"]) == pytest.approx(stop.x, abs=0.1)
        assert float(probe["y_m"]) == pytest.approx(stop.y, abs=0.1)


def test_a_strategy_sees_each_reading_before_choosing_the_next_stop(link, tmp_path, monkeypatch):
    from agrisim import robot

    seen = []
    real = robot.make_policy

    def watched(*args):
        policy = real(*args)
        choose = policy.choose

        class Watched:
            def choose(self, ctx):
                seen.append([r.value for r in ctx.readings])
                return choose(ctx)

        return Watched()

    monkeypatch.setattr(robot, "make_policy", watched)
    link.rover.moisture = lambda x, y: 0.1 + 0.001 * round(x)
    link.loses = lambda n: n % 5 == 0
    out = survey.run(link, FIELD, "m1", tmp_path / "runs", policy="greedy_variance", budget=4)
    measured = [float(p["value_vwc"]) for p in rows(out / "probes.csv")]
    assert len(measured) == 4 and seen == [measured[:n] for n in range(4)]


def test_the_geofence_stops_a_plan_that_leaves_the_field(link, tmp_path):
    outside = Plan((Waypoint(1, 0.5), Waypoint(1, -3, True)))
    out = survey.run(link, FIELD, "m1", tmp_path / "runs", plan=outside)
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert "geofence" in summary["stopped_by"] and summary["probes"] == 0
    assert link.rover.y == pytest.approx(0, abs=0.01)


def test_hard_soil_reaches_the_runner_as_a_failed_probe(link, cfg):
    link.rover.hard = lambda x, y: True
    transport = LiteTransport(link, cfg, FIELD, "m1", SHORT.waypoints[0], 0.0)
    outcome = MissionExecutor(FIELD, transport, safety=LITE_SAFETY).drive(plan=SHORT)
    assert outcome.status == "COMPLETED"
    assert [(r.valid, r.value) for r in outcome.readings] == [(False, None)] * 2


def test_battery_level_for_the_runner(cfg):
    assert charge(cfg["full_volts"], cfg) == 1.0
    assert charge(cfg["min_volts"], cfg) == 0.0
    assert charge(40.0, cfg) == 1.0 and charge(30.0, cfg) == 0.0


def test_a_real_rover_cannot_be_scored_against_a_simulated_field(link, cfg):
    transport = LiteTransport(link, cfg, FIELD, "m1", SHORT.waypoints[0], 0.0)
    with pytest.raises(TypeError, match="drive"):
        MissionExecutor(FIELD, transport).run()


def test_exported_settings_match_the_yaml(cfg, tmp_path):
    export(ROOT / "hardware" / "rover-v2-lite" / "settings.yaml", tmp_path / "settings.json")
    assert json.loads((tmp_path / "settings.json").read_text(encoding="utf-8")) == cfg

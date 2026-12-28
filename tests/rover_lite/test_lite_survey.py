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

from agrisim.config import load
from agrisim.field import FieldLayout
from agrisim.planning import LanePlanner, Plan, Waypoint

ROOT = Path(__file__).resolve().parents[2]
SHORT = Plan((Waypoint(0, 0), Waypoint(1.5, 0, True), Waypoint(3, 0, True), Waypoint(3, 1.2)))


@pytest.fixture
def link(cfg, tmp_path):
    (tmp_path / "flash").mkdir()
    return FakeLink(FakeRover(cfg, tmp_path / "flash"))


def rows(path):
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def test_survey_writes_what_the_software_reads(link, tmp_path):
    out = survey.run(link, SHORT, "m1", tmp_path / "runs")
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
    out = survey.run(link, SHORT, "m1", tmp_path / "runs")
    assert len(rows(out / "probes.csv")) == 2


def test_wifi_drop_while_driving_stops_then_carries_on(link, tmp_path):
    seen = []

    def drop(rover):
        link.up = not 15000 < rover.t_ms < 18000
        if 16000 < rover.t_ms < 18000:
            seen.append((rover.left, rover.right))

    link.on_step = drop
    out = survey.run(link, SHORT, "m1", tmp_path / "runs")
    assert set(seen) == {(0, 0)} and len(rows(out / "probes.csv")) == 2


def test_flat_battery_ends_early_but_keeps_the_readings(link, tmp_path):
    def drain(rover):
        if rover.x > 2:
            rover.volts = 33.0

    link.on_step = drain
    out = survey.run(link, SHORT, "m1", tmp_path / "runs")
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["finished"] is False and summary["stopped_by"] == "battery_low"
    assert len(rows(out / "probes.csv")) == 1


def test_jam_ends_the_survey_and_keeps_the_reading(link, tmp_path):
    link.rover.jam_at_mm = 100
    out = survey.run(link, SHORT, "m1", tmp_path / "runs")
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["stopped_by"] == "probe_jammed" and summary["probes"] == 1


def test_failed_probe_has_an_empty_value(link, tmp_path):
    link.rover.hard = lambda x, y: x > 2.5
    out = survey.run(link, SHORT, "m1", tmp_path / "runs")
    last = rows(out / "probes.csv")[-1]
    assert last["valid"] == "False" and last["value_vwc"] == ""


def test_no_rover_gives_a_clear_error(link, tmp_path):
    link.up = False
    with pytest.raises(survey.RoverError, match="no answer"):
        survey.run(link, SHORT, "m1", tmp_path / "runs")


def test_restarted_rover_is_noticed(link, cfg, tmp_path):
    def reboot(rover):
        if rover.t_ms == 16000:
            fresh = FakeRover(cfg, tmp_path / "flash")
            rover.node = fresh.node

    link.on_step = reboot
    with pytest.raises(survey.RoverError, match="restarted"):
        survey.run(link, SHORT, "m1", tmp_path / "runs")


def test_stakes_reset_the_position_at_each_lane(link, tmp_path):
    asked = []

    def put_on_stake(point, heading_deg):
        asked.append(point)
        link.rover.x, link.rover.y = point.x, point.y
        link.rover.heading = math.radians(heading_deg)

    plan = Plan((Waypoint(0, 0), Waypoint(2, 0, True), Waypoint(2, 1.2), Waypoint(0.5, 1.2, True)))
    out = survey.run(link, plan, "m1", tmp_path / "runs", at_stake=put_on_stake)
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
    out = survey.run(link, SHORT, "m1", tmp_path / "runs")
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
    out = survey.run(link, SHORT, "m1", tmp_path / "runs")
    assert len(rows(out / "probes.csv")) == 1


def test_ctrl_c_stops_the_rover_and_saves(link, tmp_path):
    def press(rover):
        if rover.t_ms == 14000:
            raise KeyboardInterrupt

    link.on_step = press
    out = survey.run(link, SHORT, "m1", tmp_path / "runs")
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["stopped_by"] == "operator" and link.rover.left == 0


def test_full_planned_survey_of_the_demo_field(link, tmp_path):
    cfg = load(ROOT / "configs" / "scenarios" / "rover_v2.yaml")
    layout = FieldLayout.generate(cfg.field, np.random.default_rng(0))
    plan = LanePlanner.plan_full_coverage(layout, cfg, 60)
    link.loses = lambda n: n % 50 == 0
    out = survey.run(link, plan, "full", tmp_path / "runs")
    probes = rows(out / "probes.csv")
    assert len(probes) == 60 and not link.rover.drove_with_probe_down
    for probe, stop in zip(probes, plan.stops, strict=True):
        assert float(probe["x_m"]) == pytest.approx(stop.x, abs=0.1)
        assert float(probe["y_m"]) == pytest.approx(stop.y, abs=0.1)


def test_exported_settings_match_the_yaml(cfg, tmp_path):
    export(ROOT / "configs" / "rover_v2_lite.yaml", tmp_path / "settings.json")
    assert json.loads((tmp_path / "settings.json").read_text(encoding="utf-8")) == cfg

"""The rover's decision loop, driven by a pretend rover: what it does when things go wrong."""

import json

import pytest
from fake_rover import FakeRover
from record import read


@pytest.fixture
def rover(cfg, tmp_path):
    r = FakeRover(cfg, tmp_path)
    spin(r, 6)  # stand still first, as on switch-on: read the sensors, learn the gyro's drift
    say(r, "hello", utc_ms=1798502400000, mission="m1")
    say(r, "set_pose", x=0, y=0, heading_deg=0)
    return r


def test_nothing_moves_before_the_first_sensor_reading(cfg, tmp_path):
    r = FakeRover(cfg, tmp_path)
    assert say(r, "goto", x=1.0, y=0.0)["error"] == "probe_not_parked"


def say(r, cmd, cmd_id=None, **kw):
    say.n = getattr(say, "n", 0) + 1
    msg = {"cmd": cmd, "id": cmd_id or f"t-{say.n}", **kw}
    return json.loads(r.node.handle(r.t_ms, json.dumps(msg).encode()))


def spin(r, seconds, alive=True, until=None):
    for _ in range(int(seconds * 50)):
        if alive:
            r.node.handle(r.t_ms, b'{"cmd": "alive"}')
        r.step()
        if until and until():
            return True
    return until is None


def idle(r):
    return lambda: r.node.status(r.t_ms)["state"] == "idle"


def records(tmp_path):
    return read((tmp_path / "rover_m1.jsonl").read_text(encoding="utf-8"))


def done(r):
    return r.node.status(r.t_ms)["done"]


def test_drives_to_a_point_and_says_so(rover):
    ack = say(rover, "goto", "go", x=3.0, y=0.0)
    assert ack["ok"]
    assert spin(rover, 20, until=idle(rover))
    assert done(rover) == {"id": "go", "ok": True, "error": None}
    assert rover.x == pytest.approx(3.0, abs=0.1) and rover.left == rover.right == 0


def test_probe_writes_one_complete_record(rover, tmp_path):
    say(rover, "probe", "p1")
    assert spin(rover, 30, until=idle(rover))
    (rec,) = records(tmp_path)
    assert rec["status"] == "ok" and rec["reason"] is None
    assert rec["vwc"] == pytest.approx(0.22) and rec["depth_m"] == pytest.approx(0.06, abs=0.004)
    assert rec["utc"].startswith("2026-12-29T") and rec["probe_id"] == "lite0" and rec["seq"] == 1
    keys = {"utc", "t_mono", "x", "y", "depth_m", "vwc", "status", "reason", "probe_id"}
    assert keys <= set(rec)


def test_repeated_probe_command_probes_once(rover, tmp_path):
    first = say(rover, "probe", "p1")
    spin(rover, 30, until=idle(rover))
    assert say(rover, "probe", "p1") == first
    spin(rover, 5)
    assert len(records(tmp_path)) == 1


def test_link_loss_stops_the_wheels_in_time(rover):
    say(rover, "goto", x=10.0, y=0.0)
    spin(rover, 3)
    assert rover.left > 0
    spin(rover, 0.54, alive=False)
    assert rover.left == rover.right == 0
    assert done(rover)["error"] == "link_lost"


def test_link_loss_during_a_probe_still_finishes_and_logs_it(rover, tmp_path):
    say(rover, "probe")
    spin(rover, 1)
    spin(rover, 30, alive=False)
    assert records(tmp_path)[0]["status"] == "ok" and rover.travel <= 2


def test_low_battery_stops_driving_but_a_short_dip_does_not(rover):
    say(rover, "goto", x=10.0, y=0.0)
    spin(rover, 2)
    rover.volts = 33.0
    spin(rover, 0.1)
    rover.volts = 38.0
    spin(rover, 1)
    assert rover.left > 0
    rover.volts = 34.0
    spin(rover, 5)
    assert rover.left == 0 and done(rover)["error"] == "battery_low"


@pytest.mark.parametrize("field", ["volts", "gyro_dps"])
def test_a_missing_sensor_stops_driving(rover, field):
    say(rover, "goto", x=10.0, y=0.0)
    spin(rover, 1)
    real = rover.node.tick
    rover.node.tick = lambda t, s: real(t, {**s, field: None})
    spin(rover, 0.1)
    assert rover.left == rover.right == 0 and not done(rover)["ok"]


def test_blocked_wheels_stop_the_motors(rover):
    rover.wheels_blocked = True
    say(rover, "goto", x=10.0, y=0.0)
    spin(rover, 3)
    assert rover.left == 0 and done(rover)["error"] == "wheels_stuck"


def test_jammed_probe_keeps_the_wheels_locked_until_it_is_up(rover):
    rover.jam_at_mm = 120
    say(rover, "probe")
    assert spin(rover, 30, until=idle(rover))
    assert done(rover)["error"] == "probe_jammed"
    assert say(rover, "goto", x=1.0, y=0.0)["error"] == "probe_not_parked"
    rover.jam_at_mm = None
    assert say(rover, "park")["ok"]
    spin(rover, 5)
    assert say(rover, "goto", x=1.0, y=0.0)["ok"]


def test_snapped_string_never_lets_it_drive_with_the_probe_down(rover):
    rover.string_ok = False
    say(rover, "probe")
    spin(rover, 1)
    say(rover, "goto", x=5.0, y=0.0)
    spin(rover, 20)
    assert not rover.drove_with_probe_down


def test_hard_soil_is_retried_once_further_on(rover, tmp_path):
    rover.hard = lambda x, y: x < 0.03
    say(rover, "probe")
    spin(rover, 60, until=idle(rover))
    (rec,) = records(tmp_path)
    assert rec["status"] == "ok" and rec["reason"] == "retry_shifted"
    assert rec["x"] == pytest.approx(0.05, abs=0.03)


def test_hard_soil_twice_is_reported_with_its_current(rover, tmp_path):
    rover.hard = lambda x, y: True
    say(rover, "probe")
    spin(rover, 60, until=idle(rover))
    (rec,) = records(tmp_path)
    assert rec["status"] == "failed_hard_soil" and rec["reason"] == "stalled_hard_soil"
    assert rec["stall_current_a"] == 25.0 and 0 < rec["depth_m"] < 0.06


def test_no_retry_when_a_person_is_pushing_the_rover(rover, tmp_path):
    rover.hard = lambda x, y: True
    say(rover, "probe", retry=False)
    spin(rover, 60, until=idle(rover))
    assert rover.x == 0 and records(tmp_path)[0]["reason"] == "stalled_hard_soil"


def test_dirty_or_silent_probe_is_misread(rover, tmp_path):
    rover.probe_answers = False
    say(rover, "probe")
    spin(rover, 30, until=idle(rover))
    real = rover.node.tick
    rover.probe_answers = True
    rover.node.tick = lambda t, s: real(t, {**s, "soil": (200, 250)})  # wet even in the air
    say(rover, "probe")
    spin(rover, 30, until=idle(rover))
    assert [r["reason"] for r in records(tmp_path)] == ["sensor_invalid"] * 2


def test_abort_stops_driving_and_lifts_the_probe(rover):
    say(rover, "goto", x=10.0, y=0.0)
    spin(rover, 2)
    say(rover, "abort")
    spin(rover, 0.04)
    assert rover.left == 0 and done(rover)["error"] == "aborted"
    say(rover, "probe")
    spin(rover, 1)
    say(rover, "abort")
    spin(rover, 5)
    assert rover.travel <= 2 and done(rover)["error"] == "aborted"


def test_gyro_drift_is_learned_while_standing_still(rover):
    spin(rover, 10)
    before = rover.node.status(rover.t_ms)["heading_deg"]
    say(rover, "goto", x=5.0, y=0.0)
    spin(rover, 20, until=idle(rover))
    assert before == 0 and abs(rover.y) < 0.05


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"\xff\xfe",
        b"[1,2]",
        b'{"cmd": "goto", "id": "a"}',
        b'{"cmd": "goto", "id": "a", "x": NaN, "y": 0}',
        b'{"cmd": "goto", "id": "a", "x": 1e9, "y": 0}',
        b'{"cmd": "goto", "id": "a", "x": "far", "y": 0}',
        b'{"cmd": "goto", "x": 1, "y": 0}',
        b'{"cmd": "goto", "id": ["a"], "x": 1, "y": 0}',
        b'{"cmd": "dance", "id": "a"}',
        b'{"cmd": "hello", "id": "a", "mission": "m", "utc_ms": 1e999}',
        b'{"cmd": "log", "n": "x"}',
        b'{"cmd": "log", "n": -1}',
    ],
)
def test_bad_messages_never_move_or_crash_it(rover, data):
    reply = rover.node.handle(rover.t_ms, data)
    assert reply is None or not json.loads(reply).get("ok")
    spin(rover, 1)
    assert rover.x == 0


def test_a_restarted_rover_will_not_drive_from_a_made_up_position(cfg, tmp_path):
    r = FakeRover(cfg, tmp_path)
    spin(r, 6)
    assert say(r, "goto", x=1.0, y=0.0)["error"] == "no_mission"
    say(r, "hello", utc_ms=0, mission="m1")
    assert say(r, "goto", x=1.0, y=0.0)["error"] == "no_position"


@pytest.mark.parametrize("side", ["left_ticks", "right_ticks"])
def test_one_dead_wheel_counter_stops_it(rover, side):
    real = rover.node.tick
    rover.node.tick = lambda t, s: real(t, {**s, side: 0})
    say(rover, "goto", x=5.0, y=0.0)
    spin(rover, 20, until=idle(rover))
    assert done(rover)["error"] == "wheels_stuck" and rover.x < 1.5


def test_a_frozen_gyro_cannot_make_it_spin_for_ever(rover):
    real = rover.node.tick
    rover.node.tick = lambda t, s: real(t, {**s, "gyro_dps": 0.8})
    say(rover, "goto", x=0.0, y=2.0)
    assert spin(rover, 40, until=idle(rover))
    assert done(rover)["error"] == "drive_timeout" and rover.left == 0


def test_abort_keeps_a_reading_that_was_already_taken(rover, tmp_path):
    say(rover, "probe")
    spin(rover, 30, until=lambda: rover.duty < 0)
    say(rover, "abort")
    spin(rover, 10, until=idle(rover))
    assert records(tmp_path)[0]["status"] == "ok" and done(rover)["error"] == "aborted"


def test_abort_during_the_retry_move_keeps_the_first_result(rover, tmp_path):
    rover.hard = lambda x, y: True
    say(rover, "probe")
    assert spin(rover, 30, until=lambda: rover.left > 0)
    say(rover, "abort")
    spin(rover, 0.04)
    assert rover.left == 0 and done(rover)["error"] == "aborted"
    assert [r["reason"] for r in records(tmp_path)] == ["stalled_hard_soil"]


def test_probe_needs_a_mission_to_log_to(cfg, tmp_path):
    assert say(FakeRover(cfg, tmp_path), "probe")["error"] == "no_mission"


def test_busy_rover_refuses_a_second_job(rover):
    say(rover, "goto", x=10.0, y=0.0)
    assert say(rover, "probe")["error"] == "busy"
    assert say(rover, "set_pose", x=0, y=0, heading_deg=0)["error"] == "busy"
    assert say(rover, "finish")["error"] == "busy"


def test_full_flash_is_reported(rover):
    def full(rec):
        raise OSError(28)

    rover.node.book.append = full
    say(rover, "probe")
    spin(rover, 30, until=idle(rover))
    assert done(rover)["error"] == "log_failed"


def test_restarted_laptop_gets_a_new_log_even_with_the_same_mission_name(rover, tmp_path):
    say(rover, "probe")
    spin(rover, 30, until=idle(rover))
    say(rover, "hello", "h2", utc_ms=1798502400000, mission="m1")
    say(rover, "hello", "h2", utc_ms=1798502400000, mission="m1")  # sent twice: still one file
    say(rover, "probe")
    spin(rover, 30, until=idle(rover))
    names = sorted(p.name for p in tmp_path.glob("*.jsonl"))
    assert names == ["rover_m1.jsonl", "rover_m1_1.jsonl"]
    assert len(records(tmp_path)) == 1

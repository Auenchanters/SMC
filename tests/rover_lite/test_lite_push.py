"""One probe cycle: every way it can end, and that 'parked' is never claimed wrongly."""

import pytest
from push import Push


def run(p, samples):
    """samples: (t_ms, travel_mm, foot, top, current_a); returns the last motor duty."""
    p.start(0)
    for s in samples:
        duty = p.step(*s)
    return duty


DOWN = [(0, 0, False, True, 2), (400, 75, False, False, 2), (800, 150, True, False, 2)]
AT_DEPTH = [*DOWN, (1200, 210, True, False, 6)]


def test_full_depth_reading_is_ok(cfg):
    p = Push(cfg)
    assert run(p, AT_DEPTH) == 0 and p.state == "read"
    p.set_reading(0.21)
    assert p.step(3200, 210, True, False, 0) < 0
    assert p.step(3600, 100, False, False, 2) < 0
    assert p.step(4000, 0, False, True, 2) == 0
    assert p.parked and p.state == "done"
    assert p.result["status"] == "ok" and p.result["reason"] is None
    assert p.result["depth_m"] == 0.060 and p.result["vwc"] == 0.21


def test_hard_soil_reports_depth_and_current(cfg):
    p = Push(cfg)
    hard = [(1000, 173, True, False, 13), (1250, 173, True, False, 13)]
    assert run(p, DOWN + hard) < 0
    assert p.result["status"] == "failed_hard_soil"
    assert p.result["reason"] == "stalled_hard_soil"
    assert p.result["depth_m"] == 0.023 and p.result["stall_current_a"] == 13


def test_over_current_stops_even_while_travel_grows(cfg):
    """A rover lifting itself off the ground looks like progress; only the current shows it."""
    p = Push(cfg)
    lifting = [(1000, 170, True, False, 13), (1250, 185, True, False, 14)]
    assert run(p, DOWN + lifting) < 0
    assert p.result["reason"] == "stalled_hard_soil"


def test_a_short_current_spike_is_ignored(cfg):
    p = Push(cfg)
    spike = [(900, 160, True, False, 20), (950, 165, True, False, 5), (1150, 190, True, False, 20)]
    assert run(p, DOWN + spike) > 0


def test_low_ground_is_dropped(cfg):
    p = Push(cfg)
    assert run(p, [*DOWN[:2], (800, 150, False, False, 2), (900, 171, False, False, 2)]) < 0
    assert p.result["status"] == "dropped" and p.result["reason"] == "surface_too_low"


@pytest.mark.parametrize("bad", [None, 0.9, -0.1])
def test_missing_or_impossible_reading_is_misread(cfg, bad):
    p = Push(cfg)
    run(p, AT_DEPTH)
    p.set_reading(bad)
    assert p.result["status"] == "misread" and p.result["reason"] == "sensor_invalid"


def test_snapped_depth_string_stops_and_is_not_parked(cfg):
    p = Push(cfg)
    assert run(p, [(0, 0, False, True, 2), (501, 0, False, False, 2)]) < 0
    assert p.result["status"] == "misread" and not p.parked


def test_stuck_top_switch_is_not_parked(cfg):
    p = Push(cfg)
    run(p, [(0, 0, False, True, 2), (400, 75, False, True, 2)])
    assert not p.parked


def test_stuck_foot_switch_never_moves_the_probe(cfg):
    p = Push(cfg)
    assert run(p, [(0, 0, True, True, 2)]) == 0
    assert p.result["reason"] == "sensor_invalid" and p.state == "done"


def test_jam_on_the_way_up_never_counts_as_parked(cfg):
    p = Push(cfg)
    run(p, AT_DEPTH)
    p.set_reading(0.2)
    p.step(3200, 190, True, False, 13)
    assert p.step(3750, 190, True, False, 13) == 0
    assert p.state == "jammed" and not p.parked
    p.park(4000)  # the operator can ask for another try
    assert p.step(4020, 189, True, False, 5) < 0


def test_a_short_sensor_glitch_pauses_the_push_and_is_not_a_depth(cfg):
    p = Push(cfg)
    run(p, [*DOWN, (900, 166, True, False, 4)])
    assert p.step(920, None, True, False, 4) == 0
    assert p.state == "insert" and not p.parked
    assert p.step(940, 168, True, False, 4) > 0


def test_a_dead_depth_sensor_ends_the_push_as_misread(cfg):
    p = Push(cfg)
    run(p, [*DOWN, (900, 166, True, False, 4)])
    p.step(920, None, True, False, 4)
    assert p.step(1040, None, True, False, 4) < 0
    assert p.result["reason"] == "sensor_invalid" and p.result["depth_m"] == 0.016
    assert p.step(1400, None, False, True, 4) == 0  # the top switch still stops it
    assert p.state == "jammed" and not p.parked


def test_abort_on_the_way_down_brings_the_probe_up(cfg):
    p = Push(cfg)
    run(p, DOWN)
    p.abort(820)
    assert p.step(840, 151, True, False, 2) < 0
    assert p.result["status"] == "dropped" and p.result["reason"] == "aborted"

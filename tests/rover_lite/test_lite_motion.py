"""Position keeping, and steering that matches the simulator's PurePursuit."""

import math
from pathlib import Path

import numpy as np
import pytest
from motion import Pose, Unwrap, steer, track

from agrisim.config import load
from agrisim.control import PurePursuit
from agrisim.rover import RoverState

ROOT = Path(__file__).resolve().parents[2]


def pose(cfg, x, y, heading_deg):
    p = Pose(cfg)
    p.reset(x, y, heading_deg)
    return p


def test_straight_line_distance(cfg):
    p = pose(dict(cfg, m_per_tick=0.01), 2.0, 5.0, 0.0)
    for _ in range(100):
        p.update(1, 1, 0.0, 0.02)
    assert p.x == pytest.approx(3.0) and p.y == pytest.approx(5.0)


def test_heading_comes_from_gyro(cfg):
    p = pose(cfg, 0, 0, 170.0)
    for _ in range(50):
        p.update(0, 0, 90.0, 0.02)
    assert p.heading_deg == pytest.approx(-100.0)  # wrapped to -180..180


def test_a_curve_uses_the_middle_heading(cfg):
    p = pose(dict(cfg, m_per_tick=0.01), 0, 0, 0.0)
    for _ in range(100):  # quarter circle, 1 m of arc
        p.update(1, 1, 45.0, 0.02)
    r = 1.0 / (math.pi / 2)
    assert p.x == pytest.approx(r, abs=1e-3) and p.y == pytest.approx(r, abs=1e-3)


def test_drives_straight_when_aligned(cfg):
    assert steer(pose(cfg, 0, 0, 0), (0, 0), (5, 0), cfg) == (0.5, 0.5)


def test_turns_on_the_spot_when_far_off_heading(cfg):
    left, right = steer(pose(cfg, 0, 0, 0), (0, 0), (0, 5), cfg)
    assert left < 0 < right and left == -right


def test_stops_on_arrival_and_after_overshoot(cfg):
    assert steer(pose(cfg, 4.96, 0, 0), (0, 0), (5, 0), cfg) == (0, 0)
    assert steer(pose(cfg, 5.2, 0, 0), (0, 0), (5, 0), cfg) == (0, 0)


def test_steering_matches_the_simulator(cfg):
    rover = load(ROOT / "configs" / "scenarios" / "rover_v2.yaml").rover
    sim = PurePursuit(rover)
    cfg.update(cruise_mps=rover.max_speed, max_yaw_rate=rover.max_yaw_rate)
    rng = np.random.default_rng(1)
    for x, y, h, ex, ey in rng.uniform([-1, -1, -180, -5, -5], [1, 1, 180, 5, 5], (500, 5)):
        v, w = sim.command(RoverState(x, y, math.radians(h)), (0, 0), (ex, ey))
        w = max(-rover.max_yaw_rate, min(rover.max_yaw_rate, w))
        assert track(pose(cfg, x, y, h), (0, 0), (ex, ey), cfg) == pytest.approx((v, w))


def test_reel_angle_unwraps_both_ways():
    u = Unwrap(4096)
    for raw in (4000, 4090, 50, 1000, 1900, 900, 100, 4000):
        total = u.feed(raw)
    assert total == 0
    assert u.feed(3900) == -100

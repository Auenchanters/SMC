"""Where the rover is, and how to turn the wheels to follow a line.

`track` is the simulator's PurePursuit (src/agrisim/control.py) without numpy, so the real rover
drives the way the simulated one does. A test compares the two.
"""

import math

LOOKAHEAD = 0.3  # m
TURN_TOL = 0.15  # rad; above this heading error, turn on the spot
K_TURN = 3.0
K_SLOW = 1.5  # 1/s; slow down near the end
V_MIN = 0.05  # m/s
REVERSE_MARGIN = 0.3  # rad beyond 90 degrees before driving backwards


def wrap(a: float) -> float:
    return (a + math.pi) % (2 * math.pi) - math.pi


class Unwrap:
    """Turns an angle sensor's repeating 0..size count into a running total."""

    def __init__(self, size: int) -> None:
        self._size = size
        self._last = None
        self.total = 0

    def feed(self, raw: int) -> int:
        if self._last is not None:
            half = self._size // 2
            self.total += (raw - self._last + half) % self._size - half
        self._last = raw
        return self.total


class Pose:
    """Position in metres. Distance comes from the wheels, heading from the gyro."""

    def __init__(self, cfg: dict) -> None:
        self._m_per_tick = cfg["m_per_tick"]
        self.reset(0.0, 0.0, 0.0)

    def reset(self, x: float, y: float, heading_deg: float) -> None:
        self.x = x
        self.y = y
        self.heading_deg = heading_deg

    def update(self, left_ticks: int, right_ticks: int, gyro_dps: float, dt_s: float) -> None:
        turn = gyro_dps * dt_s
        middle = math.radians(self.heading_deg + turn / 2)
        dist = (left_ticks + right_ticks) / 2 * self._m_per_tick
        self.x += dist * math.cos(middle)
        self.y += dist * math.sin(middle)
        self.heading_deg = (self.heading_deg + turn + 180) % 360 - 180


def _remaining(pose: Pose, start: tuple, end: tuple) -> float:
    dx, dy = end[0] - start[0], end[1] - start[1]
    seg = math.sqrt(dx * dx + dy * dy)
    if seg < 1e-6:
        return 0.0
    return seg - ((pose.x - start[0]) * dx + (pose.y - start[1]) * dy) / seg


def track(pose: Pose, start: tuple, end: tuple, cfg: dict) -> tuple:
    """(speed m/s, yaw rate rad/s) to follow the straight line from start to end."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    seg = math.sqrt(dx * dx + dy * dy)
    if seg < 1e-6:
        return 0.0, 0.0
    w_max = cfg["max_yaw_rate"]
    theta = math.radians(pose.heading_deg)
    line = math.atan2(dy, dx)
    reverse = abs(wrap(line - theta)) > math.pi / 2 + REVERSE_MARGIN
    if reverse:
        theta += math.pi
    err = wrap(line - theta)
    if abs(err) > TURN_TOL:
        return 0.0, max(-w_max, min(w_max, K_TURN * err))
    remaining = _remaining(pose, start, end)
    s = min(seg - remaining + LOOKAHEAD, seg)
    tx = start[0] + dx / seg * s - pose.x
    ty = start[1] + dy / seg * s - pose.y
    ld = math.sqrt(tx * tx + ty * ty)
    if ld < 1e-6:
        return 0.0, 0.0
    v = min(cfg["cruise_mps"], max(V_MIN, K_SLOW * remaining))
    w = v * 2 * math.sin(wrap(math.atan2(ty, tx) - theta)) / ld
    if abs(w) > w_max:  # keep the curve, slow down
        v *= w_max / abs(w)
        w = math.copysign(w_max, w)
    return (-v, w) if reverse else (v, w)


def arrived(pose: Pose, start: tuple, end: tuple, cfg: dict) -> bool:
    return _remaining(pose, start, end) <= cfg["arrive_m"]


def steer(pose: Pose, start: tuple, end: tuple, cfg: dict) -> tuple:
    """(left, right) wheel speeds in m/s; (0, 0) once there."""
    if arrived(pose, start, end, cfg):
        return 0, 0
    v, w = track(pose, start, end, cfg)
    half = w * cfg["track_m"] / 2
    return v - half, v + half

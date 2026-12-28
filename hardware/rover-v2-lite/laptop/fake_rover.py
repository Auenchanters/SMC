"""A pretend rover and field, so the real firmware logic and laptop tool can run without hardware.

It copies the parts of the machine the software can see: wheels, gyro, probe travel, switches,
motor current, battery and moisture. It is for testing the software, not for predicting results.
"""

import json
import math
from collections.abc import Callable
from pathlib import Path
from typing import Any

from node import Node

TICK_MS = 20


class FakeRover:
    def __init__(self, cfg: dict[str, Any], folder: Path) -> None:
        self.cfg = cfg
        self.node = Node(cfg, str(folder))
        self.t_ms = 5000
        self.x = self.y = self.heading = 0.0
        self.left = self.right = self.duty = 0.0
        self.travel = 0.0
        self._turned = [0.0, 0.0]
        # Things a test can change.
        self.volts: float | None = 38.0
        self.moisture: Callable[[float, float], float] = lambda x, y: 0.22
        self.hard: Callable[[float, float], bool] = lambda x, y: False
        self.ground_mm = float(cfg["surface_mm"])
        self.gyro_bias = 0.8
        self.string_ok = True
        self.wheels_blocked = False
        self.jam_at_mm: float | None = None
        self.probe_answers = True
        self.drove_with_probe_down = False

    def _probe(self, dt: float) -> float:
        """Move the probe for one step; returns the motor current."""
        if self.duty == 0:
            return 0.0
        nxt = max(0.0, self.travel + self.duty * 150 * dt)
        stop = self.ground_mm + (25 if self.hard(self.x, self.y) else 65)
        if nxt > stop or (self.duty < 0 and self.jam_at_mm and nxt < self.jam_at_mm):
            return 25.0
        self.travel = nxt
        return 6.0 if nxt > self.ground_mm else 2.0

    def step(self) -> None:
        dt = TICK_MS / 1000
        self.t_ms += TICK_MS
        current = self._probe(dt)
        yaw = (self.right - self.left) / self.cfg["track_m"]
        ticks = []
        for i, speed in enumerate((self.left, self.right)):
            before = int(self._turned[i])
            if not self.wheels_blocked:
                self._turned[i] += abs(speed) * dt / self.cfg["m_per_tick"]
            ticks.append(int(self._turned[i]) - before)
        if self.wheels_blocked:
            yaw = 0.0
        else:
            v = (self.left + self.right) / 2
            self.x += v * dt * math.cos(self.heading + yaw * dt / 2)
            self.y += v * dt * math.sin(self.heading + yaw * dt / 2)
            self.heading += yaw * dt
        under = self.travel > self.ground_mm
        vwc = self.moisture(self.x, self.y) if under else 0.01
        raw = round((vwc - self.cfg["vwc_offset"]) / self.cfg["vwc_per_count"])
        out = self.node.tick(
            self.t_ms,
            {
                "travel_mm": self.travel if self.string_ok else 0.0,
                "foot": self.travel >= self.ground_mm,
                "top": self.travel <= 2,
                "current_a": current,
                "left_ticks": ticks[0],
                "right_ticks": ticks[1],
                "gyro_dps": math.degrees(yaw) + self.gyro_bias,
                "volts": self.volts,
                "soil": (raw, 250) if self.probe_answers else None,
            },
        )
        self.left, self.right, self.duty = out["left"], out["right"], out["duty"]
        if (self.left or self.right) and self.travel > self.cfg["parked_mm"]:
            self.drove_with_probe_down = True


class FakeLink:
    """Stands in for Wi-Fi. `loses(n)` says whether message number n is lost, either way."""

    def __init__(self, rover: FakeRover, loses: Callable[[int], bool] = lambda n: False) -> None:
        self.rover = rover
        self.loses = loses
        self.up = True
        self._n = 0
        self._inbox: list[dict[str, Any]] = []
        self.on_step: Callable[[FakeRover], None] = lambda rover: None

    def _lost(self) -> bool:
        self._n += 1
        return not self.up or self.loses(self._n)

    def now_ms(self) -> int:
        return self.rover.t_ms

    def send(self, msg: dict[str, Any]) -> None:
        if self._lost():
            return
        reply = self.rover.node.handle(self.rover.t_ms, json.dumps(msg).encode())
        if reply and not self._lost():
            self._inbox.append(json.loads(reply))

    def poll(self) -> list[dict[str, Any]]:
        """Let 20 ms pass, then return what arrived."""
        self.rover.step()
        self.on_step(self.rover)
        if self.rover.t_ms % 200 == 0 and not self._lost():
            self._inbox.append(json.loads(json.dumps(self.rover.node.status(self.rover.t_ms))))
        got, self._inbox = self._inbox, []
        return got

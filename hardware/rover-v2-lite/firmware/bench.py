"""Gate G1: the probe unit alone on its stand, with dummy rods. Run from the ESP32's prompt:

    import bench
    bench.show()        # live sensor values, for calibrating
    bench.press(0.4)    # push for 1 s and print the highest current, to compare with a scale
    bench.park()        # bring the probe up
    bench.cycles(100)   # 100 probe cycles, one a minute

Hold the BOOT button to stop.
"""

import json
import time

from hw import STOP_BUTTON, Clock, ProbeMotor, ProbeSensors
from machine import Pin
from push import Push


class Stand:
    def __init__(self, cfg: dict) -> None:
        self.cfg = cfg
        self.push = Push(cfg)
        self._motor = ProbeMotor(cfg)
        self._sensors = ProbeSensors(cfg)
        self._button = Pin(STOP_BUTTON, Pin.IN, Pin.PULL_UP)

    @property
    def duty(self) -> float:
        return self._motor.duty

    def sense(self) -> tuple:
        top = self._sensors.top()
        travel = self._sensors.travel_mm(top, self._motor.duty)
        return travel, self._sensors.foot(), top, self._motor.amps()

    def stopped(self) -> bool:
        return self._button.value() == 0

    def off(self) -> None:
        self._motor.set(0)

    def _follow(self, now, wait) -> float | None:
        """Run the push until it ends. Returns the highest current, or None if stopped."""
        peak, read_ms = 0.0, None
        while self.push.state not in ("done", "jammed"):
            if self.stopped():
                return None
            t = now()
            travel, foot, top, amps = self.sense()
            peak = max(peak, amps)
            self._motor.set(self.push.step(t, travel, foot, top, amps))
            if self.push.state == "read":
                read_ms = t if read_ms is None else read_ms
                if t - read_ms >= self.cfg["read_ms"]:
                    self.push.set_reading(0.0)  # dummy rods measure nothing
            wait(20)
        return peak

    def cycles(self, count: int, every_s: float, now, wait) -> list:
        results = []
        if not self.sense()[2]:
            print("the probe is not up: run bench.park() first")
            return results
        try:
            for n in range(count):
                begun = now()
                self.push.start(begun)
                peak = self._follow(now, wait)
                if peak is None:
                    break
                result = dict(self.push.result, n=n + 1, peak_a=round(peak, 1))
                result["parked"] = self.push.parked
                results.append(result)
                print(json.dumps(result))
                if not self.push.parked:
                    print("the probe did not come up: stopping")
                    break
                while n + 1 < count and now() - begun < every_s * 1000 and not self.stopped():
                    wait(20)
        finally:
            self.off()
        good = sum(1 for r in results if r["status"] == "ok")
        print(f"{good} of {len(results)} reached full depth")
        return results

    def park(self, now, wait) -> bool:
        try:
            self.push.park(now())
            return self._follow(now, wait) is not None and self.push.parked
        finally:
            self.off()

    def press(self, duty: float, seconds: float, now, wait) -> float:
        peak, begun = 0.0, now()
        limit = self.cfg["surface_mm"] + self.cfg["low_mm"] + self.cfg["depth_mm"]
        try:
            while now() - begun < min(seconds, 3) * 1000 and not self.stopped():
                travel, _, _, amps = self.sense()
                if travel is None or travel > limit:
                    break
                peak = max(peak, amps)
                self._motor.set(max(0, min(1, duty)))
                wait(20)
        finally:
            self.off()
        return peak


def _stand() -> Stand:
    with open("settings.json") as fh:
        return Stand(json.load(fh))


def show() -> None:
    stand = _stand()
    while not stand.stopped():
        travel, foot, top, _ = stand.sense()
        where = "unreadable" if travel is None else f"{travel:.1f} mm"
        print(f"travel {where}  foot {foot}  top {top}")
        time.sleep_ms(500)


def press(duty: float, seconds: float = 1) -> None:
    print(f"highest current {_stand().press(duty, seconds, Clock().now, time.sleep_ms):.1f} A")


def park() -> None:
    print("up" if _stand().park(Clock().now, time.sleep_ms) else "not up")


def cycles(count: int, every_s: float = 60) -> None:
    _stand().cycles(count, every_s, Clock().now, time.sleep_ms)

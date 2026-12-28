"""Every decision the rover makes. No hardware calls: sensor values in, motor speeds out.

`tick` runs every 20 ms. The rover does one job at a time (drive, probe or park), and reports how
the last one ended in `done`. The wheels turn only while every safety rule holds.
"""

import math

from motion import Pose, arrived, steer
from push import Push
from record import good_name, utc_text
from safety import Commands, Link, wheels_allowed
from soil import vwc

TURN_MS = 15000  # extra time allowed per leg, for turning and slowing down
CREEP_MPS = 0.03  # slower than this, a wheel may take too long between ticks to judge
STILL_MS = 1000  # standing still this long: learn the gyro's drift
VOLTS_MS = 1000  # smoothing, so a dip when the motors start is not a flat battery


def _number(msg: dict, key: str, limit: float) -> float:
    value = float(msg[key])
    if not -limit <= value <= limit:  # also refuses NaN
        raise ValueError(key)
    return value


class Brain:
    def __init__(self, cfg: dict) -> None:
        self.cfg = cfg
        self.pose = Pose(cfg)
        self.push = Push(cfg)
        self.link = Link(cfg["link_timeout_ms"])
        self.commands = Commands()
        self.mission = None
        self.missions = 0  # goes up at every start and finish
        self.done = None
        self.volts = None
        self._seq = 0
        self._utc_offset = None  # Unix ms minus rover ms
        self._job = None
        self._job_id = None
        self._leg = None  # (start, end) being driven
        self._moved_at = [0, 0]
        self._leg_ends = 0
        self._placed = False  # has the laptop said where the rover is?
        self._wheels = (0, 0)
        self._gyro_ok = False
        self._gyro_drift = 0.0
        self._still_since = None
        self._last_ms = None

    # Messages from the laptop

    def receive(self, t_ms: int, msg: dict) -> dict | None:
        self.link.heard(t_ms)
        cmd = msg.get("cmd")
        if cmd == "alive":
            return None
        cmd_id = msg.get("id")
        if not isinstance(cmd_id, str):
            return {"ack": None, "ok": False, "error": "no_id"}
        if not self.commands.is_new(cmd_id):
            return self.commands.reply(cmd_id)
        try:
            error = self._run(t_ms, cmd, cmd_id, msg)
        except (KeyError, TypeError, ValueError, OverflowError):
            error = "bad_command"
        reply = {"ack": cmd_id, "ok": error is None, "error": error}
        self.commands.answer(cmd_id, reply)
        return reply

    def _run(self, t_ms: int, cmd: str, cmd_id: str, msg: dict) -> str | None:
        if cmd == "abort":
            if self._job == "drive":
                self._finish("aborted")
            elif self._job == "probe":  # ends in _probe, which saves what was measured
                self._aborted = True
                self.push.abort(t_ms)
            return None
        if self._job:
            return "busy"
        if cmd == "hello":
            if not good_name(msg["mission"]):
                return "bad_command"
            self._utc_offset = int(msg["utc_ms"]) - t_ms
            self.mission = msg["mission"]
            self.missions += 1
            self._seq = 0
            self.done = None
            self._placed = False
        elif cmd == "finish":
            self.mission = None
            self.missions += 1
        elif cmd == "set_pose":
            x, y = _number(msg, "x", 1e4), _number(msg, "y", 1e4)
            self.pose.reset(x, y, _number(msg, "heading_deg", 360))
            self._placed = True
        elif cmd == "goto":
            return self._start_drive(t_ms, cmd_id, msg)
        elif cmd == "probe":
            return self._start_probe(t_ms, cmd_id, msg)
        elif cmd == "park":
            self._begin("park", cmd_id)
            self.push.park(t_ms)
        else:
            return "bad_command"
        return None

    def _start_drive(self, t_ms: int, cmd_id: str, msg: dict) -> str | None:
        limit = self.cfg["max_goto_m"]
        end = (_number(msg, "x", 1e4), _number(msg, "y", 1e4))
        here = (self.pose.x, self.pose.y)
        # The planned line may start earlier, so the rover steers back onto it.
        start = (_number(msg, "x0", 1e4), _number(msg, "y0", 1e4)) if "x0" in msg else here
        for a in (start, here):
            if math.sqrt((end[0] - a[0]) ** 2 + (end[1] - a[1]) ** 2) > limit:
                return "too_far"
        why = self._locked(t_ms)
        if why:
            return why
        if self.mission is None:
            return "no_mission"
        if not self._placed:
            return "no_position"
        self._begin("drive", cmd_id)
        self._set_leg(t_ms, start, end)
        return None

    def _start_probe(self, t_ms: int, cmd_id: str, msg: dict) -> str | None:
        if self.mission is None:
            return "no_mission"
        if not self.push.parked:
            return "probe_not_parked"
        self._begin("probe", cmd_id)
        self._may_retry = bool(msg.get("retry", True))
        self._first = None
        self._aborted = False
        self._phase("air", t_ms)
        return None

    # The 20 ms loop

    def tick(self, t_ms: int, s: dict) -> dict:
        dt_ms = 0 if self._last_ms is None else max(0, min(200, t_ms - self._last_ms))
        self._last_ms = t_ms
        self._sense(t_ms, dt_ms, s)
        duty = self.push.step(t_ms, s["travel_mm"], s["foot"], s["top"], s["current_a"])
        rec = None
        self._last_wheels, self._wheels = self._wheels, (0, 0)
        if self._job == "drive":
            result = self._drive(t_ms, s)
            if result:
                self._finish(None if result == "arrived" else result)
        elif self._job == "probe":
            rec = self._probe(t_ms, s)
        elif self._job == "park" and self.push.state in ("done", "jammed"):
            self._finish(None if self.push.parked else "probe_jammed")
        if not self._wheels_safe(t_ms):  # the last word, whatever was decided above
            self._wheels = (0, 0)
        return {
            "left": self._wheels[0],
            "right": self._wheels[1],
            "duty": duty,
            "record": rec,
            "want_soil": self._job == "probe" and self._leg is None,
        }

    def _sense(self, t_ms: int, dt_ms: int, s: dict) -> None:
        if s["volts"] is None or self.volts is None:
            self.volts = s["volts"]
        else:
            self.volts += (s["volts"] - self.volts) * min(1.0, dt_ms / VOLTS_MS)

        left = -s["left_ticks"] if self._wheels[0] < 0 else s["left_ticks"]
        right = -s["right_ticks"] if self._wheels[1] < 0 else s["right_ticks"]
        gyro = s["gyro_dps"]
        self._gyro_ok = gyro is not None
        if not self._gyro_ok:
            gyro = self._gyro_drift
        if self._wheels != (0, 0) or left or right:
            self._still_since = None
        elif self._still_since is None:
            self._still_since = t_ms
        still = self._still_since is not None
        if still and t_ms - self._still_since >= STILL_MS and abs(gyro) < 5:
            self._gyro_drift += (gyro - self._gyro_drift) * 0.02
        self.pose.update(left, right, 0.0 if still else gyro - self._gyro_drift, dt_ms / 1000)

    def _wheels_safe(self, t_ms: int) -> bool:
        low = self.cfg["min_volts"]
        ok = wheels_allowed(self.link.ok(t_ms), self.push.parked, self.volts, low)
        return ok and self._gyro_ok

    def _locked(self, t_ms: int) -> str | None:
        """Why the wheels may not turn, or None if they may."""
        if self._wheels_safe(t_ms):
            return None
        if not self.link.ok(t_ms):
            return "link_lost"
        if not self.push.parked:
            return "probe_not_parked"
        if not self._gyro_ok:
            return "gyro_lost"
        return "motor_board_lost" if self.volts is None else "battery_low"

    def _drive(self, t_ms: int, s: dict) -> str | None:
        """Drive the current leg. Returns 'arrived', a problem, or None while under way."""
        start, end = self._leg
        why = self._locked(t_ms)
        if why:
            return why
        if arrived(self.pose, start, end, self.cfg):
            return "arrived"
        if t_ms >= self._leg_ends:
            return "drive_timeout"
        for i, ticks in enumerate((s["left_ticks"], s["right_ticks"])):
            if ticks or abs(self._last_wheels[i]) < CREEP_MPS:
                self._moved_at[i] = t_ms
            elif t_ms - self._moved_at[i] >= self.cfg["stuck_ms"]:
                return "wheels_stuck"
        self._wheels = steer(self.pose, start, end, self.cfg)
        return None

    def _probe(self, t_ms: int, s: dict) -> dict | None:
        """One probe job: check the clean probe in air, push, read, retract, maybe retry."""
        waited = t_ms - self._phase_ms
        if self._aborted and self._step in ("air", "shift"):  # the probe is up
            return self._probe_over(self._first, "aborted")
        if self._step == "air":
            value = vwc(s["soil"], self.cfg)
            if value is None and waited < self.cfg["soil_wait_ms"]:
                return None
            self._clean = value is not None and value <= self.cfg["air_vwc_max"]
            self._at = (self.pose.x, self.pose.y)
            self.push.start(t_ms)
            self._phase("push", t_ms)
        elif self._step == "push" and self.push.state == "read":
            self._phase("read", t_ms)
        elif self._step == "read" and self.push.state == "read":
            value = vwc(s["soil"], self.cfg) if waited >= self.cfg["read_ms"] else None
            if value is not None or waited >= self.cfg["read_ms"] + self.cfg["soil_wait_ms"]:
                self.push.set_reading(value)
        elif self._step == "shift":
            result = self._drive(t_ms, s)
            if result:
                self._leg = None
                if result != "arrived":
                    return self._probe_over(self._first)
                self._phase("air", t_ms)
        elif self.push.state in ("done", "jammed"):
            return self._pushed(t_ms)
        return None

    def _pushed(self, t_ms: int) -> dict | None:
        ended = "aborted" if self._aborted else None
        if self.push.result["reason"] == "aborted":  # nothing measured this time
            return self._probe_over(self._first, ended)
        result = dict(self.push.result, x=self._at[0], y=self._at[1])
        if result["status"] == "ok" and not self._clean:
            result.update(status="misread", reason="sensor_invalid")
        hard = result["reason"] == "stalled_hard_soil"
        again = self._may_retry and self._first is None and not self._aborted
        if hard and again and self.push.parked:
            self._first = result
            a = math.radians(self.pose.heading_deg)
            # Aim past the spot by the arrival tolerance, or it would stop short.
            far = self.cfg["retry_shift_m"] + self.cfg["arrive_m"]
            here = (self.pose.x, self.pose.y)
            self._set_leg(t_ms, here, (here[0] + far * math.cos(a), here[1] + far * math.sin(a)))
            self._phase("shift", t_ms)
            return None
        if result["status"] == "ok" and self._first is not None:
            result["reason"] = "retry_shifted"
        return self._probe_over(result, ended)

    def _probe_over(self, result: dict | None, error: str | None = None) -> dict | None:
        self._finish(error if self.push.parked else "probe_jammed")
        if result is None:
            return None
        self._seq += 1
        now = self._last_ms
        return {
            "seq": self._seq,
            "utc": utc_text(now + self._utc_offset),
            "t_mono": round(now / 1000, 2),
            "x": round(result["x"], 3),
            "y": round(result["y"], 3),
            "depth_m": result["depth_m"],
            "vwc": result["vwc"],
            "status": result["status"],
            "reason": result["reason"],
            "stall_current_a": result["stall_current_a"],
            "probe_id": self.cfg["probe_id"],
        }

    # Jobs

    def _begin(self, job: str, cmd_id: str) -> None:
        self._job, self._job_id, self.done, self._leg = job, cmd_id, None, None

    def _set_leg(self, t_ms: int, start: tuple, end: tuple) -> None:
        dx, dy = end[0] - self.pose.x, end[1] - self.pose.y
        slow_ms = 2000 * math.sqrt(dx * dx + dy * dy) / self.cfg["cruise_mps"]
        self._leg = (start, end)
        self._leg_ends = t_ms + int(slow_ms) + TURN_MS
        self._moved_at = [t_ms, t_ms]

    def _finish(self, error: str | None) -> None:
        self.done = {"id": self._job_id, "ok": error is None, "error": error}
        self._job = self._leg = None

    def fail(self, error: str) -> None:
        """Something outside went wrong with the job that just ended, such as a full disk."""
        if self.done:
            self.done = dict(self.done, ok=False, error=error)

    def _phase(self, step: str, t_ms: int) -> None:
        self._step, self._phase_ms = step, t_ms

    def status(self, t_ms: int) -> dict:
        return {
            "state": self._job or "idle",
            "done": self.done,
            "mission": self.mission,
            "x": round(self.pose.x, 3),
            "y": round(self.pose.y, 3),
            "heading_deg": round(self.pose.heading_deg, 1),
            "volts": None if self.volts is None else round(self.volts, 1),
            "parked": self.push.parked,
            "readings": self._seq,
            "t_ms": t_ms,
        }

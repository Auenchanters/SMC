"""One probe cycle: approach, insert, read, retract. No hardware calls, so it runs on a laptop too.

Travel is millimetres downward from the parked position, or None while it cannot be read.
Duty is -1 to 1, positive is down.
"""

BLIND_MS = 100  # longest gap in the depth readings to wait out


class Push:
    def __init__(self, cfg: dict) -> None:
        self.cfg = cfg
        self.state = "idle"  # idle, approach, insert, read, retract, done, jammed
        self.parked = False
        self.result = None
        self._surface = None
        self._depth = 0.0
        self._reset_timers()

    def start(self, t_ms: int) -> None:
        self.result = None
        self._surface = None
        self._depth = 0.0
        self._move("approach")

    def park(self, t_ms: int) -> None:
        """Bring the probe up, for example after a jam or a restart."""
        self._move("retract")

    def abort(self, t_ms: int) -> None:
        if self.state in ("approach", "insert", "read"):
            self._end("dropped", "aborted")

    def set_reading(self, vwc: float | None) -> None:
        """Give the moisture read at full depth (None if the probe did not answer)."""
        good = vwc is not None and self.cfg["vwc_min"] <= vwc <= self.cfg["vwc_max"]
        if good:
            self._end("ok", None, vwc)
        else:
            self._end("misread", "sensor_invalid", vwc)

    def step(
        self, t_ms: int, travel_mm: float | None, foot: bool, top: bool, current_a: float
    ) -> float:
        cfg = self.cfg
        # Both signs must agree: a snapped string reads 0 mm, and a switch can stick closed.
        self.parked = top and travel_mm is not None and travel_mm <= cfg["parked_mm"]
        if self.state not in ("approach", "insert", "retract"):
            return 0
        fault = self._fault(t_ms, travel_mm, current_a)
        if self.state == "retract":
            if top:  # never drive into the end stop, whatever the string says
                self.state = "done" if self.parked else "jammed"
                return 0
            if fault:
                self.state = "jammed"
                return 0
            return cfg["retract_duty"]

        if travel_mm is None:  # blind: stand still, and give up if it lasts
            if self._blind_since is None:
                self._blind_since = t_ms
            if t_ms - self._blind_since < BLIND_MS:
                return 0
            self._end("misread", "sensor_invalid")
            return cfg["retract_duty"]
        self._blind_since = None

        if self.state == "approach" and foot:
            if top:  # pressed before moving: the switch is stuck
                self._end("misread", "sensor_invalid")
                self.state = "done"
                return 0
            self._surface = travel_mm
            self._move("insert")
        if self._surface is not None:
            self._depth = travel_mm - self._surface
        if self.state == "insert" and self._depth >= cfg["depth_mm"]:
            self.state = "read"
            return 0
        if self.state == "approach" and travel_mm > cfg["surface_mm"] + cfg["low_mm"]:
            self._end("dropped", "surface_too_low")
        elif fault == "current" and self.state == "insert":
            self._end("failed_hard_soil", "stalled_hard_soil", None, current_a)
        elif fault:
            self._end("misread", "sensor_invalid")
        if self.state == "retract":
            return cfg["retract_duty"]
        return cfg["insert_duty"] if self.state == "insert" else cfg["approach_duty"]

    def _fault(self, t_ms: int, travel_mm: float | None, current_a: float) -> str | None:
        cfg = self.cfg
        if self._started is None:
            self._started = self._moved_at = t_ms
            self._moved_mm = travel_mm
        if travel_mm is None:  # cannot tell; the current and time limits still apply
            self._moved_at = t_ms
        elif self._moved_mm is None or abs(travel_mm - self._moved_mm) >= 1:
            self._moved_at, self._moved_mm = t_ms, travel_mm
        up = self.state == "retract"
        if current_a < (cfg["retract_current_a"] if up else cfg["push_current_a"]):
            self._over_since = None
        elif self._over_since is None:
            self._over_since = t_ms
        elif t_ms - self._over_since >= cfg["over_current_ms"]:
            return "current"
        if t_ms - self._moved_at >= cfg["no_move_ms"]:
            return "no_move"
        if t_ms - self._started >= cfg["move_timeout_ms"]:
            return "timeout"
        return None

    def _reset_timers(self) -> None:
        self._started = None
        self._moved_at = 0
        self._moved_mm = 0.0
        self._over_since = None
        self._blind_since = None

    def _move(self, state: str) -> None:
        self.state = state
        self._reset_timers()

    def _end(self, status: str, reason, vwc=None, stall_a=None) -> None:
        self.result = {
            "status": status,
            "reason": reason,
            "depth_m": round(self._depth / 1000, 3),
            "vwc": vwc,
            "stall_current_a": stall_a,
        }
        self._move("retract")

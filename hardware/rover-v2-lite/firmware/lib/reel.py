"""Probe travel from the magnet sensor on the string reel."""

from motion import Unwrap


class Reel:
    def __init__(self, mm_per_turn: float) -> None:
        self._mm = mm_per_turn / 4096
        self._turns = Unwrap(4096)
        self._zero = 0
        self._zeroed = False

    def feed(self, raw: int | None, top: bool, going_down: bool) -> float | None:
        """Millimetres below parked, or None if the sensor cannot be read."""
        if raw is None:
            return None
        total = self._turns.feed(raw)
        # Zero once per start-up. Doing it every time the switch closes would let a switch
        # that is stuck closed hide a lowered probe.
        if top and not going_down and not self._zeroed:
            self._zero, self._zeroed = total, True
        return (total - self._zero) * self._mm

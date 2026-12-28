"""The rules that keep the wheels still. Anything unknown counts as unsafe."""

MIN_VOLTS = 34.5


class Link:
    """Is the laptop still there?"""

    def __init__(self, timeout_ms: int) -> None:
        self._timeout = timeout_ms
        self._heard = None

    def heard(self, t_ms: int) -> None:
        self._heard = t_ms

    def ok(self, t_ms: int) -> bool:
        return self._heard is not None and t_ms - self._heard <= self._timeout


def wheels_allowed(
    link_ok: bool, parked: bool, volts: float | None, min_volts: float = MIN_VOLTS
) -> bool:
    return bool(link_ok and parked and volts is not None and volts >= min_volts)


class Commands:
    """Remembers the last commands, so one sent twice runs once and gets the same answer."""

    def __init__(self, keep: int = 100) -> None:
        self._keep = keep
        self._order = []
        self._replies = {}

    def is_new(self, cmd_id: str) -> bool:
        if cmd_id in self._replies:
            return False
        self._replies[cmd_id] = None
        self._order.append(cmd_id)
        if len(self._order) > self._keep:
            del self._replies[self._order.pop(0)]
        return True

    def answer(self, cmd_id: str, reply: dict) -> None:
        self._replies[cmd_id] = reply

    def reply(self, cmd_id: str) -> dict | None:
        return self._replies.get(cmd_id)

    def size(self) -> int:
        return len(self._order)

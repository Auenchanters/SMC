"""Joins the rover's decisions to its log and its messages. rover.py adds the pins and Wi-Fi."""

import json

from brain import Brain
from record import Logbook


class Node:
    def __init__(self, cfg: dict, folder: str) -> None:
        self.brain = Brain(cfg)
        self.book = Logbook(folder)
        self._open = False  # is a mission file open?
        self._missions = 0

    def handle(self, t_ms: int, data: bytes) -> bytes | None:
        """Answer one message from the laptop."""
        try:
            msg = json.loads(data)
        except (ValueError, UnicodeError):
            return None
        if not isinstance(msg, dict):
            return None
        if msg.get("cmd") == "log":
            return self._log_line(msg.get("n"))
        reply = self.brain.receive(t_ms, msg)
        if reply and self.brain.missions != self._missions:
            reply = self._mission_changed(msg, reply)
        return json.dumps(reply).encode() if reply else None

    def _mission_changed(self, msg: dict, reply: dict) -> dict:
        self._missions = self.brain.missions
        try:
            if self._open:
                self._open = False
                reply = dict(reply, log=self.book.close())
            if self.brain.mission is not None:
                self.book.open(self.brain.mission)
                self._open = True
        except OSError:
            self.brain.mission = None
            reply = dict(reply, ok=False, error="log_failed")
        self.brain.commands.answer(msg["id"], reply)  # a repeat must get the checksum too
        return reply

    def _log_line(self, n: object) -> bytes | None:
        if not isinstance(n, int) or n < 0:
            return None
        text = self.book.get(n)
        return None if text is None else json.dumps({"log": n, "line": text}).encode()

    def tick(self, t_ms: int, sensors: dict) -> dict:
        out = self.brain.tick(t_ms, sensors)
        if out["record"]:
            try:
                self.book.append(out["record"])
            except OSError:
                self.brain.fail("log_failed")
        return out

    def status(self, t_ms: int) -> dict:
        return self.brain.status(t_ms)

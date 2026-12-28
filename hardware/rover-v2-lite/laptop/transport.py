"""The link to the low-cost rover, and `LiteTransport`, which lets `agrisim.robot.MissionExecutor`
drive it with the same strategies, geofence and safety checks as the simulated rover."""

import hashlib
import json
import math
import secrets
import socket
import time
from collections.abc import Callable
from typing import Any, Protocol

import numpy as np

from agrisim.config import SimConfig
from agrisim.field import FieldLayout
from agrisim.planning import Waypoint
from agrisim.robot import RobotAck, RobotCommand, SafetyConfig, Telemetry, TransportError
from agrisim.sensor import ProbeReading

ALIVE_MS = 100
RESEND_MS = 300
SETTLE_MS = 6000  # standing still at the start, while the gyro learns its drift
SILENCE_MS = 60_000
LINK_TRIES = 5

Message = dict[str, Any]


class RoverError(TransportError):
    """The rover cannot be used; the message is for the operator."""


class Stopped(Exception):
    """The rover ended the survey for a reason it reported."""


class Link(Protocol):
    def now_ms(self) -> int: ...
    def send(self, msg: Message) -> None: ...
    def poll(self) -> list[Message]: ...


class UdpLink:
    def __init__(self, host: str, port: int) -> None:
        self._to = (host, port)
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.settimeout(0.02)

    def now_ms(self) -> int:
        return time.monotonic_ns() // 1_000_000

    def send(self, msg: Message) -> None:
        try:
            self._sock.sendto(json.dumps(msg).encode(), self._to)
        except OSError:
            time.sleep(0.02)  # Wi-Fi is down; the caller sends again

    def poll(self) -> list[Message]:
        try:
            data, sender = self._sock.recvfrom(4096)
            msg = json.loads(data)
        except (OSError, ValueError):  # nothing yet, Wi-Fi down, or a damaged message
            return []
        return [msg] if sender[0] == self._to[0] and isinstance(msg, dict) else []


class Client:
    """Sends commands until they are answered and keeps the link alive meanwhile."""

    def __init__(self, link: Link, say: Callable[[str], None]) -> None:
        self.link = link
        self.say = say
        self.status: Message = {}
        self.path: list[tuple[float, float, float, float]] = []
        self.mission: str | None = None
        self._session = secrets.token_hex(3)
        self._n = 0
        self._alive_at = self._said_at = -(10**9)
        self._heard_at = self._pumped_at = link.now_ms()
        self._strangers = 0  # status messages in a row that are not from this mission

    def pump(self) -> list[Message]:
        now = self.link.now_ms()
        if now - self._pumped_at > 1000:  # this tool was waiting for the operator, not the rover
            self._heard_at = now
        self._pumped_at = now
        if now - self._alive_at >= ALIVE_MS:
            self._alive_at = now
            self.link.send({"cmd": "alive"})
        got = self.link.poll()
        for msg in got:
            self._heard_at = now
            if "state" in msg:
                self._new_status(msg, now)
        if now - self._heard_at > SILENCE_MS:
            raise RoverError("no answer from the rover for a minute; readings are on its flash")
        return got

    def _new_status(self, msg: Message, now: int) -> None:
        if self.mission and msg["mission"] != self.mission:
            self._strangers += 1  # one alone may be an old message that arrived late
            if self._strangers >= 3:
                raise RoverError("the rover restarted; earlier readings are still on its flash")
            return
        self._strangers = 0
        self.status = msg
        self.path.append((msg["t_ms"] / 1000, msg["x"], msg["y"], msg["heading_deg"]))
        if now - self._said_at >= 1000:
            self._said_at = now
            where = f"x {msg['x']:.2f} y {msg['y']:.2f}"
            self.say(f"{msg['state']:6} {where}  {msg['volts']} V  {msg['readings']} readings")

    def _until(self, msg: Message, wanted: Callable[[Message], bool]) -> Message:
        """Send `msg` again and again until a matching answer arrives."""
        start, sent = self.link.now_ms(), -(10**9)
        while self.link.now_ms() - start < 10_000:
            if self.link.now_ms() - sent >= RESEND_MS:
                sent = self.link.now_ms()
                self.link.send(msg)
            for got in self.pump():
                if wanted(got):
                    return got
        raise RoverError("no answer from the rover: is the laptop on its Wi-Fi?")

    def ask(self, cmd: str, **fields: Any) -> Message:
        self._n += 1
        cmd_id = f"{self._session}-{self._n}"
        msg = {"cmd": cmd, "id": cmd_id, **fields}
        return self._until(msg, lambda got: got.get("ack") == cmd_id)

    def job(self, cmd: str, **fields: Any) -> str | None:
        """Start a job and wait until it ends. Returns its error, or None if it worked."""
        ack = self.ask(cmd, **fields)
        if not ack["ok"]:
            return str(ack["error"])
        idle = 0  # reports in a row of a rover that knows nothing about this job
        while True:
            done = self.status.get("done")
            if done and done["id"] == ack["ack"]:
                error: str | None = done["error"]
                return error
            for msg in self.pump():
                if "state" in msg:
                    idle = idle + 1 if msg["state"] == "idle" else 0
            if idle > 5:
                raise RoverError("the rover restarted; earlier readings are still on its flash")

    def settle(self) -> None:
        """Wait until the rover has stood still long enough and reports itself ready."""
        start = self.link.now_ms()
        while self.link.now_ms() - start < SETTLE_MS or not self.status:
            self.pump()
            if not self.status and self.link.now_ms() - start > 10_000:
                raise RoverError("no answer from the rover: is the laptop on its Wi-Fi?")
        if not self.status["parked"]:
            raise RoverError("the probe is not up; check it, then run again with --park")

    def begin(self, mission: str) -> None:
        self.settle()
        utc_ms = time.time_ns() // 1_000_000
        ack = self.ask("hello", mission=mission, utc_ms=utc_ms)
        if not ack["ok"]:
            raise RoverError(f"the rover refused to start: {ack['error']}")
        self.mission = mission
        self.path.clear()

    def set_pose(self, x: float, y: float, heading_deg: float) -> None:
        ack = self.ask("set_pose", x=x, y=y, heading_deg=heading_deg)
        if not ack["ok"]:
            raise Stopped(ack["error"])

    def drive(self, start: Waypoint, end: Waypoint) -> None:
        for _ in range(LINK_TRIES):
            error = self.job("goto", x0=start.x, y0=start.y, x=end.x, y=end.y)
            if error != "link_lost":
                break
        if error:
            raise Stopped(error)

    def probe(self, retry: bool = True) -> None:
        error = self.job("probe", retry=retry)
        if error:
            raise Stopped(error)

    def reading(self, n: int) -> Message:
        """Reading number `n` (from 0) of the mission, straight from the rover's log."""
        got = self._until({"cmd": "log", "n": n}, lambda msg: msg.get("log") == n)
        record: Message = json.loads(got["line"])
        return record

    def end(self) -> str:
        """Close the mission and copy its log, checked against the rover's checksum."""
        self.mission = None
        ack, begun = self.ask("finish"), self.link.now_ms()
        while ack["error"] == "busy" and self.link.now_ms() - begun < 60_000:
            self.pump()  # a probe that is still going up finishes first
            ack = self.ask("finish")
        info = ack.get("log")
        if not info:
            raise RoverError(f"the rover could not close its log: {ack['error']}")
        for _ in range(2):
            lines = [
                self._until({"cmd": "log", "n": n}, lambda got, n=n: got.get("log") == n)["line"]
                for n in range(info["lines"])
            ]
            text = "".join(lines)
            if hashlib.sha256(text.encode()).hexdigest() == info["sha256"]:
                return text
        raise RoverError("the copied log does not match the rover's; it is still on its flash")


def quiet(text: str) -> None:
    pass


# The rover ends a mission on battery voltage itself, so the runner only stops at empty.
LITE_SAFETY = SafetyConfig(min_battery_soc=0.0)


def charge(volts: float, settings: dict[str, Any]) -> float:
    """Rough battery level, 0 to 1. Lead-acid voltage falls fairly evenly as it empties."""
    low, high = settings["min_volts"], settings["full_volts"]
    return float(max(0.0, min(1.0, (volts - low) / (high - low))))


class LiteTransport:
    """The low-cost rover as a `SurveyTransport`.

    It probes to its own fixed depth (60 mm); the depth in a PROBE command is ignored, and the
    depth reached is in the rover's log. The log is copied when the mission closes: `text`.
    """

    def __init__(
        self,
        link: Link,
        settings: dict[str, Any],
        cfg: SimConfig,
        mission: str,
        start: Waypoint,
        heading_deg: float,
        at_stake: Callable[[Waypoint, float], None] | None = None,
        say: Callable[[str], None] = quiet,
    ) -> None:
        self.layout = FieldLayout.generate(cfg.field, np.random.default_rng(0))
        self.r_pol = np.random.default_rng(0)
        self.client = Client(link, say)
        self.text: str | None = None
        self.stopped_by: str | None = None  # the rover's own reason, if it ended the mission
        self.error: RoverError | None = None
        self._settings = settings
        self._middle = cfg.field.length_x / 2
        self._mission = mission
        self._at = start
        self._heading = heading_deg
        self._at_stake = at_stake
        self._t0_ms = 0
        self._volts = settings["min_volts"]
        self._closed = False

    def connect(self) -> Telemetry:
        self.client.begin(self._mission)
        self._place(self._heading)
        self._t0_ms = self.client.status["t_ms"]
        return self._telemetry()

    def _place(self, heading_deg: float) -> None:
        if self._at_stake:
            self._at_stake(self._at, heading_deg)
        self.client.set_pose(self._at.x, self._at.y, heading_deg)

    def _telemetry(self) -> Telemetry:
        s = self.client.status
        if s["volts"] is not None:
            self._volts = s["volts"]
        return Telemetry(
            t_s=(s["t_ms"] - self._t0_ms) / 1000,
            x_m=s["x"],
            y_m=s["y"],
            theta_rad=math.radians(s["heading_deg"]),
            battery_soc=charge(self._volts, self._settings),
        )

    def send(self, cmd: RobotCommand) -> RobotAck:
        reading, error = None, None
        try:
            if cmd.kind == "MOVE_TO":
                self._move(Waypoint(cmd.x_m, cmd.y_m))
            elif cmd.kind == "PROBE":
                reading, error = self._probe()
            elif cmd.kind == "STOP":
                self.client.ask("abort")
            else:
                error = "this rover has no dock"
        except Stopped as stop:
            error = str(stop)
        except RoverError as err:
            self.error = self.error or err
            raise
        self.stopped_by = self.stopped_by or error
        if error == "battery_low":
            error = "low battery"  # the words MissionExecutor looks for
        return RobotAck(cmd.seq, error is None, self._telemetry(), reading, error or "")

    def _move(self, to: Waypoint) -> None:
        new_lane = abs(to.y - self._at.y) > 1e-6
        self.client.drive(self._at, to)
        self._at = to
        if new_lane and self._at_stake:
            self._place(0.0 if to.x < self._middle else 180.0)  # facing into the lane

    def _probe(self) -> tuple[ProbeReading | None, str | None]:
        before, error = self.client.status["readings"], None
        try:
            self.client.probe()
        except Stopped as stop:
            error = str(stop)
        if self.client.status["readings"] == before:
            return None, error
        r = self.client.reading(self.client.status["readings"] - 1)
        ok = r["status"] == "ok"
        t_s = r["t_mono"] - self._t0_ms / 1000
        value = r["vwc"] if ok else None
        return ProbeReading(r["x"], r["y"], t_s, value, ok, r["probe_id"]), error

    def close(self) -> None:
        """Stop whatever the rover is doing and copy its log. Does nothing the second time."""
        if self._closed:
            return
        self._closed = True
        try:
            self.client.ask("abort")
            self.text = self.client.end()
        except RoverError as err:
            self.error = self.error or err

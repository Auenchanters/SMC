"""Run a survey with the real rover (or `--fake`, a pretend one) and save it as a run folder.

The route comes from the simulator's planner. Readings are saved in the simulator's probes.csv
format. See the README in this folder's parent for how to connect.
"""

import argparse
import csv
import hashlib
import itertools
import json
import math
import secrets
import socket
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from agrisim.config import load
from agrisim.field import FieldLayout
from agrisim.io import new_dir
from agrisim.planning import LanePlanner, Plan, Waypoint

LITE = Path(__file__).resolve().parents[1]
REPO = LITE.parents[1]
sys.path.insert(0, str(LITE / "firmware" / "lib"))

from record import read  # noqa: E402  (shared with the rover, found through the line above)

ALIVE_MS = 100
RESEND_MS = 300
SETTLE_MS = 6000  # standing still at the start, while the gyro learns its drift
SILENCE_MS = 60_000
LINK_TRIES = 5

Message = dict[str, Any]


class RoverError(Exception):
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


def _heading(a: Waypoint, b: Waypoint) -> float:
    return math.degrees(math.atan2(b.y - a.y, b.x - a.x))


def _follow(client: Client, plan: Plan, at_stake: Callable[[Waypoint, float], None] | None) -> None:
    points = plan.waypoints
    for i, here in enumerate(points):
        if i:
            client.drive(points[i - 1], here)
        lane_start = i == 0 or abs(here.y - points[i - 1].y) > 1e-6
        if lane_start and i + 1 < len(points) and (at_stake or i == 0):
            heading = _heading(here, points[i + 1])
            if at_stake:
                at_stake(here, heading)
            client.set_pose(here.x, here.y, heading)
        if here.probe:
            client.probe()


def _quiet(text: str) -> None:
    pass


def _session(
    link: Link, mission: str, root: Path, say: Callable[[str], None], work: Callable[[Client], None]
) -> Path:
    client = Client(link, say)
    client.begin(mission)
    stopped_by = None
    try:
        work(client)
    except Stopped as stop:
        stopped_by = str(stop)
    except KeyboardInterrupt:
        stopped_by = "operator"
        client.ask("abort")
    return _save(client.end(), client.path, mission, stopped_by, root)


def run(
    link: Link,
    plan: Plan,
    mission: str,
    root: Path,
    at_stake: Callable[[Waypoint, float], None] | None = None,
    say: Callable[[str], None] = _quiet,
) -> Path:
    """Drive the plan and probe its stops. Whatever ends it, the readings so far are saved."""
    return _session(link, mission, root, say, lambda c: _follow(c, plan, at_stake))


def run_manual(
    link: Link,
    mission: str,
    root: Path,
    ask: Callable[[str], str] = input,
    say: Callable[[str], None] = _quiet,
) -> Path:
    """A person pushes the rover; the motors stay off."""

    def work(client: Client) -> None:
        client.set_pose(0.0, 0.0, 0.0)
        while ask("Enter to probe here, q to finish: ").strip().lower() != "q":
            client.probe(retry=False)

    return _session(link, mission, root, say, work)


def _save(
    text: str,
    path: list[tuple[float, float, float, float]],
    mission: str,
    stopped_by: str | None,
    root: Path,
) -> Path:
    out = new_dir(root, f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}_rover")
    name = f"rover_{mission}.jsonl"
    (out / name).write_bytes(text.encode())
    checksum = hashlib.sha256(text.encode()).hexdigest()
    (out / f"{name}.sha256").write_text(checksum, encoding="utf-8")
    records = read(text)
    with (out / "probes.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["t_s", "x_m", "y_m", "value_vwc", "valid", "sensor_id"])
        for r in records:
            ok = r["status"] == "ok"
            value = r["vwc"] if ok else ""
            w.writerow([r["t_mono"], r["x"], r["y"], value, ok, r["probe_id"]])
    with (out / "path.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["t_s", "x_m", "y_m", "theta_rad"])
        w.writerows((t, x, y, round(math.radians(h), 4)) for t, x, y, h in path)
    reasons = [r["reason"] for r in records if r["status"] != "ok"]
    length = sum(math.dist(a[1:3], b[1:3]) for a, b in itertools.pairwise(path))
    summary = {
        "mission": mission,
        "finished": stopped_by is None,
        "stopped_by": stopped_by,
        "probes": len(records),
        "valid_probes": len(records) - len(reasons),
        "failures": {reason: reasons.count(reason) for reason in sorted(set(reasons))},
        "path_length_m": round(length, 1),
        "mission_time_s": round(path[-1][0] - path[0][0]) if path else 0,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return out


def _wait_at_stake(point: Waypoint, heading_deg: float) -> None:
    where = f"x {point.x:.1f}, y {point.y:.1f}"
    input(f"Put the rover on the stake at {where}, facing {heading_deg:.0f} deg, then press Enter ")


def _fake_link() -> Link:
    import yaml
    from fake_rover import FakeLink, FakeRover

    flash = REPO / "runs" / "fake_rover_flash"
    flash.mkdir(parents=True, exist_ok=True)
    settings = yaml.safe_load((REPO / "configs" / "rover_v2_lite.yaml").read_text(encoding="utf-8"))
    return FakeLink(FakeRover(settings, flash))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    default = REPO / "configs" / "scenarios" / "rover_v2.yaml"
    ap.add_argument("--config", type=Path, default=default, help="field layout and probe budget")
    ap.add_argument("--budget", type=int, help="number of probes (default: from the config)")
    ap.add_argument("--out", type=Path, default=REPO / "runs")
    ap.add_argument("--host", default="192.168.4.1")
    ap.add_argument("--port", type=int, default=4210)
    ap.add_argument("--manual", action="store_true", help="push by hand, Enter to probe")
    ap.add_argument("--park", action="store_true", help="only bring the probe up")
    ap.add_argument("--fake", action="store_true", help="pretend rover, no hardware")
    args = ap.parse_args()

    link = _fake_link() if args.fake else UdpLink(args.host, args.port)
    mission = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    try:
        if args.park:
            error = Client(link, print).job("park")
            print(error or "the probe is up")
            return 1 if error else 0
        if args.manual:
            out = run_manual(link, mission, args.out, say=print)
        else:
            cfg = load(args.config)
            layout = FieldLayout.generate(cfg.field, np.random.default_rng(0))
            plan = LanePlanner.plan_full_coverage(layout, cfg, args.budget)
            print(f"{len(plan.stops)} probes, {plan.length:.0f} m. Keep a hand near the kill cord.")
            stake = None if args.fake else _wait_at_stake
            out = run(link, plan, mission, args.out, at_stake=stake, say=print)
    except RoverError as err:
        print(f"Stopped: {err}")
        return 1
    print((out / "summary.json").read_text(encoding="utf-8"))
    print(f"saved in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

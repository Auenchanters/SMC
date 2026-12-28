"""Run a survey with the real rover (or `--fake`, a pretend one) and save it as a run folder.

The mission runs through `agrisim.robot.MissionExecutor`, like a simulated one. Readings are saved
in the simulator's probes.csv format. See the README in this folder's parent for how to connect.
"""

import argparse
import csv
import hashlib
import itertools
import json
import math
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from agrisim.config import SimConfig, load
from agrisim.field import FieldLayout
from agrisim.io import new_dir
from agrisim.planning import LanePlanner, Plan, Waypoint
from agrisim.policies import FIXED, make_policy
from agrisim.robot import MissionExecutor

LITE = Path(__file__).resolve().parents[1]
REPO = LITE.parents[1]
sys.path.insert(0, str(LITE / "firmware" / "lib"))

from record import read  # noqa: E402  (shared with the rover, found through the line above)
from transport import (  # noqa: E402
    LITE_SAFETY,
    Client,
    Link,
    LiteTransport,
    RoverError,
    Stopped,
    UdpLink,
    quiet,
)


def rover_settings() -> dict[str, Any]:
    text = (LITE / "settings.yaml").read_text(encoding="utf-8")
    settings: dict[str, Any] = yaml.safe_load(text)
    return settings


def run(
    link: Link,
    cfg: SimConfig,
    mission: str,
    root: Path,
    *,
    plan: Plan | None = None,
    policy: str = FIXED,
    budget: int | None = None,
    at_stake: Callable[[Waypoint, float], None] | None = None,
    say: Callable[[str], None] = quiet,
) -> Path:
    """Survey the field. Whatever ends it, the readings so far are saved."""
    layout = FieldLayout.generate(cfg.field, np.random.default_rng(0))
    if plan is None and policy == FIXED:
        plan = LanePlanner.plan_full_coverage(layout, cfg, budget)
    start, heading = Waypoint(cfg.field.headland / 2, float(layout.lane_y[0])), 0.0
    if plan:
        start, after = plan.waypoints[:2]
        heading = math.degrees(math.atan2(after.y - start.y, after.x - start.x))
    rover = LiteTransport(link, rover_settings(), cfg, mission, start, heading, at_stake, say)
    try:
        runner = MissionExecutor(cfg, rover, safety=LITE_SAFETY)
        outcome = runner.drive(policy, budget=budget, plan=plan)
        done = outcome.status == "COMPLETED"
        stopped_by = None if done else rover.stopped_by or outcome.reason
    except KeyboardInterrupt:
        rover.close()
        stopped_by = "operator"
    if rover.text is None:
        raise rover.error or RoverError("the rover's log could not be copied")
    return _save(rover.text, rover.client.path, mission, stopped_by, root)


def run_manual(
    link: Link,
    mission: str,
    root: Path,
    ask: Callable[[str], str] = input,
    say: Callable[[str], None] = quiet,
) -> Path:
    """A person pushes the rover; the motors stay off."""
    client = Client(link, say)
    client.begin(mission)
    stopped_by = None
    try:
        client.set_pose(0.0, 0.0, 0.0)
        while ask("Enter to probe here, q to finish: ").strip().lower() != "q":
            client.probe(retry=False)
    except Stopped as stop:
        stopped_by = str(stop)
    except KeyboardInterrupt:
        stopped_by = "operator"
        client.ask("abort")
    return _save(client.end(), client.path, mission, stopped_by, root)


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
    from fake_rover import FakeLink, FakeRover

    flash = REPO / "runs" / "fake_rover_flash"
    flash.mkdir(parents=True, exist_ok=True)
    return FakeLink(FakeRover(rover_settings(), flash))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    default = REPO / "configs" / "scenarios" / "rover_v2.yaml"
    ap.add_argument("--config", type=Path, default=default, help="field layout and probe budget")
    ap.add_argument("--budget", type=int, help="number of probes (default: from the config)")
    ap.add_argument("--policy", default=FIXED, help="probing strategy, as in `agrisim run`")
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
            if args.policy != FIXED:
                try:  # a misspelt name should fail before the rover is involved
                    make_policy(args.policy, cfg, np.random.default_rng(0))
                except ValueError as err:
                    ap.error(str(err))
            print(f"{args.policy} survey. Keep a hand near the kill cord.")
            stake = None if args.fake else _wait_at_stake
            out = run(
                link,
                cfg,
                mission,
                args.out,
                policy=args.policy,
                budget=args.budget,
                at_stake=stake,
                say=print,
            )
    except RoverError as err:
        print(f"Stopped: {err}")
        return 1
    print((out / "summary.json").read_text(encoding="utf-8"))
    print(f"saved in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Rover hardware transport, framed protocol, safety guard, and mission executor (Phase 2).

Provides one clean execution seam (`RoverTransport` + `SafetyGuard` + `MissionExecutor`) so
hardware-in-the-loop serial/radio links and the offline deterministic `MockTransport` run the
exact same mission planner, safety checks, and run-folder/3D-replay writers.
"""

import io
import json
import math
import zlib
from dataclasses import dataclass
from typing import Any, Literal, Protocol, TextIO

import numpy as np

from agrisim.config import SimConfig
from agrisim.control import PurePursuit, drive_segment
from agrisim.field import FieldLayout, ProbeSite
from agrisim.mapping import GridSpec
from agrisim.metrics import map_metrics, run_metrics, truth_on_grid
from agrisim.planning import LaneGraph, LanePlanner, Plan, Waypoint
from agrisim.policies import FIXED, Context, make_policy
from agrisim.rover import RoverState
from agrisim.safety import PlantContact, path_contacts
from agrisim.sensor import MoistureProbe, ProbeReading
from agrisim.sim import RunResult, Truth, map_now, world_rngs
from agrisim.soil import SoilTruth
from agrisim.weather import SoilDynamics

CommandKind = Literal["MOVE_TO", "PROBE", "STOP", "DOCK"]


@dataclass(frozen=True)
class RobotCommand:
    seq: int
    kind: CommandKind
    x_m: float = 0.0
    y_m: float = 0.0
    depth_m: float = 0.10


@dataclass(frozen=True)
class Telemetry:
    t_s: float
    x_m: float
    y_m: float
    theta_rad: float
    battery_soc: float
    estop_active: bool = False
    obstacle_contacts: int = 0


@dataclass(frozen=True)
class RobotAck:
    seq: int
    ok: bool
    telemetry: Telemetry
    reading: ProbeReading | None = None
    error: str = ""


class TransportError(RuntimeError):
    """Raised on link loss, checksum mismatch, timeout, or sequence desync."""


def _crc32_hex(payload_bytes: bytes) -> str:
    return f"{zlib.crc32(payload_bytes) & 0xFFFFFFFF:08x}"


def encode_frame(body: dict[str, Any]) -> str:
    """Serialize a protocol body as one CRC32-protected JSONL frame."""
    canonical = json.dumps(body, separators=(",", ":"), sort_keys=True, allow_nan=False)
    crc = _crc32_hex(canonical.encode("utf-8"))
    return json.dumps({"body": body, "crc32": crc}, separators=(",", ":"), allow_nan=False) + "\n"


def decode_frame(line: str) -> dict[str, Any]:
    """Decode and verify a CRC32-protected JSONL frame."""
    text = line.strip()
    if not text:
        raise TransportError("empty frame (possible link drop / EOF)")
    try:
        envelope = json.loads(text)
    except json.JSONDecodeError as exc:
        raise TransportError(f"malformed JSON frame: {exc}") from None
    if not isinstance(envelope, dict) or "body" not in envelope or "crc32" not in envelope:
        raise TransportError("missing 'body' or 'crc32' in frame")
    body = envelope["body"]
    if not isinstance(body, dict):
        raise TransportError("frame 'body' must be a JSON object")
    canonical = json.dumps(body, separators=(",", ":"), sort_keys=True, allow_nan=False)
    want = _crc32_hex(canonical.encode("utf-8"))
    got = str(envelope["crc32"]).lower()
    if got != want:
        raise TransportError(f"CRC32 mismatch: expected {want}, got {got}")
    return body


@dataclass(frozen=True)
class SafetyConfig:
    min_battery_soc: float = 0.30  # Rover V3 return-to-dock SoC (usableShare = 0.70)
    max_plant_contacts: int = 0
    geofence_margin_m: float = 0.02
    max_consecutive_link_errors: int = 1


class SafetyGuard:
    """Enforces geofence, E-stop, plant-contact, low-battery, and link-loss interlocks."""

    def __init__(self, cfg: SimConfig, safety: SafetyConfig | None = None) -> None:
        self.cfg = cfg
        self.safety = safety or SafetyConfig()

    def check_command(self, cmd: RobotCommand) -> str | None:
        if cmd.kind in ("MOVE_TO", "PROBE"):
            m = self.safety.geofence_margin_m
            f = self.cfg.field
            if not (-m <= cmd.x_m <= f.length_x + m and -m <= cmd.y_m <= f.width_y + m):
                return (
                    f"geofence violation: target ({cmd.x_m:.2f}, {cmd.y_m:.2f}) "
                    f"outside [0..{f.length_x}, 0..{f.width_y}]"
                )
        return None

    def check_telemetry(self, tel: Telemetry) -> str | None:
        if (
            not all(math.isfinite(v) for v in (tel.t_s, tel.x_m, tel.y_m, tel.theta_rad))
            or tel.t_s < 0
            or not 0 <= tel.battery_soc <= 1
            or tel.obstacle_contacts < 0
        ):
            return "invalid rover telemetry"
        if tel.estop_active:
            return "E-STOP active on rover"
        if tel.obstacle_contacts > self.safety.max_plant_contacts:
            return f"plant/obstacle contact detected ({tel.obstacle_contacts})"
        if tel.battery_soc <= self.safety.min_battery_soc:
            return (
                f"low battery ({tel.battery_soc * 100:.1f}% <= "
                f"{self.safety.min_battery_soc * 100:.0f}% return-to-dock limit)"
            )
        return None


class RoverTransport(Protocol):
    def connect(self) -> Telemetry: ...

    def send(self, cmd: RobotCommand) -> RobotAck: ...

    def close(self) -> None: ...


class SurveyTransport(RoverTransport, Protocol):
    """What `MissionExecutor.drive` needs: a rover, the field it is in, and random draws."""

    layout: FieldLayout
    r_pol: np.random.Generator


class StreamTransport:
    """Framed CRC32 JSONL transport over any bidirectional text stream (serial/TCP/pipe)."""

    def __init__(self, tx: TextIO, rx: TextIO, *, max_retries: int = 1) -> None:
        self._tx = tx
        self._rx = rx
        self._max_retries = max(0, max_retries)

    def connect(self) -> Telemetry:
        ack = self.send(RobotCommand(seq=0, kind="STOP"))
        if not ack.ok:
            raise TransportError(ack.error or "initial STOP rejected")
        return ack.telemetry

    def send(self, cmd: RobotCommand) -> RobotAck:
        frame = encode_frame(
            {
                "seq": cmd.seq,
                "kind": cmd.kind,
                "x_m": round(cmd.x_m, 4),
                "y_m": round(cmd.y_m, 4),
                "depth_m": round(cmd.depth_m, 4),
            }
        )
        last_err: Exception | None = None
        for _ in range(self._max_retries + 1):
            try:
                self._tx.write(frame)
                self._tx.flush()
                line = self._rx.readline()
                body = decode_frame(line)
                if type(body.get("seq")) is not int or body["seq"] != cmd.seq:
                    raise TransportError(f"ack seq mismatch: want {cmd.seq}, got {body.get('seq')}")
                t_raw = body["telemetry"]
                if not isinstance(t_raw, dict) or not isinstance(body.get("ok"), bool):
                    raise TransportError("invalid acknowledgement")
                if not isinstance(t_raw.get("estop_active", False), bool):
                    raise TransportError("invalid E-stop flag")
                if type(t_raw.get("obstacle_contacts", 0)) is not int:
                    raise TransportError("invalid contact count")
                tel = Telemetry(
                    t_s=float(t_raw["t_s"]),
                    x_m=float(t_raw["x_m"]),
                    y_m=float(t_raw["y_m"]),
                    theta_rad=float(t_raw["theta_rad"]),
                    battery_soc=float(t_raw["battery_soc"]),
                    estop_active=bool(t_raw.get("estop_active", False)),
                    obstacle_contacts=int(t_raw.get("obstacle_contacts", 0)),
                )
                r_raw = body.get("reading")
                reading: ProbeReading | None = None
                if isinstance(r_raw, dict):
                    if not isinstance(r_raw.get("valid"), bool):
                        raise TransportError("invalid probe validity flag")
                    reading = ProbeReading(
                        x=float(r_raw["x"]),
                        y=float(r_raw["y"]),
                        t=float(r_raw["t"]),
                        value=None if r_raw.get("value") is None else float(r_raw["value"]),
                        valid=bool(r_raw["valid"]),
                        sensor_id=str(r_raw.get("sensor_id", "rover_probe")),
                    )
                return RobotAck(
                    seq=cmd.seq,
                    ok=body["ok"],
                    telemetry=tel,
                    reading=reading,
                    error=str(body.get("error", "")),
                )
            except (TransportError, KeyError, TypeError, ValueError, OverflowError, OSError) as exc:
                last_err = exc
        raise TransportError(f"command seq={cmd.seq} ({cmd.kind}) failed: {last_err}")

    def close(self) -> None:
        pass


class MockTransport:
    """Deterministic simulator-backed transport matching Rover V3 kinematics & battery drain."""

    def __init__(
        self,
        cfg: SimConfig,
        seed: int = 7,
        *,
        initial_soc: float = 0.95,
        battery_wh: float = 460.8,
        drop_link_at_seq: int | None = None,
        force_estop_at_seq: int | None = None,
    ) -> None:
        self.cfg = cfg
        self.seed = seed
        self._initial_soc = initial_soc
        self._battery_wh = max(battery_wh, 1.0)
        self._drop_seq = drop_link_at_seq
        self._estop_seq = force_estop_at_seq
        r_lay, r_soil, r_probe, r_pol, r_w, r_pos = world_rngs(seed)
        self.layout = FieldLayout.generate(cfg.field, r_lay)
        self.soil_start = SoilTruth.generate(cfg.soil, self.layout, r_soil)
        self.dynamics = (
            SoilDynamics(self.soil_start, cfg.weather, cfg.soil.vwc_clip, r_w, self.layout)
            if cfg.weather
            else None
        )
        self.truth = Truth(self.soil_start, self.dynamics)
        self.probe = MoistureProbe(cfg.probe)
        self._r_probe = r_probe
        self.r_pol = r_pol
        self._r_pos = r_pos
        self._follower = PurePursuit(cfg.rover)
        self._state = RoverState(cfg.field.headland / 2, float(self.layout.lane_y[0]), 0.0)
        self._t = 0.0
        self._soc = initial_soc
        self._estop = False
        self.poses: list[tuple[float, float, float]] = [
            (self._state.x, self._state.y, self._state.theta)
        ]
        self.times: list[float] = [0.0]
        self.contacts: list[PlantContact] = []
        self.stopped = False

    def _tel(self) -> Telemetry:
        return Telemetry(
            t_s=round(self._t, 3),
            x_m=round(self._state.x, 4),
            y_m=round(self._state.y, 4),
            theta_rad=round(self._state.theta, 4),
            battery_soc=round(max(self._soc, 0.0), 4),
            estop_active=self._estop,
            obstacle_contacts=len(self.contacts),
        )

    def connect(self) -> Telemetry:
        self.stopped = False
        return self._tel()

    def send(self, cmd: RobotCommand) -> RobotAck:
        if self._drop_seq is not None and cmd.seq >= self._drop_seq:
            raise TransportError(f"simulated link loss at seq={cmd.seq}")
        if self._estop_seq is not None and cmd.seq >= self._estop_seq:
            self._estop = True
            self.stopped = True
            return RobotAck(seq=cmd.seq, ok=False, telemetry=self._tel(), error="E-STOP engaged")
        if cmd.kind in ("STOP", "DOCK"):
            self.stopped = True
            return RobotAck(seq=cmd.seq, ok=True, telemetry=self._tel())
        if cmd.kind == "MOVE_TO":
            seg = drive_segment(
                self._state,
                (self._state.x, self._state.y),
                (cmd.x_m, cmd.y_m),
                self._follower,
                self.cfg.dt,
            )
            if seg:
                step0 = len(self.poses)
                new_poses = np.array([(s.x, s.y, s.theta) for s in seg], dtype=np.float64)
                found = path_contacts(new_poses, self.cfg.rover, self.layout)
                for c in found:
                    self.contacts.append(
                        PlantContact(
                            step=step0 + c.step,
                            plant=c.plant,
                            x=c.x,
                            y=c.y,
                            depth=c.depth,
                        )
                    )
                prev_xy = np.array([self._state.x, self._state.y], dtype=np.float64)
                dist = float(np.linalg.norm(new_poses[0, :2] - prev_xy))
                if len(new_poses) > 1:
                    dist += float(np.linalg.norm(np.diff(new_poses[:, :2], axis=0), axis=1).sum())
                self._state = seg[-1]
                for idx, s in enumerate(seg, start=1):
                    self.poses.append((s.x, s.y, s.theta))
                    self.times.append(self._t + idx * self.cfg.dt)
                dt_seg = len(seg) * self.cfg.dt
                self._t += dt_seg
                # Realistic Rover V3 drive + electronics draw (~55 W avg while driving).
                self._soc -= (55.0 * dt_seg / 3600.0) / self._battery_wh
            return RobotAck(seq=cmd.seq, ok=True, telemetry=self._tel())
        if cmd.kind == "PROBE":
            self._t += self.cfg.probe.insertion_time_s
            self.poses.append((self._state.x, self._state.y, self._state.theta))
            self.times.append(self._t)
            # Probe actuator + air-compressor + electronics (~35 W avg during cycle).
            self._soc -= (35.0 * self.cfg.probe.insertion_time_s / 3600.0) / self._battery_wh
            rx = self._state.x
            if self.cfg.rover.along_row_error_std > 0:
                rx = float(
                    np.clip(
                        rx + self._r_pos.normal(0.0, self.cfg.rover.along_row_error_std),
                        0.0,
                        self.cfg.field.length_x,
                    )
                )
            reading = self.probe.read(
                self.truth(self._t), rx, self._state.y, self._t, self._r_probe
            )
            return RobotAck(seq=cmd.seq, ok=True, telemetry=self._tel(), reading=reading)
        raise TransportError(f"unsupported command kind: {cmd.kind!r}")

    def close(self) -> None:
        self.stopped = True


MissionStatus = Literal["COMPLETED", "ABORTED_SAFETY", "ABORTED_LINK_LOSS", "RETURNED_LOW_BATTERY"]


@dataclass(frozen=True)
class SurveyOutcome:
    """How a mission went, for any rover. A real field has no known truth to score against."""

    status: MissionStatus
    reason: str
    telemetry: Telemetry
    readings: tuple[ProbeReading, ...]


@dataclass(frozen=True)
class RobotMissionReport:
    status: MissionStatus
    reason: str
    commands_sent: int
    final_telemetry: Telemetry
    result: RunResult


class MissionExecutor:
    """Executes an `agrisim` probing strategy over any `RoverTransport` with `SafetyGuard`."""

    def __init__(
        self,
        cfg: SimConfig,
        transport: SurveyTransport,
        *,
        safety: SafetyConfig | None = None,
    ) -> None:
        self.cfg = cfg
        self.transport = transport
        self.guard = SafetyGuard(cfg, safety)
        self._seq = 0

    def _next_seq(self) -> int:
        self._seq += 1
        return self._seq

    def drive(
        self,
        policy: str = "planned_survey",
        *,
        budget: int | None = None,
        deadline: float = math.inf,
        plan: Plan | None = None,
    ) -> SurveyOutcome:
        """Carry out a survey on any rover, following `plan` if given, else choosing by `policy`."""
        try:
            tel = self.transport.connect()
            return self._drive_connected(tel, policy, budget, deadline, plan)
        finally:
            self.transport.close()

    def _drive_connected(
        self, tel: Telemetry, policy: str, budget: int | None, deadline: float, plan: Plan | None
    ) -> SurveyOutcome:
        n_budget = self.cfg.survey.probe_budget if budget is None else budget
        layout = self.transport.layout
        graph = LaneGraph.from_layout(layout)
        readings: list[ProbeReading] = []
        probed: list[tuple[float, float]] = []
        status: MissionStatus = "COMPLETED"
        reason = "all planned probes completed"

        def permitted(current: Telemetry, ok: bool = True, error: str = "") -> bool:
            nonlocal tel, status, reason
            tel = current
            err = self.guard.check_telemetry(tel)
            if not err and ok:
                return True
            reason = err or error or "command rejected"
            status = "RETURNED_LOW_BATTERY" if "low battery" in reason else "ABORTED_SAFETY"
            return False

        def send(cmd: RobotCommand) -> RobotAck:
            ack = self.transport.send(cmd)
            if ack.seq != cmd.seq:
                raise TransportError(f"{cmd.kind} acknowledgement sequence mismatch")
            return ack

        def execute_waypoints(wps: list[Waypoint]) -> bool:
            nonlocal status, reason
            for wp in wps:
                move_cmd = RobotCommand(seq=self._next_seq(), kind="MOVE_TO", x_m=wp.x, y_m=wp.y)
                err = self.guard.check_command(move_cmd)
                if err:
                    status, reason = "ABORTED_SAFETY", err
                    return False
                move = send(move_cmd)
                if not permitted(move.telemetry, move.ok, move.error):
                    return False
                if wp.probe:
                    cmd = RobotCommand(seq=self._next_seq(), kind="PROBE", x_m=wp.x, y_m=wp.y)
                    ack = send(cmd)
                    if not permitted(ack.telemetry, ack.ok, ack.error):
                        return False
                    reading = ack.reading
                    if (
                        reading is None
                        or not all(math.isfinite(v) for v in (reading.x, reading.y, reading.t))
                        or (
                            reading.valid and (reading.value is None or not 0 <= reading.value <= 1)
                        )
                    ):
                        status, reason = "ABORTED_SAFETY", "missing or invalid probe data"
                        return False
                    readings.append(reading)
                    probed.append((wp.x, wp.y))
            return True

        def survey() -> None:
            nonlocal plan
            if not permitted(tel):
                return
            if plan is None and policy in (FIXED, "full_coverage"):
                plan = LanePlanner.plan_full_coverage(layout, self.cfg, budget=n_budget)
            if plan is not None:
                execute_waypoints(list(plan.waypoints))
            else:
                pol = make_policy(policy, self.cfg, self.transport.r_pol)
                spacing = self.cfg.survey.candidate_spacing
                sites = tuple(layout.candidate_probe_sites(spacing))
                site_xy = np.array([(s.x, s.y) for s in sites], dtype=np.float64).reshape(-1, 2)
                here = ProbeSite(self.cfg.field.headland / 2, float(layout.lane_y[0]), 0)
                for _ in range(n_budget):
                    if not sites:
                        break
                    visited = np.zeros(len(sites), dtype=bool)
                    for px, py in probed:
                        d = np.hypot(site_xy[:, 0] - px, site_xy[:, 1] - py)
                        if d.min() < spacing / 2:
                            visited[int(d.argmin())] = True
                    if visited.all():
                        break
                    ctx = Context(
                        here,
                        sites,
                        site_xy,
                        visited,
                        tuple(readings),
                        graph,
                        n_budget,
                        tel.t_s,
                        deadline,
                    )
                    target = sites[pol.choose(ctx)]
                    wps, _ = graph.shortest_path(here, target)
                    leg = [*wps[:-1], Waypoint(wps[-1].x, wps[-1].y, probe=True)]
                    if not execute_waypoints(leg):
                        break
                    here = target

        try:
            survey()
        except TransportError as exc:
            status, reason = "ABORTED_LINK_LOSS", str(exc)
        finally:
            # A STOP request is not proof of a halt. Preserve any earlier abort reason.
            try:
                stop = send(RobotCommand(seq=self._next_seq(), kind="STOP"))
                if status == "COMPLETED":
                    permitted(stop.telemetry, stop.ok, stop.error)
                elif not stop.ok:
                    reason += f" (STOP rejected: {stop.error})"
            except TransportError as exc:
                if status == "COMPLETED":
                    status, reason = "ABORTED_LINK_LOSS", f"STOP unconfirmed: {exc}"
                else:
                    reason += f" (STOP unconfirmed: {exc})"
        return SurveyOutcome(status, reason, tel, tuple(readings))

    def run(
        self,
        policy: str = "planned_survey",
        *,
        budget: int | None = None,
        deadline: float = math.inf,
    ) -> RobotMissionReport:
        """`drive` on the simulated rover, then score the map against the simulated field."""
        sim = self.transport
        if not isinstance(sim, MockTransport):
            raise TypeError("run() scores against the simulated field; use drive() on a real rover")
        outcome = self.drive(policy, budget=budget, deadline=deadline)
        readings = outcome.readings
        layout = sim.layout
        grid = GridSpec.for_field(self.cfg.field, self.cfg.mapping.output_resolution)
        t_end = sim.times[-1] if sim.times else 0.0
        mean, var = map_now(self.cfg, grid, list(readings), t_end)
        truth_g = truth_on_grid(sim.truth(t_end), grid)
        poses_arr = np.array(sim.poses, dtype=np.float64)
        times_arr = np.array(sim.times, dtype=np.float64)
        m_met = map_metrics(truth_g, mean, var, self.cfg.mapping.dry_threshold)
        r_met = run_metrics(
            probes_used=len(readings),
            valid_probes=sum(1 for r in readings if r.valid),
            poses=poses_arr,
            mission_time_s=float(t_end),
            layout=layout,
            plant_contacts=len(sim.contacts),
        )
        result = RunResult(
            cfg=self.cfg,
            seed=sim.seed,
            policy=f"robot:{policy}",
            layout=layout,
            grid=grid,
            truth_grid=truth_g,
            mean=mean,
            var=var,
            readings=readings,
            poses=poses_arr,
            times=times_arr,
            contacts=tuple(sim.contacts),
            map_metrics=m_met,
            run_metrics=r_met,
            corr_length=sim.soil_start.corr_length,
            anomalies=sim.soil_start.anomalies,
            truth_at=sim.truth,
        )
        return RobotMissionReport(
            status=outcome.status,
            reason=outcome.reason,
            commands_sent=self._seq,
            final_telemetry=outcome.telemetry,
            result=result,
        )


def make_loopback_ack_stream(responses: list[dict[str, Any]]) -> io.StringIO:
    """Test helper: build a CRC32-framed rx stream from raw response dicts."""
    return io.StringIO("".join(encode_frame(r) for r in responses))

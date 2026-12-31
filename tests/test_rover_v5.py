"""V5 replay assets, preflight interlocks and acknowledgement failures."""

import io
from dataclasses import replace
from pathlib import Path

import pytest

from agrisim.config import load
from agrisim.robot import (
    MissionExecutor,
    MockTransport,
    RobotAck,
    RobotCommand,
    StreamTransport,
    Telemetry,
    TransportError,
    make_loopback_ack_stream,
)

ROOT = Path(__file__).resolve().parents[1]
PRESET = ROOT / "configs/scenarios/rover_v5.yaml"


def test_v5_replay_matches_hardware_and_preserves_v3() -> None:
    hardware = ROOT / "hardware/rover-v5"
    viewer = ROOT / "src/agrisim/viewer3d"
    for asset, original in [("glb", "blender/agrirover_v5.glb"), ("mjs", "model/model.mjs")]:
        assert (viewer / f"rover-v5.{asset}").read_bytes() == (hardware / original).read_bytes()
    assert "visual_model" not in load(PRESET.with_name("rover_v3.yaml")).rover.model_dump()
    assert load(PRESET).rover.model_dump()["visual_model"] == "v5"


@pytest.mark.parametrize(
    "fault",
    [
        {"battery_soc": 0.3},
        {"battery_soc": float("nan")},
        {"battery_soc": 1.1},
        {"x_m": float("inf")},
        {"t_s": -1},
        {"obstacle_contacts": 1},
        {"estop_active": True},
    ],
)
def test_no_motion_on_unsafe_initial_telemetry(fault: dict) -> None:
    calls = []

    class Unsafe(MockTransport):
        def connect(self) -> Telemetry:
            return replace(super().connect(), **fault)

        def send(self, cmd: RobotCommand) -> RobotAck:
            calls.append(cmd.kind)
            return super().send(cmd)

    cfg = load(PRESET)
    report = MissionExecutor(cfg, Unsafe(cfg)).drive(budget=2)
    assert calls == ["STOP"]
    assert report.status == (
        "RETURNED_LOW_BATTERY" if fault.get("battery_soc") == 0.3 else "ABORTED_SAFETY"
    )
    assert not report.readings


@pytest.mark.parametrize("fault", ["probe", "lost", "stop", "estop", "missing", "stale"])
def test_failed_measurement_or_stop_is_not_success(fault: str) -> None:
    class Fault(MockTransport):
        def send(self, cmd: RobotCommand) -> RobotAck:
            ack = super().send(cmd)
            if cmd.kind == "PROBE" and fault == "probe":
                return replace(ack, ok=False)
            if cmd.kind == "PROBE" and fault == "missing":
                return replace(ack, reading=None)
            if cmd.kind == "MOVE_TO" and fault == "stale":
                return replace(ack, seq=cmd.seq - 1)
            if cmd.kind == "STOP":
                if fault == "lost":
                    raise TransportError("no reply")
                if fault == "stop":
                    return replace(ack, ok=False)
                if fault == "estop":
                    return replace(ack, telemetry=replace(ack.telemetry, estop_active=True))
            return ack

    cfg = load(PRESET)
    transport = Fault(cfg)
    outcome = MissionExecutor(cfg, transport).drive(budget=1)
    assert transport.stopped
    assert outcome.status == (
        "ABORTED_LINK_LOSS" if fault in ("lost", "stale") else "ABORTED_SAFETY"
    )
    assert len(outcome.readings) == (0 if fault in ("probe", "missing", "stale") else 1)


@pytest.mark.parametrize("flags", [{"ok": False}, {"ok": "false"}, {}, {"ok": True, "seq": 0.9}])
def test_refuse_unconfirmed_initial_stop(flags: dict) -> None:
    tel = dict(t_s=0, x_m=1, y_m=1, theta_rad=0, battery_soc=1)
    rx = make_loopback_ack_stream([{"seq": 0, "telemetry": tel, **flags}])
    with pytest.raises(TransportError):
        StreamTransport(io.StringIO(), rx, max_retries=0).connect()

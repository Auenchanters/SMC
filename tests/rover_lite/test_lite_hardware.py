"""rover.py and hw.py on stand-in hardware: right wires, and everything off when it matters."""

import itertools
import json
import socket

import fake_machine as fm
import hover
import pytest
import soil
from reel import Reel
from test_lite_messages import feedback


@pytest.fixture
def rover(cfg, tmp_path, monkeypatch):
    fm.install(monkeypatch)
    import hw
    import rover as program

    fm.Pin.level[hw.TOP] = 0  # switch closed: probe parked
    r = program.Rover(cfg, str(tmp_path))
    r.pins = hw
    return r


def ready(r):
    run(r, 2000)
    say(r, "hello", mission="m", utc_ms=0)
    say(r, "set_pose", x=0, y=0, heading_deg=0)


def run(r, ms, boards=(1, 2)):
    for _ in range(ms // 20):
        r.t = getattr(r, "t", 1000) + 20
        for n in boards:
            if fm.UART.made[n].setup["baudrate"] == 115200:
                fm.UART.made[n].inbox += feedback(volts=3800)
        r.step(r.t)


def say(r, cmd, **kw):
    say.n = getattr(say, "n", 0) + 1
    msg = json.dumps({"cmd": cmd, "id": f"h-{say.n}", **kw}).encode()
    return json.loads(r.node.handle(r.t, msg))


def last_speed(uart):
    speeds = [d for baud, d in fm.UART.made[uart].sent if baud == 115200]
    return speeds[-1]


def test_drives_both_boards_and_counts_wheel_turns(rover):
    ready(rover)
    assert say(rover, "goto", x=5, y=0)["ok"]
    run(rover, 100)
    assert last_speed(1) == last_speed(2) == hover.command(578)
    for _ in range(10):
        fm.Pin.handlers[rover.pins.HALL_LEFT](None)
        fm.Pin.handlers[rover.pins.HALL_RIGHT](None)
    run(rover, 20)
    assert rover.node.brain.pose.x == pytest.approx(0.1728)


@pytest.mark.parametrize("still_talking", [(), (1,), (2,)])
def test_a_silent_motor_board_stops_both_sides(rover, still_talking):
    ready(rover)
    say(rover, "goto", x=5, y=0)
    run(rover, 100)
    for _ in range(30):  # the laptop is still there, the boards are not
        rover.node.handle(rover.t, b'{"cmd": "alive"}')
        run(rover, 20, boards=still_talking)
    assert last_speed(1) == last_speed(2) == hover.command(0)
    assert rover.node.status(rover.t)["done"]["error"] == "motor_board_lost"


def test_current_is_the_peak_because_the_chip_only_reports_during_pulses(rover, cfg):
    fm.ADC.volts[rover.pins.SENSE_DOWN] = itertools.cycle([0.0, 0.0, 0.0, 0.6])
    rover.motor.set(0.6)
    seen = [rover.motor.amps() for _ in range(20)]
    assert seen == [pytest.approx(0.6 * cfg["amps_per_volt"])] * 20


def test_probe_motor_direction_and_current(rover, cfg):
    motor = rover.motor
    motor.set(0.5)
    assert fm.PWM.duty[rover.pins.MOTOR_DOWN] == 32767 and fm.PWM.duty[rover.pins.MOTOR_UP] == 0
    fm.ADC.volts[rover.pins.SENSE_DOWN] = 0.5
    assert motor.amps() == pytest.approx(0.5 * cfg["amps_per_volt"])
    motor.set(-0.5)
    assert fm.PWM.duty[rover.pins.MOTOR_DOWN] == 0 and fm.PWM.duty[rover.pins.MOTOR_UP] == 32767
    motor.set(0)
    assert fm.PWM.duty[rover.pins.MOTOR_UP] == 0 and motor.amps() == 0


def test_soil_probe_shares_the_second_port(rover, cfg):
    run(rover, 2000)
    say(rover, "hello", mission="m", utc_ms=0)
    say(rover, "probe")
    run(rover, 40)
    port = fm.UART.made[2]
    assert port.setup["baudrate"] == cfg["soil_baud"]
    assert port.sent[-1] == (cfg["soil_baud"], soil.request(1, 0))
    body = bytes.fromhex("0103040001010f")
    port.inbox = body + soil.crc(body)
    run(rover, 40)  # one step to decide, one to move
    assert rover.node.brain.push.state == "approach" and fm.PWM.duty[rover.pins.MOTOR_DOWN] > 0
    say(rover, "abort")
    run(rover, 60)
    assert port.setup["baudrate"] == 115200


def test_broken_sensors_lock_the_wheels(rover):
    ready(rover)
    fm.I2C.broken = True
    run(rover, 40)
    assert not say(rover, "goto", x=5, y=0)["ok"]


def test_stop_turns_everything_off(rover):
    run(rover, 2000)
    rover.motor.set(0.5)
    rover.stop()
    assert fm.PWM.duty[rover.pins.MOTOR_DOWN] == 0 and fm.Pin.level[rover.pins.MOTOR_ENABLE] == 0
    assert last_speed(1) == last_speed(2) == hover.command(0)


def test_switch_wires_are_fail_safe(rover):
    fm.Pin.level[rover.pins.TOP] = 1  # a broken wire reads as open
    run(rover, 40)
    assert not rover.node.brain.push.parked


def test_bench_cycles_count_and_stop(cfg, monkeypatch):
    fm.install(monkeypatch)
    import bench

    class Gauge:
        travel = 0.0

    def sense(stand):
        Gauge.travel = max(0.0, Gauge.travel + stand.duty * 6)
        return Gauge.travel, Gauge.travel >= 150, Gauge.travel <= 2, 3.0

    monkeypatch.setattr(bench.Stand, "sense", sense)
    clock = iter(range(0, 10**7, 20))
    results = bench.Stand(cfg).cycles(3, 60, now=lambda: next(clock), wait=lambda ms: None)
    assert [r["status"] for r in results] == ["ok"] * 3
    fm.Pin.level[bench.STOP_BUTTON] = 0
    assert bench.Stand(cfg).cycles(3, 60, now=lambda: next(clock), wait=lambda ms: None) == []


def test_bench_stop_button_cuts_the_motor_in_mid_push(cfg, monkeypatch):
    fm.install(monkeypatch)
    import bench
    import hw

    fm.Pin.level[hw.TOP] = 0
    stand, waits = bench.Stand(cfg), []

    def wait(ms):
        waits.append(fm.PWM.duty[hw.MOTOR_DOWN])
        fm.Ticks.sleep(ms)
        if len(waits) == 5:
            fm.Pin.level[bench.STOP_BUTTON] = 0

    stand.cycles(3, 60, now=fm.Ticks.now, wait=wait)
    assert max(waits) > 0
    assert fm.PWM.duty[hw.MOTOR_DOWN] == 0 and fm.Pin.level[hw.MOTOR_ENABLE] == 0


class FakeSocket:
    def __init__(self, *args):
        self.inbox = [b'{"cmd": "alive"}', b'{"cmd": "hello", "id": "a", "mission": "../x"}']
        self.sent = []
        self.reads = 0
        FakeSocket.last = self

    def bind(self, addr):
        pass

    def setblocking(self, on):
        pass

    def recvfrom(self, n):
        self.reads += 1
        if self.reads == 200:
            raise RuntimeError("something unexpected")
        if self.inbox:
            return self.inbox.pop(0), ("192.168.4.2", 5000)
        raise OSError(11)

    def sendto(self, data, to):
        self.sent.append((json.loads(data), to))


@pytest.fixture
def program(cfg, tmp_path, monkeypatch):
    fm.install(monkeypatch)
    import rover as program

    (tmp_path / "settings.json").write_text(json.dumps(cfg), encoding="utf-8")
    (tmp_path / "wifi.json").write_text('{"name": "n", "password": "secret-1"}', "utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(socket, "socket", FakeSocket)
    monkeypatch.setattr(fm.WDT, "fed", 0)
    return program


def test_main_answers_reports_and_switches_off_on_a_crash(program):
    stopped = []
    real = program.Rover.stop
    program.Rover.stop = lambda self: (self.motor.set(0.5), real(self), stopped.append(1))
    with pytest.raises(RuntimeError):
        program.main()
    sent = [m for m, to in FakeSocket.last.sent if to == ("192.168.4.2", 5000)]
    assert sent[0] == {"ack": "a", "ok": False, "error": "bad_command"}
    assert sum("state" in m for m in sent) > 5 and fm.WDT.fed > 50
    assert fm.WLAN.settings["key"] == "secret-1"
    assert stopped and fm.Pin.level[23] == 0 and last_speed(1) == hover.command(0)


def test_boot_button_after_power_on_skips_the_program(program):
    fm.Pin.level[0] = 0
    program.main()
    assert fm.WDT.fed == 0  # the watchdog cannot be stopped once started, so never start it


def test_reel_zeroes_once_at_the_top_and_only_then():
    reel = Reel(40.96)  # 0.01 mm per count
    assert reel.feed(1000, top=False, going_down=False) == 0
    reel.feed(500, top=False, going_down=False)  # started with the probe down, now coming up
    assert reel.feed(400, top=True, going_down=False) == 0
    assert reel.feed(1400, top=False, going_down=True) == pytest.approx(10.0)
    # A switch stuck closed must not zero it again: that would look like a parked probe.
    assert reel.feed(2400, top=True, going_down=True) == pytest.approx(20.0)


def test_unreadable_reel_is_unknown():
    reel = Reel(60.0)
    assert reel.feed(None, top=True, going_down=False) is None

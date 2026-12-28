"""Pins and chips. The wiring table is in ../README.md. No decisions here."""

import struct
import time

import machine
from hover import Feedback, command
from machine import ADC, I2C, PWM, UART, Pin
from reel import Reel
from soil import parse, request

MOTOR_DOWN, MOTOR_UP, MOTOR_ENABLE = 18, 19, 23
SENSE_DOWN, SENSE_UP = 34, 35
FOOT, TOP = 33, 32  # switches to ground: closed reads 0, a broken wire reads open
HALL_LEFT, HALL_RIGHT = 4, 5  # not 36 and 39: the analogue inputs can upset those
SDA, SCL = 21, 22
LEFT_TX, LEFT_RX = 25, 26
RIGHT_TX, RIGHT_RX = 17, 16
SOIL_TX, SOIL_RX, SOIL_SEND = 27, 14, 13
STOP_BUTTON = 0  # the BOOT button on the ESP32 board

REEL_ADDR, GYRO_ADDR = 0x36, 0x68
SOIL_EVERY_MS = 300


class Clock:
    """Milliseconds since start-up. MicroPython's own counter wraps round after 12 days."""

    def __init__(self) -> None:
        self._last = time.ticks_ms()
        self._ms = 0

    def now(self) -> int:
        t = time.ticks_ms()
        self._ms += time.ticks_diff(t, self._last)
        self._last = t
        return self._ms


class ProbeMotor:
    def __init__(self, cfg: dict) -> None:
        self._down = PWM(Pin(MOTOR_DOWN), freq=5000, duty_u16=0)
        self._up = PWM(Pin(MOTOR_UP), freq=5000, duty_u16=0)
        self._enable = Pin(MOTOR_ENABLE, Pin.OUT, value=0)
        self._sense_down = ADC(Pin(SENSE_DOWN), atten=ADC.ATTN_11DB)
        self._sense_up = ADC(Pin(SENSE_UP), atten=ADC.ATTN_11DB)
        self._amps_per_volt = cfg["amps_per_volt"]
        self.duty = 0

    def set(self, duty: float) -> None:
        self.duty = duty
        self._down.duty_u16(int(max(0, duty) * 65535))
        self._up.duty_u16(int(max(0, -duty) * 65535))
        self._enable.value(1 if duty else 0)

    def amps(self) -> float:
        """The motor current. The driver chip only reports it while a PWM pulse is on, so take
        the highest of many quick reads, which together span several pulses."""
        if not self.duty:
            return 0.0
        sense = self._sense_down if self.duty > 0 else self._sense_up
        return max([sense.read_uv() for _ in range(16)]) / 1e6 * self._amps_per_volt


class ProbeSensors:
    """Depth reel, foot switch, top switch and gyro."""

    def __init__(self, cfg: dict) -> None:
        self._i2c = I2C(0, sda=Pin(SDA), scl=Pin(SCL), freq=400000, timeout=5000)
        self._foot = Pin(FOOT, Pin.IN, Pin.PULL_UP)
        self._top = Pin(TOP, Pin.IN, Pin.PULL_UP)
        self._reel = Reel(cfg["reel_mm_per_turn"])
        self._gyro_sign = cfg["gyro_sign"]
        self._gyro_awake = False

    def foot(self) -> bool:
        return self._foot.value() == 0

    def top(self) -> bool:
        return self._top.value() == 0

    def travel_mm(self, top: bool, duty: float) -> float | None:
        try:
            raw = struct.unpack(">H", self._i2c.readfrom_mem(REEL_ADDR, 0x0C, 2))[0] & 0x0FFF
        except OSError:
            raw = None
        return self._reel.feed(raw, top, duty > 0)

    def gyro_dps(self) -> float | None:
        try:
            if not self._gyro_awake:
                self._i2c.writeto_mem(GYRO_ADDR, 0x6B, b"\x00")  # wake up
                self._i2c.writeto_mem(GYRO_ADDR, 0x1A, b"\x03")  # smooth out vibration
                self._gyro_awake = True
            raw = struct.unpack(">h", self._i2c.readfrom_mem(GYRO_ADDR, 0x47, 2))[0]
        except OSError:
            self._gyro_awake = False  # it may have lost power: wake it again next time
            return None
        return raw / 131 * self._gyro_sign


class WheelCounter:
    """Counts the edges of one hall wire per side."""

    def __init__(self) -> None:
        self._counts = [0, 0]
        self._pins = (Pin(HALL_LEFT, Pin.IN), Pin(HALL_RIGHT, Pin.IN))
        edges = Pin.IRQ_RISING | Pin.IRQ_FALLING
        self._pins[0].irq(handler=self._left, trigger=edges)
        self._pins[1].irq(handler=self._right, trigger=edges)

    def _left(self, pin: object) -> None:
        self._counts[0] += 1

    def _right(self, pin: object) -> None:
        self._counts[1] += 1

    def take(self) -> tuple:
        state = machine.disable_irq()
        left, right = self._counts
        self._counts[0] = self._counts[1] = 0
        machine.enable_irq(state)
        return left, right


class Ports:
    """Two serial ports for three devices.

    The right motor board and the soil probe share port 2. That is safe because the probe is only
    read while the rover stands still, and a motor board that hears nothing stops its wheels.
    """

    def __init__(self, cfg: dict) -> None:
        self._cfg = cfg
        self._left = UART(1, baudrate=115200, tx=Pin(LEFT_TX), rx=Pin(LEFT_RX))
        self._right = UART(2, baudrate=115200, tx=Pin(RIGHT_TX), rx=Pin(RIGHT_RX))
        self._send = Pin(SOIL_SEND, Pin.OUT, value=0)
        self._boards = (Feedback(), Feedback())
        self._heard = [None, None]
        self._volts = None
        self._soil_on = False
        self._soil_buf = b""
        self._asked_ms = 0

    def use_soil(self, on: bool, t_ms: int) -> None:
        if on == self._soil_on:
            return
        self._soil_on = on
        self._soil_buf = b""
        if on:
            baud = self._cfg["soil_baud"]
            self._right.init(baudrate=baud, tx=Pin(SOIL_TX), rx=Pin(SOIL_RX))
            self._asked_ms = t_ms - SOIL_EVERY_MS
        else:
            self._right.init(baudrate=115200, tx=Pin(RIGHT_TX), rx=Pin(RIGHT_RX))

    def soil(self, t_ms: int) -> tuple | None:
        """Ask for a reading now and then; returns one when it arrives."""
        if not self._soil_on:
            return None
        self._soil_buf = (self._soil_buf + (self._right.read() or b""))[-64:]
        got = parse(self._soil_buf, self._cfg["soil_address"])
        if got:
            self._soil_buf = b""
        if t_ms - self._asked_ms >= SOIL_EVERY_MS:
            self._asked_ms = t_ms
            self._soil_buf = b""
            self._send.value(1)
            self._right.write(request(self._cfg["soil_address"], self._cfg["soil_first_register"]))
            self._right.flush()
            self._send.value(0)
        return got

    def volts(self, t_ms: int) -> float | None:
        """Battery voltage, or None if either motor board has gone quiet."""
        got = self._boards[0].feed(self._left.read() or b"")
        if got:
            self._heard[0], self._volts = t_ms, got["volts"]
        if self._soil_on:
            self._heard[1] = t_ms  # cannot be heard now; give it time after the switch back
        elif self._boards[1].feed(self._right.read() or b""):
            self._heard[1] = t_ms
        for heard in self._heard:
            if heard is None or t_ms - heard > self._cfg["board_timeout_ms"]:
                return None
        return self._volts

    def drive(self, left_mps: float, right_mps: float) -> None:
        cfg = self._cfg
        self._left.write(command(round(left_mps * cfg["cmd_per_mps"] * cfg["left_sign"])))
        if not self._soil_on:
            self._right.write(command(round(right_mps * cfg["cmd_per_mps"] * cfg["right_sign"])))

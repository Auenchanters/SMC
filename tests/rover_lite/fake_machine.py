"""Stand-ins for MicroPython's hardware modules, enough to run hw.py, rover.py and bench.py."""

import struct
import sys
import time
import types
from typing import ClassVar


class Pin:
    IN, OUT, PULL_UP, IRQ_RISING, IRQ_FALLING = 0, 1, 2, 1, 2
    level: ClassVar[dict] = {}  # pin number -> 0 or 1
    handlers: ClassVar[dict] = {}

    def __init__(self, n, mode=None, pull=None, value=None):
        self.n = n
        Pin.level.setdefault(n, 1 if pull == Pin.PULL_UP else 0)
        if value is not None:
            Pin.level[n] = value

    def value(self, v=None):
        if v is None:
            return Pin.level[self.n]
        Pin.level[self.n] = v

    def irq(self, handler, trigger):
        Pin.handlers[self.n] = handler


class PWM:
    duty: ClassVar[dict] = {}

    def __init__(self, pin, freq, duty_u16):
        self.n = pin.n
        PWM.duty[self.n] = duty_u16

    def duty_u16(self, v):
        PWM.duty[self.n] = v


class ADC:
    ATTN_11DB = 3
    volts: ClassVar[dict] = {}

    def __init__(self, pin, atten):
        self.n = pin.n

    def read_uv(self):
        v = ADC.volts.get(self.n, 0)
        return int((next(v) if hasattr(v, "__next__") else v) * 1e6)


class I2C:
    broken = False
    angle = 0
    gyro_raw = 0

    def __init__(self, *args, **kw):
        pass

    def writeto_mem(self, addr, reg, data):
        if I2C.broken:
            raise OSError(19)

    def readfrom_mem(self, addr, reg, n):
        if I2C.broken:
            raise OSError(19)
        return struct.pack(">H", I2C.angle) if addr == 0x36 else struct.pack(">h", I2C.gyro_raw)


class UART:
    made: ClassVar[dict] = {}

    def __init__(self, n, **kw):
        UART.made[n] = self
        self.setup = kw
        self.sent = []
        self.inbox = b""

    def init(self, **kw):
        self.setup = kw

    def write(self, data):
        self.sent.append((self.setup["baudrate"], bytes(data)))

    def read(self):
        got, self.inbox = self.inbox, b""
        return got or None

    def flush(self):
        pass


class WDT:
    fed = 0

    def __init__(self, timeout):
        pass

    def feed(self):
        WDT.fed += 1


class WLAN:
    settings: ClassVar[dict] = {}

    def __init__(self, kind):
        pass

    def active(self, on):
        pass

    def config(self, **kw):
        WLAN.settings.update(kw)


class Ticks:
    ms = 0

    @staticmethod
    def now():
        return Ticks.ms

    @staticmethod
    def sleep(ms):
        Ticks.ms += ms


def install(monkeypatch):
    for cls, names in ((Pin, "level handlers"), (PWM, "duty"), (ADC, "volts"), (UART, "made")):
        for name in names.split():
            monkeypatch.setattr(cls, name, {})
    monkeypatch.setattr(I2C, "broken", False)
    monkeypatch.setattr(I2C, "angle", 0)
    module = types.ModuleType("machine")
    for cls in (Pin, PWM, ADC, I2C, UART, WDT):
        setattr(module, cls.__name__, cls)
    module.disable_irq = lambda: 0
    module.enable_irq = lambda state: None
    monkeypatch.setitem(sys.modules, "machine", module)
    network = types.ModuleType("network")
    network.AP_IF, network.WLAN = 1, WLAN
    monkeypatch.setitem(sys.modules, "network", network)
    monkeypatch.setattr(time, "ticks_ms", Ticks.now, raising=False)
    monkeypatch.setattr(time, "ticks_diff", lambda a, b: a - b, raising=False)
    monkeypatch.setattr(time, "sleep_ms", Ticks.sleep, raising=False)
    for name in ("hw", "rover", "bench"):
        monkeypatch.delitem(sys.modules, name, raising=False)

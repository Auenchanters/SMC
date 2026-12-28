"""The rover program. Copy it to the ESP32 as main.py. It only moves values between the chips,
the laptop and lib/node.py, which makes every decision."""

import json
import time

import network
from hw import STOP_BUTTON, Clock, Ports, ProbeMotor, ProbeSensors, WheelCounter
from machine import WDT, Pin
from node import Node

LOOP_MS = 20
STATUS_MS = 200
ESCAPE_MS = 2000


class Rover:
    def __init__(self, cfg: dict, folder: str) -> None:
        self.motor = ProbeMotor(cfg)
        self.node = Node(cfg, folder)
        self._probe = ProbeSensors(cfg)
        self._wheels = WheelCounter()
        self._ports = Ports(cfg)

    def step(self, t_ms: int) -> None:
        top = self._probe.top()
        left, right = self._wheels.take()
        out = self.node.tick(
            t_ms,
            {
                "travel_mm": self._probe.travel_mm(top, self.motor.duty),
                "foot": self._probe.foot(),
                "top": top,
                "current_a": self.motor.amps(),
                "left_ticks": left,
                "right_ticks": right,
                "gyro_dps": self._probe.gyro_dps(),
                "volts": self._ports.volts(t_ms),
                "soil": self._ports.soil(t_ms),
            },
        )
        self.motor.set(out["duty"])
        self._ports.use_soil(out["want_soil"], t_ms)
        self._ports.drive(out["left"], out["right"])

    def stop(self) -> None:
        self.motor.set(0)
        self._ports.use_soil(False, 0)
        self._ports.drive(0, 0)


def _wifi(port: int) -> object:
    import socket

    with open("wifi.json") as fh:
        wifi = json.load(fh)
    ap = network.WLAN(network.AP_IF)
    ap.config(ssid=wifi["name"], key=wifi["password"], security=3)  # 3 is WPA2
    ap.active(True)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", port))
    sock.setblocking(False)
    return sock


def _escape() -> bool:
    """Was BOOT pressed just after power-on? The only way in for copying files: once the watchdog
    runs it cannot be stopped, and it would restart the ESP32 in the middle of a copy."""
    button = Pin(STOP_BUTTON, Pin.IN, Pin.PULL_UP)
    for _ in range(ESCAPE_MS // 20):
        if button.value() == 0:
            return True
        time.sleep_ms(20)
    return False


def main() -> None:
    with open("settings.json") as fh:
        cfg = json.load(fh)
    rover = Rover(cfg, ".")  # first, so the motors are off before anything slow happens
    if _escape():
        print("rover program skipped")
        return
    try:
        sock = _wifi(4210)
        clock = Clock()
        laptop = None
        status_ms = 0
        watchdog = WDT(timeout=2000)  # restarts the ESP32 if this loop ever hangs
        while True:
            t = clock.now()
            for _ in range(5):
                try:
                    data, laptop = sock.recvfrom(1024)
                except OSError:  # nothing waiting
                    break
                reply = rover.node.handle(t, data)
                if reply:
                    _send(sock, reply, laptop)
            rover.step(t)
            if laptop and t - status_ms >= STATUS_MS:
                status_ms = t
                _send(sock, json.dumps(rover.node.status(t)).encode(), laptop)
            watchdog.feed()
            time.sleep_ms(max(1, LOOP_MS - (clock.now() - t)))
    finally:
        rover.stop()


def _send(sock: object, data: bytes, to: tuple) -> None:
    try:
        sock.sendto(data, to)
    except OSError:
        print("message not sent")  # the laptop asks again


if __name__ == "__main__":
    main()

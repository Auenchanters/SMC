"""Serial messages to and from a hoverboard motor board (115200 baud).

One board drives the two wheels of one side, so `steer` is always 0.
"""

import struct

START = 0xABCD
SIZE = 18


def command(speed: int) -> bytes:
    speed = max(-1000, min(1000, int(speed)))
    return struct.pack("<HhhH", START, 0, speed, START ^ (speed & 0xFFFF))


class Feedback:
    """Collects bytes and returns the newest good message, skipping noise and bad ones."""

    def __init__(self) -> None:
        self._buf = b""

    def feed(self, data: bytes) -> dict | None:
        buf = self._buf + data
        latest = None
        while True:
            at = buf.find(b"\xcd\xab")
            if at < 0:
                buf = buf[-1:]  # may be the first half of a start word
                break
            buf = buf[at:]
            if len(buf) < SIZE:
                break
            check = 0
            for word in struct.unpack("<9H", buf[:SIZE]):
                check ^= word
            if check:
                buf = buf[2:]
                continue
            v = struct.unpack("<HhhhhhhHH", buf[:SIZE])
            latest = {"speed_r": v[3], "speed_l": v[4], "volts": v[5] / 100, "temp_c": v[6] / 10}
            buf = buf[SIZE:]
        self._buf = buf
        return latest

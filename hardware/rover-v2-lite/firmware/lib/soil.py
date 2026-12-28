"""Modbus messages to and from the RS485 soil probe (9600 baud on most of them)."""

import struct


def crc(data: bytes) -> bytes:
    c = 0xFFFF
    for byte in data:
        c ^= byte
        for _ in range(8):
            c = (c >> 1) ^ 0xA001 if c & 1 else c >> 1
    return struct.pack("<H", c)


def request(address: int, first_register: int) -> bytes:
    """Ask for two registers."""
    body = struct.pack(">BBHH", address, 3, first_register, 2)
    return body + crc(body)


def parse(data: bytes, address: int) -> tuple | None:
    """The two register values, or None if no complete, correct reply is in `data`."""
    head = bytes([address, 3, 4])
    at = data.find(head)
    while at >= 0:
        frame = data[at : at + 9]
        if len(frame) == 9 and crc(frame[:7]) == frame[7:]:
            return struct.unpack(">HH", frame[3:7])
        at = data.find(head, at + 1)
    return None


def vwc(raw: tuple | None, cfg: dict) -> float | None:
    if raw is None:
        return None
    return round(raw[cfg["soil_moisture_index"]] * cfg["vwc_per_count"] + cfg["vwc_offset"], 4)

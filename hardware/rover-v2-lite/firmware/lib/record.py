"""The mission log: one JSON line per probe, written to flash and checksummed at the end."""

import binascii
import hashlib
import json
import os


def line(rec: dict) -> str:
    return json.dumps(rec) + "\n"


def read(text: str) -> list:
    """All complete records. A line cut short by a power loss is skipped."""
    out = []
    for part in text.split("\n"):
        try:
            rec = json.loads(part)
        except ValueError:
            continue
        if isinstance(rec, dict):
            out.append(rec)
    return out


def utc_text(ms: int) -> str:
    """Unix milliseconds as text. Whole numbers only: the ESP32's floats are too coarse."""
    seconds, ms = divmod(ms, 1000)
    days, rest = divmod(seconds, 86400)
    # Civil date from days since 1970, counting years from 1 March so leap days come last.
    days += 719468
    era, doe = divmod(days, 146097)
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    day = doy - (153 * mp + 2) // 5 + 1
    month = mp + 3 if mp < 10 else mp - 9
    year = yoe + era * 400 + (1 if month <= 2 else 0)
    clock = f"{rest // 3600:02d}:{rest % 3600 // 60:02d}:{rest % 60:02d}.{ms:03d}"
    return f"{year:04d}-{month:02d}-{day:02d}T{clock}Z"


def good_name(name: object) -> bool:
    if not isinstance(name, str) or not 0 < len(name) <= 40:
        return False
    return all(
        c in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in name
    )


class Logbook:
    """One file per mission; an existing mission is never overwritten."""

    def __init__(self, folder: str) -> None:
        self._folder = folder
        self._path = None

    def open(self, mission: str) -> None:
        taken = os.listdir(self._folder)
        name, n = f"rover_{mission}.jsonl", 0
        while name in taken:
            n += 1
            name = f"rover_{mission}_{n}.jsonl"
        self._path = self._folder + "/" + name
        with open(self._path, "w"):
            pass

    def append(self, rec: dict) -> None:
        with open(self._path, "ab") as fh:  # closing the file puts it safely in flash
            fh.write(line(rec).encode())

    def close(self) -> dict:
        digest = hashlib.sha256()
        lines = 0
        with open(self._path, "rb") as fh:
            for raw in fh:
                digest.update(raw)
                lines += 1
        text = binascii.hexlify(digest.digest()).decode()
        with open(self._path + ".sha256", "w") as fh:
            fh.write(text)
        return {"lines": lines, "sha256": text}

    def get(self, n: int) -> str | None:
        if self._path is None:
            return None
        with open(self._path, "rb") as fh:
            for i, raw in enumerate(fh):
                if i == n:
                    return raw.decode()
        return None

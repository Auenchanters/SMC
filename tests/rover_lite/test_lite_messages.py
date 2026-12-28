"""Bytes to and from the motor boards and the soil probe, safety rules, and the reading log."""

import functools
import hashlib
import operator
import struct
from datetime import UTC, datetime

import hover
import pytest
import record
import safety
import soil


def feedback(speed_r=58, speed_l=57, volts=3600, temp=250):
    words = struct.pack("<HhhhhhhH", 0xABCD, 0, 0, speed_r, speed_l, volts, temp, 0)
    check = functools.reduce(operator.xor, struct.unpack("<8H", words))
    return words + struct.pack("<H", check)


def test_hover_command_bytes():
    assert hover.command(100) == bytes.fromhex("cdab00006400a9ab")
    assert hover.command(-1) == bytes.fromhex("cdab0000ffff3254")


def test_hover_command_is_limited():
    assert hover.command(99999) == hover.command(1000)
    assert hover.command(-99999) == hover.command(-1000)


def test_hover_feedback_recovers_after_noise_and_a_bad_checksum():
    fb = hover.Feedback()
    assert fb.feed(b"\x01\xcd" + feedback()[:-1] + b"\x00") is None
    got = fb.feed(feedback())
    assert got == {"speed_r": 58, "speed_l": 57, "volts": 36.0, "temp_c": 25.0}


def test_hover_feedback_arrives_byte_by_byte():
    fb = hover.Feedback()
    results = [fb.feed(bytes([b])) for b in feedback()]
    assert results[:-1] == [None] * 17 and results[-1]["volts"] == 36.0


def test_soil_request_bytes():
    assert soil.request(1, 0) == bytes.fromhex("010300000002c40b")


def test_soil_reply():
    body = bytes.fromhex("010304006e010f")
    good = body + soil.crc(body)
    assert soil.parse(good, 1) == (110, 271)
    assert soil.parse(b"\x00" + good, 1) == (110, 271)  # line noise before the reply
    assert soil.parse(good[:-1] + b"\x00", 1) is None
    assert soil.parse(good[:5], 1) is None
    assert soil.parse(good, 2) is None


def test_moisture_uses_the_calibration(cfg):
    cfg.update(vwc_per_count=0.002, vwc_offset=0.01)
    assert soil.vwc((110, 271), cfg) == pytest.approx(0.23)
    assert soil.vwc(None, cfg) is None


def test_link_loss_stops_after_500_ms():
    link = safety.Link(500)
    assert not link.ok(0)  # nothing heard yet
    link.heard(1000)
    assert link.ok(1500) and not link.ok(1501)


def test_wheels_locked_unless_everything_is_safe():
    assert safety.wheels_allowed(True, True, 36.0)
    assert not safety.wheels_allowed(False, True, 36.0)
    assert not safety.wheels_allowed(True, False, 36.0)
    assert not safety.wheels_allowed(True, True, 34.4)
    assert not safety.wheels_allowed(True, True, None)


def test_repeated_command_gets_the_same_answer_once():
    c = safety.Commands()
    assert c.is_new("a-1")
    c.answer("a-1", {"ok": True})
    assert not c.is_new("a-1") and c.reply("a-1") == {"ok": True}
    for i in range(500):
        c.is_new(f"b-{i}")
        c.answer(f"b-{i}", {})
    assert c.size() <= 100  # the rover's memory is small


def test_half_written_last_line_is_skipped():
    text = record.line({"seq": 1, "vwc": 0.2}) + record.line({"seq": 2})[:7]
    assert [r["seq"] for r in record.read(text)] == [1]


@pytest.mark.parametrize("ms", [0, 951782399999, 951868800123, 1798502400000, 4107542400000])
def test_utc_text_matches_python(ms):
    want = datetime.fromtimestamp(ms // 1000, UTC).strftime("%Y-%m-%dT%H:%M:%S")
    assert record.utc_text(ms) == f"{want}.{ms % 1000:03d}Z"


def test_logbook_keeps_lines_and_checksum(tmp_path):
    book = record.Logbook(str(tmp_path))
    book.open("m1")
    book.append({"seq": 1})
    book.append({"seq": 2})
    info = book.close()
    data = (tmp_path / "rover_m1.jsonl").read_bytes()
    assert info == {"lines": 2, "sha256": hashlib.sha256(data).hexdigest()}
    assert (tmp_path / "rover_m1.jsonl.sha256").read_text(encoding="utf-8") == info["sha256"]
    assert "".join(book.get(n) for n in range(2)).encode() == data
    assert book.get(2) is None


def test_logbook_never_overwrites_a_mission(tmp_path):
    book = record.Logbook(str(tmp_path))
    for seq in (1, 2):
        book.open("m1")
        book.append({"seq": seq})
        book.close()
    assert record.read((tmp_path / "rover_m1.jsonl").read_text(encoding="utf-8")) == [{"seq": 1}]
    assert record.read((tmp_path / "rover_m1_1.jsonl").read_text(encoding="utf-8")) == [{"seq": 2}]


@pytest.mark.parametrize("name", ["../x", "a b", "", "x" * 41, None, "a:b"])
def test_bad_mission_names_are_refused(name):
    assert not record.good_name(name)

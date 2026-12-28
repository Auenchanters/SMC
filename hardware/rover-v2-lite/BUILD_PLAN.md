# AgriRover v2-lite Build Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement the software tasks (marked **[code]**). Tasks marked **[hands]** are done by the team. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Build a four-wheel rover for about ₹16,400 that completes a 60-probe soil-moisture survey on a 10 x 20 m plot.

**Architecture:** An ESP32 on the rover runs the probe, wheels, safety stops and logging. The laptop plans the route and sends commands over Wi-Fi. All decisions live in plain Python modules with no hardware calls, so they are tested on the laptop before touching a motor.

**Tech Stack:** MicroPython (MIT) on the ESP32, Python and pytest on the laptop, `mpremote` (MIT) to copy files.

**Spec:** [DESIGN.md](DESIGN.md)

> **Status, 2026-12-29:** all the **[code]** work in Tasks 3, 4, 5, 8 and 9 is written and tested on a laptop; none of it has run on an ESP32. Use [README.md](README.md) and the code, not the snippets below, where they differ. What changed while building it:
>
> - A top limit switch *and* the depth reel must both say the probe is up before the wheels unlock.
> - The motor is cut on current alone. A rover lifting itself off the ground looks like the probe going deeper.
> - Steering follows the planned line, matching the simulator's `PurePursuit`, instead of heading straight for the target.
> - The right motor board and the soil probe share a serial port, because the ESP32 has only two to spare.
> - The survey runs through the team's `agrisim.robot.MissionExecutor`, so it has their geofence and probing strategies. `laptop/transport.py` connects the two.
> - The balance bar uses pins in slots, not rod ends (DESIGN.md Section 5).
> - Decisions live in `lib/brain.py`, joined to the log by `lib/node.py`, so the whole rover can be tested without hardware.
> - An independent review found 10 problems (one critical: a depth-sensor glitch saved a false good reading). All are fixed, each with a test that failed first.
> - Log lines also carry `seq` and `stall_current_a`; `probe_id` names the sensor.

## Global Constraints

- Spend nothing on a gate until the previous gate passes.
- Usable push limit 175 N. Depth 60 mm. Tips park at 150 mm; 20 mm allowance for low ground.
- Link timeout 500 ms. Mission ends at 34.5 V. Wheels locked unless the probe is parked.
- Rover at most 650 mm tall and 550 mm wide; about 31 kg with its guards.
- Status words: `ok`, `failed_hard_soil`, `misread`, `dropped`.
- SMC repo rules: no GPL code in the repo, no compiler, Windows PowerShell commands one per line, physical numbers only in `settings.yaml` (not in `configs/`, where `agrisim doctor` expects simulator scenarios only), commits authored by the human with **no AI attribution lines**.

## Review Focus

Each is pinned by a test in the task named.

1. The probe jams in the soil: wheels must stay locked (Task 3).
2. The depth string snaps: the motor must stop, and the probe must not count as parked (Task 3).
3. Wi-Fi drops while driving: wheels stop within 500 ms (Task 4).
4. The laptop resends a `probe` command: the rover must not probe twice (Task 4).
5. Power is pulled mid-write: earlier readings survive and the broken last line is skipped (Task 4).

## Files

All under `hardware/rover-v2-lite/` unless the path starts elsewhere.

| File | Job |
|---|---|
| `settings.yaml` | Every physical number, marked `# PLACEHOLDER: calibrate` |
| `tools/export_settings.py` | Turns that file into `firmware/settings.json` for the ESP32 |
| `firmware/lib/push.py` | One probe cycle: approach, insert, read, retract |
| `firmware/lib/hover.py` | Messages to and from the motor boards |
| `firmware/lib/soil.py` | Messages to and from the soil probe |
| `firmware/lib/safety.py` | Link watchdog, wheel lock, duplicate commands |
| `firmware/lib/record.py` | Writes and reads the reading lines |
| `firmware/lib/motion.py` | Position from wheel counts and gyro; steering |
| `firmware/bench.py`, `firmware/rover.py` | Pins and loops only, no decisions |
| `laptop/transport.py` | Keeps the link alive; lets `MissionExecutor` drive this rover |
| `laptop/survey.py` | The command to run a survey; saves the run folder |
| `tests/rover_lite/` | Tests, with a `conftest.py` that adds `firmware/lib` to the path |

---

### Task 1 [hands]: Decisions and workspace

- [ ] **Ask the team:** may we use the GPL-3.0 hoverboard firmware on its own chip, outside our repo? It must be built with a compiler, also outside the repo. **A "no" stops Task 6**; use new wheels and controllers instead (adds about ₹9,400).
- [ ] **Make a working copy.** `02-APPS/smc` is an old copy without the v2 design, so work in a fresh clone:

```powershell
gh repo clone apchow/SMC C:\Users\Lenovo\Desktop\SMC
```
```powershell
git -C C:\Users\Lenovo\Desktop\SMC switch -c rover-v2-lite
```
```powershell
Copy-Item -Recurse C:\Users\Lenovo\Desktop\folderAp\02-APPS\smc\hardware\rover-v2-lite C:\Users\Lenovo\Desktop\SMC\hardware\
```

- [ ] **Check:** `git -C C:\Users\Lenovo\Desktop\SMC status --short` lists only `hardware/rover-v2-lite/`.

### Task 2 [hands]: Gate G0, the bucket test (free)

**Need:** bathroom scale, bucket, soil from the real field, three 3 mm steel rods 24 mm apart end to end (12 mm spacing) fixed in a wood block, a mark at 60 mm.

- [ ] Fill the bucket with field soil packed as in the bed. Stand it on the scale and note the reading.
- [ ] Push the rods in slowly to the 60 mm mark. Record the **highest** reading minus the first one. Do this 10 times in dry soil and 10 times in soil watered the day before.
- [ ] **In the same bucket, for Rover V3:** repeat the 10 dry pushes with three 3.5 mm rods to 100 mm. This is a first look at gate S0.1 in [V3's protocol](../rover-v3/S0_BENCH_PROTOCOL.md), whose limit is 258 N (26 kg on the scale). It does not replace that test, which needs a load cell.
- [ ] Write every number in `tests/bench/g0_push.csv` with columns `soil,rod_mm,depth_mm,peak_kg`.

**Pass, using the highest dry reading with the 3 mm rods:**

| Dry push | Next step |
|---|---|
| Under 11 kg | Build with the window mechanism |
| 11 to 15 kg | Build with the linear actuator (adds ₹3,476) |
| Over 15 kg | Stop. The rover needs more weight or a different probe |

### Task 3 [code]: Probe cycle

**Files:** create `settings.yaml`, `tools/export_settings.py`, `firmware/lib/push.py`, `tests/rover_lite/conftest.py`, `tests/rover_lite/test_push.py`.

**Interfaces, produces:**
- `Push(cfg: dict)` with `start(t_ms)`, `step(t_ms, travel_mm, foot, top, current_a) -> float` (motor duty, -1 to 1, positive is down), `set_reading(vwc_or_none)`, `state`, `parked: bool`, `result: dict | None`.
- `state` is one of `idle, approach, insert, read, retract, done, jammed`.
- `result` has `status, reason, depth_m, vwc, stall_current_a`.

Settings: `surface_mm 150, depth_mm 60, low_mm 20, stall_current_a 12, stall_ms 500, move_timeout_ms 15000, approach_duty 0.5, insert_duty 0.6, retract_duty -0.7, vwc_min 0.0, vwc_max 0.6`.

Rules the tests rely on: depth is travel minus the travel at which the foot first closed. A stall is current at or above the limit with under 1 mm of progress for `stall_ms`. Every ending retracts. **Only the top limit switch (`top`) counts as parked**, never the depth string: a snapped string also reads 0 mm.

- [ ] **Step 1: Write the failing tests**

```python
def run(p, samples):
    """samples: (t_ms, travel_mm, foot, top, current_a); returns the last duty."""
    p.start(0)
    for s in samples:
        duty = p.step(*s)
    return duty


DOWN = [(0, 0, False, True, 2), (1000, 150, True, False, 2)]


def test_full_depth_reading_is_ok(cfg):
    p = Push(cfg)
    run(p, DOWN + [(3000, 210, True, False, 6)])
    assert p.state == "read"
    p.set_reading(0.21)
    assert p.step(5000, 210, True, False, 0) < 0
    assert p.step(7000, 0, False, True, 2) == 0
    assert p.parked and p.state == "done"
    assert p.result["status"] == "ok" and p.result["depth_m"] == 0.060


def test_hard_soil_reports_depth_and_current(cfg):
    p = Push(cfg)
    duty = run(p, DOWN + [(2000, 173, True, False, 13), (2600, 173, True, False, 13)])
    assert duty < 0
    assert p.result["status"] == "failed_hard_soil"
    assert p.result["reason"] == "stalled_hard_soil"
    assert p.result["depth_m"] == 0.023 and p.result["stall_current_a"] == 13


def test_low_ground_is_dropped(cfg):
    p = Push(cfg)
    assert run(p, [(0, 0, False, True, 2), (1500, 171, False, False, 2)]) < 0
    assert p.result["reason"] == "surface_too_low"


def test_missing_or_impossible_reading_is_misread(cfg):
    for bad in (None, 0.9):
        p = Push(cfg)
        run(p, DOWN + [(3000, 210, True, False, 6)])
        p.set_reading(bad)
        assert p.result["status"] == "misread"


def test_snapped_depth_string_stops_and_is_not_parked(cfg):
    p = Push(cfg)
    assert run(p, [(0, 0, False, True, 2), (15001, 0, False, False, 2)]) <= 0
    assert p.result["status"] == "misread" and not p.parked


def test_jam_on_the_way_up_never_counts_as_parked(cfg):
    p = Push(cfg)
    run(p, DOWN + [(3000, 210, True, False, 6)])
    p.set_reading(0.2)
    p.step(4000, 190, True, False, 13)
    assert p.step(4600, 190, True, False, 13) == 0
    assert p.state == "jammed" and not p.parked
```

- [ ] **Step 2:** `uv run pytest tests/rover_lite/test_push.py -v`. Expected: fails, no module `push`.
- [ ] **Step 3:** Implement `Push`. Use only features MicroPython has (no `dataclasses`, `enum` or `typing`).
- [ ] **Step 4:** Implement `export_settings.py`: read the YAML, write `firmware/settings.json`. The `cfg` fixture loads the YAML directly.
- [ ] **Step 5:** Run the tests again. Expected: 6 passed. Commit.

### Task 4 [code]: Messages, safety and logging

**Files:** create `hover.py`, `soil.py`, `safety.py`, `record.py` in `firmware/lib/`, and a test file for each.

**Interfaces, produces:**
- `hover.command(speed: int) -> bytes` (steer is always 0, because each board drives one side); `hover.Feedback().feed(data: bytes) -> dict | None` with `speed_r, speed_l, volts, temp_c`.
- `soil.request() -> bytes`; `soil.parse(data: bytes) -> tuple | None` (the two raw registers).
- `safety.Link(timeout_ms)` with `heard(t_ms)`, `ok(t_ms) -> bool`; `safety.wheels_allowed(link_ok, parked, volts) -> bool`; `safety.Commands()` with `is_new(cmd_id) -> bool`.
- `record.line(rec: dict) -> str`; `record.read(text: str) -> list[dict]`.

- [ ] **Step 1: Write the failing tests**

```python
def test_hover_command_bytes():
    assert command(100) == bytes.fromhex("cdab00006400a9ab")
    assert command(-1) == bytes.fromhex("cdab0000ffff3254")


def test_hover_feedback_rejects_bad_checksum_and_recovers():
    fb = Feedback()
    good = struct.pack("<HhhhhhhH", 0xABCD, 0, 0, 58, 57, 3600, 250, 0)
    words = struct.unpack("<8H", good)
    good += struct.pack("<H", functools.reduce(operator.xor, words))
    assert fb.feed(good[:-1] + b"\x00") is None
    assert fb.feed(good)["volts"] == 36.0


def test_soil_request_bytes():
    assert request() == bytes.fromhex("010300000002c40b")


def test_soil_reply_with_bad_crc_is_none():
    assert parse(bytes.fromhex("010304006e010f0000")) is None


def test_link_loss_stops_after_500_ms():
    link = Link(500)
    assert not link.ok(0)  # nothing heard yet
    link.heard(1000)
    assert link.ok(1500) and not link.ok(1501)


def test_wheels_locked_unless_everything_is_safe():
    assert wheels_allowed(True, True, 36.0)
    assert not wheels_allowed(False, True, 36.0)
    assert not wheels_allowed(True, False, 36.0)
    assert not wheels_allowed(True, True, 34.4)


def test_repeated_command_runs_once():
    c = Commands()
    assert c.is_new(7) and not c.is_new(7)


def test_half_written_last_line_is_skipped():
    text = line({"probe_id": 1, "vwc": 0.2}) + line({"probe_id": 2})[:9]
    assert [r["probe_id"] for r in read(text)] == [1]
```

- [ ] **Step 2:** Run `uv run pytest tests/rover_lite -v`. Expected: the new tests fail on import.
- [ ] **Step 3:** Implement the four modules. Feedback must find the start word again after a bad message.
- [ ] **Step 4:** Run again. Expected: 14 passed. Commit.

### Task 5 [hands + code]: Gate G1, probe unit on a bench (about ₹3,600)

**Buy:** window mechanism (or actuator, from G0), BTS7960, ESP32, sensor modules, 12 to 5 V converter, one battery, charger, wire, fuse, foot parts. **Not the soil probe yet.** Measure the rail first: over 480 mm is too tall.

- [ ] **Build a stand** that holds the rail upright 150 mm above the bucket. Bolt a drawer slide beside it for sideways load. Fix three dummy 3 mm rods to the glass carriage and hook the badge reel to it.
- [ ] **Make the foot:** 3 mm plate, 3 mm rubber with three tight holes, two light springs, one microswitch. Add a second microswitch at the top of the rail that closes only when the probe is parked.
- [ ] **Write `bench.py` [code]:** read pins every 20 ms, call `Push.step`, set the motor, print one record line per cycle. Holding the ESP32's BOOT button stops the motor.
- [ ] **Calibrate:** depth reel against a ruler at 5 points, to 1 mm. Then push on the scale and set `stall_current_a` to the current at 175 N (17.8 kg). Write both in the YAML.
- [ ] **Strength:** reach 150 N (15.3 kg) 20 times in a row.
- [ ] **Endurance:** 100 cycles in soil, 50 moist and 50 dry, at one per minute. Touch the motor every 10 cycles; stop if it is too hot to hold (about 60 °C).

**Pass:** 95% reach depth in moist soil and 60% in dry; every failure has the right reason; motor stays touchable. **Fail:** buy the linear actuator and repeat.

### Task 6 [hands]: Hoverboards and motors (starts the ₹10,100 stage)

- [ ] **Before paying,** get photos of the opened board: one main circuit board, chip marked STM32F103 or GD32F103. Two of the same model. Spin each wheel by hand: smooth, no grinding.
- [ ] Remove the lithium packs and take them to an e-waste collector.
- [ ] **Flash each board** with the USART variant, outside the SMC repo. Set `CTRL_MOD_REQ` to `SPD_MODE`, `N_MOT_MAX` to 100, `I_DC_MAX` to 8. Recalibrate battery voltage as its config file explains. Both motors on a board drive the same side, so use `INVERT_R_DIRECTION` or `INVERT_L_DIRECTION` until they turn the same way.
- [ ] **Wheels off the ground:** command forward, back and stop on each side. Unplug the serial wire while turning; the wheels must stop by themselves.

**Pass:** four wheels turn both ways and stop when unplugged.

### Task 7 [hands]: Frame and wiring

- [ ] Measure the real wheels, probe unit and batteries, then put their sizes in `model/model.mjs` and run `node hardware/rover-v2-lite/model/build.mjs`. It redraws the 3D model and stops if any part would hit another. Track 335, wheelbase 300, belly 150, axles 82 mm up.
- [ ] Build the two rocker beams, using the hoverboards' own axle clamps, then the body and the front balance bar.
- [ ] **Check the balance bar:** lift one front wheel 100 mm and lower it, 20 times. The pins must slide freely, never reach the end of a slot, and the body must not twist.
- [ ] **Check the rocker:** put a 100 mm block under one wheel. All four wheels must still press on the ground, and the body must tilt about 10 degrees, not 19.
- [ ] Wire to DESIGN.md Section 6. Check polarity with a meter before connecting any board. Fit both fuses and the kill plug.
- [ ] **Weigh and balance:** about 31 kg, balancing within 15 mm of the probe. Over 34 kg, leave off the bull bar and skid plates. Never under 22.4 kg, or it cannot push the probe in.
- [ ] **Lift test:** push the probe down onto a hard board at the 175 N limit. No wheel may leave the ground.

### Task 8 [code + hands]: Gate G2, hand-pushed survey

**Buy:** soil probe. **Files:** create `firmware/lib/motion.py`, `firmware/rover.py`, `laptop/survey.py`, `tests/rover_lite/test_motion.py`.

**Interfaces, produces:** `Pose(cfg)` with `reset(x, y, heading_deg)`, `update(left_ticks, right_ticks, gyro_dps, dt_s)`, and `x, y, heading_deg`. Settings add `m_per_tick`.

- [ ] **Step 1: Write the failing tests**

```python
def test_straight_line_distance(cfg):
    p = Pose(dict(cfg, m_per_tick=0.01))
    p.reset(2.0, 5.0, 0.0)
    for _ in range(100):
        p.update(1, 1, 0.0, 0.02)
    assert abs(p.x - 3.0) < 1e-6 and abs(p.y - 5.0) < 1e-6


def test_heading_comes_from_gyro(cfg):
    p = Pose(cfg)
    p.reset(0, 0, 0.0)
    for _ in range(50):
        p.update(0, 0, 90.0, 0.02)
    assert abs(p.heading_deg - 90.0) < 1e-6
```

- [ ] **Step 2:** Run them (expect an import failure), implement `Pose`, run again. Expected: 16 passed in total. Commit.
- [ ] **Step 3:** Write `rover.py`: the bench loop plus wheel counts from one hall wire per side, the gyro, the soil probe, and the log in flash. At mission end write `rover_<mission_id>.jsonl` and its `.sha256`.
- [ ] **Step 4:** Write `survey.py --manual`: Enter triggers a probe; the log is copied to the laptop and checked against its `.sha256`.
- [ ] **Step 5: Calibrate the probe.** Take 30 soil samples from dry to wet. Read each with the probe, weigh a known volume, dry in an oven at 105 °C to constant weight, and weigh again. Fit a line and put it in the YAML. Then make a calibrated field scenario from the survey's `probes.csv` with the team's `uv run agrisim calibrate --readings <probes.csv>`.
- [ ] **Step 6: Field.** Switch the motors off, push the rover down one lane from a painted stake, and probe every metre, 20 times.

**Pass:** 20 valid lines on the laptop; end position within 0.25 m of a tape measure. **You now have real field data.**

### Task 9 [code + hands]: Gate G3, driving

**Files:** add `steer` to `motion.py` with tests; extend `rover.py` and `survey.py`.

**Interfaces, produces:** `steer(pose, target_xy, cfg) -> (left_mps, right_mps)`. Settings: `cruise_mps 0.5, arrive_m 0.05, turn_first_deg 20`.

- [ ] **Step 1: Write the failing tests**

```python
def test_drives_straight_when_aligned(cfg):
    left, right = steer(pose(0, 0, 0), (5, 0), cfg)
    assert left == right == 0.5


def test_turns_on_the_spot_when_far_off_heading(cfg):
    left, right = steer(pose(0, 0, 0), (0, 5), cfg)
    assert left < 0 < right and left == -right


def test_stops_on_arrival(cfg):
    assert steer(pose(4.96, 0, 0), (5, 0), cfg) == (0, 0)
```

- [ ] **Step 2:** Define the `pose` helper in the test file, implement `steer`, run all tests. Expected: 19 passed. Commit.
- [ ] **Step 3:** Add commands to `rover.py`: `goto`, `probe`, `abort`, `status`, each with an id. Every wheel command passes through `wheels_allowed`. On `stalled_hard_soil`, retry once 50 mm further on.
- [ ] **Step 4:** `survey.py` sends a keep-alive every 100 ms and shows position, battery and state every second.
- [ ] **Step 5: Wheels off the ground:** switch the laptop's Wi-Fi off while driving, then pull the kill plug while driving. Wheels must stop both times.
- [ ] **Step 6: On the ground**, someone beside it holding the cord: 100 m straight, 90 degree turns in a 0.60 m lane, a 41 mm step.

**Pass:** within 0.10 m sideways over 100 m; stops within 500 ms of losing Wi-Fi.

### Task 10 [hands]: Gate G4, the full survey

- [ ] Mark a 10 x 20 m plot with a stake at each lane start.
- [ ] Take 20 oven-dried reference samples across the plot on the same day.
- [ ] Run 60 probes with `survey.py`, resetting position at each stake.

**Pass:** done within 60 minutes; 95% valid records; error against the reference samples at most 0.03. Record the results in `tests/bench/g4_survey.md`, including anything that failed.

---

## Order of work

Tasks 1 and 2 are free and can start today. Tasks 3 and 4 need no hardware and can run at the same time. Everything from Task 5 on waits for the gate before it.

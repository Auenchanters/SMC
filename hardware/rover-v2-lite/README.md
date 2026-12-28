# AgriRover v2-lite: how to run it

The low-cost four-wheel prototype. [DESIGN.md](DESIGN.md) says what it is and why, [BUILD_PLAN.md](BUILD_PLAN.md) says how to build it, and this page covers wiring, loading and running.

**Status:** the software is tested on a laptop with a pretend rover. It has never run on an ESP32 or moved a real motor. Every number marked `PLACEHOLDER` in [the settings](settings.yaml) must be measured first.

## See it in 3D

Open [model/rover-3d.html](model/rover-3d.html) in Edge or Chrome: turn it, drive it over bumps, watch it probe, take it apart. [model/rover.glb](model/rover.glb) is the same model for Blender or Windows 3D Viewer, without the paint and mud.

Both come from [model/model.mjs](model/model.mjs). After changing a size, rebuild them; the build stops if parts would hit each other, or if the rover gets too tall, too wide or unbalanced:

```powershell
node hardware/rover-v2-lite/model/build.mjs
```

## Try it without a rover

```powershell
uv run python hardware/rover-v2-lite/laptop/survey.py --fake
```

This runs the real rover logic against a pretend rover and saves a run folder in `runs/`.

## Wiring (ESP32 DevKit, 30 pins)

| ESP32 pin | Goes to |
|---|---|
| 18, 19 | BTS7960 RPWM (down), LPWM (up) |
| 23 | BTS7960 R_EN and L_EN, with a 10 kΩ resistor to ground so the motor stays off at start-up |
| 34, 35 | BTS7960 R_IS (down), L_IS (up) |
| 32 | Top switch to ground, closed only when the probe is fully up |
| 33 | Foot switch to ground, closed when the foot is pressed |
| 21, 22 | I2C SDA, SCL: AS5600 (reel) and MPU6050 (gyro) |
| 4, 5 | One hall wire from a left and a right motor |
| 25, 26 | Left motor board: ESP32 sends, receives |
| 17, 16 | Right motor board: ESP32 sends, receives |
| 27, 14 | RS485 module DI, RO |
| 13 | RS485 module DE and RE together |

**The ESP32 is damaged by more than 3.3 V on a pin.** Measure every incoming wire first. Hall wires, motor-board wires, current-sense pins and a 5 V RS485 module can all exceed it; use a divider (10 kΩ in series, 20 kΩ to ground) on any that do.

The ESP32 has two free serial ports for three devices, so the soil probe and the right motor board share one. The rover only reads the probe while standing still.

## Load it

1. Put MicroPython on the ESP32 ([instructions](https://micropython.org/download/ESP32_GENERIC/)).
2. Copy `firmware/wifi.example.json` to `firmware/wifi.json` and choose a password. Git ignores it. Anyone who has it can drive the rover.
3. From the repo folder:

```powershell
uv run python hardware/rover-v2-lite/tools/export_settings.py
```
```powershell
cd hardware/rover-v2-lite/firmware
```
```powershell
uvx mpremote cp -r lib settings.json wifi.json hw.py bench.py :
```

Repeat the first and last commands after every change to the settings.

**Once the rover program is installed, it must be skipped before copying anything or using the bench.** Press the ESP32's EN (reset) button, then press BOOT within 2 seconds. Do not hold BOOT while pressing EN; that starts the loader instead.

## Bench test (gate G1)

`uvx mpremote` opens the ESP32's prompt. `import bench`, then `bench.show()`, `bench.press(0.4)`, `bench.park()` or `bench.cycles(100)`. The BOOT button stops it. Do not install `main.py` yet.

**First power-on checks,** with the probe motor unplugged, because none of this has run on real hardware:

1. `bench.show()`: travel follows the string both ways, and each switch reads `True` only when pressed.
2. Plug the motor in, clamp the carriage so it cannot move (never hold it by hand), and run `bench.press(0.3)`. The current must read clearly above zero and repeat within about 10%. This reading is what limits the push, so go no further until it does.

To set `push_current_a`, press on a bathroom scale with rising duty until it reads 17.8 kg (175 N), and use the current that prints.

## Drive it

**Wheels off the ground the first time.** Install the rover program, which starts by itself at power-on:

```powershell
uvx mpremote cp rover.py :main.py
```

With the wheels still off the ground, check that:

- the rover's Wi-Fi appears and asks for the password;
- while the probe motor runs, the reported position does not change (it would mean false wheel counts);
- the wheels stop when the laptop leaves the Wi-Fi, when either motor-board wire is pulled, and when the kill plug is pulled.

Join the rover's Wi-Fi with the laptop, stand it still, and from the repo folder run one of:

| Command | What it does |
|---|---|
| `uv run python hardware/rover-v2-lite/laptop/survey.py --park` | Brings the probe up |
| `uv run python hardware/rover-v2-lite/laptop/survey.py --manual` | You push the rover; Enter probes |
| `uv run python hardware/rover-v2-lite/laptop/survey.py --budget 60` | Drives the planned survey, stopping at each lane stake |
| `uv run python hardware/rover-v2-lite/laptop/survey.py --policy greedy_variance --budget 30` | Chooses each stop from the readings so far |

Someone walks beside it holding the kill cord on every run. Ctrl+C stops the rover and saves the readings so far.

The field's size and lanes come from `--config`. **Make a config that matches the real plot first:** the rover drives where the config says the lanes are, and the geofence uses its edges.

## If something goes wrong

| It says | Do this |
|---|---|
| `probe_not_parked`, `probe_jammed` | Look at the probe and free it, then `--park` |
| `battery_low` | Charge. The motor boards switch themselves off soon after |
| `motor_board_lost` | Check the board is on and its serial wires |
| `gyro_lost` | Check the I2C wires |
| `wheels_stuck` | Free the wheels, or check both hall wires |
| `drive_timeout` | It could not finish the leg: check the gyro, `gyro_sign` and the wheel directions |
| `no_mission`, `no_position` | The rover restarted; start the survey again |
| `geofence violation` | The plan leaves the field in `--config`; fix the config |
| `log_failed` | The ESP32's flash is full; copy and delete old `rover_*.jsonl` files |
| `the rover restarted` | Skip the rover program (see *Load it*), then copy the readings: `uvx mpremote cp :rover_<mission>.jsonl .` |

**One gap to know about:** if the rover restarts with the probe down *and* the top switch is stuck closed, it will believe the probe is up. Look at the probe before every start.

## Tests

```powershell
uv run pytest tests/rover_lite -q
```

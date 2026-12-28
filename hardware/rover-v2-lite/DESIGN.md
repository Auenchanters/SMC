# AgriRover v2-lite: low-cost four-wheel prototype

Written 2026-12-28. Status: **four wheels chosen by the owner on 2026-12-28. No hardware bought or built;** the software is written and laptop-tested. Build steps: [BUILD_PLAN.md](BUILD_PLAN.md). Wiring and use: [README.md](README.md).

Parent design: `hardware/rover-v2/` in [apchow/SMC](https://github.com/apchow/SMC). The production design is now [`hardware/rover-v3/`](../rover-v3/DESIGN.md) (34 kg, about $3,145 in parts); this is the cheap prototype to learn from first, not a replacement for it. Not chosen: [the three-wheel version](DESIGN-three-wheel.md). Numbers marked [A] are assumptions to check on the bench.

**See it in 3D:** open [model/rover-3d.html](model/rover-3d.html) in a browser. It is drawn to scale from [model/model.mjs](model/model.mjs), which also computes the weight and balance below.

## 1. Intent

Build the cheapest rover that can drive between tomato beds on uneven ground, push a real probe into real soil, and send readings the existing software accepts.

- **Goals:** real readings; about 175 N of usable push; the v2 data format; money spent only after the previous test passes.
- **Non-goals:** dock, unattended running, rain, cameras, lidar, GPS, water cleaning.
- **Never cut:** the rover's weight, a real soil probe, fuses, the kill plug, and the reason given for each failed probe.

## 2. Approaches considered

| Approach | Parts, with contingency | Trade-off |
|---|---|---|
| Small demo kit | about $266 | Too light: 3 to 5 kg [A] pushes 23 to 39 N; moist soil needs 42 N |
| v2 with features removed | roughly ₹1 to 1.5 lakh (guess) | Closest to v2, but the money proves nothing extra |
| Three wheels, one hoverboard | about ₹12,000 | Stops at 10 to 20 mm clods; needs raked lanes |
| **Four wheels, two hoverboards (chosen)** | **about ₹16,400** | Handles uneven ground; needs the rocker frame |

The first four-wheel estimate was ₹23,000. The savings found for the three-wheel version that do not depend on wheel count are now included here.

## 3. Workarounds

| v2 part | v2-lite |
|---|---|
| 4 hub motors, 2 controllers | **2 dead hoverboards:** 4 motor wheels, 2 dual motor boards, axle clamps |
| LiFePO4 pack, BMS | **3 used 12 V 7 Ah UPS batteries** in series; their 7.2 kg is also useful weight |
| Raspberry Pi 5 and MCU | **ESP32 running MicroPython;** planning stays on the laptop, over Wi-Fi |
| Belt axis, stepper, bellows | **Car power-window mechanism** beside a drawer slide. Fallback: 12 V linear actuator |
| Cleaning station, time-of-flight sensor | **Spring-loaded stripper foot** that finds the surface and wipes the rods |
| Axis position sensor | Magnet sensor on a badge reel |
| Contactor and emergency stop | **Kill plug on a red pull-cord** in the shared negative wire |
| 36 to 12 V converter | 12 V taken from the lowest battery |
| RTK GNSS | Painted stake at each lane start, wheel counts, gyro |

**Rejected:** reusing the hoverboards' lithium packs (fire risk); the ₹100 circuit-board moisture sensor (snaps in dry soil); a rigid four-wheel frame (one wheel lifts, losing grip and push).

## 4. Numbers

| | v2 | v2-lite |
|---|---|---|
| Mass | 22.4 kg | **about 31 kg [A]**, of which the guards are about 4 kg. The earlier 24.7 kg guessed the frame too light. A two-person lift |
| Usable push, probe centred | 175 N | about 240 N at 31 kg; the motor is still cut at 175 N |
| Push needed at 60 mm, moist / dry | 42 / 106 N | same |
| Wheel diameter | 216 mm, air-filled | 165 mm, solid (216 mm if an off-road model turns up) |
| Step it can climb | 54 mm | about 41 mm |
| Belly clearance | 150 mm | 150 mm; the rocker brackets drop the axles to 82 mm |
| Track / wheelbase | 335 / 300 mm | same |
| Height limit | 650 mm | 650 mm, so the window rail can be at most about 480 mm |
| Probe cycle | 29 s | about 15 to 20 s [A]; about 40 s with the fallback actuator |
| 60-probe survey | 47 min | about 35 min [A]; about 57 min with the fallback actuator |

Window mechanism: a [comparable motor](https://www.robotshop.com/products/power-window-motor-with-coupling-right) gives an estimated 115 to 145 N steady and 400 to 500 N locked, before friction, on a 20 to 25 mm drum [A]. Dry soil needs 106 N, so the margin is thin.

## 5. Layout

```
 side view                              top view
       window rail (top under 650 mm)   ┌──────────────────┐
        │ │                             │ battery │ battery│ front
   ESP32│ │ drawer slide                │  ┌────────────┐  │
  ┌─────┤ ├──────┐ body                 │  │  open bay  │  │
  │ bat │ │ bat  │                      │  │   probe    │  │
  └──┬──┴┬┴───┬──┘ belly 150 mm         │  └────────────┘  │
   ==o===╪====o==  rocker beam          │ battery │ ESP32  │ rear
   (O)   ╽   (O)   wheels               └──────────────────┘
 ────────────────── ground
```

- **Rocker:** one steel beam per side carries two wheels and pivots on an M12 bolt in line with the probe. A flat bar across the front, pivoted at its centre, joins both beams and keeps the body at their average angle.
- **Balance-bar joints: pins in slots, not rod-end links.** The V3 audit found that V2's links had to stretch about 8 mm when one wheel climbs a 100 mm step, so they would bind or bend. A smooth 10 mm pin on each end of the bar slides in a slot on the end of each beam instead.
  - **Put the bar at the same height as the rocker pivots (180 mm), across the front, 200 mm ahead of them.** Height matters more than anything else here: at that height the pins slide 4.5 mm each way. Above the front box, where it was first drawn, they would slide 34 mm and jam.
  - Slot 26 mm long. Leave 9 mm of free movement along each pin; it needs 7.4 mm.
  - Rubber stops at 12 degrees. A 100 mm step uses 9.8. Grease the slots, and check them for wear after every field day.
- **Guards:** a 19 mm tube roll cage protects the tall probe rail, a 22 mm bull bar takes knocks before the wheels and balance bar do, and 3 mm skid plates cover the bottom of both boxes. The cage also braces the rail against the push.
- **Balance:** stand the rover on a pipe under the probe line and move batteries or bricks until it balances within 15 mm.
- **Probe travel:** tips park at 150 mm, level with the belly, and go to 60 mm deep, plus 20 mm for low ground.
- **Stripper foot:** a plate with a 3 mm rubber wiper, held at the rod tips by two light springs. A microswitch closes when it meets the soil. At least 60 mm of rod must stay exposed below the compressed foot.

## 6. Electronics and safety

```
 kill plug in the common negative
 B1 + B2 + B3 (36 V) ─ 30 A fuse ─┬─ motor board A (left wheels)
                                  └─ motor board B (right wheels)
 B1 only (12 V) ─ fuse ─┬─ BTS7960 ─ window motor
                        ├─ soil probe ─ RS485 ─┐
                        └─ 5 V ─ ESP32 ◄───────┘ ─ Wi-Fi ─ laptop
                                   └─ 2 serial links ─ boards A and B
```

- **Kill plug:** an XT60-class connector. Someone walks beside the rover within reach of the cord on every run.
- **Link loss:** the ESP32 stops the wheels after 500 ms without a laptop message. The motor boards stop on their own serial timeout.
- **Never drive with the probe down:** wheels stay locked unless a limit switch at the top of the rail confirms the probe is parked. The depth string alone is not trusted, because a snapped string also reads zero.
- **Push limit:** cut the window motor at the current that matched 175 N on the scale. A locked window motor can draw close to 28 A, so never hold it stalled.
- **Low battery:** end the mission at 34.5 V. The motor firmware powers off by itself at about 33.7 V, so the rover must stop first.
- **Batteries:** reject any that are swollen, leaking, or under 12 V after a day's rest. Charge each one separately with the kill plug out and the series links removed.
- **Motor firmware is GPL-3.0.** The SMC rules require the team's agreement before using GPL software. It runs on its own chip and is never copied into the SMC repo, but **the team must still say yes first.**
- **Hoverboards:** both the same model, each with a **single main board** and an STM32F103 or GD32F103 chip, to suit [the firmware](https://github.com/EFeru/hoverboard-firmware-hack-FOC).

## 7. Data the software receives

One JSON line per probe: `utc, t_mono, x, y, depth_m, vwc, status, reason, probe_id`. The status words match the `readings` table in `docs/PRODUCTION_PLAN.md`.

| Reason | How it is detected | Status |
|---|---|---|
| `null` | full depth, valid reading | `ok` |
| `retry_shifted` | worked on the second try, 50 mm further on | `ok` |
| `stalled_hard_soil` | current limit reached and depth has stopped | `failed_hard_soil` |
| `sensor_invalid` | reading out of range, or probe not back to its clean-air value | `misread` |
| `surface_too_low` | foot switch not pressed by 20 mm below level | `dropped` |

## 8. Parts list

Quoted prices are web listings seen on 2026-12-28; recheck before buying.

| # | Part | ₹ | Basis |
|---|---|---|---|
| 1 | 2 dead hoverboards at 2,000 | 4,000 | Quoted: [OLX](https://www.olx.in/en-in/items/q-hoverboard), few ads |
| 2 | 3 used 12 V 7 Ah batteries at 300 | 900 | Estimate; [scrap value](https://scraprates.in/lucknow/ups-battery-scrap-price) is under 200 each |
| 3 | WagonR window mechanism with motor | 1,625 | Quoted: [Autoretails](https://autoretails.com/product/https-autoretails-com-product-power-window-regulator-maruti-wagonr-12/), old page |
| 4 | Soil probe, RS485, REES52 RS7218 | 1,599 | Quoted: [REES52](https://rees52.com/products/soil-moisture-sensor-rs485-snpk-high-accuracy-modbus) |
| 5 | BTS7960 driver | 297 | Quoted: [Robu](https://robu.in/product/double-bts7960-43a-h-bridge-high-power-stepper-motor-driver-module/) |
| 6 | ESP32 | 405 | Quoted: [techiesms](https://techiesms.com/product/esp32-development-board-doit-devkit-v1/) |
| 7 | RS485, gyro and magnet sensor modules | 300 | Estimate |
| 8 | 12 to 5 V converter | 100 | Estimate |
| 9 | ST-Link programmer | 250 | Estimate |
| 10 | Kill plug, cord, fuses | 250 | Estimate |
| 11 | Steel, bolts, bearings, slotted ends and pins, drawer slide, welding | 2,500 | Estimate |
| 12 | Roll cage, bull bar, skid plates: tube, plate and welding | 600 | Estimate |
| 13 | Wire, connectors, lunchbox enclosure | 400 | Estimate |
| 14 | Stripper foot and two microswitches | 100 | Estimate |
| 15 | 12 V battery charger | 350 | Estimate |
| | **Subtotal** | **13,676** | 5,750 of it is estimates |
| | Contingency, 20% | 2,735 | |
| | **Total** | **16,411** | |

- **If the window mechanism fails its test:** a [linear actuator](https://zbotic.in/product/stroke-length-dc12v-300mm-12mm-350n-putter-electric-linear-actuator/) adds 3,476, for a total of about ₹20,600.
- **If no suitable hoverboards turn up:** new wheels and controllers add about 9,400 before contingency. Confirm the controllers support reverse; the rover cannot turn without it.

## 9. Main risks

1. **Window mechanism push:** thin margin in dry soil. Tested first, for about ₹3,600.
2. **Hoverboard compatibility:** ask for a photo of the inside before paying.
3. **Small solid wheels** sink and slip more in loose soil. Prefer hoverboards with 8.5-inch off-road tyres.
4. **Cheap probe:** rod material, count and length are unconfirmed. Ask the seller; otherwise buy the ₹3,037 [DFRobot SEN0600](https://evelta.com/rs485-modbus-rtu-soil-temperature-and-moisture-sensor-for-arduino-ip68-5-30v/).
5. **Wheels held from one side.** Hoverboard motors hang on a single stub axle, which V3 rejects for a production machine. Acceptable at walking pace; check the clamps after every run.
6. **Depth is 60 mm,** below the v2 brief's 100 mm. Call the result a surface-moisture survey. Dry days only.

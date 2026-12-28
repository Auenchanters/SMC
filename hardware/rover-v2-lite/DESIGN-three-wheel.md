# AgriRover v2-lite: three-wheel minimum-cost prototype

Written 2026-12-28. Status: **not chosen.** The owner picked four wheels; see [DESIGN.md](DESIGN.md). Kept as the cheapest option for raked, flat lanes.

Parent design: `hardware/rover-v2/` in [apchow/SMC](https://github.com/apchow/SMC). Numbers marked [A] are assumptions to check on the bench.

## 1. Intent

The cheapest rover that can drive a straight lane on prepared ground, push a real probe into real soil, and send readings the existing software accepts.

- **Goals:** real readings; about 175 N of usable push; the v2 data format; money spent only after the previous test passes.
- **Non-goals:** rough ground, steep slopes, turning inside a lane, rain, dock, cameras, GPS.
- **Not cut, on purpose:** the rover's weight, a real soil probe, fuses, a physical kill switch, and the reason given for each failed probe. Without these it is either unsafe or proves nothing.

## 2. Approaches considered

| Approach | Parts, with contingency | Trade-off |
|---|---|---|
| Four wheels, two hoverboards | about ₹23,000 | Better on rough ground; needs the rocker frame |
| **Three wheels, one hoverboard (proposed)** | **about ₹12,000** | Three wheels always touch the ground, so no rocker; weaker grip and climbing |
| Hand-pushed cart, no motors | about ₹9,000 (rough) | Real readings, but not a rover. It is a stage of the build here (gate G2) |

## 3. What changed from the four-wheel version

| Was | Now | Side effect |
|---|---|---|
| 2 hoverboards | **1 hoverboard** drives the two front wheels | Half the motors, one motor board |
| Rocker beams, pivots, differential bar | **One rigid frame** on three wheels | The body tilts more over clods |
| - | **Scrap child's bicycle fork and 12-inch wheel** as the swivelling rear wheel | A big air-filled wheel for little money |
| Linear actuator, 12 mm/s | **Car power-window mechanism** | Much faster, so far less motor heating; push must be proven at G1 |
| New batteries | **3 used UPS batteries** | Even at 40% health they give about 50 Wh; a survey needs about 32 Wh |
| 36 to 12 V converter | **12 V taken from the lowest battery** | Charge each battery separately, or they drift apart |
| SD card module | ESP32's own flash memory | Enough for thousands of readings |
| Emergency stop and contactor | **Kill plug on a red pull-cord** in the shared negative wire | One pull cuts everything |
| ₹3,037 probe | ₹1,599 probe | Rod material and count are not stated by the seller |

## 4. Numbers

| | Four-wheel | Three-wheel |
|---|---|---|
| Mass | 24.7 kg [A] | 21.2 kg plus 3.5 kg of bricks or water = 24.7 kg [A] |
| Usable push | 175 N | about 175 N (151 N without the bricks) |
| Push needed at 60 mm, moist / dry | 42 / 106 N | same |
| Steepest slope | about 24 deg | about 15 deg |
| Side slope before tipping | 42 deg | about 29 deg |
| Hard step from standstill | about 41 mm | **about 10 to 20 mm** |
| Overall length | about 570 mm | about 710 mm |
| Space to turn on the spot | - | **about 0.65 m radius, so turn at the field edge** |
| Probe cycle | about 40 s | about 15 to 20 s [A] |
| 60-probe survey | about 57 min | about 35 min [A] |

Window mechanism: a [comparable motor](https://www.robotshop.com/products/power-window-motor-with-coupling-right) is listed at about 2.9 N m rated and 10 N m locked. On a 20 to 25 mm cable drum [A] that is about 115 to 145 N rated and 400 to 500 N locked, before friction. Dry soil needs 106 N, so **the margin is thin**.

## 5. Layout

```
 top view (front is left)
   wheel ▓▓                       distances from the probe:
  ┌──────┴──────────────┐           front axle   150 mm ahead
  │ ESP32 │  battery    │           rear swivel  300 mm behind
  │ motor │ ┌─────────┐ ├────┐
  │ board │ │  probe  │ │    ◯══   bicycle fork and wheel,
  │       │ └─────────┘ ├────┘     free to swivel
  │       │  battery    │
  └──────┬──────────────┘           third battery: move it to
   wheel ▓▓                         balance at the probe
```

- **Balance point at the probe.** Put the rover on a pipe and shift the third battery and bricks until it balances within 15 mm of the probe. This decides the usable push.
- **Rear swivel 300 mm behind the probe.** The wheel needs about 180 mm of swing space; any closer and it hits the probe bay.
- **Probe bay about 120 mm wide,** so batteries fit on both sides between the wheels. Belly at 150 mm.
- **Probe drive:** window rail upright, probe on the glass carriage, a drawer slide beside it to take sideways load. The rover must stay under 650 mm tall, so the rail can be at most about 480 mm. Measure before buying.
- **Stripper foot, depth reel and data format:** as in Sections 5 and 7 of [the four-wheel version](DESIGN.md). Probe rods must have at least 60 mm exposed below the foot.
- **Grip:** wrap the smooth hoverboard tyres in strips of old bicycle tyre.

## 6. Electronics and safety

```
 kill plug in the common negative
 B1 + B2 + B3 (36 V) ─ fuse ─ hoverboard board ─ 2 motors
 B1 only (12 V) ─ fuse ─┬─ BTS7960 ─ window motor
                        ├─ soil probe ─ RS485 ─┐
                        └─ 5 V ─ ESP32 ◄───────┘ ─ Wi-Fi ─ laptop
                                   └─ serial ─ hoverboard board
```

- **Kill plug:** a connector rated for the full motor current. The cord must be reachable while walking beside the rover, and someone walks beside it on every run.
- **Link loss:** the ESP32 stops the wheels if the laptop goes quiet; the motor board stops if the ESP32 goes quiet.
- **Push limit:** cut the window motor at the current that matched 175 N on the scale. A locked window motor can draw close to 28 A, so never hold it stalled.
- **Batteries:** reject any that are swollen, leaking, or under 12 V after a day's rest. Charge each one separately with the kill plug out and the series links removed. Do not reuse the hoverboard's lithium pack.
- **Hoverboard:** needs a **single main board** with an STM32F103 or GD32F103 chip, for [this firmware](https://github.com/EFeru/hoverboard-firmware-hack-FOC) (GPL-3.0: review before selling a product). Get a photo of the inside before paying.

## 7. Parts list

Quoted prices are web listings seen on 2026-12-28; recheck before buying.

| # | Part | ₹ | Basis |
|---|---|---|---|
| 1 | 1 dead hoverboard | 2,000 | Quoted: [OLX](https://www.olx.in/en-in/items/q-hoverboard), few ads |
| 2 | 3 used 12 V 7 Ah batteries at 300 | 900 | Estimate; [scrap value](https://scraprates.in/lucknow/ups-battery-scrap-price) is under 200 each |
| 3 | WagonR window mechanism with motor | 1,625 | Quoted: [Autoretails](https://autoretails.com/product/https-autoretails-com-product-power-window-regulator-maruti-wagonr-12/), old page |
| 4 | Soil probe, RS485, REES52 RS7218 | 1,599 | Quoted: [REES52](https://rees52.com/products/soil-moisture-sensor-rs485-snpk-high-accuracy-modbus) |
| 5 | BTS7960 driver | 297 | Quoted: [Robu](https://robu.in/product/double-bts7960-43a-h-bridge-high-power-stepper-motor-driver-module/) |
| 6 | ESP32 | 405 | Quoted: [techiesms](https://techiesms.com/product/esp32-development-board-doit-devkit-v1/) |
| 7 | RS485, gyro and magnet sensor modules | 300 | Estimate |
| 8 | 12 to 5 V converter | 100 | Estimate |
| 9 | ST-Link programmer | 250 | Estimate |
| 10 | Kill plug, cord, fuses | 250 | Estimate |
| 11 | Scrap steel, bolts, drawer slide, some welding | 1,200 | Estimate |
| 12 | Scrap child's bicycle fork and wheel | 200 | Estimate |
| 13 | Wire, connectors, lunchbox enclosure | 400 | Estimate |
| 14 | Stripper foot | 100 | Estimate |
| 15 | 12 V battery charger | 350 | Estimate; missing from the four-wheel list |
| | **Subtotal** | **9,976** | 4,050 of it is estimates |
| | Contingency, 20% (more salvage, more surprises) | 1,995 | |
| | **Total** | **11,971** | |

**Borrow list:** batteries, charger, ST-Link, and a window mechanism from a scrapyard at about half price. If all four work out, the subtotal is about ₹7,700.

## 8. Build order: spend only after each pass

| Gate | Do | Pass | Spend before contingency |
|---|---|---|---|
| G0 | Push three 3 mm rods 60 mm into a bucket of field soil on a bathroom scale, moist and dry | Dry push under about 11 kg on the scale (106 N). At 11 to 15 kg, use the linear actuator instead of the window mechanism. Over 15 kg, stop and redesign | about 0 |
| G1 | Window mechanism, foot and ESP32 on a bench frame, pushing **dummy rods** | Reaches 150 N on the scale 20 times; then 100 soil cycles, 95% success moist and 60% dry; motor stays touchable | about 3,600 |
| G2 | Buy the probe and hoverboard, build the frame, **push it by hand down a lane** | Both wheels spin; 20 valid field readings | about 6,400 |
| G3 | Drive under power | 100 m straight within 0.10 m; turns at the field edge; stops when Wi-Fi is cut; kill plug works | 0 |
| G4 | Full survey, 10 x 20 m plot | 60 probes in 60 min; 95% valid records | 0 |

If the window mechanism fails G1, a [350 N linear actuator](https://zbotic.in/product/stroke-length-dc12v-300mm-12mm-350n-putter-electric-linear-actuator/) adds ₹3,476 and the total becomes about ₹16,000.

## 9. Main risks

1. **Window mechanism push.** Built to lift glass, with a thin margin in dry soil. G1 settles this for about ₹3,600.
2. **Clods and ruts.** Only two small wheels drive, so it can get stuck on a hard lump of 20 mm. Rake the lanes before a run.
3. **Cheap probe.** Rod material, count and length are unconfirmed. Ask the seller first; otherwise buy the ₹3,037 DFRobot one.
4. **Used batteries** vary. Test each by running a 12 V bulb and timing it.
5. **Depth is still 60 mm,** so this is a surface-moisture survey. Dry days only.

## 10. Growing it later

The probe unit, ESP32, data format and front wheels all carry over to the four-wheel version. That upgrade needs a second hoverboard of the same model and a new rocker frame.

# AgriRover Mini: design

**Status:** a design only. No hardware has been bought or built, and there is no firmware for it. Numbers marked **[A]** are assumptions to measure first. Sizes, weights and forces come from [model/model.mjs](model/model.mjs); change them there.

## 1. Intent

A rover small enough to drive between narrow crop rows, stop, push a moisture probe 60 mm into the soil, and send the reading to the SMC software. [rover-v2-lite](../rover-v2-lite/DESIGN.md) is too big for narrow rows, and stays as the low-cost prototype for wide ones.

**It fits:** rows with at least 200 mm of clear gap at wheel height, such as most vegetables, maize, cotton and sugarcane.

**It does not fit every crop:**

- Wheat rows of 200 to 225 mm are tight: leaves narrow the gap. Measure the clear gap first.
- Not for flooded rice, scattered-seed crops, or closely planted onions and garlic.

## 2. Approaches considered

| | Approach | Verdict |
|---|---|---|
| A | Heavy rover that pushes with its weight alone | 106 N in dry soil needs about 13.5 kg. In a 160 mm wide body that is mostly batteries, stacked high, so it tips sooner. Rejected. |
| B | Light rover held down by two corkscrew anchors | **Chosen.** 7.6 kg pushes far enough in moist soil; the corkscrews add the rest in dry soil. |
| C | Hammer or drill the probe in | Lighter still, but it disturbs the soil being measured and wears the probe. Rejected. |

## 3. Numbers

| | Value | Basis |
|---|---|---|
| Size, length × width × height | 346 × 158 × 260 mm | measured from the 3D model |
| Width with the front axle at full swing | 174 mm | measured from the 3D model |
| Weight | about 7.6 kg | plates calculated, bought parts **[A]** |
| Push from weight | 59 N | 80% of the weight |
| Push needed at 60 mm | 42 N moist, 106 N dry | **[A]**, from [rover-v1](../rover-v1/DESIGN.md) |
| Anchors must hold in dry soil | 47 N in total | 106 less 59 |
| Soil strength that takes | 6.2 kPa along the corkscrews | **[A]**, never tested |
| Lift motor torque | 0.13 Nm | at 106 N, 25% screw efficiency **[A]** |
| One probe, start to finish | about 35 s | 200 rpm **[A]**, plus 3 s to read |
| Drive torque per wheel to climb a 25 mm step | about 0.9 Nm | estimate: a quarter of the weight on a 46 mm arm |
| Starts to tip sideways | 18° | calculated; the front axle is still swinging |
| Goes over sideways | 27° | calculated; the axle is on its stops |
| Goes over lengthways | 43° | calculated |
| Circle swept when turning on the spot | 381 mm | calculated |

**Limits that follow from these:**

- **It cannot turn round inside a 200 mm gap.** It turns at the row ends, or reverses out.
- **Keep it off side slopes steeper than about 10°.** Bumps use up the rest of the 18°.
- The model check drives it over 20 mm clods: the front axle swings 8.9° of its 10°. Much bigger clods under one front wheel will lift a wheel.

## 4. Layout

```
 side view                                front view

        ┌──────┐ belt cover                 ┌────┐
  ┌ESP32┤ lift ├drivers┐                    │    │
  ├─────┤      ├───────┤                   ┌┴────┴┐
  │ bat │ │||│ │  bat  │                   │      │
  └──┬──┤ │||│ ├───┬───┘                 █─┤ axle ├─█
   (O)  └──╽───┘  (O)                    █ └──────┘ █
  ───────────────────── ground           ─── 158 ────
   rear           front
```

- **Wheels:** four 110 mm off-road wheels, each with its own worm-gear motor. A worm gear holds the wheel still when the power is off.
- **Axles:** the rear axle is fixed and the front one pivots 10° each way onto rubber stops, so all four wheels stay down. There are no rockers or balance bar, because there is no room for them.
- **Batteries:** two 12 V 4.5 Ah sealed lead-acid, one at each end, so the weight is centred on the probe.
- **Lift:** one motor and a belt turn two lead screws, one each side of the probe. They carry the push straight down without bending.
- **Probe:** three 70 mm rods. A spring foot with a rubber wiper meets the ground first and cleans the rods on the way out. It parks 45 mm above the ground.
- **Corkscrew anchors:** one 42 mm in front of the probe and one 42 mm behind, on the same carriage, so they pull the probe straight down. Each turns once per 12 mm of depth, so it screws in rather than drilling.

## 5. One probe

1. Stop, and lock the wheels.
2. Lower the carriage until the foot switch closes.
3. Turn the lift and the anchors together, 12 mm per anchor turn, to 60 mm.
4. Read the moisture.
5. Reverse both, and drive only once the top switch says the probe is parked.

If the depth stops increasing, or the body lifts, the anchors have slipped. The rover backs out and reports "soil too hard"; it never saves a moisture value from a probe that did not reach full depth. The record is the same as [rover-v2-lite's](../rover-v2-lite/DESIGN.md#7-data-the-software-receives):

| Reason | Detected by | Status |
|---|---|---|
| `null` | full depth, valid reading | `ok` |
| `stalled_hard_soil` | current limit reached, depth stopped, or body lifted | `failed_hard_soil` |
| `sensor_invalid` | reading out of range | `misread` |
| `surface_too_low` | foot switch still open 10 mm below level | `dropped` |

## 6. Safety

- **Kill plug** on a red cord at the back, in the main battery line. Someone walks within reach of it on every run.
- **Wheels stop** after 500 ms without a message, and stay locked unless the top switch confirms the probe is parked.
- **Keep fingers clear of the corkscrews.** The tower covers them when parked; they are exposed while probing.

## 7. Risks, and what to test before buying the rest

1. **Corkscrew grip.** The design depends on it in dry soil. Screw two into the driest soil on the plot, 84 mm apart, and pull up with a luggage scale: **together they must hold at least 47 N (4.8 kg)**, and preferably twice that.
2. **Do the anchors change the reading?** They loosen soil 42 mm from the probe. Take ten readings with them and ten without, side by side in the same soil.
3. **Probe push.** Press the real probe in by hand on a bathroom scale, in moist soil and in dry.
4. **Clear gap.** Slide a box 175 mm wide and 260 mm tall along the real rows. If leaves catch it, the rover will too.
5. **Weight.** Weigh the batteries and motors on arrival. Every extra kilogram high up makes it tip sooner.

There is no parts list with prices yet. Tests 1 to 4 need only corkscrews, the probe, a scale and a cardboard box.

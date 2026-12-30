# AgriRover V5: design

Back to [README.md](README.md). A design on paper: nothing has been bought or built.

## 1. V4 and V5, side by side

| Item | V4 | V5 |
|---|---|---|
| Length x width (mm) | 597 x 392 | 597 x 392 |
| Height (mm) | 684 | 439 |
| Weight (kg) | 33.6 | 33.5 |
| Probe depth (mm) | 100 | 100 |
| Lane needed (mm, of a 600 mm lane) | 591 | 591 |
| Time per probe stop (s) | 26.7 | 26.7 |
| Tipping angle, sideways and lengthways (degrees) | 38, 39 | 40, 40 |

The two weights are not measured the same way. V4's list is an estimate that leaves out some drawn metal. V5's metal is weighed from the drawing, so it cannot drift from the design.

V4 figures come from `node hardware/rover-v4/model/check.mjs`, V5 figures from `node hardware/rover-v5/model/check.mjs`.

## 2. What changed and why

- **Two-stage lift.** V4 uses one tall screw column, which makes the rover 684 mm high. V5 hides two telescoping stages inside the body. Each stage moves half of the 322 mm travel. The force on the screw doubles, so the screw pitch halves from 4 mm to 2 mm and the motor torque stays about the same.
- **One curved cover.** The roof line is a single curve from the tail, over the lift, to a thin nose. The curve is in `model.mjs`, so the check tests the real shape. Everything under the cover clears it by at least 2 mm.
- **Cool white paint, a small fan and finned boxes.** Without them the electronics overheat. See section 3.
- **Hollow rocker beams.** Each beam is a milled tub with a bonded 3 mm lid, solid at the pivot, the slider slot and the wheel brackets. The outside size is unchanged. An open I-section was rejected because it twists too much.
- **Thinner sheet.** Side plates are 3 mm, floors, lids and inner walls 2 mm. The wheel brackets are aluminium, not steel, and the balance bar is hollow.
- **Lower push limit.** The lift stops at 240 N instead of 280 N. A 280 N push could lift the wheels, because only about 263 N of the rover's weight is usable. Hard dry crust needs 228.8 N.
- **GNSS antenna** under the plastic roof. **Emergency stop** on top, in reach.

Do not make it much lighter: the rover's weight is what pushes the probe in. Below about 31 kg a 240 N push would lift the wheels.

## 3. Heat

`node hardware/rover-v5/model/heat.mjs` works out the temperatures on a 50 degree C day in full sun. The boxes may reach 75 degrees C.

| Design | Hottest box (degrees C) | Margin |
|---|---|---|
| Yellow paint, vents only | 79.6 | -4.6 |
| White paint, vents only | 75.8 | -0.8 |
| **White paint and a 25 m3/h fan (chosen)** | **67.4** | **7.6** |

If any one assumption is 30% worse, the chosen design still stays under the limit, by 2.6 degrees or more. The battery is not in this calculation.

## 4. Lift parts

`node hardware/rover-v5/model/lift_parts.mjs` sizes them for a 240 N push with a shock factor of 1.5. Ratings and their sources are in the file.

| Part | Safety factor | Needed |
|---|---|---|
| 15 mm GT 3M belt, steel cord, 18-tooth pulleys | 1.99 | 1.5 |
| 12 x 2 mm ball screw nut | 10.5 | 2 |
| Housing: 4 x MGN12C rail blocks | 10.7 | 2 |
| Carriage: 2 x MGN12H rail blocks | 2.7 | 2 |
| Aluminium stage, 60 x 24 x 3 mm | 26 | 2 |

The belt stretches about 0.6 mm at full push, which is the depth error to expect.

## 5. What to prove before building

- **Heat.** It is a hand calculation. Do a soak test, and measure the battery bay too.
- **Side plates.** V3 worked out a margin of 8.17 for 5 mm plates. Scaled by thickness squared, 3 mm gives about 2.9. That is a scaled figure, not a new stress calculation.
- **Belt.** Ask the supplier whether steel cord may run on 18 teeth, and confirm the 756 N rating.
- **Bonded beam lid.** Test one beam to failure. The sums assume the lid carries its full share.
- **Bought parts.** Their weights are V3's estimates. Weigh them.
- **Sideways probing.** The lift fills the space V3 kept for moving the probe sideways.
- **GNSS reception** through the cover.
- **Fan filter.** Dust will slow the fan. The heat result allows for 30% less air, not for a blocked filter.

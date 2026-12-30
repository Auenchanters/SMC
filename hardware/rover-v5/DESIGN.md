# AgriRover V5: design

Back to [README.md](README.md). A design on paper: nothing has been bought or built.

## 1. V4 and V5, side by side

| Item | V4 | V5 |
|---|---|---|
| Length x width (mm) | 597 x 392 | 597 x 392 |
| Height (mm) | 684 | 446 |
| Weight (kg) | 33.6 | 34.44 |
| Probe depth (mm) | 100 | 100 |
| Lane needed (mm, of a 600 mm lane) | 591 | 591 |
| Time per probe stop (s) | 26.7 | 26.7 |
| Tipping angle, sideways (degrees) | 38 | 39.2 |
| Tipping angle, lengthways (degrees) | 39 | 39.6 |

Tipping angle is the slope the rover can sit on before it tips over. A higher number is better.

V5 is 446 mm high because the emergency stop button is the highest part. The cover top is at 424 mm.

V4 figures come from `node hardware/rover-v4/model/check.mjs`, V5 figures from `node hardware/rover-v5/model/check.mjs`.

## 2. What changed and why

- **Two-stage lift.** V4 uses one tall screw column, which makes the rover 684 mm high. V5 hides two telescoping stages inside the body. Each stage moves half of the 322 mm travel. The screw pitch halves from 4 mm to 2 mm, and the force on the screw doubles. The motor runs at the same speeds as V4, and the torque it needs stays about the same.
- **4 mm side plates** instead of 5 mm. This saves about 0.36 kg. The plate strength margin falls with the square of the thickness. The V3 margin of 8.17 falls to about 5.2 in the worst case. The 8.17 is from `hardware/rover-v3/CALCULATIONS.md` section 3. The 5.2 is that figure scaled, not a new stress calculation.
- **Closed cover.** One moulded plastic cover closes the top. It replaces V4's open, shaded boxes.
- **GNSS antenna** moved under the plastic roof, so its signal passes through plastic.
- **Emergency stop** stays on top, so it can still be reached.
- **Heavier overall.** V5 is about 0.8 kg heavier than V4. The cover adds 1.2 kg and the lift adds 0.4 kg. Removing V4's two roofs saves 0.45 kg and the thinner plates save 0.36 kg.

## 3. What to prove before building

These are open risks. None of them is tested yet.

- **Heat.** V4's open boxes now sit under a cover. The 50 degree C heat calculation has not been redone.
- **Belt.** The belt doubles the motion. It must carry the full push of 280 N. It has not been sized.
- **Bearing.** At full reach, the stage is held by only 55 mm of bearing.
- **Weight.** The margin is 0.06 kg under the 34.5 kg limit. The masses are estimates.
- **Push force.** The probe lift can push with 280 N, but the rover's usable weight is only about 270 N. A full push could lift the wheels, so the controller must stop below that. Hard dry crust needs 228.8 N, so there is still room. V4 has the same limit.
- **Space.** The lift now fills the space V3 kept for sliding the probe sideways.
- **GNSS reception** through the plastic cover is not tested.

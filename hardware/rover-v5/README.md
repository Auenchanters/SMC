# AgriRover V5

V4 with a low probe lift and a closed body: 446 mm tall instead of 684 mm, with the same 100 mm probe depth. The lift folds up inside the body in two stages, and one plastic cover closes the top. [DESIGN.md](DESIGN.md) says what changed, why, and what must be proven first.

**Status:** a design only. Nothing has been bought or built, and it has no firmware. [rover-v3](../rover-v3/README.md) is still the production-intent design that the simulator mirrors.

| | |
|---|---|
| ![Front](pictures/front.png) | ![Top](pictures/top.png) |
| ![Rear](pictures/rear.png) | ![Cover off, probing](pictures/probing.png) |

## Files

| File | What it is |
|---|---|
| `model/model.mjs` | Every size, weight and movement. Change the design here |
| `model/check.mjs` | Looks for clashes in 32 positions, and checks size, weight, tipping, strength and the lift |
| `model/selftest.mjs` | Breaks the design 13 ways and makes sure the check notices each one |
| `blender/export_parts.mjs` | Writes `parts.json`, the shapes Blender reads. Do not edit `parts.json` by hand |
| `blender/build.py` | Builds the detailed rover in Blender: cover, tyres, bolts, clamps, pictures |
| `blender/detail_check.py` | Checks that those added details stay inside the checked size and clear of the suspension |
| `blender/agrirover_v5.blend`, `.glb` | The finished 3D model, for Blender or Windows 3D Viewer |

## Check it

Needs Node.js 22 or later. Run from the repository root:

```powershell
node hardware/rover-v5/model/check.mjs
```

```powershell
node hardware/rover-v5/model/selftest.mjs
```

## Rebuild the 3D model and pictures

Needs Blender 5.3. After changing `model.mjs`, export the shapes, then build. The pictures take a few minutes without a graphics card.

```powershell
node hardware/rover-v5/blender/export_parts.mjs
```

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" --background --factory-startup --python hardware/rover-v5/blender/build.py -- hardware/rover-v5/blender front,top,rear,probing,save 0.7
```

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" --background --factory-startup --python hardware/rover-v5/blender/detail_check.py -- hardware/rover-v5/blender none 0.25
```

CI runs the Node.js checks. It does not have Blender, so rebuild the 3D files by hand after a change.

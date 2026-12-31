# AgriRover Mini

A small four-wheel rover that drives between crop rows with 200 mm or more of clear gap and measures soil moisture 60 mm down. [DESIGN.md](DESIGN.md) says why it looks like this, what it cannot do, and what to test first.

**Status:** a design only. Nothing has been bought or built, and it has no firmware yet.

## See it in 3D

Open [model/rover-3d.html](model/rover-3d.html) in Edge or Chrome: turn it, drive it over bumps, watch it probe, hide the crops, take it apart. [model/rover.glb](model/rover.glb) is the same model for Blender or Windows 3D Viewer, without the paint and mud.

## Change it

Every size and weight is in [model/model.mjs](model/model.mjs). After changing one, rebuild both files:

```powershell
node hardware/rover-mini/model/build.mjs
```

The build stops if parts would hit each other in any of 35 positions, or if the rover gets too wide, too heavy or too easy to tip. CI checks that the committed files match the model:

```powershell
node hardware/rover-mini/model/build.mjs --check
```

Do not edit `rover-3d.html` or `rover.glb` by hand.

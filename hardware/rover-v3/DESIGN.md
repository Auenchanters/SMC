# AgriRover V3 — Production-Ready Design Specification

AgriRover V3 is the manufacturing-intent successor to `hardware/rover-v2/`. Every number is derived from [`model.mjs`](model.mjs) and checked by [`audit.mjs`](audit.mjs) and [`calc.mjs`](calc.mjs) (`CALCULATIONS.md`).

## Why V3 Replaces V2

V2 was a concept illustration with hard manufacturing blockers identified in the principal-engineer sign-off audit:

| V2 Blocker | V3 Engineering Fix |
|---|---|
| Differential rod-end links stretched **+8.35 mm (+17%)** at 100 mm twist | **Slotted-yoke rigid differential**: GE10ES-2RS spherical pins sliding inside hardened 4140 longitudinal fork slots (±8 mm slot vs 4.09 mm arc) + ±6 mm pin axial float (vs 3.92 mm), EPDM dust boots, ±15° polyurethane bump stops. Link-length error: **0.00 mm**. |
| Front tyre collided with scan beam (`-0.09 mm`) at 100 mm twist | Wheelbase `340 mm`, scan beam at `x = +314..+338 mm` → **`36 mm` rest / `31.8 mm`+ twist** clearance *including* +10 mm mud pack. |
| Rocker beam BOM (`30×70`) hit body (`0 mm`) and tyre (`-0.5 mm`) | Solid CNC **6061-T6 15×65 mm** rocker bars (`10 mm` body gap, `16 mm` tyre gap, zero weld cracks). |
| Air knife needed `81.6 L/min` (`~378 W` elec) vs `8 W` budgeted | **0.6 L 8-bar Al air reservoir** + **25 W** filtered mini-compressor (`10 µm` pleated intake filter) pulsing **0.4 s blasts at 5 bar** (`~11.3 s` recharge while driving). |
| Clamped split PU wiper forced open `16.5 mm/side` by Ø36 mm head | **Side-sliding rod-only cleaning cartridge**: slides `+52 mm` clear during probe travel so Ø3.5 mm rod wipers never see the Ø36 mm probe head. |
| Water spray exit velocity `0.42 m/s` (dribble) | Dedicated **4-bar micro-diaphragm pump** + 3× Ø0.5 mm flat-fan nozzles → **`~8.5 m/s` real jet**. |
| Sealed box volumes could not fit hardware; open vents on front box | Separated, ≤78%-filled IP66 bays: rear 12S2P LFP (**461 Wh**), isolated front wet tank (**1.0 L baffled HDPE** + drain), isolated front dry finned FOC bay (**zero top vents**), top finned compute box (**CM5 + supercap UPS**). |
| Direct-drive NEMA 17 under-torqued 2–3×; single bellows `10.7:1` exposed top rail | **5:1 planetary geared NEMA 17 closed-loop stepper w/ brake** + **sealed 1204 ballscrew** (`280 N` push / `220 N` pull), dual-end bellows + stainless band cover, **500 N inline load cell** + Belleville compliance, **Ø3.5 mm 17-4PH H900 rods** (`294 N` single-rod buckling). |
| E-stop left probe, Y-rail, scan arms & pumps live | **Dual-pole E-stop contactor** cuts ALL motion/actuator rails; only isolated CM5 UPS stays alive for 10 s clean shutdown. |
| Electronics box hit `92–107°C` at `50°C` desert ambient | **Split white double-skin solar shade canopies** (+20 mm air gap), conduction-cooled external fins, industrial CM5 (`-20..+80°C`), rated `< 75°C` at `50°C` ambient. |
| Bare hoverboard single-shear hubs + 90 CPR Halls + no pivot cable path | **IP65 planetary geared hub motors**, double-supported Ø16 mm stub axles, **1000 CPR magnetic encoders**, foam-filled thorn-proof tyres, **hollow OD30/ID22 SS pivot tubes** with Igus Chainflex continuous-flex cables. |
| `anatomy --audit` skipped `solidClearances()` in V2 | `audit.mjs` runs **50+ automated checks** covering swept 3D collisions, linkage error, packaging fill, thermal ΔT, fault coordination, structural FoS, hydraulics, and `demo.yaml` lane/headland fit. |

## Agronomy & Honest Limits

- Default probe depth is **`100 mm`** (1.67× deeper than V2's 60 mm surface reading), reaching the upper feeder-root layer in drip-irrigated tomato beds. Deeper `150 mm` soft-soil sleeve is optional.
- Lane-centre probing still misses narrow drip wetted strips directly under plants (`research.md §7.1`). V3 reserves space inside the open bay (`x = ±105 mm`) for an optional extended `±120 mm` Y-rail kit (not yet verified for tip-over side load).
- **Pre-build status:** V3 is a verified parametric design and calculation baseline. **Do not cut metal** until completing the S0–S3 bench gates listed in Blueprint Sheet 3 (especially real desert crust cone-resistance testing, FreeCAD/SolidWorks full STEP CAD detailing with weld symbols/GD&T, and a 50°C soak test).

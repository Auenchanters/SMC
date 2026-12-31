# AgriRover V5 engineering review

**31 December 2026 · IDT · Hold field release and production fabrication.**

The replay and numerical studies are suitable for a supervised classroom demonstration. The first physical prototype should be a guarded force-and-depth rig, followed by a rolling chassis with ballast. Resolve the plate load path, single-needle snag, cleaning supply, traction and fan fault before committing to a field unit. The team has no measured service-life, waterproofing or autonomous-safety result from this review.

[Current competitors and software](ROVER_LANDSCAPE.md) · [V5 design](../hardware/rover-v5/DESIGN.md) · [Study source](../hardware/rover-v5/validation/) · [V5 scenario](../configs/scenarios/rover_v5.yaml)

## What was integrated

- On GitHub the November [soil-physics-and-blueprints branch](https://github.com/Auenchanters/SMC/pull/3) was already included through 95ed51a. At audit time its tip b38110c had zero unique commits and was 23 commits behind origin/main 803a52e.
- The [Vercel deployment](https://smc-simulator-eight.vercel.app/) had a newer model. Its 1,945,568-byte GLB matched [the teammate’s V5 branch](https://github.com/apchow/SMC/commit/50b3d516b6dd0e8b941b5675d4215779a65363a8) byte-for-byte, Git blob a64435a819a6c9f7f0a4c6038ef8617027d5bc04. This comparison establishes asset identity only. Local main was fast-forwarded 13 commits to 50b3d51, preserving existing work. The origin and deployment remain unchanged. The fork's unrelated main-branch examples and Mini work were outside this integration.
- The deployed site used a V5 asset with the older motion module. Its browser-local history differs from the local service's saved runs. Local V5 is explicitly selectable, so old runs retain their original rover. The new replay uses a two-stage lift and moves the wiper clear before lowering. At full nominal depth the probe travels 302 mm, the middle stage 151 mm and the wiper 52 mm. These are animation transforms. Local controls still assume 0.5 m/s and 0.8 rad/s. Wheel sinkage and terrain effects in the replay are visual.
- V5 is lower than V4, with the same nominal lane requirement. The hardware branch also includes separate Lite hardware, a controller, firmware and tests. It does not establish that a V5 rig has driven a survey. V5 has no validated autonomous hardware stack in this checkout.

## Mechanical results

**Clearance.** The V3 audit passed 45 checks. Lite checked 25 poses, V4 and V5 each checked 32. V5 reported 184 parts and caught all 14 deliberately introduced faults. The Blender sweep examined 260 visible objects with 0.1° increments. It found no flagged clashes, and measured 392.42 mm across tread details against 392 mm nominal. V5 is 597 × 392 × 439 mm with modeled full mass 33.55 kg. A 591 mm planned lane in 600 mm leaves **9 mm total additional allowance** after the model's clearance terms. Measure actual plants, tracking error, mud and tread. Nominal tyre-to-body clearance is 18 mm, pin engagement drops to 8.88 mm at full articulation, and the minimum under-cover clearance is 2.5 mm. Nominal probe depth is 100 mm with 20 mm extra stroke. At the 322 mm mechanical limit the stage foot is 38 mm above level ground and 81 mm of stage is retained. Tolerances, deflection and uneven ground can consume these gaps.

### Side plate and rocker

The load path from the outboard wheel through the pivot into the 3 mm plate is the main structural uncertainty. The existing [beam and shaft calculations](../hardware/rover-v5/model/model.mjs) give nominal yield ratios of 5.0 for the bar, 24.7 for the stub and 15.8 for the rocker. They omit the detailed joint, local contact, corrosion and load cycling.

The added [plate solver](../hardware/rover-v5/validation/plate.py) uses rectangular 12-degree-of-freedom Adini thin-plate elements and 3 × 3 quadrature, with three unknowns per node. It uses N and mm, E = 69 GPa, ν = 0.33 and a provisional 240 MPa yield value. Confirm the supplied product form, temper, direction, joining effects and certificate. [Hydro's 6061 data](https://www.hydro.com/globalassets/01-products--services/extruded-profiles/americas/ena-resources/alloy-data-sheets/hydro_2019_data_sheet_6061.pdf) concern extrusions. A cut plate needs its own specification.

The sheet runs from x = −105 to +135 mm and z = 150 to 272 mm. A 30 × 84 mm opening interrupts the front edge. The window case fixes the two vertical end edges wherever material exists. The alternate case assumes a fully rigid brace across x = 105 mm. Both may be too stiff for flexible joints. A 30 mm square proxy at z = 215 carries distributed transverse load and a linear gradient for the couple. No pivot hole, bushing contact, fasteners, residual stresses or real tunnel stiffness are resolved.

Use W = 329.12 N. The severe case combines 0.45 W/2 side force (74.05 N) at 215 mm with one 3× and one 1× wheel reaction at 71.5 mm lateral offset. With moments adding, this gives 39.45 N·m. Transferring the whole couple through one sheet is a sensitivity case. The actual split must be measured. The 5 mm option holds the load and geometry fixed to isolate stiffness. It would change mass and fit in a redesign.

| Load and support, 2 mm grid | Sheet | Maximum deflection | 95th percentile stress | Element-centre peak | 240 MPa / peak |
|---|---:|---:|---:|---:|---:|
| Side force only, window | 3 mm | 0.322 mm | 12.3 MPa | 21.0 MPa | 11.41 |
| Level vertical reaction couple, window | 3 mm | 0.808 mm | 35.9 MPa | 54.0 MPa | 4.44 |
| Side force plus half couple, window | 3 mm | 1.675 mm | 62.5 MPa | 110.2 MPa | 2.18 |
| Full, window | 3 mm | **3.029 mm** | **121.6 MPa** | **200.8 MPa** | **1.19** |
| Full, rigid brace | 3 mm | 2.131 mm | 109.8 MPa | 173.0 MPa | 1.39 |
| Full, window | 5 mm | 0.654 mm | 43.8 MPa | 72.3 MPa | 3.32 |
| Full, rigid brace | 5 mm | 0.460 mm | 39.5 MPa | 62.3 MPa | 3.85 |

**Interpretation.** The severe 3 mm case falls below a provisional 2× yield screen. Deflection reaches sheet thickness, outside reliable small-deflection theory. Use the contour to choose locations for strain gauges. Fracture prediction requires additional analysis. A thickened pickup or local doubler with load transfer to a crossmember deserves a nonlinear comparison against a 5 mm reference. Recheck the bar window and side envelope in CAD. The 2.5 mm roof gap is at a different location and direction, so the numbers cannot be subtracted to infer a collision.

**Numerical checks.** An independent pure-moment cantilever with ν = 0 gave 0.579710145 mm by both the analytical formula and solver. Rigid modes, force and moment equilibrium are checked at runtime. In the full window case the 8, 4 and 2 mm grids give 3.024, 3.028 and 3.029 mm. The last grid has 7,084 elements. Element-centre peaks still rise from 171 to 187 to 201 MPa. The 95th percentile is an unweighted statistic across elements. Resolve corner radii, contacts, fasteners and nonlinear behaviour before using local peaks for design.

**Lid and torsion.** Thin-wall closed and open section approximations for the longest 132 mm hollow run give about 0.13° and 7.79° of twist under the model's combined bump and skid torque. Treat the open section as a loss-of-lid sensitivity. The walls are relatively thick and restraint matters. No adhesive strength or cycles to delamination can be inferred. Require tested bonding procedures or a mechanically retained load path, including wet and hot samples.

### Terrain, grip and insertion

[Ride study](../hardware/rover-v5/validation/ride.py) ran 243 combinations. A 108 mm radius rolling circle clears a half-cosine ridge with 0.5 mm spatial sampling. A unilateral spring and damper carry one quarter of the mass with gravity and permit loss of contact. The grid combines 10/30/60 mm heights, 100/200/400 mm widths, 15/30/60 N/mm tyre rates and 0.1/0.25/0.4 damping ratios. A midpoint step of 0.25 ms changed peak force by at most 1.4% from 0.5 ms. No measured tyre curve, coupled rocker response, flexible soil or endurance spectrum is available.

| Speed | Above 3× static wheel load | Contact force reached zero | Largest computed multiplier |
|---|---:|---:|---:|
| 0.25 m/s | 3 / 81 | 7 / 81 | 3.81× |
| 0.50 m/s | 21 / 81 | 25 / 81 | 6.43× |
| 0.75 m/s, overspeed sensitivity | 30 / 81 | 38 / 81 | 13.51× |

These counts describe the chosen grid. Real-world frequencies remain unknown. The most extreme rebounds exceed the credible range of an isolated wheel model. Do not multiply the plate peaks by these numbers or use the least severe speed as a safe limit. Instrument the axle and chassis, fit the contact parameters and measure the full system response.

The grip sweep includes 1,944 combinations of fill level, grade, push and friction. It uses a centred, ground-normal probe, no lateral support from rods, constant rolling resistance coefficient 0.16 and no independent anchors. For a slope θ, tyre normal load during insertion is W cos θ − F. The holding reserve is μ(W cos θ − F) − W sin θ. Both tip axes also require a positive moment about the downhill tyre line, using the worse direction of centre-of-gravity offset. Driving is a separate probe-up calculation.

- **5°, assumed low grip μ = 0.20, full water, 228.8 N push.** Tyres retain 99.1 N, with an 8.9 N holding deficit and 15.6 N drive deficit. On the 0.25° grid, the last positive parked result was 3.25° full and 3° empty. The team still needs a measured slope limit.
- **15°, μ = 0.45, same push.** The rover has about 7 N of ideal drive reserve but a 45.1 N parked deficit and a negative side-tip reserve. The unloaded static tip estimate near 40° cannot justify probing on a slope. Fixed grade, wetness and push limits require measured data. Do not use the probe as a brake.
- **Snag.** Dry demand of 228.8 N leaves only 11.2 N before the assumed 240 N control cap. Euler buckling with E = 196 GPa, diameter 3.5 mm, free length 110 mm and effective-length factor 2 gives 294 N per ideal rod. At the design shock assumption of 1.5 × 240 N, three evenly sharing rods give a ratio of 2.45. One rod striking a stone gives **0.82**. Real eccentricity, rod finish, engagement and soil support matter. Use a guarded rig to calibrate force against depth, detect asymmetric or stalled insertion, stop on overload and verify safe retraction. Motor torque reserve alone cannot prevent buckling.

## Components, packaging and weather

The [V3 parts list](../hardware/rover-v3/bom.csv) provides candidates. Its 5:1 actuator, metal canopy, side plates and 0.6 L tank conflict with V5. Do not order from that list unchanged. The V5 model contains envelopes and assumed masses. Part numbers, interfaces and supplier ratings remain open unless documented.

| Assembly | What the study supports | Before purchasing or energising |
|---|---|---|
| Four geared hub drives, encoders, tyres and two dual controllers | 336 mm track, 340 mm wheelbase, 108 mm wheel radius. At 15° the ideal drive requirement is 3.67 N·m per wheel before losses. | Obtain measured torque–speed, controller and temperature limits. Test turns, slope braking, stall protection, cable flex, loss of one encoder, wheel slip and plant clearance. Monitor bus overvoltage under braking. |
| Frame, rocker pivots, slider pins, boots, axle brackets and lid | The detailed model clears the nominal sweep. Sensitivity to plate stiffness and lid retention is substantial. | Use metal for the load path. Measure tolerances, bearing loads and deflection. Recheck loaded articulation, fastener retention, abrasive mud, cable slack and galvanic isolation. |
| Lift drive, guides, belt, brake and limits | Two-stage 12 × 2 mm screw, direct closed-loop motor, 15 mm 3M belt and 18 tooth pulleys. Modeled minimum available/required motor torque is 2.36. The assumed shock produces 380 N tight and 20 N slack. The required allowable tension is 570 N. | Confirm speed curve at actual supply voltage, brake holding on power loss, screw end support and rated life. The model assumes 756 N steel cord and 433 N glass. The latter misses the target. Confirm the steel bend radius, tooth capacity, pretension and supplier rating. The [HIWIN catalogue](https://hiwin.com/wp-content/uploads/2026/08/HIWIN-Linear-Guideway-Catalog-1.pdf) provides sizing data. Installed performance still needs verification. |
| Probe, load cell, ground reference, wiper and cleaning | Three metal needles, load sensing and an isolated sensor interface are candidates. An air check and a fully parked indication are needed before movement. | Instrument force, depth, current and soil contact. Test rocks, roots, wet clay withdrawal, stuck wiper, stuck sensor, false retraction, cleaning carryover and timeouts. Verify a ground-relative depth sensor and independent end stops. |
| Air, compressor, pump and water | Two ideal internal cylinders total **0.531 L** before fittings. At the V3 absolute pressure drop from 6 to 3.5 bar, they release about **1.33 L** referred to 1 bar. The inherited 0.6 L model implies **1.50 L per pulse**. Two such pulses need 22.5 s recharge at an assumed 8 L/min free-air delivery. V5 budgets 0.8 s of blast time. | There is less available air than one inherited pulse. Measure cleaning with a certified pneumatic assembly or investigate a mechanical wipe and low-pressure rinse. Verify required flow over the whole pulse. Do not print, fabricate or increase pressure in a reservoir to compensate. The water envelope is 1.133 L gross and only 1.004 L with hypothetical 2 mm walls before fittings and headspace. Measure delivered volume. |
| Battery, protection, charging and isolation | V3 candidate 12S2P LiFePO₄, 460.8 Wh. The V5 cell layout leaves 1.5 mm end-to-end and 0.8 mm transverse gaps. Calculated 980 W / 32.4 V gives 30.25 A, or 35.58 A at an illustrative 85% conversion efficiency if 980 W is downstream. The 40 A BMS assumption alone proves little. | Obtain a qualified pack including BMS, charger, insulation, restraint, fusing, contactor, disconnect and temperature sensors. Verify actual enclosure, conductors, heat and protection coordination with qualified supervision. [IEC 62619](https://webstore.iec.ch/en/publication/64073) is an industrial battery reference. The heat study excludes battery temperatures. |
| Compute, real-time controller, radio and shutdown | The candidate CM5 and independent microcontroller need separate power and fault domains. The inherited 130 J hold-up budget gives 5.53 s at 20 W with 85% conversion efficiency. | Verify the exact [CM5 variant](https://pip-assets.raspberrypi.com/categories/944-raspberry-pi-compute-module-5/documents/RP-008180-DS-9-cm5-datasheet.pdf), carrier, radio, enclosure, data flush, shutdown and reboot under brownout. A laptop command cannot substitute for a local watchdog. |
| Pose, obstacle detection and emergency stop | GNSS antenna, two cameras, lidar, scan bar and mushroom button are drawn. Encoders, inertial sensing, close-range contact protection and alerts need integrated tests. | Prove sensor overlap at wheel height, obscured lenses, rain, harsh backlight, GNSS dropout, row-end people detection and braking distance. Require independent actuator isolation, verified brake operation, local manual reset and no automatic restart. Use [ISO 18497-2](https://www.iso.org/standard/82686.html) and [ISO 18497-4](https://www.iso.org/standard/82688.html) for obstacle protection and verification planning. |

### Sun, blocked filters and rain

The 1,620-case thermal sweep covers 25–50 °C ambient, 0/600/1,000 W/m² direct irradiance plus 10% diffuse, sun elevations 30/60/85°, absorptance 0.25/0.45/0.70, three fan flows, two heat loads and two convection factors. Reused V3 heat losses are 20 W compute and 18 W drives. All heat balances closed to much better than 0.001%. In **321 cases** a modeled box exceeded 75 °C. This grid does not estimate failure probability.

| 50 °C air, 1,000 W/m² direct, 60° elevation | Hotter box | Headroom to 75 °C |
|---|---:|---:|
| White cover, nominal losses, 25 m³/h delivered | 67.4 °C | +7.6 °C |
| Same, half airflow | 71.8 °C | +3.2 °C |
| Same, fan stopped | 75.8 °C | −0.8 °C |
| Absorptance 0.45, losses +30%, box convection −30%, full airflow | 79.8 °C | −4.8 °C |
| Same combined adverse case, fan stopped | 90.2 °C | −15.2 °C |

Require fan-speed feedback, measured airflow against dirty/wet filters, temperature monitoring at both boxes, motors, cells and regulators, plus derating and an independent safe shutdown. The 75 °C box target is a project assumption. Neither a chip temperature nor a cell limit follows from it. Test against actual supplier limits including uncertainty and retain the provisional 5 °C design margin where applicable.

**Rain exposure.** The separate 27-case projection uses vertical rainfall of 10/50/100 mm/h for 30 minutes, at 0/30/60° from vertical. For 100 mm/h, the 0.1127 m² roof footprint intercepts up to 5.64 L in the rectangular approximation. With rain at 60° aligned to one side, 270 mL crosses the projected 3,120 mm² gill area. From the rear the corresponding projection is 218 mL. These directions are separate. These amounts describe incident water. **Water ingress remains unknown.** There is no splash, pressure, wind-flow, condensation or gasket simulation. The large open probe bay makes it essential to separate wet and dry volumes. Use independently rated enclosures, mated glands, drip loops, baffles, suitable drains and corrosion-resistant hardware. Measure cooling again after adding baffles.

No assembly IP rating follows from a motor label or shell. Use the [IEC IP framework](https://www.iec.ch/ip-ratings), [water tests](https://webstore.iec.ch/en/publication/29728), [steady damp heat](https://webstore.iec.ch/en/publication/82357) and [solar radiation](https://webstore.iec.ch/en/publication/32126) to define the lab programme. Test first with inert weights and moisture indicators. Do not spray an energised open prototype. A competent lab must verify any claimed rating.

### What to 3D print

| Part | Prototype decision | Evidence needed |
|---|---|---|
| White outer fairing segments, sunshade, ducts, splash shields, removable mudguards | UV-stabilised ASA is a candidate. Keep a serviceable seam, drainage and thermal expansion allowance. The modeled cover is moulded. | Print actual wall thicknesses, expose coupons in multiple orientations to heat, UV and wet cycling, then inspect warpage, impact resistance and insert pullout. Reweigh the printed assembly. |
| Alignment jigs, fit gauges, camera mock-ups, replaceable clips, wiper housing trials | Print for fit and maintenance access. A flexible lip can be tried in a compatible elastomer. | Verify chemical compatibility, abrasion, creep, repeated insertion and sealing separately. Keep sensors positively retained. |
| Plates, rocker lids, axle brackets, pivots, belt anchors, brake mounts, restrained battery cradle, load-cell chain, probe rods, pressure system and emergency-stop retention | Use specified engineering metal or qualified commercial parts for the load and safety functions. A printed mock-up can check clearance. | Require rated parts, material and process data, tolerance stack, inspected joints and proof testing. No printed air receiver. |

[Prusa’s ASA guidance](https://help.prusa3d.com/article/asa_1809) supports outdoor screening. A [2026 FFF PETG aging study](https://link.springer.com/article/10.1007/s10965-026-04876-9) shows why the actual print process and exposure matter. No filament is qualified here. Print an orientation and lot ID on each coupon, measure before and after conditioning and use the weakest relevant direction for design. Do not assume isotropic bulk material values or sealed layer lines.

## What the application tests actually showed

The local UI includes 15 presets. In Chrome, desktop and mobile-width checks covered the tour, configuration validation, replay, layers and camera, stop navigation, repeat runs, results, filters, settings, and CSV/valve downloads. An isolated API run covered seven jobs plus invalid requests and missing IDs. No page errors or bad responses were recorded in the desktop/mobile walkthrough. The V5 run additionally verified the GLB hierarchy, retraction, wiper timing, lift travel and Console result. The offline engineering report rendered at desktop and phone widths and all 130 selector options were exercised. These checks do not cover every browser, physical sensor or field condition.

- **64 service jobs.** Ran all 15 field choices × three policies at 10 stops and seed 7, one V5 boundary case at 100 stops and seed 2,147,483,647, then 18 V5 jobs at 60/100 stops and seeds 7/17/37. Checked recorded stops, scene, map, probe CSV, irrigation CSV, JSON schedule and verdict. All completed. In the first 46 only Cook Farm with planned survey scored SUCCESS. In the 18 higher-budget jobs, only three did. The remaining 60 jobs scored PARTIAL. Current [rules](../configs/verdict_rules.yaml) are draft targets. No thresholds were loosened to obtain the demo.
- **90 separate mock-control missions.** Five profiles (V5 demo, hot afternoon, shower, monsoon and Kolar), with V5 footprint and timing, three policies, three seeds and budgets of 10/30. The mock vehicle recorded 34.01 km, zero modeled plant contacts, 1,800 attempts and 1,718 valid readings. Median RMSE improved from 0.04632 to 0.03393 m³/m³, while median dry recall rose from 2.2% to 21.5%. Zero dry recall occurred in 21 of 45 short and 17 of 45 longer missions. The mock executor and the web survey engine are separate paths. Weather changes soil truth in the simulation. Grip, ingress and component temperatures are calculated separately. No physical kilometres or fatigue cycles were accumulated.
- **Control faults.** [MissionExecutor and StreamTransport](../src/agrisim/robot.py) now guard startup telemetry before motion, validate acknowledgements, reject absent or invalid samples marked as usable, and flag rejected or lost final STOP commands. [Tests](../tests/test_rover_v5.py) cover unsafe charge, invalid position/time, contact, E-stop, malformed acknowledgements, stale sequence, failed readings and lost stop confirmation. The compatibility status RETURNED_LOW_BATTERY indicates a stop request. It does not prove a return to dock. A transport failure can prevent the stop reaching a motor. A separate hardware interlock and watchdog must handle that case.
- **Software regression.** 402 Python tests passed. Ruff, formatting, mypy for the host and Linux target, the licence gate and project doctor passed. The frozen quick benchmark produced 1,920 rows with zero errors. All non-timing fields matched the earlier reference keyed by task, split, seed and strategy. Median compute time per row was 0.300 s vs 0.304 s in that reference. The timing difference is too small to establish a new speedup.
- **V5 live demonstration.** In Simulator choose Rover v5, Planned survey, 60 stops and seed 37. The example passed with 60 valid, zero contacts, 0.02848 m³/m³ RMSE, 51.8% dry recall and F1 0.605. The 49.5 minutes shown are mission time. Show seed 7 with 10 stops alongside it. Local and Vercel runs both produced 10 valid probes, zero contacts, 0.0463 RMSE and 0% dry recall. Even at 100 planned stops seed 7 reached 0.02448 RMSE and 50% recall but only 0.573 F1. Improving overall map error does not guarantee reliable dry-zone detection.

## Acceptance sequence for the next prototype

These are proposed tests. The lab should agree the duty cycle, loads, acceptance limits, supervision and stopping rules before applying energy. Do not use numerical screening values as operating limits.

1. **Freeze interfaces and mass.** Obtain dimensioned CAD, component and material certificates, a wiring diagram, supplier limits and real prices. Fit harnesses and cable glands to the physical layout. Weigh each corner full and empty. Confirm slack, stop reach, service access and clearance under assembly tolerances.
2. **Validate the load path in a guarded fixture.** Measure pivot reactions, plate displacement and strains at the window and fasteners. Compare 3 mm, braced and locally reinforced or 5 mm alternatives. Fit measured boundary conditions in a nonlinear assembly model. Inspect residual set, slipping joints and bond damage and repeat after environmental conditioning.
3. **Test insertion separately.** Use a supervised, guarded force-depth fixture, with travel limits, independent load cutoff and safe recovery. Include moist soil, dry crust, stone under one rod, wet clay, jammed wiper, sensor disconnection and loss of power. Record contact position, achieved depth, peak and residual force, bend, carryover, cycle time, pressure and water draw. Verify against independent paired soil measurements.
4. **Establish environmental protection.** Start with an inert assembly for water and mud tests. Check seals and drainage, then retest after vibration. A supervised thermal run should include clean and partly obstructed filters and a stopped fan, with controlled cutoffs. Log external air, airflow, cell, BMS, compute and drive temperatures. Stop before any manufacturer's limit is crossed. Inspect printed parts for drift and cracks.
5. **Verify fail-safe controls on stands.** Prove that a jammed or unparked probe prevents wheel motion and that a moving chassis prevents probing. Test loss of communications, watchdog expiry, emergency stop, low voltage, reset, controller reboot, conflicting position sensors, wheel encoder loss, obstacles and camera masking. Measure stopping distance and require deliberate reset and independent evidence of actuator isolation.
6. **Progress to a restrained test track, then supervised plots.** Measure braking, drawbar pull, rolling resistance, wheel slip, sinkage, steering error and repeated bumps with full/empty tanks. Use a clear exclusion area, remote stop and a spotter. Derive fatigue inputs from measured load histories, intended missions per day, days per season and service years. Inspect fasteners, bearings, cable loops, seals and rod straightness at specified intervals. No lifetime in years or number of safe cycles is established yet.

## Reproduce the engineering screens

From the project root in the locked Python environment with Node available, run these commands. The scripts write to output/engineering. Open V5-lab.html locally. It embeds the calculated cases, requires no network and offers the 60° slice of the thermal sweep. The CSV contains all elevations.

```powershell
node hardware/rover-v5/model/check.mjs
node hardware/rover-v5/model/selftest.mjs
node hardware/rover-v5/model/lift_parts.mjs
node hardware/rover-v5/model/heat.mjs
node hardware/rover-v5/blender/export_parts.mjs --check
node hardware/rover-v5/validation/motion.mjs
uv run --frozen python hardware/rover-v5/validation/study.py
uv run --frozen python hardware/rover-v5/validation/missions.py
uv run --frozen pytest -q
```

For the Blender clearance sweep use the procedure in [detail_check.py](../hardware/rover-v5/blender/detail_check.py) with step 0.1. The evidence bundle includes plate, traction, ride, thermal, rain, articulation, mission and service CSVs, the model inputs, logs and selected replay captures. Changing a design constant requires regenerating the relevant model files and rerunning the studies. The live application does not automatically apply calculated wheel loads, slope constraints or temperatures to survey scores.

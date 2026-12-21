# Master Execution Plan — Photorealistic 3D Simulation Overhaul

**Companion R&D:** [`docs/RENDERING_RD.md`](RENDERING_RD.md)  
**Target Directory:** `src/agrisim/viewer3d/`, `src/agrisim/view3d.py`, `scripts/assets/`  
**Non-Goals:** Do not modify UI/UX (`huggingface_space/web/*`, `viewer3d/index.html`, `viewer.css`, `theme.css`), simulation physics/benchmark math, `rover-model.mjs`, or `viewer3d/vendor/`.

---

## Architecture & Module Map

```
src/agrisim/
├── view3d.py                      [Phase 2] Add additive weather_t / weather_vwc keyframes
└── viewer3d/
    ├── app.js                     [Phase 1-5] Wire Wind, Tracks, Particles, continuous moisture & live idle loop
    ├── assets/
    │   ├── LICENSES.md            [Phase 1] Document all new CC0 Poly Haven + procedural botanical maps
    │   ├── soil/                  [Phase 1] Add cracked_red_ground_*, dry_ground_01_*
    │   ├── wood/                  [Phase 1] Add bark_brown_02_*
    │   └── foliage/               [Phase 3] Add tomato_leaf_albedo.png, _normal.jpg, _rtt.jpg
    └── js/
        ├── data.js                [Phase 2] Continuous moistureBracket(t), moistureAt(x,y,t), wind/weather helpers
        ├── render.js              [Phase 1] Diurnal solar arc, overcast storm sky/fog, natural filmic grade
        ├── wind.js                [NEW P4]  Unified SSOT spatio-temporal WindField & shared GLSL uniforms
        ├── tracks.js              [NEW P2]  Scrub-safe dynamic wheel rut/berm/compaction/borehole DataTexture
        ├── terrain.js             [Phase 2] 3-biome PBR soil, Lagarde wetness, clearcoat puddles, Voronoi ripples, track deformation
        ├── plants.js              [Phase 3] Botanical branching tomato plants, veined SSS+sheen leaves, ribbed fruits+calyx, yellow flowers, bark stakes
        ├── rain.js                [Phase 4] GPU-instanced wind-tilted rain streaks, ground/leaf splashes, scrub-safe wetness & ponding
        ├── particles.js           [NEW P4]  Wind dust motes/wisps, wheel dry dust & mud flecks, probe crumbs, air-blast jet, drip droplets
        ├── rover.js               [Phase 5] Procedural PBR brushed metal, powder-coat, deep-lug tires with dynamic dirt/wetness
        ├── field.js               [Phase 5] Rolling semi-arid terrain skirt, weathered fence, branching dryland trees, emitters
        ├── scatter.js             [Phase 5] Moisture-aware clods/stones, ribbed fallen tomatoes, wind-coupled arid tufts
        └── markers.js             [Phase 4] Wind-fluttering survey flags, refined borehole/spoil integration
```

---

## Phased Execution Schedule

### Phase 1: Assets, Lighting, Diurnal Sky & Atmosphere (`scripts/assets/`, `js/render.js`)
1. Extend `scripts/assets/make_soil.py` (or add `scripts/assets/make_assets.py`) to fetch and pack Poly Haven CC0 1.0 textures:
   - `cracked_red_ground` (2K albedo, 1K normal, 1K ARH)
   - `dry_ground_01` (2K albedo, 1K normal, 1K ARH)
   - `bark_brown_02` (1K albedo, 1K normal, 1K ARH)
2. Create `scripts/assets/make_foliage.py` to deterministically synthesize high-res 1024×1024 botanical tomato compound leaf PBR atlas (`tomato_leaf_albedo.png`, `tomato_leaf_normal.jpg`, `tomato_leaf_rtt.jpg`).
3. Update `src/agrisim/viewer3d/assets/LICENSES.md` with every asset's exact source and CC0 1.0 licence.
4. Overhaul `js/render.js`:
   - Restore rich organic color balance in `GradeShader` (`uSaturation ~ 1.04`, subtle warm highlights / cool shadows, clean aerial depth).
   - Add **dynamic solar elevation & color temperature** driven by `D.PHYS` (`start_hour`, `diurnal`) when available, with refined sun/sky balance and tighter texel-snapped PCF shadows.
   - Add **dynamic overcast storm cloud sky dome** + fog color/density blending during rain/monsoon and warm dust haze on hot arid afternoons.

### Phase 2: Continuous Moisture, Real-Life Soil Absorption & Dynamic Rover Tracks (`view3d.py`, `data.js`, `tracks.js`, `terrain.js`)
1. Update `src/agrisim/view3d.py` to include compact `weather_t` and `weather_vwc` arrays when `cfg.weather` is active (additive, backwards-compatible, strict JSON, zero simulation change).
2. Update `js/data.js` with `moistureBracket(t)` and bilinear `moistureAt(x, y, t)` for continuous soil physics queries.
3. Build `js/tracks.js`: scrub-safe high-res `RGBA` soil deformation buffer tracking all 4 wheels (`R` = moisture-dependent rut depth, `G` = raised lateral berms, `B` = compaction & wetness-at-pass, `A` = probe borehole craters).
4. Overhaul `js/terrain.js`:
   - Remove pre-baked static lane ruts.
   - Upgrade to `MeshPhysicalMaterial` with `clearcoat` water film (`clearcoatF0 = 0.02`) and custom `onBeforeCompile` shader:
     - 3-way height-blended CC0 soils (`cracked_red_ground` ↔ `farm_soil` ↔ `brown_mud_02`) with anti-tiling + close-up grain micro-normal.
     - GPU continuous dual-texture moisture interpolation (`uMoistA`/`uMoistB`/`uMoistMix`).
     - Sébastien Lagarde nonlinear porous darkening + chroma saturation boost.
     - Active drip-emitter capillary wetting bulbs expanding along ridge tops during `D.dripAt(t)`.
     - Dynamic standing puddles pooling in micro-depressions, pits, furrows, AND depressed rover tire ruts (`tracks.R`).
     - Analytical 2-octave Voronoi concentric raindrop ripples perturbing `clearcoatNormal` on puddles during rain.
     - Vertex displacement (`-rutDepth`, `+berm`) + sharp central-difference track normal reconstruction + chevron tire lug imprints.
     - Clean translucent data-layer compositing preserving full legibility for Layers `0–3`.

### Phase 3: Botanical Tomato Plants, Leaves, Fruits, Flowers & Stakes (`js/plants.js`)
1. Delete `lumpyBall` completely.
2. Build multi-tier branching tomato plant geometry with `InstancedMesh`:
   - Crooked tapered woody-green stems + lateral shoots with `MeshPhysicalMaterial` trichome `sheen`.
   - Arched, cupped 3D multi-segment compound fronds mapped to the 1024×1024 botanical tomato leaf PBR atlas (`alphaTest`, `alphaToCoverage`, veined normal map, packed roughness/translucency/AO).
   - Inject Barré-Brisebois backlit subsurface scattering (SSS), dynamic rain clearcoat wetness, slight dry-soil stress tinting, and hierarchical GPU wind sway — PLUS matching wind-animated `customDepthMaterial` for serrated swaying shadows!
   - Sculpted ribbed oblate 3D tomato fruits + 5-pointed star green calyxes + truss pedicels with waxy cuticle `clearcoat`, shoulder-to-blossom ripeness gradient, and red/amber SSS.
   - Delicate 5-petaled yellow tomato flower trusses on upper shoots.
   - Bark-textured bamboo/wooden stakes with nodal rings + natural catenary hemp twine.
   - Strictly enforce `S.canopy[k]` radius bounds so zero leaf/fruit enters the rover lane.

### Phase 4: Unified Wind Flow, Photoreal Rain & Particle Physics (`js/wind.js`, `js/rain.js`, `js/particles.js`, `js/markers.js`)
1. Create `js/wind.js`: SSOT `WindField` with scenario-aware wind speed, direction, and 2-octave rolling spatial gust fronts sharing uniforms across foliage, grass, flags, trees, rain, and dust.
2. Overhaul `js/rain.js`:
   - 100% GPU-animated instanced velocity-stretched translucent raindrop quads tilted by live `WindField`.
   - GPU-animated instanced ground & canopy raindrop splash crowns.
   - Scrub-safe analytical `surfaceWetness` and `ponding` accumulation/ET-evaporation state driving terrain puddles/ripples, foliage wet sheen, rover wet sheen, and storm sky overcast/fog.
3. Create `js/particles.js`:
   - Ambient sunlit desert dust motes & low-skimming dry ground dust wisps advected by `WindField` (suppressed during rain).
   - Wheel dry-soil dust plumes & wet-soil mud flecks emitted from moving wheel contact patches.
   - Probe insertion soil-crumb ejection & pressurized `air blast` dust jet.
   - Glistening drip-emitter water droplets along ridge drip tape when `D.dripAt(t)` is active.
4. Enhance `js/markers.js`: real wind-flutter shader on survey flags aligned with `uWindDir`, crisp ground-integrated borehole spoil.

### Phase 5: Rover PBR Materials & Semi-Arid Surroundings (`js/rover.js`, `js/field.js`, `js/scatter.js`, `js/app.js`)
1. Upgrade `js/rover.js` materials (strictly preserving `rover-model.mjs` parts/kinematics):
   - Procedural high-res PBR albedo/normal/roughness maps for brushed aluminum, powder-coated chassis, anodized rail, polycarbonate enclosure, and deep-chevron lugged rubber tires.
   - Dynamic tire dust/mud weathering & rain-wetness clearcoat uniforms reacting to local soil moisture & rain.
2. Overhaul `js/field.js`:
   - Replace flat green square with continuous rolling semi-arid terrain skirt textured with `dry_ground_01` + `cracked_red_ground` + sparse dry scrub fading cleanly into horizon haze.
   - Add subtle emitter nubs on drip tape, weathered wooden perimeter fence posts, and realistic multi-branch dryland trees (bark-textured trunks/boughs + alpha-tested leaf-cluster cards, zero `lumpyBall`).
3. Upgrade `js/scatter.js`: moisture-aware soil clods & desert rocks (darkening with local `uMoist`), ribbed fallen tomatoes, richer wind-coupled arid grass/weed tufts.
4. Wire everything seamlessly in `app.js` with live gentle idle animation while visible (`!document.hidden`, respecting `prefers-reduced-motion`).

### Phase 6: Visual Verification, Performance Profiling & Quality Gates
1. Generate real survey scenes across 4 diverse scenarios: `demo.yaml`, `rain_shower.yaml`, `drip_irrigation.yaml`, and `hot_afternoon.yaml` (plus `monsoon_shower.yaml`).
2. Capture headless Chrome GPU screenshots (close-up follow, eye-level plain soil, overhead field, active rain with puddles/ripples, active drip wetting, dry dust) and inspect every screenshot visually; iterate until photorealism and zero visual bugs are verified.
3. Run GPU frame-time benchmark (`perf` across Low / Medium / High) and verify ~60 FPS budget and zero WebGL/console errors.
4. Run full repository quality gates:
   - `uv run ruff check .`
   - `uv run ruff format --check .`
   - `uv run mypy` & `uv run mypy --platform linux`
   - `uv run pytest -q`
   - `.\scripts\check_licenses.ps1`
5. Update `EXECPLAN.md` Progress, Decision Log, and Outcomes sections.

# 3D Simulation Rendering Overhaul — Research & Development Document

**Project:** SMC / `agrisim` Desert & Smallholder Tomato-Field Soil-Moisture Survey Simulator  
**Scope:** Complete graphical and physical-visual overhaul of the 3D simulation viewport (`src/agrisim/viewer3d/` and read-only scene-export helpers in `src/agrisim/view3d.py`). The application UI/UX, dashboard, inspector, timeline, and Console (`huggingface_space/web/`, `viewer3d/index.html`, `viewer.css`, `theme.css`) are intentionally preserved untouched.

---

## 1. Baseline Audit (Commits `5119731` & `fb444c8`)

Visual inspection of the live Simulator (`tmp/smc-review/live.png`, `tmp/smc-review/whole.png`, `docs/img/viewer3d.jpg`) and a full code audit of `src/agrisim/viewer3d/js/` revealed eight concrete causes of the "plastic / CGI" look and missing real-world physical feedback:

| Domain | Current Implementation | Observed Visual / Physical Defect |
|---|---|---|
| **Lighting & Tone** | `render.js`: single static HDRI + sun, `GradeShader` sets `uSaturation = 0.76`, no diurnal solar movement, no storm cloud darkening. | Scene looks washed-out, grey-olive, and flat; bright blue sky persists during heavy monsoon rain; solar time (`D.PHYS.start_hour`) has no effect on sun angle or color temperature. |
| **Tomato Plants & Leaves** | `plants.js`: 4 faceted `IcosahedronGeometry` (`lumpyBall`) blobs per stem + untextured flat Bezier polygon fronds + bare cylinders. | Faceted low-poly green blobs dominate close-up views; flat leaves lack serrated edges, venation normals, trichome velvet sheen, subsurface scattering (backlit translucency), and any wind sway. |
| **Tomato Fruits & Flowers** | `plants.js`: bare `SphereGeometry(1, 14, 10)` placed at random offsets; no calyx, stem trusses, or blossoms. | Fruits look like glossy plastic balls floating inside foliage rather than ribbed/oblate tomatoes hanging on trusses with green 5-point calyxes and natural shoulder-to-blossom ripeness gradients. |
| **Soil Texture & Aridity** | `terrain.js`: 2 textures (`farm_soil`, `brown_mud_02`), single scale, washed out by desaturation. | Dry zones look featureless grey-brown rather than parched, cracked, sun-baked desert/semi-arid soil; clods (`scatter.js`) ignore local moisture darkening. |
| **Moisture Absorption & Dryness** | `rain.js` updates `uMoist` only when probe index `k` changes; `terrain.js` linearly multiplies albedo (`1 - 0.4 * wet`) only above `vwc = 0.24`. | Soil wetness freezes between probe stops and snaps discontinuously; zero standing puddles in depressions/furrows; zero capillary wetting halos around active drip emitters; unrealistic linear darkening. |
| **Rover–Ground Interaction** | `terrain.js` pre-bakes static wheel ruts along every lane at `t = 0`; `markers.js` expands a flat ring for probe dust. | Tracks exist before the rover arrives; zero progressive soil deformation, lateral displaced berms, moisture-dependent sinkage, wheel dust plumes, mud spray, or realistic probe borehole craters/air-blast jets. |
| **Wind & Air Flow** | `scatter.js`: 1D `sin(uTime)` sway on grass tufts only. | Tomato plants, leaves, fruits, survey flags, distant trees, rain streaks, and air particles are completely static; no coherent wind vector, traveling gust waves, or visible desert air/dust flow. |
| **Rain Simulation** | `rain.js`: 7,000 vertical `THREE.LineSegments` updated on the CPU; dims sun/sky scalar only. | Flat white vertical sticks; zero wind slant, zero ground/canopy splashes, zero puddle raindrop ripples, zero wet clearcoat sheen buildup & sun-drying cycle on leaves and rover. |
| **Rover & Surroundings** | `rover.js`: untextured flat `RoundedBoxGeometry`; `field.js`: flat green `ShapeGeometry` square + `lumpyBall` lollipop trees. | Rover looks like clean untextured CAD blocks; field ends at a sharp geometric rectangle surrounded by featureless bright green grass and cartoonish lollipop trees. |

---

## 2. Hard Project Constraints & Engineering Rules

From `CLAUDE.md`, `HANDOVER.md`, and `EXECPLAN.md`:
1. **Engine & Runtime:** Stay on vendored **Three.js 0.186.1** (`WebGLRenderer` / WebGL2) in plain ES modules — **no React, no front-end build step, no external CDN fetches at runtime** (must work 100% offline on Windows 11, Linux CI, and Hugging Face Space). Never edit `src/agrisim/viewer3d/vendor/`.
2. **Licences (Hard Rule):** Only **CC0 1.0, MIT, BSD, Apache-2.0, ISC, PSF, Zlib** assets and dependencies. Every asset must be documented in `src/agrisim/viewer3d/assets/LICENSES.md` with reproducible generator/fetcher scripts in `scripts/assets/`.
3. **Simulation & Hardware Integrity:**
   - Never alter deterministic physics, kriging, metrics, or agribench outcomes (`tests/` and `agrisim suite` must remain bit-for-bit identical).
   - `src/agrisim/viewer3d/rover-model.mjs` must remain a byte-for-byte copy of `hardware/rover-v2/model.mjs` (`test_viewer_rover_model_is_the_hardware_model`).
   - Every plant must remain strictly inside the simulator's `canopy[k]` radius so the rover never visually clips foliage.
4. **UI/UX Preservation:** Preserve all DOM IDs, hooks (`window.viewer`), panels, toolbar buttons, layer selector (`1–5`), scene visibility toggles, graphics quality selector (`Auto / Low / Medium / High`), and `huggingface_space/web/` unchanged.
5. **Performance & Asset Budget:** Target **60 FPS (≤ 16.7 ms/frame)** at Medium/High on the NVIDIA GeForce RTX 3050 Laptop GPU (6 GB VRAM), `< 100` draw calls, zero per-frame JS object allocations in the render loop, clean Low fallback, and compact asset footprint (~4–6 MB added total).

---

## 3. Research & Pre-Existing Open-Source Solutions Evaluated

### 3.1 Physically Based Wetness, Porosity Darkening & Puddle Ripples
- **Reference:** Sébastien Lagarde (2012–2013), *"Water Drop: Dynamic Rain and its Effects"* & *"Physically Based Wetness"*; MIT-licensed GLSL Voronoi raindrop ripple synthesis.
- **Core Physics:**
  1. **Porous Darkening + Chroma Deepening:** Water filling microscopic pores in dry soil causes internal total reflection, reducing diffuse reflectance nonlinearly while *deepening* color saturation:
     $$\mathbf{c}_{\text{wet}} = \operatorname{mix}\!\big(\mathbf{c}_{\text{dry}},\; \mathbf{c}_{\text{dry}}^{1 + 0.72 w} \cdot (1 - 0.36 w),\; w\big)$$
  2. **Dual-Lobe Specular (Water Film over Porous Base):** Three.js 0.186.1's `MeshPhysicalMaterial` natively computes a dual-lobe BRDF via `USE_CLEARCOAT` (`material.clearcoat`, `material.clearcoatRoughness`, `material.clearcoatF0`, `clearcoatNormal`). Setting `clearcoatF0 = vec3(0.02)` (exact Fresnel $F_0$ for water IOR $1.333$), raising `clearcoat` up to `0.98` in puddles/saturated furrows, and flattening `clearcoatNormal` toward world-up produces true mirror-like sky reflections in puddles while preserving micro-rough soil underneath.
  3. **Texture-Free Procedural Voronoi Raindrop Ripples:** Two-octave grid-jittered analytical concentric wave rings (finite clamped damped sinusoid envelope per random cell lifetime) perturb `clearcoatNormal` inside puddles and wet tire ruts whenever `uRainRate > 0`, requiring zero extra ripple textures.

### 3.2 Arid / Desert & Agricultural CC0 PBR Assets
- **Source:** **Poly Haven** (`https://api.polyhaven.com/`, verified **CC0 1.0 Public Domain**).
- **Selected Asset Stack (reproducibly fetched & compactly packed via `scripts/assets/make_soil.py`):**
  - **Existing:** `farm_soil` (tilled loam), `brown_mud_02` (saturated mud), `kloofendal_48d_partly_cloudy_puresky_2k.hdr` (IBL + sky).
  - **New CC0 Additions:**
    - `cracked_red_ground` — sun-baked desiccated arid clay/red soil with natural fracture cracks for dry zones (`vwc < dry_threshold`).
    - `dry_ground_01` — arid semi-desert earth/gravel for field margins, bunds, and seamless rolling surrounding terrain.
    - `bark_brown_02` — furrowed natural wood bark for tomato stakes and surrounding dryland trees.
- **Anti-Tiling & Close-Up Micro-Detail:** Dual-rotated stochastic texture blending (`sTurn`) eliminates macro tiling; high-frequency procedural grain normal perturbation adds millimeter-scale sand/soil grain crispness close to the rover wheels.

### 3.3 Botanical Foliage, Subsurface Scattering & Instanced GPU Rendering
- **References:**
  - Colin Barré-Brisebois & Marc Bouchard (GDC 2011), *"Approximating Translucency for a Fast, Cheap and Convincing Subsurface Scattering Look"* — view-dependent backlit transmission `pow(saturate(dot(viewDir, -(lightDir + normal * distortion))), power)` injected into `MeshPhysicalMaterial` after `#include <lights_fragment_end>`.
  - Dan Greenheck's **`@dgreenheck/ez-tree`** (MIT) & Three.js alpha-tested foliage best practices (`alphaTest: 0.42`, `alphaToCoverage: true`, `side: THREE.DoubleSide`, `depthWrite: true`, GPU `InstancedMesh` + synchronized `customDepthMaterial` for wind-animated serrated shadows).
  - Native Three.js 0.186.1 **`MeshPhysicalMaterial` `sheen`** (Charlie micro-fiber BRDF) to capture the characteristic velvety white-green glandular trichome fuzz of real *Solanum lycopersicum* stems and leaves.
- **Botanical Asset Strategy (Deterministic High-Res PBR Atlas + Sculpted 3D Geometry):**
  - **Why Baked High-Res Botanical PBR Atlas + Multi-Segment 3D Curved Compound Fronds beats static heavy glTF per plant:**
    - A single deterministic Python generator (`scripts/assets/make_foliage.py` using NumPy + SciPy + Pillow) synthesizes crisp **1024×1024** botanically accurate odd-pinnate compound tomato leaf maps: RGBA Albedo (terminal + 3 lateral pairs of deeply serrated lobed leaflets + tiny intercalary leaflets + organic chlorophyll mottling), Tangent-Space Normal Map (recessed midrib/pinnate veins + puffed interveinal lamina), and Packed RTT Map (`R` = Roughness, `G` = Translucency/SSS thickness, `B` = AO).
    - Mapped onto **3D arched, cupped, multi-segment frond geometry** arranged around crooked branching main stems & lateral shoots in natural `137.5°` golden-angle phyllotaxis — completely replacing `lumpyBall` spheres while rendering all ~400 plants in **< 10 GPU instanced draw calls** (~450 KB total atlas size, zero heavy glTF download!).
  - **Sculpted Fruits & Blossoms:** Parametric ribbed oblate tomato mesh + 5-pointed curled green calyx sepals + truss pedicels + 5-petaled yellow tomato flowers, using `MeshPhysicalMaterial` waxy cuticle clearcoat, vertex-driven stem-shoulder ripeness gradient, and backlit red/amber SSS.

### 3.4 Real-Time Terramechanics & Scrub-Safe Dynamic Tire Tracks
- **References:** Render-target / heightmap trail splatting architectures (e.g. `oguzhantufenk/dynamic-terrain-deformation` & snow/mud trail shaders), adapted specifically for **scrub-safe deterministic survey replay** (users drag the timeline freely forward and backward!).
- **Core Insight:** Pure stateful GPU feedback ping-pong buffers break when users scrub backward on a timeline. Instead, because the full rover path `D.path` and local moisture `D.moistureAt(x, y, t)` are known deterministically:
  - Maintain a high-resolution CPU→GPU `DataTexture` (`RGBA`, `768×512` High / `512×340` Med / `256×170` Low) representing soil deformation up to current playback time `t`:
    - **R:** Wheel rut sinkage depth (moisture-dependent Bekker-Wong scaling: deeper in soft wet mud, shallower in firm dry crust).
    - **G:** Raised lateral displaced soil berms flanking each tire edge.
    - **B:** Soil compaction & moisture-at-pass (wet passes leave glossy compacted mud; dry passes crumble loose dust).
    - **A:** Probe borehole craters & disturbed spoil mounds (stamped only once each probe actually inserts!).
  - **Incremental forward updates** stamp only newly traversed path segments (< 0.1 ms/frame); **backward scrubs** rebuild cleanly from `0..here.index` in < 1.5 ms.
  - **Vertex + Fragment Coupling:** Vertex shader depresses ruts (`-2.6 cm`) and raises berms (`+1.1 cm`); fragment shader reconstructs sharp central-difference normals from `(R, G)` + directional chevron tire-lug imprints, and lets rain puddles pool preferentially *inside* depressed tire ruts.

### 3.5 Unified Spatio-Temporal Wind Field & GPU Particle Physics
- **References:** `CK42BB/procedural-weather-threejs` (MIT), `achrefelouafi/GrassSystemThreeJS` (MIT), Single-Source-of-Truth (SSOT) Wind Controller pattern.
- **Architecture:**
  - Central `WindField` (`js/wind.js`) maintains prevailing wind direction, speed, scenario-aware storm/heat scaling, and rolling 2-octave spatial gust waves (`gust(worldXZ, t)`), sharing one GLSL uniform bundle across **tomato leaves, stems, fruits, leaf shadow depth materials, grass/weeds, fluttering survey flags, distant trees, rain slant, and airborne particles**.
  - **100% GPU-Animated Rain (`js/rain.js`):** Single-draw-call `InstancedBufferGeometry` of camera-aligned velocity-stretched translucent raindrop quads tilted along `uWindDir * uWindSpeed`, plus GPU-animated instanced ground/canopy splash crowns and a scrub-safe analytical surface wetness + ponding state machine synced to rain history and `et0At(t)` evapotranspiration.
  - **Multi-Purpose Atmospheric & Terramechanics Particles (`js/particles.js`):**
    1. Sunlit drifting wind-borne desert dust motes & low-skimming dry ground dust wisps (showing real-time air flow, suppressed during rain).
    2. Rolling wheel dry-dust plumes & wet-soil mud flecks emitted from actual wheel contact points.
    3. Probe borehole soil-crumb ejection during `inserting` and directional pressurized air-blast dust cone during `air blast`.
    4. Active drip-irrigation water droplets glistening along the black drip tape during `D.dripAt(t)`.

### 3.6 Continuous Soil Moisture Time-Slicing (`src/agrisim/view3d.py`)
- Currently `scene.json` records `truth_k` only at probe timestamps, causing soil wetness to jump abruptly every 30–90 s during rain or drip runs.
- **Additive Export:** When `cfg.weather` is enabled, `scene_dict()` exports compact `weather_t` (timestamps at `weather.step_s` intervals, downsampled to ≤ 64 keyframes on very long runs) and `weather_vwc` (`_milli` grids). Existing keys (`truth`, `truth_k`, `physics`, etc.) remain completely untouched for 100% backward compatibility.
- The terrain shader binds two textures (`uMoistA`, `uMoistB`) with continuous GPU interpolation `uMoistMix`, making Green-Ampt infiltration, drip strip widening, drainage, and sun-driven drying visually smooth at 60 FPS.

### 3.7 Skills & Tooling Applied
- **Local Skills Used:** `.claude/skills/_jutsu/threejs-r3f` (`SKILL.md`, `references/scene-setup.md`, `references/shaders.md` — PBR lighting rigs, GLSL noise/Fresnel/displacement, instancing, zero per-frame allocations, `< 100` draw calls, `< 1M` triangles).
- **Verification Harness:** Existing headless Chrome + GPU look-dev & performance recorder (`scripts/demo_video/record.mjs` + custom multi-scenario capture across `demo.yaml`, `rain_shower.yaml`, `monsoon_shower.yaml`, `drip_irrigation.yaml`, and `hot_afternoon.yaml`), plus full Python quality gates (`ruff`, `mypy` Windows + Linux, `pytest`, `check_licenses.ps1`).

---

## 4. Target Quality & Acceptance Criteria

1. **Zero Plastic Artifacts:** Zero `lumpyBall` blobs anywhere (plants or trees); serrated veined translucent tomato leaves with shadow sway; sculpted ribbed tomatoes with green star calyxes; matte dry dusty soil vs glossy dark wet soil & reflective puddles.
2. **Real-Life Physical Coupling:**
   - Soil visibly cracks/brightens in dry zones, darkens/glosses continuously during rain & drip irrigation, pools reflective rippled puddles in depressions & tire ruts, and dries gradually under sun/ET.
   - Rover leaves progressive moisture-dependent tire tracks with raised lateral berms & lug impressions ONLY where it has driven up to time `t`, kicking up dust in dry soil or mud flecks in wet soil, and leaves probe craters + air-blast plumes.
   - Unified wind sweeps visibly across plants, grass, flags, trees, rain slant, and sunlit desert dust motes.
3. **UI/UX Untouched:** Zero layout/style regressions in Simulator, Console, or viewer panels.
4. **Performance & Gates:** Median frame time ≤ 16.7 ms (~60 FPS) at Medium on RTX 3050 Laptop GPU; zero console/WebGL errors; all Python tests, strict mypy (Windows & Linux), ruff, and licence gates pass.

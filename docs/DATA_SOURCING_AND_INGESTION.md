# Data sourcing and testing guide for `agrisim`

> **Superseded by the complete India-only R&D dossier:** Start with **[`docs/india_farm2sim_rd/00_MASTER_RD_BLUEPRINT.md`](india_farm2sim_rd/00_MASTER_RD_BLUEPRINT.md)** for the full late-2026 India-focused dataset catalog (NISAR L4 100 m, EcoIrrigate Kolkata, ICON/COSMOS-India Karnataka stations, Indian PTFs, Bhoonidhi STAC, NASA POWER/ERA5-Land, DGCA drone rules), the complete `farm2sim` (`agrisim digitize`) image-to-YAML/Python tool architecture, 10 Indian crop & 5 Indian soil profiles, 2026 Indian + global competitive teardown, starter templates, and Milestones M13–M20 execution playbook. This file is kept as a quick overview.

Our simulator (`src/agrisim/`), benchmark (`agribench`), 3D replay, calibration CLI, irrigation planner, and web app (`huggingface_space/`) are working. What is missing is real Indian farm data. Every soil, crop-row, and probe parameter in `configs/demo.yaml` is still marked `# PLACEHOLDER: calibrate`, except for one wheat-farm hydrology fit (`configs/scenarios/cookfarm_fit.yaml`).

This guide answers three questions so you can pick up the repository and wire real data into the simulator:

1. Can we use Google DeepMind's AlphaEarth Foundations to pull overhead farmland photos into `agrisim`?
2. What inputs does `agrisim` actually read today, and which real datasets match each input layer?
3. What exact code, schemas, and tests should we build next on this repository?

---

## 1. Short answer: why AlphaEarth Foundations cannot feed farmland images into `agrisim`

Blog reference: [AlphaEarth Foundations](https://deepmind.google/blog/alphaearth-foundations-helps-map-our-planet-in-unprecedented-detail/).

AlphaEarth Foundations (`GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL` in Google Earth Engine, and Cloud-Optimized GeoTIFFs in `gs://alphaearth_foundations`, CC-BY 4.0) will not give us top-down photographs of farmlands, and it cannot drive sub-metre row-crop simulations. Four concrete mismatches explain why:

1. **It outputs 64-D numerical vectors, not RGB photos.** AlphaEarth fuses optical imagery (Sentinel-2, Landsat), radar (Sentinel-1), LiDAR/elevation, and climate data into a 64-dimensional unit-sphere embedding per pixel. The colourful maps in the DeepMind blog map 3 of those 64 abstract dimensions to Red, Green, and Blue. They are false-colour feature visualizations, not overhead imagery.
2. **10 m x 10 m pixels are far coarser than a tomato row.** Each AlphaEarth pixel covers 100 m². Our entire default `configs/demo.yaml` field (`30 m x 20 m`) is just **3 x 2 = 6 pixels** in AlphaEarth. One pixel spans roughly 8 tomato rows (`row_spacing: 1.2 m`), 20 plants along a row (`plant_spacing: 0.5 m`), and 1,600 cells of our `0.25 m` soil grid (`soil.grid_resolution: 0.25`). It cannot resolve rover lane width (`0.392 m` on AgriRover V3), canopy overhang (`0.22–0.30 m` radius), or a clogged drip emitter (`1–3 m` dry patch).
3. **The public dataset is annual, while a survey runs in 30 to 60 minutes.** The free GEE and GCS archive gives one summary per calendar year (starting 2017). Higher-frequency custom embeddings sit in Enterprise Private Preview through Google Maps Platform rather than open self-serve download. `agrisim` models moisture changing over minutes and hours from rain showers, diurnal FAO-56 evapotranspiration, and 20-minute drip pulses.
4. **Embeddings are not calibrated volumetric soil moisture (VWC).** Our simulator, mapper (`src/agrisim/mapping.py`), and irrigation planner (`src/agrisim/irrigation.py`) operate in physical volumetric water content (`m³/m³`) at `0–10 cm` probe depth. Embeddings do not return physical VWC or soil crust penetration resistance.

### Where AlphaEarth *can* help SMC later

Do not drop AlphaEarth completely, just put it in the right slot:

- **Site selection before a field visit.** Run cosine similarity search in Google Earth Engine to find smallholder tomato or row-crop plots across Karnataka (or another region) with matching soil/crop/climate regimes.
- **Coarse zone clustering on large farms (> 2 ha).** Cluster pixels into homogeneous management blocks before deciding where to deploy the rover.
- **Transferability checks (future Phase 5+).** Group multi-farm deployments by agro-ecological regime to see whether a calibrated scenario YAML from Farm A applies to Farm B, even under persistent monsoon cloud cover.

---

## 2. What `agrisim` actually takes as input (no RGB images today)

`agrisim` is a pure-Python physical and geostatistical simulator (Layer A), not a camera/vision simulator. Before pulling any satellite or drone imagery, check what the codebase consumes right now:

| Input layer | Where in the repo | Format and units | Current status |
|---|---|---|---|
| **Field layout** | `src/agrisim/config.py` (`FieldConfig`), `src/agrisim/field.py` | YAML scalars in metres (`length_x`, `width_y`, `headland`, `row_spacing`, `plant_spacing`, `canopy_radius_min/max`, `stem_keepout`, `plant_dropout_prob`). Local metric frame: SW corner `(0, 0)`, `x` along rows, `y` across rows. | Procedural rectangular rows only. All numbers in `demo.yaml` are placeholders. |
| **Hidden soil moisture field** | `src/agrisim/soil.py` (`SoilTruth`) | 2D `float32` grid of VWC (`m³/m³`), shape `(ny, nx)` at `0.25 m` default resolution, generated from `mean_vwc`, `std_vwc`, `corr_length_range`, `covariance`, `drip_stripe_amplitude`, dry/wet patches, `vwc_clip`. | Synthetic FFT Gaussian random field + synthetic drip stripes and anomalies. No real-grid loader yet. |
| **Soil hydraulics and weather** | `src/agrisim/weather.py` (`PhysicalSoilConfig`, `WeatherConfig`) | USDA soil texture class (11 Clapp & Hornberger classes in `SOIL_TEXTURES`), optional overrides (`theta_s`, `ks_mm_per_h`, `psi_s_cm`, `b`, `crust_factor`), FAO-56 `et0_mm_per_day`, `crop_coefficient`, `depletion_fraction`, `RainEvent` list, `IrrigationEvent` list. | Validated on daily rain-fed wheat data at Cook Farm (`configs/scenarios/cookfarm_fit.yaml`); sub-hour drip dynamics still unvalidated. |
| **Probe and rover error model** | `src/agrisim/sensor.py`, `src/agrisim/config.py` (`ProbeConfig`, `RoverConfig`) | `bias`, `noise_std`, `failure_prob`, `bad_contact_prob/drop`, `hard_soil` (`hard_below`, `width`, `fail_prob`, `partial_prob`, `partial_drop`), `insertion_time_s`, `along_row_error_std`. | Placeholders in `demo.yaml`; Rover V3 footprint and timing are in `configs/scenarios/rover_v3.yaml`. |
| **Real probe and lab CSVs** | `src/agrisim/calibrate.py`, CLI `agrisim calibrate` | Field CSV (`x_m`, `y_m`, optional `t_s`, `value_vwc`, `valid`, `depth_m`, `source`, `sensor_id`) + paired lab CSV (`probe_vwc`, `lab_vwc`, optional `x_m`, `y_m`, `depth_m`). | **Implemented and tested.** Outputs `calibration.json` and a `# MEASURED` scenario YAML. Waiting on real tomato-plot CSVs. |
| **3D replay visuals** | `src/agrisim/view3d.py`, `src/agrisim/viewer3d/` | `scene.json` (poses, readings, moisture grids, rover V3 primitives from `rover-model.mjs`). | Procedural terrain and botanical tomato plants; does not require overhead imagery. |

Notice the main consequence: **you do not need top-down satellite photos to test the simulator on real data.** You need real VWC grids/point surveys, real soil texture and weather priors, real field dimensions/row spacings, and eventually our own dense tomato-plot probe readings.

---

## 3. Data sources mapped to `agrisim`'s needs

Different sources solve different layers. Pick the source that matches the layer you are testing.

### Layer A: Real sub-field soil moisture and hydrology (highest priority)

These datasets directly test `SoilTruth`, `weather.py`, `mapping.py`, `calibrate.py`, and probing strategies (`planned_survey` vs baselines).

| Source | Spatial / temporal scale | Format and access | What it plugs into in `SMC` | Limits |
|---|---|---|---|---|
| **Own tomato-plot campaign (Gate S0.4)** | 100–150 points on a `~20 x 30 m` plot + lane-to-row transects + 10–20 oven-dry cores, before and after a drip pulse | CSV directly into `agrisim calibrate` | Calibrates `ProbeConfig` (`bias`, `noise_std`, `hard_soil`), `SoilConfig` (variogram range, sill, drip stripe), and `WeatherConfig` drip spread. | Requires local field access and a handheld FDR/capacitive probe. **Only source that captures 1.2 m tomato drip stripes at 0–10 cm depth.** |
| **Tarrawarra Soil Moisture Dataset** (Western & Grayson, 1998, *Water Resources Research* 34(10)) | 500–2,000 TDR points per campaign on `10 m` and `10 x 20 m` grids across a 10.5 ha catchment; multiple wet/dry seasons | Tabular point grids + topography + meteorology (University of Melbourne archive) | Best public open dataset for building a real measured `SoilTruth` grid and testing `planned_survey` vs `spatial_coverage` on real spatial correlation structures (`FUTURE_SCOPE.md` §2.1, §2.3). | Temperate pasture in Australia, 10 m grid (no 1.2 m row crop or drip lines). |
| **Cook Agronomy Farm** (Gasch et al., 2015, [DOI](https://doi.org/10.1016/j.spasta.2015.04.001)) | 42 stations across 37 ha, daily VWC at 0.3–1.5 m depth (2011–2012 via CRAN `GSIF` `cookfarm.rda`) | Already scripted in `scripts/calibrate_cookfarm.py` (downloads at runtime) | Validates `weather.water_balance` intake, drainage, and FAO-56 drying (`docs/CALIBRATION.md`). | Rain-fed wheat on silt loam in Washington, USA; daily cadence and 0.3 m depth (no sub-hour cloudburst or drip). |
| **International Soil Moisture Network (ISMN)** ([ismn.earth](https://ismn.earth/)) | Point stations globally, including Indian networks; hourly to daily multi-depth VWC | Free registration for research; MIT-licensed Python package `ismn` | Regional soil-water dynamics and Indian climate/texture sanity checks (`weather.py`). | Sparse point stations (cannot produce sub-field spatial maps). |

### Layer B: Field boundaries, row geometry, and overhead imagery

Use these when testing `FieldConfig` on real farm dimensions, arbitrary polygons, or extracting real row/canopy geometry.

| Source | Resolution / format | Access and licence | What it plugs into in `SMC` | Limits |
|---|---|---|---|---|
| **OpenAerialMap** ([openaerialmap.org](https://openaerialmap.org/)) & open UAV ag orthomosaics (WeedMap, PhenoBench, Agriculture-Vision) | **1–5 cm/px** RGB/multispectral GeoTIFF | Free; OpenAerialMap imagery is CC-BY 4.0 (check per-dataset licence for others) | Sharp enough to measure actual `row_spacing`, `plant_spacing`, `canopy_radius_min/max`, `plant_dropout_prob`, and headland sizes, or to drape real ground textures in future viewer/Gazebo tests. | Patchy geographic coverage; must pick row-crop scenes or fly our own drone over the test plot. |
| **Google DeepMind ALU + AMED (AnthroKrishi)** | Field-level vector polygons + trees/ponds (ALU); 15-day crop type, sowing & harvest dates (AMED) | API access request required; built India-first (includes Karnataka & Telangana pilots) | Real smallholder field polygons (`geometry_geojson` in `PRODUCTION_PLAN.md` Phase 0), field `length_x`/`width_y`, and realistic crop-season windows. | Does not give raw RGB pixels, row spacing inside the plot, or soil VWC. |
| **NAIP via Google Earth Engine** (`USDA/NAIP/DOQQ`) | 0.6–1.0 m RGB + NIR raster | Free for academic/research via GEE Python/REST API (`computePixels` / export) | Good for prototyping polygon-to-`FieldConfig` or coarse row-orientation scripts on large US row crops. | **US-only**; 0.6–1.0 m is too coarse to resolve individual 0.25 m tomato canopies or 0.40 m rover clearances. |
| **OpenStreetMap (OSM) / ISRO Bhuvan / Map Tiles APIs** (Google Map Tiles, Mapbox Satellite, Esri World Imagery) | ~0.3–0.6 m RGB tiles or vector polygons | OSM is ODbL; commercial Map Tiles APIs require billing & strict TOS review before caching/downloading | Fast manual digitization of real Indian farm outlines (GeoJSON) in QGIS for testing realistic field dimensions. | Never bulk-scrape or cache commercial tiles against their terms of service; still too blurry for canopy-radius measurement. |

### Layer C: Soil texture, weather forcing, and coarse spatial covariates

Use these to auto-populate `WeatherConfig` and `PhysicalSoilConfig` for any real farm coordinate `(lat, lon)` so we replace hand-typed placeholders with site-specific priors.

| Source | Resolution / cadence | Access and licence | What it plugs into in `SMC` | Limits |
|---|---|---|---|---|
| **ISRIC SoilGrids 250m v2.0** | 250 m global; sand/silt/clay %, bulk density at `0–5 cm` and `5–15 cm` | Free via REST API or GEE (`projects/soilgrids-isric/...`), CC-BY 4.0 | Automatically maps any farm's `(lat, lon)` to one of the 11 USDA classes in `SOIL_TEXTURES` (`src/agrisim/config.py`) for `PhysicalSoilConfig.texture`. | 250 m resolution gives regional soil class, not intra-field variation or surface crusting. |
| **Open-Meteo / NASA POWER / ERA5-Land / IMD** | Hourly to daily precipitation, temperature, solar radiation, FAO-56 `et0_fao_evapotranspiration` | Open-Meteo is free (CC-BY 4.0 non-commercial) with zero API key; NASA POWER is public domain | Populates `WeatherConfig.rain` (`RainEvent` start/duration/rate) and `PhysicalSoilConfig.et0_mm_per_day` for realistic local weather stress tests. | Coarse grid (~1–25 km); does not capture local irrigation schedules. |
| **Sentinel-2 MSI** (`COPERNICUS/S2_SR_HARMONIZED`) | 10 m RGB+NIR, 20 m SWIR; 2–5 day global revisit | Free via GEE or Copernicus Data Space | Computes NDVI/NDMI/SWIR surface moisture & vigor proxies across larger fields (> 1 ha) as a weak spatial prior or drift covariate. | 10 m pixels; cloud gaps during monsoon; measures canopy/surface reflectance, not 10 cm root-zone VWC. |
| **PlanetScope** | 3 m daily RGB + multispectral | Commercial (Education & Research program available) | Much sharper multi-hectare field heterogeneity than Sentinel-2; useful for large-farm covariate testing. | Paid beyond research quota; still too coarse for 1.2 m tomato lanes and does not measure subsurface VWC. |
| **Dynamic World V1** (`GOOGLE/DYNAMICWORLD/V1`) & **USDA CDL** | 10 m near-real-time global (Dynamic World) / 30 m annual US (CDL) | Free on GEE | Land-cover/cropland masking when scanning a region for candidate test farms. | Classification masks only; no sub-field physics or imagery. |
| **AlphaEarth Foundations** (`GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL`) | 10 m annual 64-D embeddings | Free on GEE & `gs://alphaearth_foundations` (CC-BY 4.0) | Cloud-free regional site similarity search and multi-farm stratification (see Section 1). | Not imagery, not VWC, annual cadence, 10 m pixels. |

### Recommended hybrid pipeline for `SMC`

Do not try to pull everything from one satellite source. Split the pipeline into three clean layers that match our code:

1. **Field geometry (`FieldConfig`):** Get the farm boundary and dimensions from ALU, OSM/QGIS, or a drone orthomosaic (1–5 cm/px if measuring rows and canopies automatically).
2. **Site physical priors (`WeatherConfig` + `PhysicalSoilConfig`):** Pull USDA soil texture from SoilGrids 250m and local rain + FAO-56 ET0 from Open-Meteo or NASA POWER.
3. **Sub-field moisture truth (`SoilTruth` + `agrisim calibrate`):** Test strategies first on dense public TDR grids (Tarrawarra) and Cook Farm weather time-series, then run our local tomato-plot handheld + oven-dry calibration campaign (Gate S0.4) to replace every `# PLACEHOLDER: calibrate` tag with `# MEASURED`.

---

## 4. What already works in the repo today (test this first)

Run these commands in **Windows PowerShell 5.1** (one command per line, no `&&`).

### Step 1: Set up the repo and check health

```powershell
git clone git@github.com:Auenchanters/SMC.git
cd SMC
uv sync
git config core.hooksPath .githooks
uv run agrisim doctor
```

Add your GitHub handle to the contributor list at the top of `CLAUDE.md` in your first commit.

### Step 2: Run the verification suite

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run mypy --platform linux
uv run pytest -q
.\scripts\check_licenses.ps1
```

Expected: all checks pass, **207 tests** pass, zero GPL/AGPL/LGPL dependencies.

### Step 3: Run existing simulation, calibration, irrigation, and web pipelines

```powershell
# Baseline survey + 3D replay
uv run agrisim run --config configs/demo.yaml --seed 7 --policy planned_survey --view

# Physical soil model with drip irrigation and Rover V3 timing
uv run agrisim run --config configs/scenarios/drip_irrigation.yaml --seed 7 --policy planned_survey
uv run agrisim run --config configs/scenarios/rover_v3.yaml --seed 7 --policy planned_survey

# Per-zone irrigation plan + asymmetric water regret on a finished run folder
uv run agrisim irrigate runs\<run_folder> --segments 2

# Offline verified agronomist debrief (works with zero network or Ollama)
uv run agrisim debrief runs\<run_folder> --backend none

# Phase-2 rover hardware transport + SafetyGuard mock mission
uv run agrisim robot-run --config configs/scenarios/rover_v3.yaml --seed 7 --policy planned_survey

# Local Simulator & Console web app (identical to the live Hugging Face Space)
uv run --with gradio==6.32.0 python huggingface_space/app.py
```

The live deployed web app is at [https://huggingface.co/spaces/Auenchanters/SMC](https://huggingface.co/spaces/Auenchanters/SMC).

---

## 5. Exact input contracts already built in `agrisim calibrate`

You do not need to build a CSV importer from scratch. `src/agrisim/calibrate.py` already parses, validates, deduplicates, and calibrates real field data.

### Field readings CSV (`--readings`)

Required columns: `x_m`, `y_m` (metres from the field's south-west corner; `x_m` along rows, `y_m` across rows).
Optional columns: `t_s`, `value_vwc` (`0.0` to `1.0`, empty if `valid=false`), `valid` (`true`/`false`), `depth_m` (default `0.10`), `source` (`handheld`, `rover`, `lab`, `sim`), `sensor_id`.

```csv
t_s,x_m,y_m,value_vwc,valid,depth_m,source,sensor_id
0.0,2.5,0.6,0.241,true,0.10,handheld,fdr_01
45.0,4.5,0.6,0.228,true,0.10,handheld,fdr_01
90.0,6.5,0.6,,false,0.10,handheld,fdr_01
```

### Paired lab samples CSV (`--lab`, optional)

Use `probe_vwc` and a direct reference `lab_vwc`, or replace the reference column with `wet_mass_g,dry_mass_g,bulk_density_g_cm3`. Use net soil masses after subtracting the container. The converter multiplies (wet − dry)/dry by dry bulk density in g/cm³ assuming a water density of 1 g/cm³. Fit one sampling depth at a time.
Optional columns: `x_m`, `y_m`, `depth_m`.

```csv
x_m,y_m,probe_vwc,lab_vwc,depth_m
2.5,0.6,0.241,0.225,0.10
8.5,3.0,0.172,0.158,0.10
```

### Run calibration

```powershell
uv run agrisim calibrate --readings path\to\field_readings.csv --lab path\to\lab_pairs.csv --out runs\my_field_cal
```

This writes:
- `runs\my_field_cal\calibration.json`: fitted probe bias (with 95% Student-t CI), `noise_std`, `ubrmse`, linear drift slope (`drift_flag`), hard-soil insertion failure threshold, and ordinary-kriging variogram (`mean_vwc`, `std_vwc`, `partial_sill`, `range_m`, `nugget`).
- `runs\my_field_cal\calibrated.yaml`: a runnable profile embedding the demo base by default. Use `--base-config configs/scenarios/india_kolar_tomato_v3.yaml` to embed Kolar geometry. Use `--extends` only when maintaining a relative reference. Verify provenance before labelling any fitted value as measured.

---

## 6. Build roadmap for the teammate (4 concrete tracks)

Work through these tracks in order. Tracks 1 and 2 need no hardware and no field visit, so you can start today.

### Track 1: Real soil-moisture grid replay (1–2 days, no field visit needed)

**Goal:** Feed real measured spatial moisture grids (starting with Tarrawarra TDR campaigns) into `agrisim` so we can evaluate `planned_survey`, `spatial_coverage`, `fixed_spacing`, and `moisturemapper_a1` on real spatial moisture patterns instead of synthetic Gaussian random fields.

**What to build:**
1. Add an external loader script `scripts/prepare_tarrawarra.py` (downloads or reads local Tarrawarra TDR CSV outside git; never commit raw external datasets to the repository). Interpolate or resample a campaign onto a local `(ny, nx)` regular grid (`0.25 m` or `0.5 m` cell size) and save as `.npy` + metadata JSON under a gitignored `data/` folder.
2. Add a clean loader helper `SoilTruth.from_array(grid, resolution, origin=(0.0, 0.0))` in `src/agrisim/soil.py` (or an optional `soil.grid_path` field in `SoilConfig` checked for path safety and finite VWC bounds in `[0, 1]`).
3. Preserve **truth isolation**: only `metrics.py`, `sensor.py`, and `env.py` reward may read the loaded grid; mappers and policies must still see `ProbeReading` objects only.
4. Add unit tests in `tests/test_soil.py` verifying deterministic sampling, shape/bounds checks, and that existing `configs/demo.yaml` and `benchmarks/v1/` runs remain byte-identical.
5. Run `uv run agrisim bench` comparing all strategies on the real grid and record the table in `docs/CALIBRATION.md` and `EXECPLAN.md`.

### Track 2: Site-to-config prior fetcher (1–2 days, pure Python)

**Goal:** Given any real farm's `(lat, lon)` and field dimensions (or a GeoJSON polygon from ALU / OSM / QGIS), generate a realistic starting scenario YAML with real local soil texture and real local rain/ET weather.

**What to build:**
1. Create `scripts/fetch_farm_priors.py` using only permissive dependencies (e.g., standard library `urllib` or `httpx` [BSD-3], `shapely` [already installed]). Keep network scripts under `scripts/`, never inside `src/agrisim/` (core simulator must stay 100% offline).
2. Query:
   - **SoilGrids 250m REST API** (`sand`, `silt`, `clay` at `0–5 cm` and `5–15 cm`) mapped via the USDA soil texture triangle to one of the 11 classes in `SOIL_TEXTURES` (`src/agrisim/config.py`).
   - **Open-Meteo Historical/Forecast API** (`precipitation`, `et0_fao_evapotranspiration`, hourly) converted into `WeatherConfig.rain` events and `PhysicalSoilConfig.et0_mm_per_day`.
   - **Optional GeoJSON polygon input** converted to an oriented bounding box (`length_x`, `width_y`) using `shapely.minimum_rotated_rectangle`.
3. Emit a scenario YAML extending `configs/demo.yaml` where fetched parameters carry `# SOURCE: SoilGrids250m` / `# SOURCE: Open-Meteo` comments and unmeasured micro-parameters (`canopy_radius_*`, `drip_stripe_amplitude`, `probe.bias`) keep `# PLACEHOLDER: calibrate`.
4. Test the generated YAML with `uv run agrisim run --config <generated.yaml> --seed 7 --policy planned_survey --view` and `uv run agrisim doctor`.

### Track 3: Drone orthomosaic to field geometry extractor (2–4 days, optional until UAV data is available)

**Goal:** Turn a `1–5 cm/px` drone orthomosaic (from OpenAerialMap or a local drone flight) into measured `FieldConfig` parameters (`row_spacing`, `plant_spacing`, `canopy_radius_min/max`, `plant_dropout_prob`, `headland`).

**What to build:**
1. Create `scripts/extract_field_from_orthomosaic.py` (offline preprocessing script; optional runtime deps via `uv run --with rasterio --with scikit-image`, both BSD-licensed; do **not** add GPL/AGPL packages like Ultralytics YOLO).
2. Compute Excess Green Index (`ExG = 2G - R - B`) or NDVI (if NIR band is present) on the georeferenced GeoTIFF to segment plant canopies from bare soil lanes.
3. Estimate row angle via Hough transform or Radon projection, rotate to align rows along `+x`, measure inter-row peak distance (`row_spacing`), estimate canopy disc radii along rows (`canopy_radius_min/max`), and count missing positions (`plant_dropout_prob`).
4. Validate the extracted `FieldConfig` against AgriRover V3 (`configs/scenarios/rover_v3.yaml`) using `agrisim.config.load()` to confirm the rover physically fits in the real lanes and headlands.

### Track 4: Local tomato-plot field campaign (Gate S0.4, mandatory before hardware fabrication)

**Goal:** Collect the first real sub-metre drip-irrigated tomato dataset and run it end-to-end through `agrisim calibrate`, `agrisim run`, and `agrisim irrigate`. See [hardware/rover-v3/S0_BENCH_PROTOCOL.md](../hardware/rover-v3/S0_BENCH_PROTOCOL.md) for the mechanical S0.1–S0.3 checks.

**Field checklist (one morning on a ~20 x 30 m staked tomato plot):**
1. Measure and record true field geometry with a tape measure: `length_x`, `width_y`, `headland`, `row_spacing`, `plant_spacing`, min/max canopy overhang, lowest trellis wire height.
2. Mark a local `(x_m, y_m)` metric grid from the SW corner (`x` along rows, `y` across rows).
3. Take **100–150 handheld probe readings** at `10 cm` depth across lanes and **3–5 lane-to-row transects** (points at `0.0 m`, `0.15 m`, `0.30 m`, `0.45 m`, `0.60 m` from lane centre to the drip line) to measure the real drip stripe profile.
4. Repeat 3 consecutive insertions at 10 spots to measure pure repeatability noise. Log every insertion that refuses to enter dry crust as `valid=false` with its `(x_m, y_m)`.
5. Collect **10–20 paired soil cores** (weigh wet, oven-dry at 105 °C for 24 h, weigh dry, compute bulk density and true VWC) for `lab_pairs.csv`.
6. Repeat one transect 30 minutes before and 30 minutes after a timed drip-irrigation pulse (note emitter flow rate in L/h and spacing in m).
7. Run `uv run agrisim calibrate`, commit the resulting `# MEASURED` scenario YAML under `configs/scenarios/`, and verify `uv run agrisim doctor` reports it as measured.

---

## 7. Non-negotiable repository rules while building

Check [CLAUDE.md](../CLAUDE.md) and [HANDOVER.md](../HANDOVER.md) before opening a PR:

- **Git authorship:** Commit only under your own GitHub identity (add your name to `CLAUDE.md`). Never add AI `Co-Authored-By` trailers; `.githooks/` rejects them. Never pass `--no-verify`.
- **Windows-first:** Every new command, script, and doc snippet must run in Windows PowerShell 5.1 (no `&&`, use `pathlib`, `encoding="utf-8"`, `spawn`-safe multiprocessing).
- **Permissive licences only:** MIT, BSD, Apache-2.0, ISC, PSF, Zlib, or CC0. Never add GPL, AGPL, or LGPL dependencies (e.g., `ultralytics`, `gstools`). Always run `.\scripts\check_licenses.ps1` and record any new package in `EXECPLAN.md`.
- **Frozen benchmark:** Never edit `benchmarks/v1/` (`LOCK.json`). Tune new strategies or mappers on dev seeds `0–99` only; keep seeds `500–599` untouched for paper results.
- **No large raw datasets in git:** Keep downloaded GeoTIFFs, Tarrawarra files, and satellite tiles in a gitignored folder (such as `runs/` or a gitignored `data/` path), committing only small scripts, schemas, and calibrated YAML configs.
- **Syncing GitHub and Hugging Face Space:** Whenever `src/agrisim/`, `configs/`, or `huggingface_space/` changes, push to `origin/main` and redeploy the Space with:

```powershell
uv run --with huggingface_hub python scripts/deploy_huggingface_space.py
```

- **Definition of done before pushing:** `ruff check .`, `ruff format --check .`, `mypy`, `mypy --platform linux`, `pytest -q`, `.\scripts\check_licenses.ps1`, and `uv run agrisim doctor` must all pass.

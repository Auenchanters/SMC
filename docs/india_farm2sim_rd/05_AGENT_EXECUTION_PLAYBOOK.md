# 05. Teammate and coding-agent end-to-end execution playbook (Milestones M13–M20)

This playbook is written so a human engineer **and** an AI coding agent can execute the entire India-data and `farm2sim` roadmap on `Auenchanters/SMC` sequentially, without breaking existing tests, licenses, or frozen benchmarks.

---

## 0. Hard repository invariants (read before editing a single file)

1. **Git authorship (`CLAUDE.md`):** Add your GitHub handle to `CLAUDE.md` in your first commit. Run `git config core.hooksPath .githooks`. Never include AI `Co-Authored-By` trailers or pass `--no-verify`.
2. **Windows PowerShell 5.1 first:** Every CLI command, script, and doc snippet must run natively on Windows PowerShell 5.1 (`pathlib`, `encoding="utf-8"`, no `&&`, `spawn`-safe multiprocessing, no WSL/Docker/MSVC compiler toolchain).
3. **Strict permissive license gate (`.\scripts\check_licenses.ps1`):** `MIT`, `BSD`, `Apache-2.0`, `ISC`, `PSF`, `Zlib`, `CC0` ONLY (GEOS inside `shapely` is the lone documented exception).
   - **Hard bans:** `ultralytics` (AGPL-3.0), `OpenDroneMap`/`WebODM` inside Python (AGPL-3.0 — external CLI only), `pysheds` (GPL-3.0), `richdem` (GPL-3.0), `opencv-python-headless` (bundles LGPLv2.1 FFmpeg — use `scikit-image` + `scipy.ndimage` instead!), `rfdetr[plus]` (PML-1.0), `nvidia/segformer-*` weights (non-commercial).
   - **Data commercial-split guard:** Raw IMD (`imdlib`) and Open-Meteo free API are **non-commercial**. Always keep **NASA POWER** (Public Domain) and **Copernicus CDS ERA5-Land** (CC-BY 4.0) as the default commercial-safe weather providers!
4. **Truth isolation:** Only `metrics.py`, `sensor.py`, and `env.py` reward may read `SoilTruth`. Observable satellite/UAV rasters live strictly in `CovariateStack`.
5. **Frozen benchmark:** NEVER modify `benchmarks/v1/` (`LOCK.json`). Tune new mappers/policies on dev seeds `0–99` only; keep seeds `500–599` untouched for paper numbers.
6. **Zero raw large datasets in git:** Keep downloaded GeoTIFFs, EcoIrrigate/NISAR/Zenodo downloads, and world `.npy` rasters in gitignored `data/` or `worlds/` (add `data/` and `worlds/` to `.gitignore`). Commit only small scripts, schemas, unit-test fixtures, and YAML configs.
7. **Definition of done for EVERY milestone (PowerShell 5.1):**

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run mypy --platform linux
uv run pytest -q
.\scripts\check_licenses.ps1
uv run agrisim doctor
```

Whenever `src/agrisim/`, `configs/`, or `huggingface_space/` changes, also run `uv run agrisim suite --tier quick --workers 8 --fail-on hard`, push to `origin/main`, and sync the Hugging Face Space via `uv run --with huggingface_hub python scripts/deploy_huggingface_space.py`.

---

## Milestone M13: India soil & crop profile library + EcoIrrigate India sensor benchmark

**Goal:** Replace placeholder US/temperate assumptions with 5 Indian soil profiles, 10 Indian crop profiles, multi-file `extends:` composition, and SMC's first India-native real-sensor calibration script (`EcoIrrigate`, Kolkata, CC-BY 4.0).

**Files to create / modify:**
- `src/agrisim/config.py`: Allow `extends:` to accept `str | list[str]` (deep-merged left-to-right, preserving `_allowed_root`, loop detection, and `MAX_EXTENDS_DEPTH = 8`).
- `configs/soils/*.yaml`: Copy & validate the 5 profiles from `docs/india_farm2sim_rd/templates/soils/` (`red_sandy_loam_alfisol.yaml`, `black_cotton_vertisol.yaml`, `alluvial_silt_loam_inceptisol.yaml`, `red_lateritic_ultisol.yaml`, `arid_sandy_loam_aridisol.yaml`).
- `configs/crops/*.yaml`: Create all 10 crop profiles from File `02` §2.1 & §3.2 (explicitly setting `PolyRover` / `AgriRover-Straddle` rover blocks on `capsicum_polyhouse.yaml` and `onion_bbf_straddle.yaml`, and marking V3-FAIL crops clearly in header comments).
- `configs/scenarios/`: Add composed India scenarios (`india_kolar_tomato_v3.yaml`, `india_nashik_grapes_v3.yaml`, `india_solapur_pomegranate_v3.yaml`, `india_jalgaon_banana_v3.yaml`, `india_maharashtra_sugarcane_early_v3.yaml`).
- `scripts/calibrate_ecoirrigate.py`: Downloads/ingests **EcoIrrigate** (`https://doi.org/10.17632/8x4v7yy3ds.1`, CC-BY 4.0, Kolkata) into gitignored `data/ecoirrigate/`, runs `agrisim.calibrate.fit_probe_calibration()`, reports Indian capacitive probe bias/noise/drift + 15-min drying residuals, and writes a Markdown report under `runs/`.
- `tests/test_india_profiles.py`: Verify every soil/crop/composed scenario passes `agrisim.config.load()`, passes `SimConfig._check_geometry()`, executes a 10-probe `run_survey()` with `0` plant contacts, and verify V3 explicitly rejects narrow-furrow Onion/Capsicum when paired with `rover_v3.yaml`!

**Done when:** All 7 standard quality gates pass + `test_india_profiles.py` green + `agrisim doctor` validates every new config + `agrisim suite --tier quick` public-field scores are bit-identical to pre-M13.

---

## Milestone M14: Real field geometry, obstacle polygons, raster `SoilTruth`, and `CovariateStack`

**Goal:** Teach core `agrisim` to run on real irregular Indian field polygons, internal obstacles (trees, ponds, wells, sheds), curved/variable-length lanes, real raster `SoilTruth`, and observable `CovariateStack` rasters — with zero impact on `configs/demo.yaml` or `benchmarks/v1/`.

**Files to create / modify:**
- `src/agrisim/config.py`: Add optional `FieldConfig.geometry_path: str | None = None`, `SoilConfig.initial_grid_path: str | None = None`, `MappingConfig.covariates_path: str | None = None` (all path-confined inside `_allowed_root`).
- `src/agrisim/field.py`:
  - Add frozen dataclasses `GeoReference(epsg: int, origin_easting: float, origin_northing: float, rotation_rad: float, gsd_m: float)` and `Obstacle(kind: str, polygon: Polygon)`.
  - Add optional fields `obstacles: tuple[Obstacle, ...] = ()` and `georef: GeoReference | None = None` to `FieldLayout`.
  - Add `FieldLayout.from_geometry(cfg: FieldConfig, path: Path) -> FieldLayout` (parses local-metric `geometry.geojson` containing `boundary`, `obstacles`, `rows`, `lanes`, `stems` with `canopy_radius`).
  - Update `free_space` and `site_ok()` to reject sites inside obstacle polygons + `stem_keepout` buffer.
- `src/agrisim/planning.py`:
  - Extend `LaneGraph` to support variable-length / curved `LineString` lanes and obstacle-blocked lane segments via `scipy.sparse.csgraph.dijkstra` (already installed!), preserving the exact closed-form rectangular fast path when all lanes share `(x_west, x_east)` and are horizontal.
- `src/agrisim/safety.py`:
  - Add `ObstacleContact` check in `contacts()` against `layout.obstacles` and `~layout.boundary.contains(footprint)`.
- `src/agrisim/soil.py`:
  - Add `SoilTruth.from_array(grid, resolution, origin=(0.0, 0.0), clip=(0.0, 1.0))` and `SoilTruth.from_file(path, cfg)` with strict finite, `vwc_clip`, and `>= 2 x 2` shape checks.
- `src/agrisim/mapping.py`:
  - Add immutable `CovariateStack(layers: dict[str, FloatArray], resolution: float, origin: tuple[float, float])` with bilinear `sample(x, y)` and `CovariateStack.from_npz(path)`. Enforce that `SoilTruth` is NEVER stored in `CovariateStack`.
- `src/agrisim/sim.py` & `src/agrisim/view3d.py`:
  - Wire `from_geometry`, `from_file`, and `CovariateStack.from_npz` in `run_survey()`.
  - Add optional `boundary_poly`, `obstacles`, and curved `lanes_xy` fields to `scene_dict()` (keep `version: 2` keys intact so `tests/test_view3d.py` never breaks).
- `tests/test_real_world_loading.py`: Test trapezoidal field + internal pond obstacle (0 plant/obstacle contacts!), curved lane routing, `SoilTruth.from_array` determinism, and path-traversal rejection (`../outside.npy` must raise `ValueError`).

**Done when:** All gates pass + `test_real_world_loading.py` green + `benchmarks/v1/` byte-identical.

---

## Milestone M15: Pure-NumPy Regularized KED + 2-layer Richards/Darcy & Vertisol physics

**Goal:** Break the RMSE/CRPS ceiling on covariate-rich & drip-irrigated fields and close the Indian Vertisol / deep-root physics gap without adding a single external dependency.

**Files to create / modify:**
- `src/agrisim/config.py`:
  - Extend `MappingConfig.method` to include `"ked"`; add `ked_ridge: PositiveFloat = 1.0`, `anisotropic: bool = False`.
  - Add `VertisolConfig(crack_threshold_vwc, gamma, max_bypass_fraction, swell_tau_h)` and `SubsurfaceLayerConfig(depth_m, initial_vwc, root_fraction_top, vertisol: VertisolConfig | None = None)` as optional `PhysicalSoilConfig.subsurface = None`.
- `src/agrisim/mapping.py`:
  - Implement `KEDMapper(_Readings)` (~150 lines, pure NumPy/SciPy, exact math in File `03` §4.3): row-aligned geometric anisotropy `h_eff(dx/lx, dy/ly)`, 2-step Ridge-GLS + Profile REML residual variogram (`scipy.optimize.minimize` L-BFGS-B), Cholesky BLUP mean & variance, `predict_points()`, `covariance()`, and graceful fallback ladder (`n < min_readings` -> GlobalMean, `n < p + 4` -> OK/high-ridge).
  - Add automatic built-in covariate `"drip_dist"` ($\cos^2(\pi d_{\text{row}} / d_r)$) computable purely from `FieldLayout.row_y` so KED improves row-aware drip mapping even without satellite/UAV rasters!
- `src/agrisim/weather.py`:
  - Implement `water_balance_2layer()` (exact equations in File `03` §4.4: Campbell Darcy-Buckingham geometric-mean inter-layer flux $q_{12}$, split FAO-56 ET, optional cracking Vertisol bypass flow with swelling hysteresis lag $\tau_{\text{swell}}$).
  - Dispatch inside `_step()` ONLY when `cfg.physical.subsurface is not None`.
- `tests/test_ked.py` & `tests/test_weather_2layer.py`:
  - Prove `KEDMapper` beats `KrigingMapper` RMSE significantly on fields with `drip_stripe_amplitude > 0` and on fields correlated with a synthetic `CovariateStack` (dev seeds `0–29`).
  - Add AST/truth-swap test proving `KEDMapper` never sees `SoilTruth`.
  - Prove 2-layer `water_balance_2layer()` conserves mass within `1e-9`, exhibits upward capillary rise when top layer dries, and diverts surface runoff into Layer 2 when Vertisol cracks are open (`theta_1 < crack_threshold_vwc`).

**Done when:** All gates pass + `test_ked.py` and `test_weather_2layer.py` green + `agrisim suite --tier quick` unchanged on `v1`.

---

## Milestone M16: `farm2sim` India priors & hydrology engine (`agrisim digitize priors`)

**Goal:** Given any Indian `(lat, lon)` + optional GeoJSON polygon + date window, automatically generate a realistic India farm prior bundle using 100% permissive libraries and commercial-safe defaults.

**Files to create / modify:**
- `pyproject.toml`: Add `[project.optional-dependencies]` groups `digitize`, `digitize-sat`, and `digitize-vision` from File `03` §6.1 (verify every transitive dep with `.\scripts\check_licenses.ps1`!).
- `src/agrisim/farm2sim/__init__.py`: Lazy import guard giving a clear `uv sync --extra digitize` error if extras are not installed.
- `src/agrisim/farm2sim/terrain.py`: ~120-line pure-NumPy Priority-Flood (Barnes 2014) + Tarboton (1997) $D_\infty$ + Beven & Kirkby (1979) TWI + slope (`deg`) + local roughness (`mm`).
- `src/agrisim/farm2sim/priors.py`:
  - **Soil prior:** Stream **ISRIC SoilGrids 250 m v2.0** COGs via `rasterio` `/vsicurl/https://files.isric.org/soilgrids/latest/data/...` (0–5 cm & 5–15 cm `sand`, `silt`, `clay`, `bdod`, `soc`) -> implement Indian PTFs (Adhikary 2008 / Patil 2012–13 Vertisols / Santra 2018 Aridisols) with mandatory $\theta_v = \theta_g \rho_b$ conversion -> `PhysicalSoilConfig` overrides.
  - **Weather forcing:** Default `--weather-provider nasa-power` (Public Domain hourly `PRECTOTCORR`, `T2M`, `RH2M`, `WS2M`, `ALLSKY_SFC_SW_DWN` + pure-NumPy FAO-56 Penman-Monteith Eq. 6); optional `--weather-provider era5` (CC-BY 4.0) and `--weather-provider open-meteo` (explicitly prints non-commercial license notice!).
  - **Satellite covariates (optional `--with-sat`):** STAC client (`pystac-client` + `odc-stac`) querying Microsoft Planetary Computer / CDSE for cloud-free **Sentinel-2 L2A** (`NDVI`, `NDRE`, `SAVI`, `OPTRAM STR` from B12) + **Sentinel-1 RTC**, plus optional NASA **NISAR L3 200 m** (`earthaccess`) / ISRO Bhoonidhi **NISAR L4 100 m** regional `mean_vwc` sanity anchor and **Copernicus GLO-30 / FABDEM** macro-TWI.
  - **14-day hydrological spin-up:** Runs `weather.water_balance()` forward over fetched hourly weather + TWI weighting -> writes `covariates.npz` + `soil_prior.npy` + `world.yaml` (every param explicitly commented `# PRIOR: SoilGrids250m+IndianPTF`, `# SOURCE: NASA_POWER`, or `# PLACEHOLDER`).
- `src/agrisim/cli.py`: Add lazy `digitize` Typer sub-app with `agrisim digitize priors`.
- `tests/test_farm2sim_priors.py`: Offline mocked HTTP/STAC unit tests (zero network in pytest!) testing Indian PTF gravimetric-to-volumetric math, FAO-56 PM ET0 against worked Allen et al. (1998) Example 18 textbook numbers (`within 0.05 mm/day`!), pure-NumPy TWI on analytical tilted/V-valley DEMs, and OPTRAM dry/wet edge bounds.

**Done when:** Offline tests pass + manual live run on Kolar (`13.136, 78.129`) and Nashik (`20.011, 73.790`) produces valid runnable `world.yaml` bundles passing `agrisim run --view`.

---

## Milestone M17: `farm2sim` image-to-YAML/Python CV compiler (`agrisim digitize build` & `check`)

**Goal:** Convert real `1–5 cm/px` drone orthomosaics + DSM (+ optional thermal LWIR + boundary GeoJSON) into complete `worlds/<farm_id>/` bundles with automated AgriRover V3 mechanical & clearance audits.

**Files to create / modify:**
- `src/agrisim/farm2sim/ingest.py`: GeoTIFF/DSM/Thermal/GeoJSON reader (`rasterio` + `geopandas` + `pyproj`), Indian UTM CRS validation, affine alignment to common pixel grid.
- `src/agrisim/farm2sim/indices.py`: Vectorized `ExG`, `ExGR` (default for Indian red Alfisols), `VARI`, `CIVE`, `NDVI`, `NDRE`, `SAVI`, `OPTRAM`, `TVDI`, empirical `CWSI`.
- `src/agrisim/farm2sim/rows.py`: Dual-consensus 2D FFT + Radon orientation (`|theta_FFT - theta_Radon| < 3 deg` confidence gate), SW-corner rotation, autocorrelation `row_spacing`, overlapping-strip Hungarian + RANSAC + curvature-bounded cubic B-spline curved rows, and medial-axis lane centerlines.
- `src/agrisim/farm2sim/canopy.py`: Morphological bare-ground DTM -> CHM (`DSM - DTM`), peak stem detection, marker-controlled Watershed canopy radii & lateral overhang, dropout estimation, plus optional `[digitize-vision]` SAM 2 (`SAM2_BUILD_CUDA=0`) / DINOv2 refinement hooks.
- `src/agrisim/farm2sim/obstacles.py`: Boundary cleanup, shade tree (`CHM > 1.5 m`), pond/well (`NDWI`), and Google Open Buildings V3 shed extraction -> `obstacles[]`, plus automated **AgriRover V3 feasibility audit** (clear lane `>= 0.5958 m`, headland `>= 0.9543 + 2*r_max`, DTM slope `<= 16.2 deg`, local step `<= 88 mm`).
- `src/agrisim/farm2sim/package.py`: Writes `world.yaml`, `geometry.geojson`, `georef.json`, `covariates.npz`, `audit_report.json`, `preview.png`, and SHA-256 `manifest.json` matching `docs/india_farm2sim_rd/templates/world_manifest.schema.json`.
- `src/agrisim/cli.py` & `src/agrisim/doctor.py`: Wire `agrisim digitize build` & `agrisim digitize check`; extend `agrisim doctor` to validate any `worlds/*/manifest.json`.
- `tests/test_farm2sim_cv.py`: Generate synthetic georeferenced `3 cm/px` rotated & curved row-crop GeoTIFF + DSM fixtures (with known ground-truth angle `27.5 deg`, `row_spacing = 1.50 m`, `plant_spacing = 0.50 m`, `canopy_radius = 0.28 m`, `dropout = 10%`, and a `2 m` tree obstacle + `20 deg` slope ditch) -> verify `farm2sim` recovers angle `< 1.0 deg`, `row_spacing < 0.03 m`, `canopy_radius < 0.04 m`, flags the `20 deg` slope violation, and outputs a world that runs `agrisim run` with `0` plant/obstacle contacts!
- External CV validation test (offline, outside git): Run `agrisim digitize build` on a **WeedMap** (`1 cm/px`) orthomosaic strictly as a CV geometry smoke test before flying an Indian farm.

**Done when:** Synthetic accuracy gates pass + external WeedMap CV smoke test visually verified in `preview.png` and `agrisim view` + all 7 repo gates green.

---

## Milestone M18: Karnataka Gate S0.4 field campaign + "SMC Smart-Walk" wedge

**Goal:** Capture India's first real sub-metre drip-irrigated tomato dataset (plus an optional `₹15k–₹35k` hired DGCA RGB+Thermal drone flight of the same plot!) and close the physical calibration loop.

**Execution steps:**
1. Build Tier-1 (`₹18k–₹24k`) or Tier-2 (`₹58k–₹75k` with METER TEROS 12) kit from File `02` §4.3.
2. Add lightweight **"Smart-Walk" export/interactive CLI (`agrisim walk`)** (or extend `huggingface_space/` mobile view) that reads current handheld `(x_m, y_m, value_vwc)` entries and prints the next optimal `planned_survey` waypoint in real time.
3. Run the 1-day Kolar / Chikkaballapur / ICAR-IIHR Hesaraghatta SOP (File `02` §5.2): 120–150 probe points, nested 0.5 m / 1.0 m transects, refusal logging (`valid=false`), 15–20 paired 105 C oven-dry cores, and 20x dry/wet 500 N force tests (Gates S0.1/S0.2).
4. Ingest via `uv run agrisim calibrate --readings data\kolar_readings.csv --lab data\kolar_lab_pairs.csv --out runs\kolar_cal`, commit `# MEASURED` YAML into `configs/scenarios/kolar_tomato_measured.yaml`, and (if drone flight was flown) compile the matching `worlds/kolar_tomato_real/` via `agrisim digitize build`!
5. Also request **ICON / COSMOS-India** (Berambadi & Dharwad Karnataka stations via M-TROPICS) to build `scripts/calibrate_icon_karnataka.py` replacing US Cook Farm for temporal `water_balance()` validation.

**Done when:** `kolar_tomato_measured.yaml` achieves `probe.ubrmse <= 0.03`, finite variogram range, passes `agrisim doctor`, and has a full before/after simulation vs reality gap report in `docs/CALIBRATION.md`.

---

## Milestone M19: `agribench v2` (India real-data + water-regret + yield-loss benchmark)

**Goal:** Keep `benchmarks/v1/` frozen forever; create `benchmarks/v2/` with:
- Real-data replay tasks (Kolar `# MEASURED` tomato grid + Nashik Vertisol grape scenario + EcoIrrigate sensor noise);
- Zone-level asymmetric `water_regret` + optional **AquaCrop-OSPy (MIT)** `₹/acre` yield-loss metric;
- Non-myopic lookahead oracle + correlated random-walk GNSS drift + `mapping.censored` enabled by default;
- Embedded compute-latency gate (Raspberry Pi CM5 budget) + multi-step rollout lookahead (`WP7`) tested against `planned_survey` + `KEDMapper`.

---

## Milestone M20: Commercial India scale features (valves, clogging, vernacular, fleet, ROS 2)

1. **Emitter-clogging fault detector (`src/agrisim/irrigation.py`):** Flag specific row segments where post-irrigation `delta_vwc` or spatial residual falls `> 2 sigma` below adjacent emitters; emit `fault_tickets.json` alongside `valve_schedule.json`.
2. **OEM Valve Adapters (`valve_schedule.json` v2):** JSON/MQTT adapters for **FasalJet / FasalJet Pro**, **Netafim GrowSphere**, **Jain Logic**, and generic Indian LoRaWAN pump-interlocked panels (including rural power-cut auto-resume state).
3. **Vernacular WhatsApp + Voice Advisory (`src/agrisim/advisor.py`):** Rule-checked Kannada, Marathi, Hindi, and Telugu farmer summaries grounded strictly in `verdict_rules.yaml` + `irrigation_plan.csv` + `fault_tickets.json` (zero hidden-truth metrics!).
4. **Multi-Rover SSI Auction & Phase-2 Gazebo/ROS 2 Bridge:** Expose `agrisim` hydrology + probe physics as an external ROS 2 service (`ProbeService`) for Gazebo Jetty while keeping `src/agrisim/` ROS-free.

---

## Data quality and simulation realism QA rubric

Reject any generated world package or calibrated YAML that fails ANY of these 8 checks:
1. **Provenance completeness:** Every physical number carries an explicit comment tag: `# MEASURED`, `# PRIOR: <source>`, or `# PLACEHOLDER: calibrate`. Zero untagged magic literals.
2. **Unit discipline:** SI units everywhere (`m`, `s`, `m^3/m^3` VWC); gravimetric Indian lab/PTF values MUST show $\rho_b$ conversion ($\theta_v = \theta_g \rho_b$).
3. **Hydraulic validity:** `0 < wilting_point < dry_threshold < field_capacity < theta_s < 1` and `vwc_clip` brackets `[wilting_point, theta_s]`.
4. **Mass conservation:** Over a 24 h rain + drip + ET test with zero drainage, $|\Delta \text{storage} - (\text{infiltration} + \text{drip} - \text{ET})| < 10^{-6}\text{ m}$.
5. **AgriRover V3 geometric honesty:** Every lane passes `clear_lane >= 0.5958 m` and slope `<= 16.2 deg`, OR explicitly declares the required variant chassis (`PolyRover`, `AgriRover-Straddle`).
6. **Zero truth leakage:** Automated truth-swap test confirms changing `SoilTruth` values outside probed coordinates produces zero change in `CovariateStack`, `KEDMapper` outputs, or policy choices.
7. **Determinism & integrity:** Same config + world package + seed gives byte-identical `metrics.json`, and `manifest.json` SHA-256 hashes verify cleanly in `agrisim doctor`.
8. **License & TOS compliance:** `.\scripts\check_licenses.ps1` exits `0`; zero commercial map-tile scraping (Google/Mapbox/Esri); commercial-safe weather provider verified before commercial deployment.

# `SMC` (`agrisim`) India Real-Data, `farm2sim` Image-to-World Compiler, and Market-Leadership R&D Blueprint

**Target readers:** Incoming engineering teammate and AI coding agent building on [github.com/Auenchanters/SMC](https://github.com/Auenchanters/SMC).
**Verification date:** December 27, 2026. Every dataset, satellite mission status, API endpoint, Python package license, Windows Python 3.13 wheel, Indian agronomic parameter, and 2025–2026 competitor event in this dossier was verified via live web research and direct codebase inspection.

---

## How to use this folder (`docs/india_farm2sim_rd/`)

Read this master document (`00_MASTER_RD_BLUEPRINT.md`) **start to finish first** — it gives the complete architecture, verified findings, build order, and hard constraints end-to-end. Then open the deep-dive modules and starter templates inside this same folder as you build each milestone:

| File / Folder | Purpose | When to open |
|---|---|---|
| **`00_MASTER_RD_BLUEPRINT.md`** *(this file)* | Complete end-to-end R&D synthesis, architecture, build order, and decision table | Read first, end-to-end |
| [`01_INDIA_DATASETS_AND_GEOSPATIAL_CATALOG.md`](01_INDIA_DATASETS_AND_GEOSPATIAL_CATALOG.md) | Exhaustive verified India soil, moisture, weather, ISRO/NISAR, satellite, DEM, and DGCA drone catalog + URL/DOI index | Milestones M13, M16, M17, M18 |
| [`02_INDIA_CROPS_SOILS_AND_FIELD_CAMPAIGN.md`](02_INDIA_CROPS_SOILS_AND_FIELD_CAMPAIGN.md) | 10 Indian drip crops vs AgriRover V3 limits, 5 Indian soil profiles, Indian PTFs, FAO-56 trigger matrix, India probes/costs, Gate S0.4 Kolar/IIHR SOP | Milestones M13, M18 |
| [`03_FARM2SIM_IMAGE_TO_YAML_SPEC.md`](03_FARM2SIM_IMAGE_TO_YAML_SPEC.md) | Complete engineering spec for `farm2sim` (`agrisim digitize`): CV equations, OPTRAM/TVDI/CWSI/SAR/TWI, pure-NumPy KED & 2-layer Vertisol hydrology, 24-package license audit, `src/agrisim/` extension seams | Milestones M14, M15, M16, M17 |
| [`04_COMPETITOR_TEARDOWN_AND_PRODUCT_MOAT.md`](04_COMPETITOR_TEARDOWN_AND_PRODUCT_MOAT.md) | 2025–2026 Indian + global competitive landscape, startup failure autopsy, Indian RaaS unit economics, "Smart-Walk" wedge, 12-feature moat roadmap | Product decisions, M18–M20 |
| [`05_AGENT_EXECUTION_PLAYBOOK.md`](05_AGENT_EXECUTION_PLAYBOOK.md) | Concrete step-by-step Milestones M13–M20 with exact file paths, function signatures, test requirements, QA rubric, and PowerShell 5.1 verification commands | Daily engineering & coding-agent execution |
| [`templates/`](templates/) | Validated starter YAMLs (5 Indian soils + 4 primary V3 crops), `world_manifest.schema.json`, and `agrisim calibrate` India CSV templates | Copy directly into `configs/` / `data/` during M13–M18 |

---

## 1. Current repository state and why this pivot matters

`agrisim` is already a working, tested, reproducible soil-moisture survey simulator:
- Core pure-Python simulator (`src/agrisim/`, 28 modules, **207 passing tests**, strict `mypy` on Windows & Linux, `agrisim doctor` PASS).
- `planned_survey` leads frozen `agribench v1` at **75.2 / 100** (beating every baseline on dry-zone F1 in 7 of 8 tasks, zero plant contacts in 15,232 benchmark surveys).
- Production Plan Phases 1 (`agrisim calibrate`), 2 (`agrisim robot-run`), 3 (`agrisim debrief`), 6 (`agrisim irrigate` + `irrigation_plan.csv` + `valve_schedule.json`), and 7 (`agrisim doctor`) are built and live on the Hugging Face Space (`Auenchanters/SMC`).
- Production-intent **AgriRover V3** (`hardware/rover-v3/`, `34.10 kg`, `640 x 392 x 672 mm`, `280 N` ballscrew probe to `100 mm` depth, `45/45` automated checks) is mirrored in the 3D replay.

**The single biggest gap holding `SMC` back from becoming the market-leading product:**
1. **Only one synthetic rectangular placeholder tomato field (`configs/demo.yaml`) exists.** Every soil, canopy, drip, and probe number is a placeholder, and the only real-data validation done so far (`configs/scenarios/cookfarm_fit.yaml`) is rain-fed wheat in Washington, USA.
2. **SMC is focused strictly on crops in India.** US/Australian datasets (Cook Farm, NAIP, USDA CDL, Tarrawarra) cannot represent Indian red Alfisol crusts, Deccan black cotton Vertisol cracking clays, monsoon cloudbursts, staked bamboo-wire tomato rows, or Nashik grape trellises.
3. **Today `agrisim` reads only YAML configs and CSVs — it cannot turn real overhead farmland imagery (drone orthomosaics, satellite GeoTIFFs, DEMs, field polygons) into runnable Python/YAML worlds.**

This blueprint solves all three gaps: **(A) an India-only multi-layer real-data acquisition stack**, **(B) a brand-new permissive-licensed `farm2sim` (`agrisim digitize`) image-to-YAML/Python compiler**, **(C) a 10-crop x 5-soil India agronomy library + Gate S0.4 local field campaign**, and **(D) a 12-feature competitive moat roadmap** informed by every 2025–2026 Indian and global player.

---

## 2. India-only real-data acquisition architecture (replacing US/Australian datasets)

### 2.1 Why no single satellite (including AlphaEarth) can feed `agrisim` alone

- **AlphaEarth Foundations (`GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL`, `gs://alphaearth_foundations`, CC-BY 4.0):** Outputs **64-D annual numerical embeddings at 10 m x 10 m**, NOT overhead RGB photos and NOT calibrated volumetric water content (VWC). Our entire `30 m x 20 m` plot is only `3 x 2 = 6` pixels, and annual compression blurs India's Kharif, Rabi, and Zaid seasons. *Use AlphaEarth strictly for India-wide agro-climatic site similarity search and benchmark stratification.*
- **NISAR L4 100 m (ISRO Beta v1.0.0 released Dec 14, 2026 on Bhoonidhi) & NASA NISAR L3 200 m (`NISAR_L3_SME2_V1`):** Huge late-2026 breakthrough for free, open, all-weather L-band/S-band Indian soil moisture — **but** a `100 m x 100 m` pixel is still **16.7x larger** than our `600 m^2` plot and senses only the top `2–5 cm`. *Use NISAR strictly as a regional seasonal `mean_vwc` sanity anchor and monsoon watershed covariate.*
- **Soil Health Card (`soilhealth.dac.gov.in`):** Measures **12 chemical fertility values only** (pH, EC, OC, N, P, K, S, micronutrients) — **zero soil texture, zero bulk density, zero `Ks`/FC/PWP**. *Use only to flag saline high-EC blocks that bias cheap FDR probes.*

### 2.2 The 5-layer India-native real-data stack (all verified late-2026)

| Layer | Best verified India sources | Resolution / format | Programmatic access | License & commercial safety | Exact input into `agrisim` |
|---|---|---|---|---|---|
| **1. Weather & FAO-56 ET0** | **NASA POWER** (default commercial-safe); **Copernicus CDS ERA5-Land** (9 km hourly); **Open-Meteo Archive** (9 km hourly, academic only); **KSNDMC** (Karnataka GP rain via MoU) | Hourly rain (mm/h) + T/RH/wind/solar -> exact **FAO-56 Penman-Monteith ET0** | Pure HTTPS JSON (`httpx`) / `cdsapi` | NASA POWER = **Public Domain**; ERA5-Land = **CC-BY 4.0**; Open-Meteo free & raw IMD (`imdlib`) = **NON-COMMERCIAL ONLY** | `WeatherConfig.rain` (`RainEvent` hourly bursts for Green-Ampt runoff!) + `PhysicalSoilConfig.et0_mm_per_day` |
| **2. Soil Texture & Indian Hydraulics** | **ISRIC SoilGrids 250 m v2.0** COGs (`/vsicurl/https://files.isric.org/soilgrids/latest/data/`) + **Indian Pedotransfer Functions** (Adhikary 2008; Patil 2012–13 Vertisols; Santra 2018 Aridisols) | 250 m at `0–5` & `5–15 cm` (`sand`, `silt`, `clay`, `bdod`, `soc`, Q0.05/Q0.95) | `rasterio` `/vsicurl/` COG streaming (avoid flaky `rest.isric.org` beta) | **CC-BY 4.0** (commercial + academic OK) | `PhysicalSoilConfig` overrides (`texture`, `theta_s`, `ks_mm_per_h`, `b`, `field_capacity`, `wilting_point`), converting gravimetric Indian PTFs via $\theta_v = \theta_g \rho_b$ |
| **3. India Ground Validation & Regional Moisture** | **EcoIrrigate** (Kolkata, `10.17632/8x4v7yy3ds.1`); **ICON / COSMOS-India** (4 of 7 stations in **Karnataka**: Berambadi, Madahalli, Singanallur, Dharwad via M-TROPICS); **Zenodo Pan-India RZSM 0.05 deg** (`10.5281/zenodo.15469972`); **NISAR L4 100 m** (Bhoonidhi) & **NASA L3 200 m** (`earthaccess`) | EcoIrrigate: 15-min ADC + VWC. ICON: Karnataka Alfisol & Vertisol watershed series. NISAR: 100–200 m / 6 d. Zenodo: 5 km daily RZSM | Direct download / Bhoonidhi STAC / `earthaccess` / M-TROPICS institutional request | EcoIrrigate & Zenodo = **CC-BY 4.0**; NISAR = **Open (ISP 2023 / NASA)**; ICON = academic request | Replaces US Cook Farm completely: `scripts/calibrate_ecoirrigate.py` validates `ProbeConfig`/`calibrate.py`; ICON Karnataka validates `weather.water_balance()` |
| **4. Boundaries, Macro Covariates & DEM** | **Resourcesat-2A LISS-IV** (5.8 m free, Bhoonidhi STAC); **Sentinel-2C** (10–20 m, OPTRAM B12); **Sentinel-1C** (10 m SAR); **NASA ECOSTRESS** (70 m diurnal LST/ET); **PlanetScope E&R** (3 m daily free for Indian university teams); **DeepMind ALU + AMED** (GeoJSON field polygons + trees/ponds + 15-d crops); **Google Open Buildings V3**; **FABDEM** (academic bare-earth DTM) / **Copernicus GLO-30** (commercial) | 3–30 m optical/SAR/DEM + GeoJSON parcels | Bhoonidhi STAC, Planetary Computer / CDSE STAC (`pystac-client`), NASA AppEEARS, Google Cloud ALU API | Copernicus/GLO-30/Open Buildings/LISS-IV (`>=5 m`) = **Free & Open**; Planet E&R & FABDEM = **Academic/Non-Commercial** | Irregular Indian farm polygons, rural shed obstacles, macro-slope/TWI, and `CovariateStack` layers (`optram_w`, `ndvi`, `tvdi`, `twi`) for KED |
| **5. Centimetre Row/Canopy & Sub-Metre VWC Truth** | **Hired DGCA-certified Karnataka/Maharashtra mapping crew** (`₹15k–₹35k` mobilization for 1–3 cm/px RGB + Thermal/Multispectral in Green Zones) + **Gate S0.4 local Karnataka tomato-plot probing** (120–150 points + 15–20 oven-dry cores @ `105 C`, `₹18k–₹24k` Tier-1 or `₹58k–₹75k` Tier-2 TEROS-12 kit) | `1–5 cm/px` GeoTIFF ortho + DSM + thermal; `0.5–2.0 m` probe grid @ `10 cm` depth | `agrisim digitize build` + `agrisim calibrate` | 100% owned by SMC team | Real `FieldLayout` (exact rows, curved lanes, stems, canopies, obstacles), real `# MEASURED` variogram, probe bias/noise, hard-soil crust threshold, and drip-stripe profile |

### 2.3 Late-2026 "Do-Not-Build-On" Pitfalls (Verified Dead Ends)

Do not waste engineering time on any of these verified traps:
1. **NICFI PlanetScope mosaics:** Discontinued January 23, 2025; Norway cancelled Phase 2 in late 2025. Apply for **Planet Education & Research (E&R)** (`3,000 km^2/mo` free for Indian university emails) instead.
2. **GalaxEye Mission Drishti:** Launched May 3, 2026, lost contact around July 7, 2026. No operational API in 2026–2027.
3. **Commercial Map Tile scraping (Google Map Tiles, Mapbox Satellite, Esri World Imagery):** Explicit TOS bans on downloading, caching, and ML feature extraction. Live UI backdrop ONLY.
4. **SVAMITVA 5 cm orthomosaics:** Maps inhabited rural residential *Abadi* villages, NOT croplands, and raw GeoTIFFs are non-public.
5. **ISMN India coverage:** Contains only **one** inactive historical station (`IIT_KANPUR`, 2011–2012); no `AMBUR` station exists in ISMN.
6. **Raw Bhoomi / AgriStack / NBSS&LUP bulk downloads:** Government-consent or copyright gated; no open bulk developer shapefile API.
7. **Buying DJI enterprise drones in India for off-campus flights:** Caught by the DGFT foreign drone import ban and missing DGCA Type Certificates — hiring a DGCA-certified local mapping crew (or using **DGCA Rule 42** on university-owned Green-Zone plots) is faster, cheaper, and legal.

---

## 3. Converting images into YAML and Python: the `farm2sim` (`agrisim digitize`) tool

**Can we convert overhead imagery into complete YAML + Python worlds for `agrisim`? YES — with strict separation between what images *can* measure directly (geometry, rows, canopies, obstacles, micro-topography, surface/thermal covariates) and what requires physics/ground calibration (10 cm subsurface VWC).**

### 3.1 Five-stage compilation pipeline (full equations in File `03`)

1. **Stage 1 — External Photogrammetry (Clean AGPL Isolation):** Operator runs **OpenDroneMap / WebODM** (**AGPL-3.0** — MUST stay an external standalone CLI, never imported or hosted inside `agrisim`!) or **Pix4Dfields** (100% offline Windows desktop) or **MicMac** (CeCILL-B) on raw drone photos to emit standard `1–5 cm/px` `ortho.tif` + `dsm.tif` + optional `thermal.tif`.
2. **Stage 2 — Crop Row, Curved-Lane, Stem & Obstacle Extraction (`farm2sim/{indices,rows,canopy,obstacles}.py`):**
   - Compute **`ExGR = 3g - 2.4r - b`** (default for Indian red Alfisols where red soil breaks plain `ExG`) or **`SAVI` / `NDRE`** (for multispectral).
   - Detect global row angle $\theta^*$ via dual consensus: **2D FFT power-spectrum peak** + **Radon projection variance** (`|theta_FFT - theta_Radon| < 3 deg`), then rotate to `agrisim`'s local metric SW-origin frame (`+x` along rows, `+y` across rows) saving UTM affine metadata in `georef.json`.
   - Measure `row_spacing` via cross-row autocorrelation; for bowed/contour-tilled Indian smallholder fields, track rows across overlapping `2–3 m` strips via Hungarian assignment + RANSAC + curvature-bounded cubic B-splines -> medial-axis `LineString` lanes.
   - Extract bare-ground `DTM` -> Canopy Height Model (`CHM = DSM - DTM`) -> peak stem locations + marker-controlled Watershed (`scikit-image`) canopy radii & safety-critical lateral overhang + missing-lattice `plant_dropout_prob` (with optional Apache-2.0 **SAM 2** [`$env:SAM2_BUILD_CUDA="0"`] / **DINOv2** refinement).
   - Mask shade trees (`CHM > 1.5 m`), farm ponds/wells (`NDWI`), and rural pump sheds (**Google Open Buildings V3**) into `obstacles[]`, and run an automated **AgriRover V3 feasibility audit** (`clear_lane >= 0.5958 m`, `headland >= 0.9543 + 2 * r_max`, `slope <= 16.2 deg`, `step <= 88 mm`).
3. **Stage 3 — Terrain TWI & Multi-Sensor Moisture/Stress Inversion (`farm2sim/{terrain,priors}.py`):**
   - Run a **~120-line pure-NumPy Priority-Flood (Barnes 2014) + Tarboton $D_\infty$ + TWI kernel** (`< 50 ms` on 40k cells; eliminates GPL `pysheds` and `richdem`!).
   - Compute observable moisture/stress covariates: **OPTRAM** (Sentinel-2 B12 SWIR vs NDVI, `RMSE ~0.035–0.06` on bare/sparse soil), **TVDI / CWSI** (UAV radiometric thermal or ECOSTRESS 70 m LST — detects 10–40 cm root stress even under full tomato canopy!), and **NISAR L-band / Sentinel-1 C-band Water Cloud Model** for cloud-free monsoon priors.
   - Fetch **SoilGrids 250 m COG + Indian PTFs** and 14 days of hourly **NASA POWER / ERA5-Land** rain + FAO-56 ET0 -> spin up `weather.water_balance()` weighted by TWI to create deterministic `hydro_prior` and optional `soil_prior.npy`.
4. **Stage 4 — Self-Contained Offline World Package (`worlds/<farm_id>/`):**
   Emits `world.yaml` (strictly validated via `agrisim.config.load()`), `geometry.geojson`, `georef.json`, `covariates.npz` (observable rasters ONLY, strictly isolated from `SoilTruth`), `soil_prior.npy`, `audit_report.json`, `preview.png`, and SHA-256 `manifest.json`.
5. **Stage 5 — Core `src/agrisim/` Upgrades (`benchmarks/v1/` 100% untouched):**
   - **`config.py` & `field.py` & `planning.py` & `safety.py`:** Multi-file `extends:` lists; `FieldLayout.from_geometry()` with irregular polygons, `Obstacle` keepouts, and curved/variable-length `LaneGraph` shortest paths (`scipy.sparse.csgraph.dijkstra`, keeping rectangular closed-form fast path untouched).
   - **`soil.py` & `mapping.py`:** `SoilTruth.from_array/from_file`; `CovariateStack` (never holds truth); **~150-line pure-NumPy Regularized KED (`KEDMapper`)** with 2-step Ridge-GLS + row-aligned anisotropic REML residual variogram + Cholesky BLUP (replacing installed `pykrige==1.7.3` `UniversalKriging`, which was verified to fit variograms on raw `Z` instead of residuals and blow up at low $n$!).
   - **`weather.py`:** Opt-in pure-NumPy **2-layer Richards/Darcy** (`0–10 cm` probe layer coupled to `10–40 cm` root zone via geometric-mean conductivity + upward capillary rise) + **cracking Indian Vertisol bypass flow** with swelling lag $\tau_{\text{swell}}$.

### 3.2 License-clean Windows Python 3.13 stack (critical traps avoided)

Full 24-package audit is in File `03` §5. The core `agrisim[digitize]` extra requires ONLY:
`rasterio` (BSD-3), `pyproj` (MIT), `geopandas` + `pyogrio` (BSD-3/MIT), `scikit-image` (BSD-3), `xarray` + `rioxarray` (Apache-2.0), `httpx` (BSD-3) — plus optional `[digitize-sat]` (`pystac-client`, `odc-stac`, `earthaccess`) and `[digitize-vision]` (`timm`, `torchgeo`, `sam2` with `SAM2_BUILD_CUDA=0`).

**Four license traps caught and banned:**
1. **`opencv-python-headless`** bundles **LGPLv2.1 FFmpeg DLLs** despite MIT metadata -> use **`scikit-image` + `scipy.ndimage`** instead!
2. **`pysheds`** and **`richdem`** are **GPL-3.0** -> replaced by our 120-line pure-NumPy Priority-Flood + $D_\infty$ TWI!
3. **`ultralytics` YOLO** and **`OpenDroneMap`** are **AGPL-3.0** -> never install or import!
4. **`nvidia/segformer-*` weights** (non-commercial) and **`rfdetr[plus]`** (Roboflow PML-1.0) -> avoid!

---

## 4. India crop and soil library + Gate S0.4 calibration strategy

Full agronomic tables, equations, and ready-to-copy YAMLs are in File `02` and `templates/`.

### 4.1 AgriRover V3 crop compatibility across 10 major Indian drip crops

AgriRover V3 requires **`clear_lane >= 0.5958 m`** (`width 0.392 + 2*(0.050 + 0.0519)`) and **`headland >= 0.9543 + 2 * canopy_radius_max`**:

- **EXCELLENT V3 FIT (priority commercial targets):**
  1. **Table Grapes Y-Trellis** (Nashik/Sangli/Vijayapura — `2.70 m` alley, `1.80 m` clear, ₹17–30+ L/ha).
  2. **Pomegranate HDP** (Solapur/Nashik/Koppal — `3.60–4.50 m` alley, `1.60–2.00 m` clear, ₹10–18 L/ha).
  3. **Staked Hybrid Tomato** (Kolar/Chikkaballapur/Nashik — `1.50 m` gives `0.90 m` clear; `1.20 m` is marginal at `0.600 m`, +4 mm).
  4. **Grand Naine Banana** (Jalgaon/TN/KA — `1.80 m` gives `1.00 m` clear; ~80% feeder roots in top `30–40 cm`).
  5. **Wide-Row Brinjal (`1.50 m`)**, **Wide-Row Bt Cotton (`1.50 m`)**, and **Wide-Row Sugarcane (`1.50–1.80 m`, Months 1–6 only before lodging)**.
- **HONEST V3 FAILURES (require variant chassis in software configs):**
  - **IIHR Polyhouse Capsicum (`0.40–0.50 m` path + `0.25–0.30 m` raised bed):** Needs `0.25 m` `PolyRover` + side-reach probe arm.
  - **Standard Chilli (`0.60–0.90 m`):** Needs `~0.24 m` narrow rover (V3 fits only wide `>= 1.15 m` hybrids).
  - **Onion BBF (`0.45 m` furrow + `1.20 m` bed) & Potato ridges (`0.40–0.45 m` furrow + tuber-spearing risk):** Need `1.65 m` `AgriRover-Straddle` gantry (or stationary probes for potato).

### 4.2 Five Indian soil profiles & mandatory dynamic `dry_threshold`

A hardcoded `dry_threshold: 0.18` fails across India (`0.22 VWC` is near Field Capacity on Kolar Red Sandy Loam and Permanent Wilting Point on Nashik Black Cotton Vertisol!). Every scenario must compute $\theta_{\text{trigger}} = \theta_{FC} - p(\theta_{FC} - \theta_{WP})$:
- **Red Sandy Loam (Alfisol — Kolar/Bengaluru):** FC `0.23`, WP `0.09`, tomato trigger **`0.174`**, severe dry crusting `>4.5 MPa` below `0.14 VWC` -> **`mapping.censored` mandatory**.
- **Black Cotton Soil (Vertisol — Nashik/Solapur/Vijayapura):** FC `0.40`, WP `0.22`, tomato trigger **`0.328`** (grapes `0.337`), dry cracks (`bad_contact_prob: 0.12`) + wet clay sticking (`~31.5 s` wash cycle) + 2-layer crack-bypass physics.
- **Alluvial Silt Loam (Inceptisol — IGP):** FC `0.29`, WP `0.12`, tomato trigger **`0.222`**, benign push forces (`<200 N`).
- **Red Lateritic (Ultisol — Coastal KA/Kerala/Konkan):** FC `0.26`, WP `0.14`, tomato trigger **`0.212`**, ironstone gravel strikes (`failure_prob: 0.06`, `bad_contact_prob: 0.10`).
- **Arid Sandy Loam (Aridisol — Rajasthan/N. Gujarat):** FC `0.16`, WP `0.06`, tomato trigger **`0.120`**, high EC (`2–8 dS/m`) + `50 C` heat.

### 4.3 Gate S0.4 local Karnataka campaign (₹18k–₹24k Tier-1 or ₹58k–₹75k Tier-2)

Leverage MSRIT Bengaluru's proximity to **ICAR-IIHR Hesaraghatta** (28 km), **UAS Bengaluru GKVK** (soil lab), and **Kolar/Chikkaballapur** commercial staked tomato plots:
- Build the `₹7k–₹9k` DIY 500 N load-cell 3-rod Ø3.5 mm + 30 deg cone force rig (tests Gates S0.1 `<= 258 N` & S0.2 `<= 220 N`), pair with 2x industrial RS485 FDR probes (Tier 1) or 1x **METER TEROS 12** SDI-12 on ESP32 (`₹24k–₹34k`, Tier 2), collect 120–150 spatial readings (logging every dry-crust refusal as `valid=false`!) + 15–20 undisturbed `100 cm^3` cores oven-dried at `105 C` for 24 h (free at college Civil/Geotech lab), and ingest directly via:

```powershell
uv run agrisim calibrate --readings data\kolar_readings.csv --lab data\kolar_lab_pairs.csv --extends ../demo.yaml --out runs\kolar_cal
```

---

## 5. 2026 competitive landscape and how `SMC` becomes best-in-market

Full competitor matrix and Indian RaaS unit economics are in File `04`.

- **Why ag-robotics startups died in 2024–2026 (Mineral, Small Robot Co., FarmWise, Naïo distress):** Selling heavy single-purpose capex hardware + "pretty scouting maps" without closed-loop actuation or incumbent distribution burns out in the ag-hardware Valley of Death. Even **Fasal**'s FY24 revenue (`₹34–35.5 Cr`) was ~91% fruit trading (only ~`₹3 Cr` pure IoT/SaaS), prompting Fasal to sell its produce arm to Innoterra (Mar 2025) and double down on **FasalJet / FasalJet Pro** valve automation (Jan 2026).
- **SMC's uncontested white-space moat:** Zero commercial product or academic simulator combines **(1) `farm2sim` India real-farm digitization**, **(2) 2-layer root-zone + Vertisol + emitter-clogging hydrology**, **(3) row-constrained zero-contact censored-insertion probing**, **(4) decision-focused IPP beating every published method (`75.2` vs `49.8` MoistureMapper / `47.8` DOV)**, and **(5) closed-loop `valve_schedule.json` + clogged-emitter fault tickets**.
- **Winning 3-phase India Go-To-Market:**
  1. **Wedge 1 ("SMC Smart-Walk" — Months 0–6, zero hardware burn):** Human operator + calibrated handheld Bluetooth/ESP32 probe + live `planned_survey` waypoint companion delivers paid **Clogged-Emitter & Drip Uniformity Audits + `valve_schedule.json`** in Kolar/IIHR tomorrow at 1/8th hardware capex while collecting India's first real `# MEASURED` dataset.
  2. **Wedge 2 (AgriRover V3 FPO RaaS — Months 6–18):** At `₹800/acre` (`400–550 ac/yr/rover`), one rover clears `₹1.6L–₹2.5L/yr` contribution margin (`15–24 mo` payback, `< 9 mo` under SMAM 40–80% FPO subsidy), saving farmers `₹10k–₹40k/acre` from 15–40% emitter-clogging yield losses (**10–40x farmer ROI**). Ship native valve adapters for **FasalJet**, **Netafim GrowSphere**, and **Jain Logic**.
  3. **Wedge 3 (Platform & OEM Licensing — Months 18–36):** License `agrisim` + `farm2sim` + `agribench v2` as the Soil-to-Valve Digital Twin Engine to drip OEMs, IoT platforms, agri-insurers/SatSure, and ICAR/SAU institutes.

---

## 6. Master phased build order (Milestones M13–M20)

Full per-milestone file lists, function signatures, unit tests, and QA gates live in [`05_AGENT_EXECUTION_PLAYBOOK.md`](05_AGENT_EXECUTION_PLAYBOOK.md):

1. **M13 (2–3 days):** Multi-file `extends:` list in `config.py` + 5 Indian Soil YAMLs + 10 Indian Crop YAMLs + `scripts/calibrate_ecoirrigate.py` (Kolkata CC-BY 4.0 real sensor validation).
2. **M14 (3–4 days):** Real geometry & raster support in core `agrisim` (`FieldLayout.from_geometry`, `Obstacle`, curved/variable `LaneGraph`, `SoilTruth.from_file`, `CovariateStack`, `view3d.py` v3) — zero breakage on `benchmarks/v1/`.
3. **M15 (3–4 days):** Pure-NumPy Regularized KED + row-aligned anisotropic variogram (`KEDMapper` in `mapping.py`) + 2-layer Richards/Darcy & cracking Vertisol physics (`weather.py`).
4. **M16 (3–4 days):** `farm2sim` India Priors Engine (`agrisim digitize priors`: SoilGrids 250 m COG + Indian PTFs + NASA POWER/ERA5 hourly + Sentinel-2 OPTRAM STAC + NISAR regional anchor + pure-NumPy TWI + spin-up).
5. **M17 (4–5 days):** `farm2sim` Image-to-YAML/Python CV Compiler (`agrisim digitize build` & `check`: ExGR/SAVI -> 2D FFT+Radon -> RANSAC+B-spline curved rows -> CHM+Watershed stems/canopies -> V3 clearance & 16.2 deg slope audit -> `worlds/<farm_id>/` bundle).
6. **M18 (Field campaign + 2 days):** Gate S0.4 Karnataka tomato-plot campaign (Kolar/IIHR) + "SMC Smart-Walk" companion + `scripts/calibrate_icon_karnataka.py` (ICON/M-TROPICS replacing US Cook Farm).
7. **M19 (3–4 days):** `agribench v2` (India real-data track, zone `water_regret` + AquaCrop-OSPy `₹/acre` yield loss, non-myopic lookahead, correlated GNSS drift, censored hard-soil default, CM5 compute gate).
8. **M20 (Ongoing scale):** Emitter-clogging `fault_tickets.json`, FasalJet/GrowSphere/Jain Logic `valve_schedule.json` v2 webhooks, Kannada/Marathi/Hindi WhatsApp + voice debrief, multi-rover SSI auction, and Phase-2 Gazebo/ROS 2 `ProbeService` bridge.

Every milestone finishes ONLY when all 7 repository gates pass cleanly in PowerShell 5.1 (`ruff check .`, `ruff format --check .`, `mypy`, `mypy --platform linux`, `pytest -q`, `.\scripts\check_licenses.ps1`, `uv run agrisim doctor`) plus `agrisim suite --tier quick --workers 8 --fail-on hard` whenever core simulation code changes.

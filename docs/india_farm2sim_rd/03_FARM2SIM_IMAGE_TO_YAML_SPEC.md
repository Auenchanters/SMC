# 03. `farm2sim` (`agrisim digitize`): image-to-YAML/Python tool architecture and physics spec

This is the complete engineering specification for building a **new tool inside `SMC` (`farm2sim` / `agrisim digitize`)** that converts overhead farmland imagery (drone RGB/multispectral/thermal orthomosaics, satellite GeoTIFFs, DEMs, and Indian field polygons) into **validated, offline, deterministic `agrisim` YAML + Python world packages**.

Every algorithm, equation, library license, and `src/agrisim/` seam below respects SMC's hard rules in `CLAUDE.md`: Windows x86-64 / Python 3.13 native wheels (no WSL/Docker/C++ build step), strict permissive license allowlist (`MIT`, `BSD`, `Apache-2.0`, `ISC`, `PSF`, `Zlib`, `CC0` — GEOS inside `shapely` is the lone documented LGPL exception), offline core execution, truth isolation, and zero changes to frozen `benchmarks/v1/` (`LOCK.json`).

---

## 1. End-to-end compilation pipeline (`image -> YAML + Python world`)

```text
RAW DRONE PHOTOS (optional)
  └─► External photogrammetry CLI (ODM/WebODM [AGPL - isolated!] OR Pix4Dfields OR MicMac)
        └─► ortho.tif (1-5 cm/px RGB/MS) + dsm.tif + optional thermal.tif

INPUTS TO `agrisim digitize` (100% permissive Python 3.13):
  ├─► [Geometry]   ortho.tif + dsm.tif + boundary.geojson (ALU / OSM / manual)
  │     ├─► ExGR / SAVI vegetation mask (`indices.py`)
  │     ├─► 2D FFT + Radon consensus row angle -> SW rotated local metric frame (`rows.py`)
  │     ├─► Autocorrelation spacing + RANSAC + curvature-bounded cubic B-spline rows (`rows.py`)
  │     ├─► CHM (DSM - DTM) + Watershed/blob stems & canopy radii + optional SAM2/DINOv2 (`canopy.py`)
  │     ├─► Obstacles (trees, ponds, sheds from Open Buildings, trellis posts) (`obstacles.py`)
  │     └─► Pure-NumPy Priority-Flood + D-inf slope/TWI + AgriRover V3 clearance/16.2 deg audit (`terrain.py`)
  │
  ├─► [Priors]     (lat, lon, date) via `agrisim[digitize-sat]`
  │     ├─► ISRIC SoilGrids 250 m COG (/vsicurl/) + Indian PTFs (Adhikary/Patil/Santra) -> PhysicalSoilConfig
  │     ├─► NASA POWER (commercial-safe) / ERA5-Land / Open-Meteo (academic) hourly rain + FAO-56 ET0
  │     ├─► Sentinel-2 B12 OPTRAM + Sentinel-1/NISAR WCM + ECOSTRESS/UAV Thermal TVDI/CWSI
  │     └─► 14-day `weather.water_balance` hydrological spin-up weighted by TWI + drip geometry
  │
  └─► [Compiler]   `package.py` -> Self-contained offline world bundle `worlds/<farm_id>/`:
        ├─► world.yaml           (strictly validated SimConfig extending configs/scenarios/rover_v3.yaml)
        ├─► geometry.geojson     (real boundary, obstacles[], curved/straight rows[], lanes[], stems[])
        ├─► georef.json          (EPSG, UTM SW origin, rotation_rad, GSD, 2x3 affine matrix)
        ├─► covariates.npz       (observable rasters ONLY: ndvi, exgr, twi, slope_deg, drip_dist, optram_w, tvdi)
        ├─► soil_prior.npy       (optional spun-up initial VWC grid for synthetic twin replay)
        ├─► audit_report.json    (per-lane V3 clearance vs 0.5958 m, headland margin, max slope vs 16.2 deg)
        ├─► preview.png          (4-panel visual QA plot)
        └─► manifest.json        (schema version, input/output SHA-256 hashes, provenance tags)
```

---

## 2. Photogrammetry layer and the AGPL-3.0 isolation boundary

Target flight for an Indian `0.1–2 ha` plot: `25–45 m` AGL, `>= 75%` front / `>= 70%` side overlap, 4–6 checkerboard GCPs (or RTK), projected to Indian UTM (e.g., `EPSG:32643` for Karnataka/Maharashtra), outputting `1–5 cm/px` orthomosaic + matching DSM GeoTIFF.

| Tool | License | Windows native | Multispectral + GeoTIFF DSM | Role in `farm2sim` |
|---|---|---|---|---|
| **OpenDroneMap (ODM) / WebODM** | **AGPL-3.0** (strong network copyleft) | Via Docker / WebODM Installer | **Yes** (RGB, MicaSense/DJI M3M radiometric, thermal, DSM/DTM) | **EXTERNAL OPERATOR TOOL ONLY.** Never `import`, wrap, or host ODM inside `agrisim` or `huggingface_space/` (doing so triggers AGPL-3.0 disclosure across the whole repo). `farm2sim` reads only its standard GeoTIFF outputs. |
| **Pix4Dfields** | Proprietary (~$1,990/yr, unlimited acreage) | **Yes (100% offline desktop)** | **Yes** (turnkey DJI M3M / MicaSense / thermal) | **Best commercial rural-India option** (no 4G upload bottleneck). |
| **MicMac** | **CeCILL-B** (BSD-equivalent; avoid GPL ALGLIB branch) | Yes (Win64 binaries) | Yes (steep CLI, weak turnkey MS) | Viable permissive external CLI for metrological DSM work. |
| **COLMAP** | **BSD-3-Clause** core *(avoid prebuilt binaries linked with GPL Graclus/PBA or AGPL LSD!)* | Yes | Partial (SfM/MVS point clouds; needs extra pipeline for GIS ortho) | Research SfM fallback only. |
| **AliceVision / Meshroom** | **MPL-2.0** (not on SMC Python allowlist) | Yes | 3D meshes (`obj`/`glb`), not GIS GeoTIFF orthos | Visualization only; skip for `farm2sim`. |

---

## 3. Image -> field geometry, crop rows, and canopy extraction

### 3.1 Spectral vegetation indices (`farm2sim/indices.py`)

Normalize DN `(R, G, B)` to `[0, 1]` and chromaticities $r = R/(R+G+B+\epsilon)$, $g = G/(R+G+B+\epsilon)$, $b = B/(R+G+B+\epsilon)$:

- **RGB-only indices (1–5 cm/px consumer drone):**
  1. **ExG** (Woebbecke et al., 1995): $\text{ExG} = 2g - r - b$
  2. **ExGR** (Meyer & Neto, 2008) — **default for Indian red Alfisols**, where high red soil reflectance fools plain ExG:
     $$\text{ExGR} = (2g - r - b) - (1.4r - g) = 3g - 2.4r - b$$
  3. **VARI** (Gitelson et al., 2002): $\text{VARI} = \frac{G - R}{G + R - B + \epsilon}$
  4. **CIVE** (Kataoka et al., 2003): $\text{CIVE} = 0.441r - 0.811g + 0.385b + 18.78745$ (inverted; combine with ExG via Otsu/Yen thresholding for shadow immunity)
- **Multispectral indices (DJI Mavic 3M / MicaSense / Sentinel-2 / PlanetScope):**
  5. **NDVI**: $(\text{NIR} - \text{Red}) / (\text{NIR} + \text{Red})$
  6. **NDRE** (resists saturation at $\text{LAI} > 3$ in mature staked tomatoes): $(\text{NIR} - \text{RedEdge}) / (\text{NIR} + \text{RedEdge})$
  7. **SAVI** ($L = 0.5$, suppresses bright bare-soil background in young rows): $\frac{\text{NIR} - \text{Red}}{\text{NIR} + \text{Red} + 0.5} \times 1.5$

### 3.2 Automated row orientation, spacing, and curved-row tracking (`farm2sim/rows.py`)

On vegetation index map $V(u, v)$ (`ExGR` or `SAVI`) cropped to boundary polygon at `2–5 cm/px`:

1. **Dual-consensus global row orientation $\theta^*$ and spacing $d_r$:**
   - **2D FFT Power Spectrum Peak:** Compute windowed spectrum $P(f_x, f_y) = |\mathcal{F}_2\{W \cdot (V - \bar{V})\}|^2$. Restrict search to spatial-frequency annulus $f \in [1/d_{\max}, 1/d_{\min}]$ (for Indian row crops, $d \in [0.5\text{ m}, 4.8\text{ m}]$). Peak $(f_x^*, f_y^*)$ yields:
     $$d_r^{\text{FFT}} = \frac{1}{\sqrt{f_x^{*2} + f_y^{*2}}}, \qquad \theta_{\text{row}}^{\text{FFT}} = \operatorname{atan2}(f_y^*, f_x^*) + \frac{\pi}{2} \pmod{\pi}$$
   - **Radon Transform Cross-Check (`skimage.transform.radon`):** Maximize cross-row projection variance over $\theta \in [\theta^{\text{FFT}} - 15^\circ, \theta^{\text{FFT}} + 15^\circ]$ in `0.25 deg` steps:
     $$\theta^* = \arg\max_\theta \operatorname{Var}_s\!\big[\mathcal{R}\{V\}(\theta, s)\big]$$
   - **Confidence gate:** Require $|\theta^{\text{FFT}} - \theta^{\text{Radon}}| < 3^\circ$; otherwise flag manual angle review or curved-row tracking.
2. **Local metric rotation & straight-row extraction:** Rotate raster and boundary by $-\theta^*$ around SW corner of the aligned bounding box so rows run along `+x` and lanes separate along `+y`. Autocorrelation of the 1D cross-row profile $p(y) = \frac{1}{L_x}\int V_{\text{rot}}(x, y)\,dx$ gives `row_spacing`; `scipy.signal.find_peaks` gives `row_y`; 5th/95th percentiles of planted $x$ extent give west/east `headland`.
3. **Curved / non-parallel smallholder row tracking:** Because Indian power-tiller or contour-bund plots often bow `15–40 cm` laterally:
   - Slice along $x$ into overlapping `2.0–3.0 m` strips (`50%` overlap), find local cross-row peaks $\{y_{j,m}\}$ per strip, and link adjacent peaks with Hungarian assignment (`scipy.optimize.linear_sum_assignment`, gate $|\Delta y| < 0.35\,d_r$).
   - Reject weed outliers via RANSAC (`skimage.measure.ransac`), fit a curvature-bounded smoothing cubic B-spline (`scipy.interpolate.make_smoothing_spline`) $y_r(x)$ for each row, and derive medial-axis lane centerlines `lanes: tuple[LineString, ...]`.
   - If `max_lateral_deviation < 0.08 m`, collapse to straight `FieldConfig`; otherwise store polylines in `geometry.geojson`.

### 3.3 Individual plant stems, canopy radii, obstacles, and V3 audit (`canopy.py`, `obstacles.py`)

- **Tier 1 (Default — zero-GPU pure `scikit-image` + `scipy`, BSD-3):**
  1. **Canopy Height Model (CHM):** Morphological ground filter on bare inter-row lanes -> interpolate bare-ground `DTM` -> $\text{CHM} = \max(\text{DSM} - \text{DTM}, 0)$.
  2. **Stems & dropout:** Along each tracked row $y_r(x)$, smooth `CHM` (or $V$) with $\sigma \approx 0.3\,d_{\text{plant}}$, extract peaks (`skimage.feature.peak_local_max` / `blob_log`), derive `plant_spacing` via along-row autocorrelation, and count missing lattice slots for `plant_dropout_prob`.
  3. **Canopy radius:** Marker-controlled Watershed (`skimage.segmentation.watershed`) on `-distance_transform_edt(veg_mask)` (or `-CHM`) seeded at stems. Compute equivalent radius $r_k = \sqrt{A_k/\pi}$ and safety-critical lateral overhang $w_{y,k}$ perpendicular to the lane -> `canopy_radius_min` (10th pct) and `canopy_radius_max` (95th pct).
- **Tier 2 (Optional `[digitize-vision]` — strictly permissive deep models):**
  - **SAM 2** (`facebookresearch/sam2`, **Apache-2.0 code & weights**): Point-prompted with Tier-1 stem peaks for overlapping canopies & obstacles. **Windows Py 3.13 build fix:** set `$env:SAM2_BUILD_CUDA="0"` before install so it skips compiling `connected_components.cu` (`skimage.morphology` handles small-hole cleanup).
  - **DINOv2** (`timm` / `facebookresearch/dinov2`, **Apache-2.0**): Zero-label ViT patch clustering to separate red soil, black plastic mulch, weeds, shadows, and tomato foliage.
  - **RF-DETR core** (`rfdetr`, **Apache-2.0** — **NEVER install `rfdetr[plus]`**, which is Roboflow PML 1.0) or **RT-DETR** (`PekingU/rtdetr_*` in `transformers`, **Apache-2.0**): Detects stems, trellis posts, wells, and trees.
  - **DeepForest** (`deepforest`, **MIT**): Pretrained airborne tree-crown detector for masking Indian farm boundary shade trees.
  - **HARD LICENSE BANS:** **NEVER use `ultralytics` YOLO (AGPL-3.0)**; **NEVER use official `nvidia/segformer-*` pretrained weights (non-commercial NVIDIA Source Code License)**.
- **Obstacles & AgriRover V3 pre-flight audit:**
  - Extract shade trees (`CHM > 1.5 m`), ponds/open wells (`NDWI` / dark flat basins), pump sheds (`Google Open Buildings V3`), bunds, and trellis posts into `obstacles[]` in `geometry.geojson`.
  - Check every lane against V3's exact `0.5958 m` clear-lane width, headland `>= 0.9543 + 2 * r_max`, DTM slope `<= 16.2 deg`, and local step height `<= 88.0 mm`, then validate `world.yaml` with `agrisim.config.load()`.

---

## 4. Imagery -> soil moisture, terrain TWI, KED mapping, and 2-layer Vertisol physics

### 4.1 Physical honesty boundary

**Overhead RGB photography CANNOT measure 10 cm subsurface volumetric water content (VWC).** Visible light penetrates `< 1 mm`, soil brightness is confounded by clay/Fe-oxide/SOC mineralogy and solar angle, and tomato foliage blocks the drip line. Therefore `farm2sim` never pretends RGB pixels are ground truth; instead it uses peer-reviewed multi-sensor inversions + hydrology spin-up to build **(a) realistic digital-twin priors** and **(b) observable exogenous covariates (`CovariateStack`)** fused with physical rover readings via KED.

### 4.2 Peer-reviewed remote sensing inversion equations

1. **OPTRAM — Optical Trapezoid Model (Sadeghi et al., 2017, *Remote Sensing of Environment* 198:52–68)** — requires SWIR (Sentinel-2 Band 12 @ 2190 nm [20 m]):
   $$\text{STR} = \frac{(1 - R_{\text{SWIR}})^2}{2\,R_{\text{SWIR}}}$$
   Fit dry edge $\text{STR}_d(\text{NDVI}) = i_d + s_d\,\text{NDVI}$ and wet edge $\text{STR}_w(\text{NDVI}) = i_w + s_w\,\text{NDVI}$ across a multi-date cloud-free regional stack:
   $$W = \operatorname{clip}\!\left(\frac{\text{STR} - \text{STR}_d(\text{NDVI})}{\text{STR}_w(\text{NDVI}) - \text{STR}_d(\text{NDVI})},\ 0,\ 1\right), \qquad \hat{\theta}_{\text{OPTRAM}} = \theta_{wp} + W(\theta_s - \theta_{wp})$$
   *Verified accuracy:* `0.035–0.04 m^3/m^3` RMSE calibrated (`0.04–0.06` uncalibrated) on bare/sparse soil; **saturates under dense tomato canopy (`LAI > 3`)**, `20 m` pixels, blocked by monsoon clouds.
2. **Thermal-Optical Trapezoid: TVDI (Sandholt et al., 2002) & CWSI (Idso/Jackson, 1981)** — **detects 10–40 cm root-zone water stress even under full tomato canopy** via stomatal closure (`2–6 C` canopy warming):
   $$\text{TVDI} = \frac{T_s - T_{s,\min}(\text{NDVI})}{T_{s,\max}(\text{NDVI}) - T_{s,\min}(\text{NDVI})}$$
   $$\text{CWSI}_{\text{emp}} = \frac{(T_c - T_a) - (T_c - T_a)_{\text{LL}}}{(T_c - T_a)_{\text{UL}} - (T_c - T_a)_{\text{LL}}}, \qquad (T_c - T_a)_{\text{LL}} = a - b \cdot \text{VPD}$$
   Uses midday (`11:00–14:30 IST`) radiometric UAV thermal (emissivity `0.98`, pure-canopy pixels via ExGR mask) or NASA **ECOSTRESS 70 m LST** / Landsat-8/9 LST.
3. **SAR Soil Moisture Inversion (Cloud-Penetrating Monsoon Layer):**
   - **Water Cloud Model (Attema & Ulaby, 1978):** $\sigma^0_{\text{total}}(\theta) = A V_1 \cos\theta (1 - \gamma^2) + \gamma^2 \sigma^0_{\text{soil}}(\theta)$ with $\gamma^2 = \exp(-2 B V_2 / \cos\theta)$ -> invert $\sigma^0_{\text{soil}}$ -> Dubois (1995) dielectric $\varepsilon_r$ -> Topp (1980) VWC:
     $$\theta_v = -5.3\times 10^{-2} + 2.92\times 10^{-2}\varepsilon_r - 5.5\times 10^{-4}\varepsilon_r^2 + 4.3\times 10^{-6}\varepsilon_r^3$$
   - **NISAR L-band (`24 cm` wavelength, operational Dec 2026)** penetrates dense Indian crop canopies far better than Sentinel-1 C-band (`5.6 cm`).
4. **Pure-NumPy Topographic Wetness Index (`farm2sim/terrain.py`, ~120 lines, MIT, zero GPL!):**
   - Fill pits with **Priority-Flood** (Barnes et al., 2014, $O(n \log n)$ via Python `heapq`).
   - Route continuous flow with **Tarboton (1997) $D_\infty$** steepest-facet angle across each `3 x 3` neighborhood -> specific catchment area $a = A_{\text{upslope}} / L_{\text{contour}}$.
   - Compute **TWI** (Beven & Kirkby, 1979): $\text{TWI} = \ln(a / (\tan\beta + \epsilon_\beta))$. Executes in `< 50 ms` on a `50 m x 50 m` field at `0.25 m` (`40,000` cells) and completely avoids GPL `pysheds` / `richdem`.
5. **Hydrological Spin-Up (`farm2sim/priors.py`):** Pull SoilGrids 250 m COGs -> Indian PTFs -> `PhysicalSoilConfig`, pull 14–30 days of hourly rain + FAO-56 ET0 (NASA POWER / ERA5-Land / Open-Meteo), and run `weather.water_balance()` forward with infiltration weighted by normalized TWI + drip-row geometry -> deterministic `hydro_prior` covariate + synthetic initial `soil_prior.npy`.

### 4.3 Pure-NumPy Regularized KED (`KEDMapper` in `src/agrisim/mapping.py`)

**Why NOT `pykrige.uk.UniversalKriging`?** Direct inspection of `.venv/Lib/site-packages/pykrige/uk.py` (lines 342–354) revealed three flaws: (1) PyKrige fits its variogram on **raw `Z` instead of trend residuals** (biasing sill, range, and variance); (2) zero automatic anisotropy fitting; (3) unregularized saddle-point inversion blows up with `p = 4` covariates when only `n = 5–15` probes have been taken.

**Build a ~150-line pure-NumPy/SciPy `KEDMapper` (zero new dependencies):**
Given observable standardized covariates $\mathbf{f}(\mathbf{s}) = [1, c_1(\mathbf{s}), \dots, c_p(\mathbf{s})]^\top$ from `CovariateStack` (`optram_w`, `ndvi`, `tvdi`, `twi`, `drip_dist`) and $n$ valid/censored rover readings $(\mathbf{s}_i, z_i)$:
1. **Row-aligned geometric anisotropy:** $h_{\text{eff}}(\Delta x, \Delta y) = \sqrt{(\Delta x / \ell_x)^2 + (\Delta y / \ell_y)^2}$ with $C(h_{\text{eff}}) = \sigma_s^2 \exp(-h_{\text{eff}}) + \tau^2 \delta_{h=0}$.
2. **2-Step Iterative Ridge-GLS + REML Residual Variogram:**
   - Initial trend: $\hat{\boldsymbol{\beta}}^{(0)} = (\mathbf{F}^\top \mathbf{F} + \boldsymbol{\Lambda})^{-1}\mathbf{F}^\top \mathbf{z}$ ($\Lambda_{00} = 0$, $\Lambda_{jj} = \lambda > 0$ for $j \ge 1$ so weak covariates shrink cleanly at low $n$).
   - Fit $(\sigma_s^2, \tau^2, \ell_x, \ell_y)$ on residuals $\mathbf{e} = \mathbf{z} - \mathbf{F}\hat{\boldsymbol{\beta}}^{(0)}$ via bounded L-BFGS-B maximizing Profile REML.
   - Update GLS trend: $\hat{\boldsymbol{\beta}}_{\text{GLS}} = (\mathbf{F}^\top \mathbf{C}^{-1}\mathbf{F} + \boldsymbol{\Lambda})^{-1}\mathbf{F}^\top \mathbf{C}^{-1}\mathbf{z}$.
3. **Exact Positive-Definite Cholesky BLUP Mean & Variance:**
   $$\hat{z}_{\text{KED}}(\mathbf{s}_0) = \mathbf{f}_0^\top \hat{\boldsymbol{\beta}}_{\text{GLS}} + \mathbf{c}_0^\top \mathbf{C}^{-1}(\mathbf{z} - \mathbf{F}\hat{\boldsymbol{\beta}}_{\text{GLS}})$$
   $$\sigma^2_{\text{KED}}(\mathbf{s}_0) = C(0) - \mathbf{c}_0^\top \mathbf{C}^{-1}\mathbf{c}_0 + \mathbf{u}_0^\top (\mathbf{F}^\top \mathbf{C}^{-1}\mathbf{F} + \boldsymbol{\Lambda})^{-1} \mathbf{u}_0, \qquad \mathbf{u}_0 = \mathbf{f}_0 - \mathbf{F}^\top \mathbf{C}^{-1}\mathbf{c}_0$$
4. **Fallback ladder:** $n < \text{min\_readings}$ -> GlobalMean; $n < p + 4$ -> Ordinary Kriging or high-$\lambda$ KED; supports `_Readings` censored dry probes AND exposes `covariance()` for `planned_survey`.

### 4.4 Pure-NumPy 2-Layer Richards/Darcy + Cracking Indian Vertisol Physics (`src/agrisim/weather.py`)

Skip HYDRUS 2D/3D (proprietary) and AquaCrop-OSPy (daily 1D tipping-bucket, wrong timescale). Add an opt-in `PhysicalSoilConfig.subsurface: SubsurfaceLayerConfig | None = None` in pure NumPy:
- **Two coupled layers:** Layer 1 (probe zone `z_1 = 0.10 m`, $\theta_1$) + Layer 2 (root zone `z_2 = 0.30 m`, spanning 10–40 cm, $\theta_2$), midpoint $\Delta z_{12} = (z_1 + z_2)/2$.
- **Inter-layer Darcy-Buckingham flux** (geometric-mean conductivity $K_{12} = \sqrt{K(\theta_1) K(\theta_2)}$):
  $$h(\theta) = \frac{\psi_s}{100}\left(\frac{\theta}{\theta_s}\right)^{-b}, \qquad q_{12} = K_{12}\left(\frac{h(\theta_2) - h(\theta_1)}{\Delta z_{12}} + 1\right)$$
  Captures both downward wetting percolation and upward midday capillary wicking; sub-stepped/equilibrium-clamped for strict mass conservation.
- **Split FAO-56 ET:** Surface evaporation draws from Layer 1; transpiration splits across Layer 1 (`~35%`) and Layer 2 (`~65%`) weighted by each layer's stress factor.
- **Cracking Indian Vertisol bypass flow (`vertisol: VertisolConfig | None = None`):**
  - Crack index $\omega_{\text{eq}}(\theta_1) = \operatorname{clip}\!\left(\frac{\theta_{\text{crack}} - \theta_1}{\theta_{\text{crack}} - \theta_{wp}}, 0, 1\right)^\gamma$ with re-wetting clay swelling lag $\tau_{\text{swell}}$ ($\omega_{k+1} = \omega_k e^{-\Delta t/\tau_{\text{swell}}}$ if $\omega_{\text{eq}} < \omega_k$).
  - Excess water past Green-Ampt matrix intake $P_{\text{ex}} = \max(0, P_{\text{sup}} - I_{\text{mat}})$ bypasses straight into Layer 2 via open cracks:
    $$I_{\text{bypass}} = \min\!\left(\beta_{\max}\,\omega\,P_{\text{ex}},\ (\theta_s - \theta_2)\frac{1000\,z_2}{\Delta t}\right), \qquad R_{\text{runoff}} = P_{\text{ex}} - I_{\text{bypass}}$$

---

## 5. Strict license and Windows-x64 Python 3.13 wheel audit

Verified against PyPI, upstream `LICENSE` files, and `.\scripts\check_licenses.ps1`.

| Package | Exact license | Hidden caveats / license traps | Win-x64 Py 3.13 wheel | SMC verdict |
|---|---|---|---|---|
| `rasterio` | **BSD-3-Clause** | PyPI wheel bundles MIT GDAL/PROJ (+ optional LGPL GEOS, same class as `shapely`) | Yes (`cp313-win_amd64`) | **APPROVE** (`[digitize]`) |
| `pyproj` | **MIT** | Bundles MIT/X PROJ | Yes (`cp313-win_amd64`) | **APPROVE** (`[digitize]`) |
| `geopandas` | **BSD-3-Clause** | Uses `pyogrio` (MIT) + `shapely` + `pyproj` | Yes (`pyogrio cp313`) | **APPROVE** (`[digitize]`) |
| `scikit-image` | **BSD-3-Clause** | **Clean!** Zero LGPL FFmpeg; primary CV engine | Yes (`cp313-win_amd64`) | **APPROVE** (`[digitize]`) |
| `xarray`, `rioxarray` | **Apache-2.0** | Clean pure Python | Yes | **APPROVE** (`[digitize]`) |
| `httpx` | **BSD-3-Clause** | Clean pure Python | Yes | **APPROVE** (`[digitize]`) |
| `pystac-client`, `odc-stac` | **Apache-2.0** | Clean pure Python | Yes | **APPROVE** (`[digitize-sat]`) |
| `earthengine-api`, `earthaccess` | **Apache-2.0** / **MIT** | Clean pure Python (GEE / NASA Earthdata NISAR) | Yes | **APPROVE** (`[digitize-sat]`) |
| `imdlib` | **MIT** (code) | **DATA WARNING:** IMD raw data is strictly non-commercial | Yes | **ACADEMIC ONLY** (`[digitize-sat]`) |
| `ismn` | **MIT** (code) | **DATA WARNING:** ISMN data is strictly non-commercial | Yes | **VALIDATION SCRIPTS ONLY** |
| `sam2` | **Apache-2.0** (code + weights) | Set `$env:SAM2_BUILD_CUDA="0"` on Windows Py 3.13 | Pure Py w/ env var | **APPROVE** (`[digitize-vision]`) |
| `timm`, `torchgeo`, `rfdetr` (core) | **Apache-2.0** / **MIT** | Audit per-checkpoint license (`DINOv2` Apache-2.0 OK; **skip `rfdetr[plus]`** PML-1.0 & **skip `nvidia/segformer-*`** non-commercial weights) | Yes | **APPROVE** (`[digitize-vision]`) |
| `opencv-python-headless` | MIT wrapper / Apache-2.0 | **LGPL TRAP:** PyPI wheels bundle **LGPLv2.1 FFmpeg DLLs**! | Yes | **AVOID** — use `scikit-image` + `scipy.ndimage`! |
| `segment-geospatial` (`samgeo`), `deepforest` | MIT | Pull `opencv-python-headless` (LGPL FFmpeg caveat) | Yes | **CAUTION** — call `sam2` + `rasterio` directly instead |
| `pysheds` | **GPL-3.0-or-later** | Fails `check_licenses.ps1` | Pure Py | **HARD REJECT** (use pure-NumPy TWI!) |
| `richdem` / `richdem2` | **GPL-3.0-only** | Fails `check_licenses.ps1` + fails Win Py 3.13 C++ build | **No** | **HARD REJECT** (use pure-NumPy TWI!) |
| `ultralytics` | **AGPL-3.0** | Strong network copyleft; fails `check_licenses.ps1` | Yes | **HARD REJECT** |
| `whitebox` | MIT (open core) | Downloads Win64 binary at runtime (breaks offline guarantee if uncached) | Yes | **OPTIONAL ONLY** (prefer pure-NumPy TWI) |

---

## 6. Package layout, CLI commands, and `src/agrisim/` extension seams

### 6.1 Optional extras in `pyproject.toml`

```toml
[project.optional-dependencies]
digitize = [
    "rasterio>=1.4,<2",       # BSD-3
    "pyproj>=3.7,<4",         # MIT
    "geopandas>=1.0,<2",      # BSD-3 + pyogrio MIT
    "scikit-image>=0.25,<1",  # BSD-3 (replaces OpenCV)
    "xarray>=2025.1",         # Apache-2.0
    "rioxarray>=0.18",        # Apache-2.0
    "httpx>=0.28,<1",         # BSD-3
]
digitize-sat = [
    "agrisim[digitize]",
    "pystac-client>=0.8",     # Apache-2.0
    "odc-stac>=0.3.10",       # Apache-2.0
    "earthaccess>=0.11",      # MIT (NASA NISAR / ECOSTRESS)
]
digitize-vision = [
    "agrisim[digitize]",
    "timm>=1.0",              # Apache-2.0 (DINOv2)
    "torchgeo>=0.7",          # MIT
]
```

### 6.2 New `src/agrisim/farm2sim/` modules & PowerShell CLI

```text
src/agrisim/farm2sim/
  __init__.py    # lazy import guard with crisp install message if [digitize] not installed
  ingest.py      # GeoTIFF / DSM / Thermal / GeoJSON loader, CRS check, UTM->local affine
  indices.py     # ExG, ExGR, VARI, CIVE, NDVI, NDRE, SAVI, OPTRAM STR, TVDI, CWSI
  rows.py        # 2D FFT + Radon orientation, autocorrelation spacing, RANSAC+B-spline curved rows
  canopy.py      # CHM (DSM-DTM), Watershed/blob stems & radii, optional SAM2/DINOv2 hook
  obstacles.py   # Boundary, trees/ponds/sheds/posts extraction, V3 clearance + 16.2 deg slope audit
  terrain.py     # Pure-NumPy Priority-Flood + Tarboton D-inf + Beven-Kirkby TWI
  priors.py      # SoilGrids 250m COG + Indian PTFs, NASA POWER / ERA5 / Open-Meteo, S2 OPTRAM, spin-up
  package.py     # Deterministic worlds/<farm_id>/ writer + SHA-256 manifest + config.load() check
```

```powershell
# Digitize a drone orthomosaic + DSM + optional thermal into a validated SMC world bundle
uv run agrisim digitize build `
  --ortho data\kolar_ortho.tif `
  --dsm data\kolar_dsm.tif `
  --thermal data\kolar_lwir.tif `
  --boundary data\kolar_plot.geojson `
  --rover configs\scenarios\rover_v3.yaml `
  --fetch-priors `
  --out worlds\kolar_plot_01

# Fetch site soil (SoilGrids + Indian PTF) + weather (NASA POWER) + S2 OPTRAM priors only
uv run agrisim digitize priors --lat 13.136 --lon 78.129 --days 14 --weather-provider nasa-power --out worlds\kolar_prior

# Validate world bundle SHA-256 manifest, config schema, and AgriRover V3 clearances
uv run agrisim digitize check worlds\kolar_plot_01 --rover configs\scenarios\rover_v3.yaml

# Run 100% offline simulation on the digitized Indian farm
uv run agrisim run --config worlds\kolar_plot_01\world.yaml --seed 7 --policy planned_survey --view
```

### 6.3 Backward-compatible `src/agrisim/` seams (`benchmarks/v1/` 100% untouched)

1. **`config.py`:** Support `extends:` as `str | list[str]`; add optional `FieldConfig.geometry_path`, `SoilConfig.initial_grid_path`, `MappingConfig.method` += `"ked"` + `covariates_path` + `ked_ridge` + `anisotropic`, and `PhysicalSoilConfig.subsurface` (2-layer + optional `vertisol`). All default to `None` / `False`.
2. **`field.py`:** Add `Obstacle(kind, polygon)`, `GeoReference`, optional `obstacles` & `georef` on `FieldLayout`, and `FieldLayout.from_geometry(cfg, path)` loading irregular boundaries, obstacles, real stem/canopy arrays, and straight/curved `LineString` lanes. Update `free_space` and `site_ok()` to honor obstacle keepouts.
3. **`planning.py` & `safety.py`:** Extend `LaneGraph` with per-lane variable `(x_west_i, x_east_i)` / arc-length polyline routing (`scipy.sparse.csgraph.dijkstra`, already installed) while keeping the closed-form rectangular fast path intact. Extend `safety.contacts()` to check `layout.obstacles` and boundary containment.
4. **`soil.py`:** Add `SoilTruth.from_array(...)` and `SoilTruth.from_file(path, cfg)` with strict finite/bounds/shape checks. Keep truth isolation intact.
5. **`mapping.py`:** Add immutable `CovariateStack` (observable rasters only, never `SoilTruth`) and pure-NumPy `KEDMapper(_Readings)` wired into `make_mapper()`.
6. **`weather.py`:** Add `water_balance_2layer()` (Darcy-Buckingham geometric-mean flux + split FAO-56 ET + optional Vertisol crack bypass), called only when `cfg.physical.subsurface is not None`.
7. **`sim.py`, `cli.py`, `doctor.py`, `view3d.py`:** Wire loaders in `sim.py`, lazy `digitize` Typer sub-app in `cli.py`, manifest/V3 audit check in `doctor.py`, and optional `obstacles` / `boundary_poly` / `elevation_m` / draped ortho texture in `view3d.py` (`scene.json` v3, backward-compatible).

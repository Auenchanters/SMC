# 01. India-specific soil, moisture, weather, satellite, and UAV dataset catalog

Verified late-December 2026 technical catalog for `Auenchanters/SMC` (`agrisim`). Because SMC is focused strictly on crops in India, international benchmark farms (such as Cook Agronomy Farm in Washington, USA, NAIP/USDA CDL in the US, and Tarrawarra in Australia) are **not** used as target farm worlds. Every portal, API, spatial/temporal resolution, license, and limitation below was checked against official sources and mapped directly to `src/agrisim/`.

---

## 1. The core spatial and physical reality check

Before wiring any API into `agrisim`, keep four hard physical facts in mind:

1. **No public Indian remote-sensing product gives sub-metre intra-field soil moisture.** Even ISRO's newest **NISAR L4 100 m** soil moisture product (Beta v1.0.0 released December 14, 2026) has a `100 m x 100 m` (`10,000 m^2`) pixel — **16.7x larger** than our entire `30 m x 20 m` (`600 m^2`) default tomato field — and measures only the top `2–5 cm`, not the `10–40 cm` probe and root zone.
2. **AlphaEarth Foundations is not overhead farm photography.** `GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL` (`gs://alphaearth_foundations`, CC-BY 4.0) outputs 64-dimensional annual vector embeddings at `10 m x 10 m`. One `30 m x 20 m` plot is `3 x 2 = 6` pixels, and annual compression averages across Kharif, Rabi, and Zaid seasons. Use AlphaEarth only for India-wide agro-climatic site similarity search and benchmark stratification.
3. **Soil Health Card (`soilhealth.dac.gov.in`) has zero soil texture or hydraulic data.** It measures 12 chemical/fertility parameters (pH, EC, OC, N, P, K, S, Zn, Fe, Cu, Mn, B) — no sand/silt/clay fractions, no bulk density, and no Ks/FC/PWP. Its only use for `agrisim` is flagging high-salinity (EC) blocks where low-cost FDR probes suffer bias.
4. **India can still replace US/Australian datasets completely** by stacking four verified India-native layers:
   - **Weather & FAO-56 ET0:** Open-Meteo Archive (9 km hourly, academic/non-commercial) + **NASA POWER** (Public Domain, commercial-safe) + **ERA5-Land CDS** (9 km hourly, CC-BY 4.0, commercial-safe) + KSNDMC (institutional MoU for Karnataka village rain).
   - **Soil texture & Indian hydraulic priors:** **ISRIC SoilGrids 250 m v2.0** COGs (CC-BY 4.0) transformed via **Indian Pedotransfer Functions** (Adhikary 2008, Patil 2012/2013, Santra 2018) with mandatory gravimetric-to-volumetric conversion.
   - **India ground-truth validation:** **EcoIrrigate** (Kolkata, CC-BY 4.0, 15-min capacitive ADC + calibrated VWC) + **ICON / COSMOS-India** (4 of 7 stations inside Karnataka) + **Zenodo Pan-India Daily RZSM 0.05 deg** (CC-BY 4.0) + **NISAR L4 100 m / NASA L3 200 m**.
   - **Sub-metre field geometry & drip-stripe truth:** **Resourcesat-2A LISS-IV (5.8 m free)** + **PlanetScope E&R (3 m daily free for Indian university teams)** + **DeepMind ALU/AMED** polygons + **hired DGCA-certified 1–3 cm/px UAV survey** + **Gate S0.4 local Karnataka tomato-plot probing** into `agrisim calibrate`.

---

## 2. ISRO, NASA-ISRO NISAR, and Indian government soil-moisture & hydrology portals

### 2.1 Indian geospatial and space data policy tiers (NGP 2022 & ISP 2023)

Under the **National Geospatial Policy (2022)** and **Indian Space Policy (2023)** (enforced on NRSC Bhoonidhi via IN-SPACe):

| GSD tier | Who gets free access | Non-Government Entities (private universities, startups) | Notes |
|---|---|---|---|
| **>= 5 m GSD** | **Free and open for everyone** (public, academic, NGE, global) | Free on Bhoonidhi after account registration | Covers Resourcesat-2A LISS-IV (5.8 m), EOS-04 MRS/CRS, NISAR L4 100 m, CartoDEM 30 m. |
| **< 5 m to > 30 cm GSD** | Free only for verified **Government Entities (GE)** | **Commercial purchase via NSIL** (`eodata@nsilindia.co.in`, prepaid `Nxxxx00` account, 100% advance) | Covers Cartosat-2S/3 MX, CartoDEM 10 m / 2.5 m (~₹6,290/tile excl. tax). Academic discounts depend on GE vs private NGE status. |
| **<= 30 cm GSD at nadir** | Restricted | **Mandatory IN-SPACe authorization and vetting** + NSIL pricing | Covers Cartosat-3 PAN (~0.25–0.28 m, ~₹3,860–₹4,810+/scene). Slow procurement vs hiring a local UAV crew. |

### 2.2 Soil moisture and hydrology platforms

| Platform / Product | Verified URL / Endpoint | Spatial, temporal, and depth spec | Format & programmatic access | Auth | License & commercial rules | Exact mapping to `agrisim` |
|---|---|---|---|---|---|---|
| **NISAR — ISRO L4 Soil Moisture** *(Beta v1.0.0 released 14 Dec 2026)* | `https://bhoonidhi.nrsc.gov.in`<br>STAC: `https://bhoonidhi-api.nrsc.gov.in/data/search` | **100 m** (`0.000898 deg`); ~2 obs per 12-day cycle (~6-day revisit); surface **2–5 cm** (S/L-band + SMAP APS); target RMSE `< 0.06 m^3/m^3` | 32-bit float GeoTIFF (WGS84, fill `-9999`) + RQF GeoTIFF. Bhoonidhi OAuth `/auth/token` + `NISAR_SSAR_SoilMoisture` query | Free Bhoonidhi signup (API enable via `bhoonidhi@nrsc.gov.in`) | **Free Open Data (Indian Space Policy 2023)** — open to researchers, govt, and NGEs | Regional seasonal `SoilConfig.mean_vwc` sanity prior and watershed anchor (too coarse for 1.2 m rows; Beta/Provisional as of Dec 2026) |
| **NISAR — NASA L3 Soil Moisture (`NISAR_L3_SME2_V1`)** *(Provisional Dec 2026)* | `https://search.asf.alaska.edu` | **200 m** grid (~400 m effective); ~6-day revisit; **L-band** (canopy-penetrating, ~5 cm depth) | HDF5 + XML/YAML. Python SDKs: **`earthaccess`** (`short_name="NISAR_L3_SME2_V1"`) and **`asf_search`** | Free NASA Earthdata Login (`.netrc`) | **NASA Open Earth Science Data Policy** (free, commercial + research OK with attribution) | Cleanest Windows Python programmatic pipeline for all-weather L-band moisture prior over India |
| **NRSC Bhuvan — NHP / HYDROSiGHT & NOEDA** | `https://bhuvan.nrsc.gov.in`<br>`https://bhuvan.nrsc.gov.in/nhp/` | **0.05 deg (~5.5 km)** daily/weekly/monthly VIC soil moisture, SMAI, runoff, ET; plus **Permanent Soil Moisture Probes** (Ludhiana, Pantnagar, Hyderabad, Shadnagar) | GeoTIFF/NetCDF (VIC), CSV (probes). OGC **WMS/WMTS** only; bulk/FTP requires email request to `bhuvan@nrsc.gov.in` | Mandatory free Bhuvan account | Free for academic/research/non-commercial with ISRO/NRSC attribution; commercial redistribution restricted | Macroscale seasonal climatology; in-situ NHP probe CSVs useful for `water_balance()` validation if formally requested |
| **ISRO VEDAS** | `https://vedas.sac.gov.in` | Satellite soil moisture, agromet, NDVI/NDMI, rain, temp (regional/district/grid) | **VEDAS API Centre**: WMS API + **Temporal Profile Services** (point/polygon JSON/CSV time-series) | Free VEDAS signup + API key | ISRO/SAC portal terms (research/planning; check commercial clearance before commercial shipping) | Point/polygon seasonal NDVI curve to infer `PhysicalSoilConfig.crop_coefficient` (`Kc`) stage |
| **ISRO MOSDAC** | `https://www.mosdac.gov.in`<br>`https://www.mosdac.gov.in/swi/` | **SMAP Soil Wetness Index (SWI)** at **0.125 deg (~13–14 km)**; SCATSAT-1 Sigma-0; EOS-04 browse | NetCDF/HDF/GeoTIFF via cart order -> SFTP (`sftp://ftp.mosdac.gov.in`) | Free SSO login (General: ~3-day latency) | **Strictly scientific, academic, non-commercial** (commercial needs DoS clearance) | Too coarse and non-commercial-restricted for shipped defaults |
| **India-WRIS / NWIC + AIKosh Mirror** | `https://indiawris.gov.in`<br>`https://aikosh.indiaai.gov.in` | **NRSC VIC Soil Moisture**: **0.05 deg (~5 km)** daily VWC (%) at **0–15 cm** (June 2018–present), State/District/Basin; CWC hydro-met; CGWB groundwater | WebGIS CSV/Shapefile/GeoJSON; NWIC REST APIs (India IP often required); **AIKosh Python SDK** (`pip install aikosh`) | India-WRIS forms open; AIKosh free portal API key | Government of India / OGD aligned (attribution required) | Matches `agrisim`'s `0.10–0.15 m` layer depth better than 5 cm satellite skins, though district/5 km averaged |

---

## 3. Indian soil texture, soil property, and ground-truth networks

### 3.1 Soil texture and property databases

| Source | Verified URL | Parameters | Resolution & depth | Programmatic access | License & terms | Accuracy & `agrisim` role |
|---|---|---|---|---|---|---|
| **ISRIC SoilGrids 250 m v2.0 & WoSIS** | `https://soilgrids.org`<br>COGs: `https://files.isric.org/soilgrids/latest/data/`<br>REST: `https://rest.isric.org/soilgrids/v2.0/docs` | `sand`, `silt`, `clay`, `bdod` (bulk density), `soc`, `phh2o`, `cec`, `cfvo`, `wv0010`, `wv0033` (FC), `wv1500` (PWP) + `Q0.05`/`Q0.5`/`Q0.95` uncertainty | **250 m** grid; 6 depths (`0–5`, `5–15`, `15–30`, `30–60`, `60–100`, `100–200 cm`) | **Recommended:** COG/VRT via `rasterio` `/vsicurl/https://files.isric.org/soilgrids/latest/data/...` (avoid flaky `rest.isric.org` beta rate limits!). Also GEE `ISRIC/SoilGrids250m_v2_0` and OGC WCS | **CC-BY 4.0** (commercial + research OK — fully compliant with `CLAUDE.md`) | **Primary programmatic Indian soil prior** (`0–5` + `5–15 cm` weighted mean) -> pass through **Indian PTFs** (File `02`). **Caveat:** WoSIS under-samples India (sand RMSE can reach ~28% in sparse zones; Peninsular Alfisols have lower pixel confidence due to sharp micro-topography). Always tag `# PRIOR: SoilGrids250m` and calibrate on site. |
| **ICAR-NBSS&LUP & Bhoomi Geoportal** | `https://www.icar-nbsslup.org.in`<br>`https://www.bhoomigeoportal-nbsslup.in/` | Authoritative Indian soil taxonomy (orders/series), texture, depth, drainage, agro-ecological zones | 1:50K, 1:250K, 1:1M vector polygons | WebGIS view only; **no self-service bulk download API**. Raw shapefiles require formal request (`director.nbsslup@icar.gov.in`) / MoU / fee | **Copyright ICAR-NBSS&LUP** (research/planning only; commercial use and redistribution prohibited without written permission) | Authoritative reference check for Indian soil series; cannot be bundled in automated open downloads |
| **Soil Health Card (SHC) & `data.gov.in`** | `https://soilhealth.dac.gov.in`<br>`https://data.gov.in` | **12 chemical params only**: pH, EC, OC, N, P, K, S, Zn, Fe, Cu, Mn, B. **No texture, no bulk density, no hydraulics** | 2.5 ha (irrigated) / 10 ha (rainfed) grids, aggregated to village/block | Official SHC API credential-gated; front-end WAF/CAPTCHA protected (never scrape). Aggregated tables via `data.gov.in` OGD API | **GODL-India** on `data.gov.in` (commercial + non-commercial with attribution) | **Cannot set `PhysicalSoilConfig.texture`.** Use only to flag high-EC saline blocks that bias cheap FDR probes |

### 3.2 Ground soil moisture networks & open Indian datasets

| Dataset / Network | Verified URL / DOI | Location, resolution & contents | License & auth | Exact role in `SMC` |
|---|---|---|---|---|
| **EcoIrrigate (Mendeley Data)** — Saha et al. (2026) | `https://doi.org/10.17632/8x4v7yy3ds.1` | Experimental farms, **Kolkata, India** (Jan–Apr 2025); **15-min** multi-sensor IoT logs: **calibrated VWC**, raw capacitive **ADC**, soil temp, local met | **CC-BY 4.0**; direct free download | **Immediate India benchmark!** Build `scripts/calibrate_ecoirrigate.py` to test `agrisim.calibrate.fit_probe_calibration()` (ADC->VWC bias, noise, drift) and 15-min Indian drying/irrigation |
| **High-Resolution Daily RZSM for India (1981–2024)** — Abhishek et al. (Zenodo) | `https://doi.org/10.5281/zenodo.15469972` | Pan-India **0.05 deg (~5 km)** daily **root-zone soil moisture (RZSM)**, 1981–2024 (H08 + SMAP RF) | **CC-BY 4.0**; direct free download | Open historical seasonal RZSM climatology to initialize `SoilConfig.mean_vwc` for any Indian district and season |
| **ICON / COSMOS-India** — Upadhyaya et al. (2021) | `https://doi.org/10.3390/rs13030537`<br>M-TROPICS: `https://mtropics.obs-mip.fr/` | **7 Indian Cosmic-Ray Neutron Probe stations (since 2016), 4 INSIDE KARNATAKA**: Berambadi (`11.76 N, 76.58 E` Kabini CZO Alfisol), Madahalli (`11.73 N, 76.78 E`), Singanallur (`12.14 N, 77.22 E`), Dharwad (`15.29 N, 74.91 E` Vertisol), plus Pune, Kanpur, Henval. 150–250 m radius, 10–70 cm depth | Institutional research request via M-TROPICS (IISc/IRD) or IITM Pune | **Prime India-native replacement for US Cook Farm** to validate `weather.water_balance()` across Karnataka red and black soils |
| **Lesser Himalayan Hillslopes — Aglar Watershed** (HydroShare) | `https://www.hydroshare.org` | Uttarakhand, India (IIT Roorkee); **5-min** multi-point spatial soil moisture, rainfall, runoff | Open FAIR / **CC-BY** (free HydroShare account) | High-frequency multi-point Indian spatial soil moisture for temporal/spatial stress testing (note: steep hillslopes, not flat drip beds) |
| **ICRISAT Dataverse** | `https://dataverse.icrisat.org` (`10.21421/D2/`) | Semi-arid tropical India (Patancheru/Hyderabad Alfisols & Vertisols): watershed trials, soil profiles, weather | CGIAR Open Data (**CC-BY / CC-BY-NC**, check per dataset) | Verified Deccan Alfisol vs Vertisol profile hydraulics and watershed runoff benchmarks |
| **ISMN India Inventory** | `https://ismn.earth` | **Verified reality:** ONLY **1 historical station in all of India** (`IIT_KANPUR`, `26.5114 N, 80.23 E`, June 2011–Nov 2012, Water Scout SM100 at 10/25/50/80 cm). **No `AMBUR` network exists in ISMN.** | Free registration; **strictly non-commercial research**, no redistribution | Historical Indo-Gangetic alluvial single-point check only; do not rely on ISMN for modern Indian coverage |
| **ICAR KRISHI & KrishiKosh** | `https://krishi.icar.gov.in`<br>`https://krishikosh.egranth.ac.in` | Research trial datasets (KRISHI) & MSc/PhD theses from UASB, IIHR, MPKV, TNAU (KrishiKosh) | KRISHI: ICAR RDM / OGD; **KrishiKosh: strictly academic/educational** | Literature mining for Indian drip wetted-bulb widths (`strip_half_width`, `lateral_diffusivity_m2_per_h`) |

### 3.3 Karnataka, South India, and Maharashtra institutional data partners

| Institution | Verified URL / Contact | Data & assets | Access reality | Value for MSRIT Bengaluru SMC team |
|---|---|---|---|---|
| **KSNDMC / Varuna Mitra** | `https://ksndmc.org` (`Director@ksndmc.org`, Yelahanka, Bengaluru) | Ultra-dense **Gram Panchayat Telemetric Rain Gauges** + **Hobli Telemetric Weather Stations** across Karnataka | No open REST API (dashboards only; do not scrape). Institutional MoU / formal letter grants research CSVs | Located ~20 min from MSRIT; gives hyperlocal Gram Panchayat rainfall for Kolar/Bengaluru Rural scenarios |
| **ICAR-IIHR** (Hesaraghatta) | `https://www.iihr.res.in` | Arka hybrid staked tomato drip/fertigation/mulch research plots + on-campus soil lab (28 km NW of Bengaluru) | Institutional collaboration / academic request | **#1 target site for Gate S0.4 real tomato-plot campaign** on Karnataka red sandy loam |
| **UAS Bengaluru (GKVK)** & KVK Hadonahalli | `https://uasbangalore.edu.in` | Soil physics lab (Dept. of SS&AC), dryland/horticulture plots, Doddaballapura farmer network | Academic collaboration / KVK testing fee (₹50–200/sample) | Agronomist review of `dry_threshold`, bulk density / retention verification, farmer introductions |
| **MPKV Rahuri** & **TNAU / TAWN** | `https://mpkv.ac.in`<br>`https://agritech.tnau.ac.in`<br>`https://tawn.tnau.ac.in` | MPKV: AICRP-IWM & *Phule Jal* Vertisol drip schedules. TNAU/TAWN: block-level AWS + soil moisture + drip manuals | Web portals/bulletins; no open developer bulk REST API | Authoritative Maharashtra Vertisol & Tamil Nadu drip schedules and crop coefficients |
| **Telangana ADeX** & **AgriStack / Karnataka FRUITS** | `https://adex.org.in`<br>`https://agristack.gov.in`<br>`https://fruits.karnataka.gov.in` | ADeX: consent-based DPI exchange (Telangana + IISc). AgriStack/FRUITS: Farmer ID, geo-referenced village/plot maps, Digital Crop Survey | ADeX: structured consumer agreement under ADMF. **AgriStack/FRUITS: strictly farmer-consent-gated under DPDP Act** — no bulk scientific downloads | Future commercial production connectors only (not open training datasets today) |

---

## 4. Indian weather and evapotranspiration (ET0) APIs

| API / Library | Verified URL | Spatial & temporal res (India) | Key variables for `WeatherConfig` | Windows Py 3.13 access | Rate limits | Exact license & commercial rules |
|---|---|---|---|---|---|---|
| **NASA POWER API** *(Best commercial-safe default)* | `https://power.larc.nasa.gov/api/temporal/{hourly\|daily}/point`<br>`https://power.larc.nasa.gov/docs/` | Met: `0.5 x 0.625 deg` (~50–65 km); Solar: `1 deg`. **Hourly & daily** | `PRECTOTCORR` (mm/h), `T2M`, `RH2M`, `WS2M`, `ALLSKY_SFC_SW_DWN` -> compute exact **FAO-56 Penman-Monteith ET0** in ~25 lines of pure NumPy | Pure HTTPS JSON (`httpx`/`urllib`); free `api.data.gov` key | 1,000 req/hr; max 15 params/call (hourly) | **Public Domain / Open NASA Data** — **100% free for commercial AND academic use** |
| **Copernicus CDS ERA5-Land** *(Best 9 km commercial-safe archive)* | `https://cds.climate.copernicus.eu/` (`reanalysis-era5-land`) | **~9 km (`0.1 deg`)**, **hourly**, 1950–present (~5-day lag) | `total_precipitation` (**must de-accumulate from 00 UTC!**), `2m_temperature`, `2m_dewpoint_temperature`, `10m_u/v_wind`, `surface_solar_radiation_downwards`, `volumetric_soil_water_layer_1..4` (**do NOT use raw `potential_evaporation` as FAO-56 ET0!**) | `cdsapi` + `~/.cdsapirc` + NetCDF (`xarray`) | Async server queue (batch offline caching) | **CC-BY 4.0** — **free for commercial AND academic use** with attribution |
| **Open-Meteo Archive & Forecast** *(Best academic rapid prototyper)* | `https://archive-api.open-meteo.com/v1/archive`<br>`https://api.open-meteo.com/v1/forecast` | Archive: **~9 km (ERA5-Land)**; Forecast: **9 km ECMWF IFS** + 90 m DEM. **Hourly & daily** | Direct hourly `rain` (mm), **direct hourly & daily `et0_fao_evapotranspiration`** (FAO-56 PM!), plus `soil_moisture_0_to_7cm`, `7_to_28cm` | Pure HTTPS JSON, zero API key on free tier | 600/min, 5,000/hr, 10,000/day | **LICENSE SPLIT:** Underlying ERA5-Land is CC-BY 4.0, **but Open-Meteo free API is STRICTLY NON-COMMERCIAL** (commercial needs paid plan or AGPLv3 self-host) |
| **IMD Gridded Data + `imdlib`** | `https://www.imdpune.gov.in`<br>`https://pypi.org/project/imdlib/` | Rain: **0.25 deg (~25 km)**; Tmin/Tmax: **1.0 deg (~110 km)**. **DAILY ONLY** (no hourly, no ET0) | Daily rain + Tmin/Tmax (Hargreaves-Samani ET0 approximation only) | `imdlib` (pure Python + `xarray`, caches `.GRD`/`.nc`) | Static annual archives | **LICENSE SPLIT:** `imdlib` library is **MIT**, **but raw IMD data is STRICTLY NON-COMMERCIAL** (commercial needs paid IMD/BharatKosh license) |

**Physics warning for `weather.py`:** `water_balance()` runs Green-Ampt infiltration/runoff (`min(supply_mm_per_h, capacity)`). Spreading daily rainfall uniformly over 24 h (`r / 24`) destroys Indian convective monsoon runoff (real storms dump `30–80 mm` in 1–2 hours). Always prefer **hourly rainfall** (NASA POWER, ERA5-Land, Open-Meteo Archive, or KSNDMC) over daily IMD grids for storm scenarios.

---

## 5. India satellite imagery, Indian NewSpace, field boundaries, and DEMs

### 5.1 Indian satellites (NRSC Bhoonidhi STAC API) & Indian NewSpace (Late-2026 verified)

Bhoonidhi programmatic STAC endpoints:
- Collections: `https://bhoonidhi-api.nrsc.gov.in/data/collections`
- Search: `https://bhoonidhi-api.nrsc.gov.in/data/search` (Bearer token via `/auth/token`)

| Sensor / System | Late-2026 status | Resolution & bands | Revisit | Access & pricing | Role in `SMC` / `farm2sim` |
|---|---|---|---|---|---|
| **Resourcesat-2 / 2A LISS-IV** | Operational | **5.8 m**; 3 VNIR (Green, Red, NIR — no Blue or SWIR) | 5 d steered (~24–26 d full swath) | **Free & Open** (`>= 5 m` tier on Bhoonidhi) | Best free Indian sub-10 m optical NIR/NDVI source for smallholder bunds & crop vigor |
| **EOS-04 (RISAT-1A)** | Operational | C-band SAR (MRS **33 m**, CRS **50 m** free; HRS 1 m / FRS-1 3 m paid) | 17 d systematic (MRS) | MRS/CRS **Free & Open**; HRS/FRS via NSIL | Coarse monsoon SAR backup (Sentinel-1C 10 m is sharper for free) |
| **Cartosat-2S / Cartosat-3** | Operational | 2S: 0.65 m PAN / 1.6 m MX. 3: **0.25–0.28 m** PAN / 1.2 m MX | ~4–5 d steerable | **Paid via NSIL** (~₹3,860–₹4,810+/scene) + **IN-SPACe `<= 30 cm` vetting** for Cartosat-3 | Slow & regulated for private/university teams; UAV hiring beats it on resolution and cost |
| **Pixxel Firefly** | **Operational** (6 Firefly sats deployed across 2025; *Honeybee* SWIR slated ~2027) | **~5 m**, **135+ narrow VNIR bands** (472–890 nm) | Up to 24-hr | Commercial via Aurora EO Studio / UP42 (**~$8/km^2**; +15% low-cloud) | Grant-funded research option for hyperspectral stress/SOC; lacks SWIR until Honeybee (2027) |
| **GalaxEye — Mission Drishti** | **NOT OPERATIONAL** (launched May 3, 2026; **lost contact ~July 7, 2026**; TDB-backed successors planned) | Pathfinder OptoSAR | N/A | No live API | **Do not depend on Drishti in 2026–2027** |
| **SatSure Sparta / KaleidEO** | Sparta: operational enterprise B2B. KaleidEO: pre-constellation (IN-SPACe PPP) | Sparta: 10 m 15-day crop/NDVI analytics | Commercial enterprise only | No free developer tier | Enterprise benchmark / future partner, not an open data input |

### 5.2 Field boundaries, crop maps, and foundation models in India

| Source | Identifier / Portal | Resolution / Format | Access & license | What it gives vs misses for `farm2sim` |
|---|---|---|---|---|
| **Google DeepMind ALU + AMED (AnthroKrishi)** | `agriculturalunderstanding.googleapis.com` (`lookupLandscape`, `monitorLandscape`); Google Earth ALU layer; Telangana ADeX | GeoJSON (`RFC 7946`) in Level-13 S2 cells (~1 km^2): **field polygons**, acreage, trees, farm ponds/wells (ALU, since 2011) + **15-day crop type, sowing & harvest** (AMED, since 2021) | Google Cloud project + API enablement (often developer-preview/partner-gated; live in Karnataka WRD & Telangana ADeX) | **Gives:** Real irregular Indian smallholder parcel boundaries, boundary trees, ponds/wells, Kharif/Rabi windows. **Misses:** Raw RGB pixels, intra-field row orientation/spacing, soil VWC. |
| **AlphaEarth Foundations** | GEE `GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL`; GCS `gs://alphaearth_foundations` (provider-pays COGs, 2017–2025) | **10 m** annual 64-D embeddings (Custom sub-annual in Enterprise Private Preview) | **CC-BY 4.0** (free, mandatory Google DeepMind attribution) | **Gives:** India-wide agro-climatic site similarity search & benchmark clustering. **Misses:** Raw imagery, intra-seasonal cycles, sub-metre rows, VWC. |
| **Google Open Buildings V3** | GEE `GOOGLE/Research/open-buildings/v3/polygons` & GeoParquet | Derived from ~50 cm imagery | **CC-BY 4.0** (free) | **Immediate obstacle mask** for rural farmhouses, pump sheds, and storage structures in `farm2sim` |
| **Dynamic World V1** & **ESA WorldCover 10 m** | GEE `GOOGLE/DYNAMICWORLD/V1` (2–5 d NRT); `ESA/WorldCover/v200` (static) | **10 m** cropland/tree/water/bare probabilities | **CC-BY 4.0** (free) | Automated cropland masking and Kharif/Rabi/fallow phenology check |
| **Karnataka Bhoomi / Dishaank** & **OSM India** | Dishaank app; Overpass API / Geofabrik `india-latest.osm.pbf` | Bhoomi: survey/hissa parcels (view-only; raw `.shp` restricted). OSM: roads/canals (ODbL; sparse rural field polygons) | Bhoomi: view-only without SSLR/KSRSAC MoU. OSM: ODbL | Manual single-farm cross-check (Bhoomi) and road/canal context (OSM) |

### 5.3 Global optical, SAR, thermal, high-res satellites, and DEMs over India

Cloud-native STAC endpoints (all work natively in Windows Python via `pystac-client` [Apache-2.0]):
- **CDSE STAC v1:** `https://stac.dataspace.copernicus.eu/v1/`
- **Microsoft Planetary Computer STAC:** `https://planetarycomputer.microsoft.com/api/stac/v1`
- **AWS Earth Search STAC:** `https://earth-search.aws.element84.com/v2`
- **NASA AppEEARS / CMR-STAC (`LPCLOUD`):** `https://appeears.earthdatacloud.nasa.gov/api/`

| Sensor / DEM | Resolution & bands | Revisit (India) | Programmatic ID | License & access | `farm2sim` role |
|---|---|---|---|---|---|
| **Sentinel-2 MSI** *(2A + 2B + 2C)* | **10 m** RGB+NIR, **20 m** Red-Edge & **SWIR (B11/B12)** | **2–5 days** | GEE `COPERNICUS/S2_SR_HARMONIZED`; STAC `sentinel-2-l2a` | **Free & Open** (Copernicus, commercial OK) | **Primary optical backbone:** NDVI/NDMI/SAVI + **OPTRAM** (`B12` SWIR) surface moisture covariate |
| **Sentinel-1 SAR** *(1A + 1C)* | **~10 m** C-band VV/VH | **6–12 days** *(restored by S1C)* | GEE `COPERNICUS/S1_GRD`; PC STAC `sentinel-1-rtc` | **Free & Open** (Copernicus, commercial OK) | Monsoon cloud-free SAR backscatter & roughness/moisture change covariate |
| **NASA ECOSTRESS (Col. 2)** | **70 m** tiled COGs (5 TIR bands -> LST + **PT-JPL ET / Soil Evap**) | **~3–5 days** at **varying diurnal solar hours** | NASA AppEEARS / CMR-STAC `LPCLOUD` (`ECO_L2T_LSTE`, `ECO_L3T_JET`) | **Free & Open** (NASA Earthdata login) | Diurnal midday thermal stress & evaporative partitioning across Indian farmland |
| **Landsat-8 / 9 (C2 L2)** | **30 m** optical/SWIR; **100 m** TIR (resampled 30 m LST) | **8 days** | GEE `LANDSAT/LC08/C02/T1_L2`, `LC09`; STAC `landsat-c2-l2` | **Public Domain** | Long-term 30 m LST & TVDI thermal stress baseline |
| **PlanetScope (SuperDove)** | **3 m**, 8 bands (incl. Red-Edge + NIR) | **Daily** | Planet Data/Orders API v2 | **Free for verified Indian universities (Planet E&R Program: ~3,000 km^2/mo non-commercial)**; SkySat (0.5 m) excluded (paid only) | **Best legal sub-5 m optical source for student/university teams** to trace smallholder field polygons & within-field vigor |
| **NICFI Planet Mosaics** | *(Discontinued)* | **DEAD** | Ended **Jan 23, 2025**; Norway cancelled Phase 2 in late 2025 | No longer available | **DO NOT USE** |
| **Commercial Map Tiles** *(Google Map Tiles, Mapbox Satellite, Esri World Imagery)* | ~0.3–0.6 m in peri-urban India | Static mosaic | **TOS BAN on downloading, caching, scraping, and ML feature extraction** (Esri allows non-commercial GeoAI strictly inside ArcGIS Pro only) | Commercial TOS | **Live visual UI backdrop ONLY — NEVER feed into `farm2sim` Python extractors!** |
| **FABDEM** (bare-earth DTM) vs **Copernicus GLO-30** (DSM) vs **CartoDEM** | **30 m** (CartoDEM 10 m / 2.5 m paid via NSIL) | Static | FABDEM: GEE `projects/sat-io/open-datasets/FABDEM` (OpenTopography/AWS). GLO-30: STAC `cop-dem-glo-30`. CartoDEM 30 m: Bhuvan/Bhoonidhi | **GLO-30: Free Commercial + Academic.** **FABDEM: Free Academic/Non-Commercial** (paid commercial). CartoDEM 30 m: Free ISRO terms | **FABDEM** removes bund trees & village houses (cuts vertical bias ~50% vs GLO-30) -> best 30 m macro-slope/TWI for academic research; use **GLO-30** for commercial purity. Micro-relief (`< 1 m`) requires UAV DSM/DTM. |

---

## 6. UAV / drone imagery in India: DGCA regulations, SVAMITVA reality, and INR costs

### 6.1 DGCA Drone Rules 2021, Rule 42 & DGFT import ban

- **Airspace (`digitalsky.dgca.gov.in`):** Most rural Indian farmland lies in **Green Zones** (up to 400 ft / 120 m AGL, no prior permission needed; verify on DigitalSky map to avoid Yellow/Red zones near airports/defense sites).
- **Registration & Pilot Rules:** UIN and DGCA Type Certificate (TC) are required for Micro (`250 g–2 kg`) and Small (`2–25 kg`) drones. Remote Pilot Certificate (RPC) is **exempt** for Nano (`<= 250 g`) drones and strictly non-commercial/recreational Micro operations, but **mandatory** for commercial operations and Small+ drones.
- **Rule 42 (University / R&D Exemption):** Recognized educational institutions and R&D organizations are exempt from TC, UIN, and RPC **strictly inside their own or rented premises located within a Green Zone**. Flying off-campus over a third-party farmer's plot triggers standard UIN + TC + RPC (or Nano/non-commercial rules).
- **DGFT Foreign Drone Import Ban (Feb 2022–present):** Complete foreign drones (including DJI Mavic 3M/3T) are restricted/banned from general commercial import (R&D/defense exceptions only) and typically lack a standard Indian DGCA Type Certificate.
- **SVAMITVA 5 cm orthomosaics — NOT USABLE:** Two blockers: (1) SVAMITVA maps **inhabited rural residential *Abadi* (lal dora) areas**, not agricultural croplands; (2) raw 5 cm GeoTIFFs are restricted and not publicly downloadable.
- **OpenAerialMap India:** CC-BY 4.0, but India coverage is fragmented disaster/urban patches rather than systematic farmland.

### 6.2 Public UAV row-crop datasets (CV algorithm testbeds ONLY — never Indian soil truth!)

Use these strictly to unit-test `farm2sim`'s row-detection, canopy-watershed, and photogrammetry code before flying an Indian farm:
- **WeedMap** (ETH Zurich, DOI `10.3929/ethz-c-000788571`): `~1 cm/px` 5-band MicaSense RedEdge-M orthomosaics + pixel masks (Academic/Research free; sugar beet, Switzerland/Germany).
- **PhenoBench** (Univ. of Bonn): `~1 mm/px` RGB UAV crop/leaf instance masks (Academic/Research).
- **Agriculture-Vision**: `10–20 cm/px` RGB+NIR aerial tiles with standing-water/drydown/endrow masks (Research/Non-Commercial, US).
- **ODMData**: Raw overlapping RGB & multispectral UAV flight sets for testing external OpenDroneMap photogrammetry.

### 6.3 Hiring vs buying drone mapping in Karnataka / Maharashtra (INR)

| Approach | Typical cost (INR) | Practical recommendation for `SMC` |
|---|---|---|
| **Hire DGCA-certified local mapping crew — RGB Photogrammetry** | **₹200–₹1,500/acre** or **₹8,000–₹18,000/day** *(min mobilization ₹15,000–₹35,000 for <20 ac + 18% GST)* | **BEST OPTION FOR 1–5 TEST FARMS.** Produces `1–3 cm/px` RGB GeoTIFF + micro-DSM/DTM with zero DGFT/TC headaches! |
| **Hire DGCA-certified crew — Multispectral (Mavic 3M / MicaSense) or Thermal (Mavic 3T)** | **₹800–₹3,500/acre** or **₹15,000–₹30,000/day** (+ mobilization & GST) | Adds calibrated RedEdge/NIR (`NDVI`/`NDRE`) + `640x512` radiometric thermal (`CWSI`/`TVDI`) for wet/dry patch mapping! |
| **Buy DJI Mavic 3M / 3T (R&D channel)** | **₹3.9L–₹5.7L+** (excl. GST; no standard DGCA TC) | Defer until high survey volume; R&D import/TC friction. |
| **Buy Indian DGCA Type-Certified Drone** *(Asteria A200-XT / ideaForge Ryno/Q6)* | **₹4.5L–₹15L+** (heavy Q6 up to ₹25L) | Defer to commercial RaaS scale. |
| **Sub-250 g Nano RGB Drone + External ODM** | **₹35,000–₹80,000** (exempt from UIN/TC/RPC in Green Zones) | Viable low-cost student fallback for `2–4 cm/px` RGB orthomosaic + relative DSM of a 1–5 acre plot (requires manual ground control markers for metric scale; no thermal/NIR). |

---

## 7. Verified URL and DOI index

- **ISRO Bhoonidhi & STAC API:** `https://bhoonidhi.nrsc.gov.in`, `https://bhoonidhi-api.nrsc.gov.in/data/collections`, `https://bhoonidhi-api.nrsc.gov.in/data/search`
- **NASA ASF DAAC (NISAR L3):** `https://search.asf.alaska.edu`
- **NRSC Bhuvan & NHP:** `https://bhuvan.nrsc.gov.in`, `https://bhuvan.nrsc.gov.in/nhp/`
- **ISRO VEDAS & MOSDAC:** `https://vedas.sac.gov.in`, `https://www.mosdac.gov.in`, `https://www.mosdac.gov.in/swi/`
- **India-WRIS & AIKosh:** `https://indiawris.gov.in`, `https://aikosh.indiaai.gov.in`
- **ISRIC SoilGrids v2.0:** `https://soilgrids.org`, `https://files.isric.org/soilgrids/latest/data/`, `https://rest.isric.org/soilgrids/v2.0/docs`
- **ICAR-NBSS&LUP & Bhoomi Geoportal:** `https://www.icar-nbsslup.org.in`, `https://www.bhoomigeoportal-nbsslup.in/`
- **Soil Health Card & OGD India:** `https://soilhealth.dac.gov.in`, `https://data.gov.in`
- **EcoIrrigate (Kolkata, CC-BY 4.0):** `https://doi.org/10.17632/8x4v7yy3ds.1`
- **Pan-India Daily RZSM 0.05 deg 1981–2024 (Zenodo, CC-BY 4.0):** `https://doi.org/10.5281/zenodo.15469972`
- **ICON / COSMOS-India (Upadhyaya et al. 2021) & M-TROPICS:** `https://doi.org/10.3390/rs13030537`, `https://mtropics.obs-mip.fr/`
- **HydroShare / ICRISAT Dataverse / ISMN:** `https://www.hydroshare.org`, `https://dataverse.icrisat.org`, `https://ismn.earth`
- **ICAR KRISHI & KrishiKosh:** `https://krishi.icar.gov.in`, `https://krishikosh.egranth.ac.in`
- **Institutional Portals:** `https://ksndmc.org`, `https://www.iihr.res.in`, `https://uasbangalore.edu.in`, `https://mpkv.ac.in`, `https://agritech.tnau.ac.in`, `https://tawn.tnau.ac.in`, `https://adex.org.in`, `https://agristack.gov.in`, `https://fruits.karnataka.gov.in`
- **Weather APIs:** `https://power.larc.nasa.gov/docs/`, `https://cds.climate.copernicus.eu/`, `https://archive-api.open-meteo.com/v1/archive`, `https://www.imdpune.gov.in`, `https://pypi.org/project/imdlib/`
- **Cloud STAC & NASA AppEEARS:** `https://stac.dataspace.copernicus.eu/v1/`, `https://planetarycomputer.microsoft.com/api/stac/v1`, `https://earth-search.aws.element84.com/v2`, `https://appeears.earthdatacloud.nasa.gov/api/`
- **DigitalSky (DGCA India):** `https://digitalsky.dgca.gov.in`
- **AlphaEarth Foundations:** `https://deepmind.google/blog/alphaearth-foundations-helps-map-our-planet-in-unprecedented-detail/`

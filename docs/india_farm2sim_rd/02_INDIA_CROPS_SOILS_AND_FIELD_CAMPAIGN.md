# 02. Indian row-cropped agronomy, soil profiles, and Gate S0.4 field calibration manual

This document defines the **India Crop and Soil Profile Library** (`configs/crops/*.yaml`, `configs/soils/*.yaml`) and the ground-truth sensor & field-campaign SOP for `Auenchanters/SMC` (`agrisim`), grounded against `src/agrisim/config.py`, `src/agrisim/calibrate.py`, `configs/scenarios/rover_v3.yaml`, `hardware/rover-v3/CALCULATIONS.md`, and `hardware/rover-v3/S0_BENCH_PROTOCOL.md`.

---

## 1. AgriRover V3 hard geometric and mechanical envelope

Every crop and soil config MUST be checked against AgriRover V3's exact physics and `SimConfig._check_geometry()` in `src/agrisim/config.py`:

- **Chassis footprint:** `width = 0.392 m` (`336 mm` track + `56 mm` tyre), `length = 0.640 m`, tower top height `= 0.672 m`, belly clearance `= 0.150 m`, mass `= 34.10 kg` (`334.5 N`), `safety_margin = 0.05 m`.
- **Exact tracking allowance (`config.py`):**
  $$\text{tracking\_allowance} = 0.015 + 0.320\sin(0.12) + 0.196(\cos(0.12) - 1) = \mathbf{0.05190\text{ m}}$$
- **Hard minimum clear inter-row lane width:**
  $$\text{clear\_lane} = \text{row\_spacing} - 2 \cdot \text{canopy\_radius\_max} \ge 0.392 + 2(0.050 + 0.05190) = \mathbf{0.5958\text{ m}}$$
  *(Note: `configs/demo.yaml` at `1.20 m` row spacing and `0.30 m` canopy radius gives `0.600 m`, passing by only `4.2 mm`.)*
- **Hard minimum headland width:** `turn_radius = hypot(0.196, 0.320) = 0.37525 m`, giving:
  $$\text{headland} \ge 2(0.37525 + 0.050 + 0.05190 + \text{canopy\_radius\_max}) = \mathbf{0.9543 + 2 \cdot \text{canopy\_radius\_max}\text{ m}}$$
- **Soil-force and terrain limits (`CALCULATIONS.md`):**
  - 3-rod Ø3.5 mm 17-4PH H900 probe, `100 mm` insertion depth (`110 mm` rods).
  - Chassis lift-off push limit on 15 deg slope: **`258.5 N`** (~`5.08 MPa` cone); flat: `267.6 N`; actuator max push: **`280 N`** (~`5.5 MPa`); single-rod Euler buckling: `294.4 N`.
  - Wet-clay pull-out actuator limit: **`220 N`** (modeled wet clay adhesion + suction: `107.5 N`).
  - Max climbable grade: **`16.2 deg`** (soft tilled loam); max articulated step: **`88.0 mm`**; static roll limit: **`37.8 deg`**.

**Config composition note (`config.py:421`):** `_read()` currently requires `extends:` to be a single string path. Adding list support (`extends: [../soils/red_sandy_loam_alfisol.yaml, ../crops/tomato_staked_kolar.yaml, rover_v3.yaml]`, merged left-to-right) is a ~6-line upgrade scheduled in Milestone M13 (`05_AGENT_EXECUTION_PLAYBOOK.md`) so crops, soils, and rovers compose cleanly without duplicating YAMLs.

---

## 2. Ten major Indian drip-irrigated crops (ICAR / IIHR / TNAU / MPKV / FAO-56)

### 2.1 Master agronomic, drip, economic, and V3 feasibility matrix

*For tall trellised or orchard crops (Grapes, Pomegranate, Banana), `canopy_radius_max` in `FieldConfig` represents obstacle radius inside AgriRover V3's `0–0.672 m` height slice (trunk, post, bund, low foliage), not the overhead trellis or leaf crown at `z > 1.3 m`.*

| # | Crop (Primary Indian hubs) | Indian drip row x plant spacing (m) | Obstacle width & rover-height radius `0–0.67 m` (m) | Clear lane vs V3 (`>= 0.596 m`) & honest fit verdict | Effective root depth `Zr` (m) *(active drip zone)* | Drip emitter spacing / flow / schedule | FAO-56 `Kc` (`ini / mid / end`) & depletion `p` | Indian drip yield & gross revenue (2025–26) |
|---|---|---|---|---|---|---|---|---|
| **1** | **Tomato — Staked hybrid** *(Kolar, Chikkaballapur, Nashik, Madanapalle)* | Single-row staked: **`1.20–1.50 x 0.45–0.60`**; TNAU paired-bed: `1.2 m` bed + `0.3 m` furrow | `0.45–0.60` (`r = 0.22–0.30` pruned upright on bamboo + GI wire) | **`1.50 m`:** `0.90 m` -> **PASS (+304 mm)**. **`1.20 m`:** `0.60 m` -> **MARGINAL (+4 mm)**. **TNAU `0.30 m` furrow:** **FAIL** | `0.70–1.50` *(top `0.25–0.40 m`)* | `0.40–0.50 m` inline; `2.0–4.0 L/h`; daily/alt-day `30–60 min` (`2–5 L/plant/d`) | `0.60 / 1.15 / 0.80` *(1.05–1.10 w/ mulch)*; **`p = 0.40`** | `50–95 t/ha`; ₹5–30+/kg -> **₹3.0–12.0 L/ha** |
| **2** | **Chilli — Irrigated hybrid / dry** *(Guntur AP, Byadgi/Haveri KA, Khammam TS)* | Std: `0.60–0.90 x 0.45–0.60`; wide hybrid: `1.05–1.20 x 0.45` | `0.35–0.55` (`r = 0.18–0.28`) | **Std `0.60–0.90 m`:** **FAIL**. **Wide `>= 1.15 m`:** `0.65 m` -> **CONDITIONAL PASS** *(std needs `~0.24 m` micro-rover)* | `0.50–1.00` *(top `0.20–0.35 m`)* | `0.40–0.60 m` inline; `2.0–4.0 L/h`; alt-day / 2–3 d | `0.60 / 1.05–1.15 / 0.60–0.85`; **`p = 0.30`** | Dry `2.0–4.5 t/ha` @ ₹170–250/kg -> **₹3.5–8.5 L/ha** |
| **3** | **Capsicum / Bell Pepper** *(Bengaluru Rural, Kolar, Pune, Nashik)* | Open: `0.60 x 0.45`. IIHR Polyhouse: `0.90–1.00 m` bed (`0.25–0.30 m` tall) + **`0.40–0.50 m` path** | `0.40–0.50` (`r = 0.20–0.25`; trellised vertically) | **HARD FAIL FOR V3:** `0.40–0.50 m` path `< 0.596 m` + raised bed `0.25–0.30 m` > belly clearance + center probe misses bed top. *(Requires `0.25 m` `PolyRover` + side-reach arm)* | `0.50–1.00` *(top `0.15–0.30 m`)* | 2 laterals/bed; `0.30–0.40 m`; `2.0–4.0 L/h`; 2–4 pulses/d in polyhouse | `0.60 / 1.05 / 0.90` *(polyhouse up to 1.15)*; **`p = 0.30`** | Open `15–25 t/ha` (**₹3–8 L/ha**). Polyhouse `80–120 t/ha` (**₹32–80+ L/ha**) |
| **4** | **Brinjal (Eggplant)** *(KA, TN, MH, WB, Odisha)* | Hybrid: `0.90–1.20 x 0.60–0.75`; wide hybrid: **`1.35–1.50 x 0.60`** | `0.60–0.75` (`r = 0.28–0.375` mature) | **`0.90 m`:** **FAIL**. **`1.20 m`:** passes early/mid, **FAILS late**. **Wide `1.35–1.50 m`:** `0.60–0.75 m` -> **PASS** | `0.70–1.20` *(top `0.25–0.40 m`)* | `0.40–0.60 m` inline; `2.0–4.0 L/h`; 2–3 d | `0.60 / 1.05–1.15 / 0.90`; **`p = 0.45`** | `30–45 t/ha` @ ₹10–25/kg -> **₹3.0–9.0 L/ha** |
| **5** | **Grapes (Table)** — Extended Y-trellis *(Nashik, Sangli, Vijayapura)* | **`2.70–3.00 x 1.50–1.80`** (ICAR-NRCG) | Overhead at `z = 1.4–2.0 m` (clears V3 `0.672 m`). At rover height: trunk + post + bund `r = 0.25–0.45` | **`2.70 m` alley:** `1.80–2.20 m` clear -> **EXCELLENT PASS (+1.20 m)** *(pair with 1–2 fixed 0.45 m deep sensors per block)* | `1.00–2.00` *(active drip `0.15–0.60 m`)* | 1–2 PC laterals/row; `0.50–0.75 m`; `2.0–4.0 L/h`; `7,000–31,500 L/ha/d` | `0.30 / 0.85 / 0.45`; **`p = 0.35`** | Export `25–37 t/ha` @ ₹70–110/kg -> **₹17–30+ L/ha** *(dom. ₹10–18 L/ha)* |
| **6** | **Pomegranate** — High-density *Bhagwa* *(Solapur, Nashik, Koppal KA)* | **`4.50 x 1.50–3.00`** or intensive **`3.60 x 1.50–2.00`** (ICAR-NRCP) | Pruned HDP `r = 0.80–1.25` | **`3.60–4.50 m` HDP:** `1.60–2.00 m` clear -> **EXCELLENT PASS** *(drive offset near drip line; headland >= `3.5–4.0 m`)* | `0.60–1.00` *(active `0.15–0.60 m` within 1 m of stem)* | 1–2 PC laterals; 2–4 x `4.0 L/h` emitters/tree; `20–45 L/tree/d` | `0.35 / 0.95–1.10 / 0.55`; **`p = 0.45`** | HDP `12–17 t/ha` @ ₹80–120/kg -> **₹10–18 L/ha** |
| **7** | **Sugarcane** — Wide-row / paired drip *(W. Maharashtra MPKV, N. Karnataka)* | Wide: **`1.50–1.80 x 0.45–0.60`**; paired `(0.60:1.20)` or `(0.90:1.80)` | Basal `r = 0.20–0.30` (Months 1–6); **lodges & trash-mulches Months 7–12** | **`1.50–1.80 m`:** **PASS Months 1–6**, **FAIL Months 7–12** (lodged cane, 25 cm earthing-up ridge, trash mat; buried 20 cm SDI sits below V3 10 cm probe) | `1.20–2.00` *(active drip `0.20–0.60 m`)* | `0.40–0.50 m` inline; `2.0–4.0 L/h`; `0.6–0.8 ETc` | `0.40 / 1.25 / 0.75`; **`p = 0.65`** | `110–135 t/ha` @ 2025–26 Central FRP ₹3,550/t -> **₹3.9–4.8 L/ha** |
| **8** | **Cotton (Bt)** — Drip *(Gujarat, Maharashtra, Telangana)* | Std: `1.20 x 0.45–0.60`; wide: **`1.50 x 0.50`**; HDPS: `0.60–0.90 x 0.15` | `r = 0.18–0.30` early -> `0.40–0.45` peak boll | **`1.50 m`:** **PASS full season**. **`1.20 m`:** PASS DAS 20–75, **FAIL peak boll**. **HDPS `0.90 m`:** **FAIL** | `1.00–1.70` *(drip feeders `0.25–0.50 m`)* | `0.40–0.50 m`; `2.0 L/h` (Vertisol) to `4.0 L/h` (sandy loam) | `0.35 / 1.15–1.20 / 0.70`; **`p = 0.65`** | `2.5–3.5 t/ha` @ 2025–26 MSP ₹7,710–8,110/q -> **₹1.9–2.8 L/ha** |
| **9** | **Banana (Grand Naine G-9)** *(Jalgaon MH, TN, KA)* | **`1.80 x 1.50`** (~3,700/ha) or `1.80 x 1.80`; HDP `1.50 x 1.50` (ICAR-NRCB) | Overhead leaves `z > 1.3 m`. At rover height: pseudostem + mound `r = 0.25–0.40` | **`1.80 x 1.50 m`:** `1.00 m` clear -> **GOOD PASS (+404 mm)**. **`1.50 m`:** `0.70 m` -> **PASS** *(watch bunch-propping bamboo poles M8–12)* | `0.50–0.90` *(**~80% feeder roots in top `0.30–0.40 m`** — strong match to 10 cm probe!)* | 2 x `4.0 L/h` drippers/plant (or inline `0.50 m`); `5–25 L/plant/d` | 1st yr `0.50 / 1.10 / 1.00` *(ratoon `1.00/1.20/1.10`)*; **`p = 0.35`** | `50–65 t/ha` (Jalgaon up to 80) @ ₹10–22/kg -> **₹5.0–12.0 L/ha** |
| **10a** | **Onion (Bulb)** — Raised BBF drip *(Nashik/Pune MH, Kolar/Chitradurga KA)* | **ICAR-DOGR BBF:** `1.20 m` bed (`0.15 m` tall) + **`0.45 m` furrow** (`1.65 m` pitch) | Dense 8-row leaf bed across `1.20 m` | **HARD FAIL FOR V3:** `0.45 m` furrow `< 0.596 m`, `0.15 m` bed = belly clearance, and center probe samples dry furrow, not bed. *(Requires `1.65 m` `AgriRover-Straddle` gantry)* | `0.30–0.50` | 2 laterals/bed @ `0.60 m`; `0.30–0.50 m`; `2.0–4.0 L/h` | `0.70 / 1.05 / 0.75`; **`p = 0.30`** | `20–30 t/ha` @ ₹10–35+/kg -> **₹2.5–8.0+ L/ha** |
| **10b** | **Potato** — Raised ridge drip *(Banaskantha GJ, Agra UP, Hassan KA)* | **ICAR-CPRI:** `0.50–0.60 m` ridge + **`0.40–0.45 m` furrow** | Canopy closes furrow completely by 35–45 DAP | **HARD FAIL FOR V3:** `0.40–0.45 m` furrow fails Day 1 + direct rod push risks **spearing shallow tubers** (`5–12 cm`). *(Use stationary sensors or high-clearance straddle gantry)* | `0.40–0.60` *(tubers at `0.05–0.15 m`)* | 1 lateral/ridge; `0.30–0.40 m`; `2.0–4.0 L/h` | `0.50 / 1.15 / 0.75`; **`p = 0.35`** | `30–36 t/ha` @ ₹10–25/kg -> **₹3.0–8.0 L/ha** |

### 2.2 Priority AgriRover V3 target ranking (Fit x Commercial Value under PMKSY-PDMC)

Under **PMKSY — Per Drop More Crop (PDMC)** (Category-A states: Karnataka, Maharashtra, Tamil Nadu, Gujarat; capped at 5 ha/beneficiary), central subsidies are **55%** (small/marginal) and **45%** (other), lifted by state top-ups to **75–90% in Karnataka**, **75–80%+ in Maharashtra**, **70–75%+ in Gujarat**, and **70–100% in Tamil Nadu** on DA&FW indicative cost norms (`₹1,19,422/ha` for close-spaced vegetables, `₹1,06,026/ha` for banana, `₹52,063–₹74,396/ha` for grapes/pomegranate). Consequently, drip systems are already widespread on India's highest-value horticulture plots.

**Top 5 AgriRover V3 deployment targets (no chassis redesign needed):**
1. **Table Grapes (Nashik / Sangli / Vijayapura)** — `1.80 m` clear alley, ₹17–30+ L/ha export value, acute emitter-clogging pain.
2. **Pomegranate HDP (Solapur / Nashik / Koppal)** — `1.60–2.00 m` clear alley, ₹10–18 L/ha value, water-scarce semi-arid belt.
3. **Staked Hybrid Tomato (Kolar / Chikkaballapur / Nashik)** — right next to MSRIT Bengaluru, `1.50 m` / `1.20 m` rows, acute red-soil crusting and emitter clogging.
4. **Grand Naine Banana (Jalgaon / TN / KA)** — `1.00 m` clear alley, ~80% feeder roots in top 30–40 cm (strong match to 10 cm probe).
5. **Wide-Row Sugarcane Months 1–6 (W. Maharashtra / N. Karnataka)** — `0.90–1.20 m` clear alley during critical formative/tillering moisture stage.

---

## 3. Indian pedotransfer functions (PTFs) and five Indian soil profiles

### 3.1 Why Clapp & Hornberger (1978) defaults fail on Indian soils

`src/agrisim/config.py` currently ships temperate US means from Clapp & Hornberger (1978). Peer-reviewed Indian soil-physics studies show large systematic biases on tropical Indian soils due to 2:1 expanding smectite clays (Deccan Vertisols), 1:1 kaolinite + Fe/Al-oxide crusting (Peninsular Alfisols & Laterites), and low-SOC high-bulk-density arid sands (Aridisols).

**Verified Indian PTF references to implement in `farm2sim/priors.py`:**
- **Adhikary et al. (2008)** (*Soil Research* 46(5):476–484): National Indian PTFs for FC (-33 kPa), PWP (-1500 kPa), AWC, and `Ks` from sand/silt/clay + bulk density.
- **Patil et al. (2012, 2013)** (ICAR-NBSS&LUP): Dedicated shrink-swell **Vertisol** PTFs for Indian black cotton soils.
- **Santra et al. (2018)** (*J. Earth System Science* 127(3):35, CAZRI SAWI database, $N = 370$): Hot arid western India **Aridisol** PTFs (validation gravimetric RMSE `2.65%` FC, `1.08%` PWP).

**Mandatory unit-conversion rule (do not skip!):**
Indian soil bulletins and PTFs report FC/PWP in **gravimetric water content** $\theta_g$ (`g/g` or `% w/w`). `agrisim` requires **volumetric water content** $\theta_v$ (`m^3/m^3`):
$$\theta_v = \theta_g \times \frac{\rho_b}{\rho_w}$$
Converting van Genuchten $(\theta_r, \theta_s, \alpha, n)$ to Campbell $(\psi_s, b)$ for `PhysicalSoilConfig`: match retention at `330 cm` (FC) and `15,000 cm` (PWP):
$$b = \frac{\ln(15000 / 330)}{\ln(\theta_{FC} / \theta_{PWP})} = \frac{3.8167}{\ln(\theta_{FC} / \theta_{PWP})}, \qquad \psi_s = 330 \left(\frac{\theta_{FC}}{\theta_s}\right)^b$$
Always also set explicit `field_capacity` and `wilting_point` overrides in `PhysicalSoilConfig` (checked automatically by `wp < fc < theta_s`).

### 3.2 Five major Indian agricultural soil profiles

Ready-to-use YAML files for all five profiles are in `docs/india_farm2sim_rd/templates/soils/`.

| Soil profile & Indian belts | `texture` base | Bulk density (g/cm^3) | `theta_s` | `ks_mm_per_h` | `FC / WP / AWC` (VWC) | `psi_s_cm` / `b` / `crust_factor` | Cone resistance (MPa): moist -> dry | Dry-season `ET0` (mm/d) | Mechanical & sensor caveats for AgriRover V3 |
|---|---|---|---|---|---|---|---|---|---|
| **1. Red Sandy Loam (Alfisol)** *(Kolar, Chikkaballapur, Bengaluru Rural, Madanapalle, Telangana)* | `sandy_loam` | `1.40–1.55` | `0.43` | `30.0` | `0.23 / 0.09 / 0.14` | `22.0 / 5.1 / 0.35` *(0.75 mulched)* | `0.5–1.5` -> **`2.5–4.5`** (CRIDA peak `>5–7`) | `5.2–6.2` | **High dry-crust refusal** below `0.14 VWC` (> V3 `258 N` lift-off). **Enable `mapping.censored`.** |
| **2. Black Cotton Soil (Vertisol)** *(Nashik, Solapur, Jalgaon, Vidarbha, Vijayapura, Koppal, MP)* | `clay` | `1.20–1.55` *(dynamic)* | `0.50` | `4.0` *(swollen)* | `0.40 / 0.22 / 0.18` | `42.0 / 10.8 / 0.65` | `0.6–1.4` -> **`3.0–6.0+`** + deep cracks | `5.5–8.0` | **Dual extremes:** dry cracks (`bad_contact_prob: 0.12`, refusal `<0.24`) + wet smectite sticking (pull-out toward `220 N`, wash share ~45% -> `31.5 s` cycle). Needs 2-layer crack-bypass upgrade in `weather.py`! |
| **3. Alluvial Silt Loam (Inceptisol)** *(Indo-Gangetic Plains: PB, HR, UP, Bihar)* | `silt_loam` | `1.35–1.50` | `0.46` | `22.0` | `0.29 / 0.12 / 0.17` | `60.0 / 5.4 / 0.70` | `0.5–1.5` -> `1.8–2.8` | `5.5–7.2` | **Best mechanical soil for V3:** push `<200 N`, low stickiness, low failure rate (`<10%`). |
| **4. Red Lateritic Soil (Ultisol/Oxisol)** *(Coastal KA, Kerala, Konkan MH)* | `sandy_clay_loam` | `1.20–1.45` | `0.47` | `55.0` | `0.26 / 0.14 / 0.12` | `28.0 / 6.8 / 0.75` | `0.4–1.2` -> `2.0–3.8` | `4.5–5.4` | **Ironstone gravel (`5–30 mm`)** risks rod strikes (`failure_prob: 0.06`, `bad_contact_prob: 0.10`); Fe-oxides shift FDR calibration; acidic pH `5.0–6.2`. |
| **5. Arid Sandy Loam (Aridisol)** *(W. Rajasthan CAZRI, N. Gujarat)* | `loamy_sand` | `1.48–1.65` | `0.40` | `85.0` | `0.16 / 0.06 / 0.10` | `14.0 / 4.4 / 0.45` | `<0.5–1.0` -> `2.0–4.0` | `7.0–9.0` | **High salinity EC (`2–8+ dS/m`)** breaks uncalibrated low-freq probes (need 70 MHz EC-compensated probe); `50 C` thermal soak; loose sand drag. |

### 3.3 Soil x crop irrigation trigger matrix (`mapping.dry_threshold`, VWC in `m^3/m^3`)

Computed via FAO-56 Readily Available Water: $\theta_{\text{trigger}} = \theta_{FC} - p(\theta_{FC} - \theta_{WP})$.
**A single hardcoded `dry_threshold: 0.18` is physically wrong across India:** `0.22 VWC` is nearly Field Capacity on Kolar Red Sandy Loam, over-wet on Rajasthan Aridisol, and Permanent Wilting Point on Nashik Black Cotton Vertisol.

| Crop group (FAO-56 `p`) | Red Sandy Loam Alfisol (`0.23 / 0.09`) | Black Cotton Vertisol (`0.40 / 0.22`) | Alluvial Silt Loam (`0.29 / 0.12`) | Red Lateritic Ultisol (`0.26 / 0.14`) | Arid Sandy Loam (`0.16 / 0.06`) |
|---|---|---|---|---|---|
| **Chilli / Capsicum / Onion (`p = 0.30`)** | `0.188` | `0.346` | `0.239` | `0.224` | `0.130` |
| **Grapes / Banana / Potato (`p = 0.35`)** | `0.181` | `0.337` | `0.231` | `0.218` | `0.125` |
| **Tomato (`p = 0.40`)** | **`0.174`** | **`0.328`** | `0.222` | `0.212` | `0.120` |
| **Brinjal / Pomegranate (`p = 0.45`)** | `0.167` | **`0.319`** | `0.214` | `0.206` | `0.115` |
| **Sugarcane / Bt Cotton (`p = 0.65`)** | `0.139` | **`0.283`** | `0.180` | `0.182` | `0.095` |

---

## 4. Field-campaign sensors, penetrometers, and India budget tiers (Gate S0.4)

### 4.1 Soil moisture probes purchasable in India (2025–2026 landed pricing)

| Sensor | Principle & frequency | Rod length | Protocol | Accuracy & salinity/soil caveats | Landed India price (INR) | India sourcing & verdict |
|---|---|---|---|---|---|---|
| **METER TEROS 12** *(Best ref value)* | 70 MHz Capacitance | 3 x 5.5 cm SS | **SDI-12** (VWC + T + EC) | `+-0.03 m^3/m^3` mineral (`EC < 8 dS/m`); `<1%` unit-to-unit; drops to `+-0.01–0.02` with site cal | **₹24,000–₹34,000** *(skip ₹90k ZL6 logger; read with ₹500 ESP32!)* | **Aimil Ltd.** **#1 recommended reference sensor** |
| **Campbell Scientific CS655** | Reflectometer + EC comp. | **2 x 12.0 cm SS** *(closest to V3 10 cm)* | **SDI-12** (VWC + T + EC) | `+-0.03 m^3/m^3` (`EC <= 8 dS/m`) | **₹40,000–₹58,000** | **Campbell Scientific India Pvt. Ltd.** Best depth match to AgriRover V3 |
| **Delta-T SM150T + HH150/HH2** | 100 MHz Impedance | 2 x 5.1 cm SS | Analog 0–1 V + thermistor | `+-0.03 m^3/m^3` after soil-type cal; rugged spot-checker | **₹55,000–₹80,000** | Scientific importers / IndiaMART |
| **Stevens HydraProbe** | 50 MHz Coaxial Impedance | 4 x 5.7 cm heavy SS | SDI-12 or RS485 Modbus | `+-0.01–0.03 m^3/m^3` gold standard | **₹65,000–₹85,000** | Scientific importers |
| **NEERX SHOOL (V3/V4)** *(Indigenous)* | WCR (ISRO/ICAR validated) | Multi-rod portable | Bluetooth / handheld | `+-3% VWC`, temp, salinity, 5,200 mAh | Quote via DeHaat / NEERX | Strong Indian commercial handheld benchmark |
| **Industrial RS485 3-Pin FDR** *(CWT / JXCT / Renke / SEN0600-class)* | Low/Mid-freq FDR | 3 x 7.0 cm SS | **RS485 Modbus-RTU** | **CAVEAT:** Uncalibrated RMSE is **`0.05–0.12 m^3/m^3`** with strong clay/Fe-oxide bias & **severe EC/fertigation drift**. Thin pins bend in `>3 MPa` crust! **Mandatory 15–20 core gravimetric calibration** brings ubRMSE to `~0.025–0.035`. | **₹1,500–₹4,500** (VWC+T); **₹3,500–₹8,700** (VWC+T+EC IP68 316SS) | **Robu.in / IndiaMART** (2–4 day delivery). Viable for Tier-1 student campaign **only with oven-dry cores + pilot hole jig** |

### 4.2 Force rig (Gates S0.1/S0.2) & phased INR campaign budgets

- **Highest-ROI Force Rig (`₹7,000–₹9,000`):** 500 N S-type load cell (IndiaMART `₹4,500–₹5,500`) + HX711 + ESP32 (`₹800`) + Peenya Bengaluru CNC-machined **3-rod Ø3.5 mm 17-4PH head** + screw-on 30 deg ASABE cone (`₹1,500–₹2,000`). Measures **both** exact V3 push/pull forces (`<= 258 N` / `<= 220 N`) and standard MPa cone resistance at 1/25th the price of an SC900 (`₹1.6L–₹3.2L`).
- **Gravimetric Core Kit (`₹5,000–₹10,000`):** 5 x 100 cm^3 SS304 core rings (`Ø50 x 50 mm`, machined locally `₹1,500–₹4,000`) + 20 aluminum moisture tins + `0.01 g` balance (`₹3,500–₹6,000`) + **₹0 college Civil/Geotech Lab 105 C hot-air oven** (IS:2720 Part 2).

| Tier | Budget (INR) | Hardware included | Deliverables unlocked |
|---|---|---|---|
| **Tier 1 (Student / Bootstrapped)** | **₹18,000 – ₹24,000** | 2 x IP68 RS485 FDR (VWC+T+EC) + ESP32/MAX485/SD handheld logger + DIY 500 N 3-rod/cone force rig + core rings/tins/scale + college oven | Passes **Gates S0.1, S0.2, and S0.4**; first `# MEASURED` Kolar tomato YAML |
| **Tier 2 (Research-Defensible)** | **₹58,000 – ₹75,000** | All of Tier 1 + **1 x METER TEROS 12 (SDI-12)** via Aimil (`₹30k`) on ESP32 + budget L1/L2 RTK GNSS (`u-blox ZED-F9P`, `₹16k`) | Publication-grade EC-immune reference + cm-level `(x_m, y_m)` tagging across Alfisols & Vertisols |
| **Tier 3 (Commercial Multi-State)** | **₹1,35,000 – ₹1,55,000** | Campbell CS655 or Delta-T SM150T + TEROS 12 + dedicated S0.1–S0.3 bench rig + RTK GNSS + dedicated lab kit | Multi-state Alfisol + Vertisol commercial calibration kit |

---

## 5. One-day Karnataka tomato-plot SOP (Gate S0.4 -> `agrisim calibrate`)

**Target partner sites near MSRIT Bengaluru (all Red Sandy Loam Alfisols):**
1. **ICAR-IIHR Hesaraghatta** (28 km NW): staked *Arka Rakshak*/*Arka Samrat* drip plots + on-campus soil lab.
2. **UAS Bengaluru (GKVK) + KVK Hadonahalli (Doddaballapura)** (35–45 km N): Dept. of SS&AC soil lab + farmer network.
3. **Commercial plots in Chikkaballapur / Sidlaghatta / Kolar / Malur** (55–75 km E/NE): real commercial `1.2–1.5 m` staked tomato plots with authentic emitter clogging and crusting.

**Field checklist (one morning, 5–6 hours total):**
1. **Grid setup (45 min):** Pick a `30 m x 20 m` (or `40 m x 24 m`) mid-season (`45–75 DAT`) staked tomato block **18–24 h after irrigation**. Stake SW origin `(0, 0)` with two 50 m tapes (`+x` along rows, `+y` across rows).
2. **Gate S3 geometry & drip uniformity audit (30 min):** Across 5 rows, measure `row_spacing`, `plant_spacing`, bed height, `canopy_radius_min/max` at `z = 0–0.67 m`, lowest trellis wire height, and run a 5-min catch-can test on 10 random emitters (`emitter_l_per_h` + Christiansen Uniformity `CU%`).
3. **Gate S0.4 spatial probe survey — 120 to 150 points (2.5 h):**
   - Coarse grid: every `2.0 m` along 6–8 alternating lanes (sampling both drip shoulder `row +- 0.18 m` and lane center `row +- 0.60 m` -> ~90–110 points).
   - Nested short-lag transects: 20–30 extra points at `0.5 m` and `1.0 m` spacings to resolve variogram nugget and lateral drip stripe.
   - **Never skip refusals:** whenever dry crust blocks insertion (or exceeds `258 N`), log `valid=false` and empty `value_vwc` so `fit_hard_soil_threshold()` calibrates `hard_below` and `dry_failure_rate`.
4. **Paired gravimetric cores — 15 to 20 samples (1.5 h):** Span 5 dry inter-row/clogged spots, 5 moderate bed-shoulder spots, and 5–10 freshly wetted emitter bulbs. Average 3 probe inserts within 10 cm (`probe_vwc`), extract undisturbed `100 cm^3` SS304 ring (`0–100 mm`), seal in tared aluminum tin, oven-dry at **`105 C` for 24 h**, and compute $\rho_b = M_{\text{dry}} / V_{\text{core}}$, $\theta_g = (M_{\text{wet}} - M_{\text{dry}}) / M_{\text{dry}}$, and $\text{lab\_vwc} = \theta_g \cdot \rho_b$.
5. **Gates S0.1 & S0.2 force tests (45 min):** Run 20 dry crust insertions (pass `<= 258 N`, zero rod bend) and 20 wet pull-outs after 5 s dwell at `20 mm/s` (pass `<= 220 N`) with the 500 N 3-rod head.
6. **Ingest directly into `agrisim` (Windows PowerShell 5.1):**

```powershell
uv run agrisim calibrate --readings data\kolar_readings.csv --lab data\kolar_lab_pairs.csv --extends ../demo.yaml --out runs\kolar_cal
```

*(Templates matching exact `src/agrisim/calibrate.py` headers are in `docs/india_farm2sim_rd/templates/field_readings_india.template.csv` and `lab_cores_india.template.csv`.)*

**Calibration acceptance gates:** `probe.ubrmse <= 0.03`, `probe.drift_flag == false` (otherwise apply linear slope/intercept correction in probe firmware), finite `variogram.range_m`, and copy `runs\kolar_cal\calibrated.yaml` into `configs/scenarios/` then verify `uv run agrisim doctor` reports `# MEASURED`.

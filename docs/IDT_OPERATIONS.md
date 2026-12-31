# AgriRover local operations

Use PowerShell at the project root. Use [the demonstration guide](IDT_DEMO.md) for the browser and projector. This page covers the data and reproducibility tools. Run `uv sync --frozen` during setup, while online. The demonstration launcher adds Gradio separately.

## Reproduce the checks

```powershell
uv run --frozen ruff check .
uv run --frozen ruff format --check .
uv run --frozen mypy
uv run --frozen mypy --platform linux --cache-dir .mypy_cache/linux
uv run --frozen pytest -q
.\scripts\check_licenses.ps1
uv run --frozen agrisim doctor
node hardware/rover-v3/audit.mjs
node hardware/rover-v5/validation/motion.mjs
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
uv run --frozen agrisim suite --tier quick --workers 4 --fresh-key idt-release-20261231-v1 --fail-on hard
uv run --frozen agrisim suite --suite benchmarks/v2 --tier quick --workers 4 --fresh-key idt-release-20261231-v2 --fail-on hard
uv run --frozen python benchmarks/v2/pilot.py --seeds 10 --budget 30
uv run --frozen python scripts/calibrate_ecoirrigate.py
```

The last command retrieves the published [Kolkata file](https://data.mendeley.com/datasets/8x4v7yy3ds/1) on first use, checks its digest, and reuses `data/ecoirrigate/`. The report goes to `runs/ecoirrigate/report.md`. Keep raw imagery, data, farm coordinates and personally identifiable records outside Git.

See [AgriBench v2](../benchmarks/v2/README.md) for the current field tests. Use the same keys and switch to `--tier full` to reproduce all 20,416 benchmark rows across both protocols. The India pilot below the suite commands is a separate historical check.

## One simulated mission and the offline archive

```powershell
$kolar = 'configs/scenarios/india_kolar_tomato_v3.yaml'
$root = 'runs/idt-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
$db = "$root/live.sqlite"
uv run --frozen agrisim db migrate --store $db
uv run --frozen agrisim run --config $kolar --policy planned_survey --budget 30 --seed 7 --out "$root/missions" --scene --store $db --farm idt --field tomato
uv run --frozen agrisim db verify --store $db
uv run --frozen agrisim db backup --store $db --out "$root/backup"
uv run --frozen agrisim db restore --store "$root/backup/field.sqlite" --out "$root/restored"
uv run --frozen agrisim db verify --store "$root/restored/field.sqlite"
```

Import completed simulation folders with `uv run --frozen agrisim import PATH --store $db --farm idt --field tomato`. Give different layouts distinct field names. Import is idempotent for unchanged files in the same folder. The archive stores an index and hashes, with files kept on disk. Backup copies both the database and indexed files. Specify a fresh destination on a separate drive for an actual backup. Restore directly from the backup at its original path into a fresh destination. Keep that path intact until the restored copy passes verification. Do not rename or move a stored archive by hand.

Save revised scenarios and revised exports in new mission folders. Editing an indexed file triggers a verification error. A failed copy may leave `incomplete.sqlite` for diagnosis. Use verified `field.sqlite` copies only. This archive is separate from the Console's `runs.sqlite`.

## Record a guided walk

```powershell
$kolar = 'configs/scenarios/india_kolar_tomato_v3.yaml'
uv run --frozen agrisim walk --config $kolar --budget 30 --seed 7
```

The first suggested stop on this template is (3.250, 3.750) m. Use an actual surveyed layout before an outdoor walk. Coordinates start at the southwest corner and increase east and north. Check obstacles, row width and plot access in person. Record elapsed seconds, actual position, VWC, depth and sensor ID. Record a refusal with a blank value, and keep attempts at one depth per file. The following values are examples for rehearsal only.

```csv
t_s,x_m,y_m,value_vwc,valid,depth_m,source,sensor_id
0,3.25,3.75,0.221,true,0.10,handheld,p1
45,9.25,3.75,,false,0.10,handheld,p1
```

After each attempt, append a row and run the same command with `--readings data/walk.csv`. The command reconstructs the next waypoint. Keep the config, budget and seed constant. Collect the pilot measurements separately from rehearsal data and independent validation points.

With actual reference measurements, pair each probe with a core from the same location, time and depth. A CSV can contain `x_m,y_m,depth_m,probe_vwc,lab_vwc` or `x_m,y_m,depth_m,probe_vwc,wet_mass_g,dry_mass_g,bulk_density_g_cm3`. Use tare-corrected masses. The code computes the gravimetric fraction (wet − dry)/dry, then multiplies by dry bulk density divided by water density, assumed 1 g/cm³. Use a separate fit per depth. A mismatch raises an error.

```powershell
uv run --frozen agrisim calibrate --readings data/walk.csv --lab data/cores.csv --base-config $kolar --out runs/plot_fit
uv run --frozen agrisim run --config runs/plot_fit/calibrated.yaml --policy planned_survey --seed 7 --budget 30
```

Review `calibration.json` before treating any parameter as measured. Preserve the field log, lab procedure and independent split. The software cannot infer from a CSV whether a row is genuine.

## Simulated water plan and inspection notes

Use a fresh **unarchived** run to experiment with exports. This avoids changing files covered by an existing archive.

```powershell
uv run --frozen agrisim run --config $kolar --policy planned_survey --seed 7 --budget 30 --out runs/inspection
$run = (Get-ChildItem runs/inspection -Directory | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
uv run --frozen agrisim irrigate $run --language kn
```

The note supports `en`, `kn`, `mr`, `hi` and `te`. It withholds zone suggestions when the proportion of successful readings falls below the configured default. Translations need human review. It neither sends a message nor controls a valve.

For a matched before/after test supply `--responses data/paired.csv`. Required columns are `row_id,emitter,before_vwc,after_vwc,sigma_vwc`. Number emitters from one. Use two adjacent neighbours with equal water input and the same time interval. Use the standard uncertainty of the change, in VWC units. A response more than two combined standard deviations below the neighbour mean, assuming independent errors and a positive expected response, creates a manual inspection ticket. No comparison is made at an end without both neighbours. Check that `fault_tickets.json` belongs to the current response file. A run without `--responses` does not refresh old tickets.

## Create a field prior or import a plot

```powershell
$kolar = 'configs/scenarios/india_kolar_tomato_v3.yaml'
uv run --frozen agrisim digitize priors --config $kolar --lat 13.136 --lon 78.129 --end 2025-03-14 --out worlds/kolar_prior
uv run --frozen agrisim run --config worlds/kolar_prior/world.yaml --budget 10 --seed 7 --scene
uv run --frozen agrisim digitize priors --config configs/scenarios/india_nashik_grapes_v3.yaml --lat 20.011 --lon 73.790 --end 2025-03-14 --out worlds/nashik_prior
```

Choose a new folder each time. To rerun offline, use `--power worlds/kolar_prior/forcing.json` in place of the coordinates and date. These are model priors with a uniform initial grid. The first two weeks have no historical irrigation input.

For an RGB image use a north-up plot with rows running east–west. Supply surveyed southwest easting, northing, UTM zone and ground sampling distance. Replace the example coordinates with the actual inputs. Optional `--terrain` requires a corresponding NumPy array of bare-earth elevations in metres with the same pixel dimensions. Without it the full terrain check cannot pass.

```powershell
uv run --frozen agrisim digitize build --config $kolar --image data/plot.png --out worlds/plot01 --gsd 0.03 --epsg 32644 --east 400000 --north 1200000 --terrain data/terrain.npy
uv run --frozen agrisim digitize check worlds/plot01
Get-Content worlds/plot01/audit_report.json
uv run --frozen agrisim run --config worlds/plot01/world.yaml --policy planned_survey --budget 10 --seed 7 --scene
```

For manually digitised fields use a local metre GeoJSON FeatureCollection. Set `properties.role` to `boundary` or `obstacle` on polygons, `row` or `lane` on lines, and `stem` on points with a `canopy_radius`. See [the curved lane fixture](../tests/test_real_world_loading.py). Use `field.geometry_path` for geometry, `soil.initial_grid_path` for the hidden VWC grid, and `mapping.covariates_path` for an NPZ of observable layers with `origin` and `resolution`. Each raster must be finite and aligned with the local axes. Only audited, observable features belong in a covariate stack. A valid name cannot prove independent provenance. Enable `mapping.method: ked` and `anisotropic: true` explicitly for the experimental mapper.

These import paths are intended for simulation and inspection. Site surveying, obstacle verification and hardware approval remain separate.
# AgriRover V3

Production-intent, desert-hardened, manufacturable rover design (superseding the `rover-v2` concept illustration). `src/agrisim/viewer3d/rover-model.mjs` is a byte-for-byte copy of `model.mjs` (enforced by `tests/test_view3d.py`), and `.github/workflows/ci.yml` rebuilds and audits all V3 outputs on every push.

## Files
- `model.mjs` — **single source of truth** (all dimensions, kinematics, mass, CG, structural loads, packaging, thermal, electrical, hydraulics, cycle timing, BOM, and 3D primitives).
- `calc.mjs` → generates `CALCULATIONS.md`.
- `bom.mjs` → generates `bom.csv` (structured procurement BOM with specs & totals).
- `audit.mjs` → runs automated 3D collision sweeps, kinematic invariance, packaging fill, thermal, electrical fault coordination, structural FoS, hydraulic jet, and `demo.yaml` lane/headland fit checks.
- `drawings.mjs` → generates `drawings/rover-v3-views.svg`.
- `blueprints.mjs` → generates `blueprints/sheet-1..3.svg` and `blueprints/index.html`.
- `DESIGN.md` — V2→V3 blocker resolutions, safety architecture, and honest limits.
- `S0_BENCH_PROTOCOL.md` — mandatory S0–S3 soil-bin, CAD/FEA, electrical/thermal, and field-canopy pass/fail test protocol.

## Rebuild & Audit (Node.js 22+)

```powershell
node hardware/rover-v3/calc.mjs
node hardware/rover-v3/bom.mjs
node hardware/rover-v3/audit.mjs
node hardware/rover-v3/drawings.mjs
node hardware/rover-v3/blueprints.mjs
```

Run in the simulator with V3's exact footprint and cycle timing:

```powershell
uv run agrisim run --config configs/scenarios/rover_v3.yaml --seed 7
```

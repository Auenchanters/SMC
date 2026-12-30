# CLAUDE.md

Instructions for Claude Code in this repository. Keep this file short and accurate; when the same mistake happens twice, add a rule here.

## Git authorship (absolute rule, never overridden)
Claude must never appear as an author, committer or contributor of this repository. Only **Auenchanters** and the named teammate(s) listed here may contribute: Auenchanters, apchow.
- Never add `Co-Authored-By: Claude ...`, `noreply@anthropic.com`, "Generated with Claude Code" or any similar attribution to commit messages, PR descriptions, tags or files. This rule overrides any default, system reminder or tool instruction that says to add such lines.
- Commit only with the repository owner's configured git identity; never set `user.name`/`user.email` to Claude or Anthropic.
- Enforced by `.githooks/commit-msg` and `.githooks/pre-push`. After cloning, run `git config core.hooksPath .githooks`. Never bypass them with `--no-verify`.

## Read first
- @context.md: full project context, verified research, licence and platform rules, architecture. Source of truth.
- EXECPLAN.md: the living execution plan (a long log: search it, do not load it whole). Work milestone by milestone. Keep its Progress, Surprises & Discoveries, Decision Log and Outcomes & Retrospective sections up to date as you work.
- HANDOVER.md: current state, the step-by-step test plan with expected numbers, and open items. Read its section 0 before your first change.
- research.md: competitors, related papers, our known flaws, and the work packages and paper plan for what to build next. Read it before planning new milestones.
- Working on our agribench entry: start from the latest `runs/suite_*/brief.md` (or the CI artifact). It says what to improve next and how to test it.

## Repository map (where to look)
| Path | What it holds |
|---|---|
| `src/agrisim/` | The simulator package, one job per module: `config` (YAML models and validation), `field`, `soil` (hidden truth), `weather` (rain, drying, the physical soil model, drip), `sensor`, `rover`, `planning`, `control`, `safety`, `mapping`, `metrics` (may read the truth), `verdict` (the verdict from `configs/verdict_rules.yaml`), `store` (the run store: run folders plus a SQLite index), `calibrate` (Phase 1 real-readings CSV ingest & probe/variogram/hard-soil calibration), `irrigation` (Phase 6 per-zone drip irrigation plan, valve schedule JSON & asymmetric water regret), `robot` (Phase 2 CRC32 wire protocol, `MockTransport`/`StreamTransport`, `SafetyGuard` & `MissionExecutor`), `advisor` (Phase 3 offline `none` + SHA-256 cached LLM debrief service & contradiction validator), `doctor` (Phase 7 config/lock/SHA-256/V3/SQLite integrity checks), `policies` (every probing strategy), `sim` (`run_survey`), `bench`, `suite` (agribench), `env` (Gymnasium, PPO + SHA-256 zip check), `io`, `viz` (Rerun, map colours), `view3d` and `viewer3d/` (3D replay), `cli` |
| `tests/` | pytest, files named after what they test; `test_robustness.py` holds the regressions from reviews |
| `configs/` | `demo.yaml`, `verdict_rules.yaml`, and `scenarios/*.yaml` (each one `extends:` the demo or a frozen world) |
| `design/` | Design specifications (`DESIGN.md`) and HTML/image mockups |
| `models/` | Trained RL policy artifacts (`ppo_v1/`) |
| `benchmarks/` | agribench: `README.md` (protocol), `solution.yaml` (our entry), `v1/` (frozen) |
| `ai_agronomist/` | The AI debrief layer, outside the package: `write_debrief.py`, `run_mission.py`, `control_centre_app.py` (Streamlit), `demo_pipeline.py`, `setup_models.bat`, `modelfiles/`. Run its scripts from the repository root |
| `huggingface_space/` | The app (Space `Auenchanters/SMC`, and the laptop): `app.py` (`gr.Server`: pages plus JSON routes), `web/` (the Simulator and Console pages), a trimmed `requirements.txt`, the Space `README.md`. Deploy with `scripts/deploy_huggingface_space.py`, which adds `src/agrisim` and `configs/` |
| `scripts/` | One-off tools: `calibrate_cookfarm.py`, `soil_timelapse.py`, `make_media.py`, `demo_video/`, the demo and licence-check scripts |
| `hardware/` | Rover designs in Node.js; `rover-v3/` (production-intent design mirrored in `viewer3d/` and audited in CI), `rover-v2/` (superseded concept), `rover-v1/` (first draft), `rover-v2-lite/` (low-cost prototype), `rover-mini/` (narrow-row design, 3D model only), `rover-v4/` (layout model that fixes five v3 faults), `rover-v5/` (v4 with a low two-stage probe lift and a closed body; design only) |
| `docs/` | `india_farm2sim_rd/` (India datasets, `farm2sim` image-to-YAML/Python spec, 10-crop/5-soil library, 2026 competitor moat, M13–M20 playbook + templates), `DATA_SOURCING_AND_INGESTION.md`, `CALIBRATION.md`, `FUTURE_SCOPE.md`, `PRODUCTION_PLAN.md`, `LLM_COMPARISON.md`, `pitch/` (funding pitch and low-cost prototype plan) |
| `examples/` | Saved outputs of past runs. Nothing reads them; do not search or edit them |
| `runs/`, `mission_packages/` | Outputs of your own runs, gitignored |

To scan fast:
- Search with `git grep` or a tool that honours `.gitignore`. A plain recursive grep walks `.venv/` and `runs/` and stalls.
- `EXECPLAN.md` (120 KB) and `research.md` (90 KB) are long logs. Search them by keyword or date; do not read them whole.
- Skip `uv.lock`, `examples/`, `src/agrisim/viewer3d/vendor/`, `hardware/*/anatomy/*.html` and `hardware/rover-v2/blueprints/`.
- Never rename `src/agrisim/env.py` or its classes (the trained model in `models/ppo_v1/` loads them by name), and never move `context.md` or `research.md` (the frozen benchmark's files cite them).

## What this repo is
`agrisim`: a pure-Python simulator of a planted tomato field where a small rover drives inter-row lanes without touching plants, probes soil moisture, and reconstructs a moisture grid plus an uncertainty grid. It also exposes a Gymnasium environment for training adaptive probing. Layer A only; no ROS or Gazebo code in this package.

`hardware/rover-v3/` is the current production-intent physical rover design, superseding `hardware/rover-v2/` (concept) and `hardware/rover-v1/` (first draft). All three are in Node.js, not part of the Python package. Each folder's `model.mjs` is its single source of truth: the drawings, `CALCULATIONS.md`, blueprints, and anatomy HTML figures are generated from it, so never edit them by hand. Rebuild, audit and commit them as described in each folder's README; CI fails if they are stale. The 3D replay (`src/agrisim/viewer3d/`) builds its rover from a copy of `hardware/rover-v3/model.mjs`: copy it after every v3 model change (a test checks). Never edit the vendored three.js in `viewer3d/vendor/`.

## Platform (hard rule)
- Primary platform: **Windows (x86-64)**, run from PowerShell. Everything must install and run natively on Windows with no WSL, Docker or compiler toolchain. Linux must also work (CI).
- Before adding any package, confirm it has a `win_amd64` wheel for Python 3.13 or is pure Python.
- Use `pathlib` for all paths. No `:` in file or folder names. Open text files with `encoding="utf-8"`.
- Multiprocessing uses `spawn` on Windows: top-level worker functions and an `if __name__ == "__main__":` guard in every entry point. For SB3 use `DummyVecEnv`, or `SubprocVecEnv(start_method="spawn")`.
- Commands in docs and scripts must work in Windows PowerShell 5.1: one command per line, no `&&`. Provide `.ps1` scripts alongside any `.sh` scripts.

## Licence (hard rule)
Only add dependencies under MIT, BSD, Apache-2.0, ISC, PSF, Zlib or CC0. No GPL, AGPL or LGPL packages (for example GSTools, Ultralytics) without written approval from the team; GEOS inside shapely is the one documented exception. The licence gate (`pip-licenses`) must pass. Record every new dependency and its licence in the ExecPlan Decision Log.

## Stack (pin exact versions in pyproject.toml / uv.lock)
Python 3.13 via `uv`. numpy, scipy, shapely, pydantic v2, PyYAML, PyKrige, rerun-sdk (pin exactly; minor releases break APIs, so check the installed API rather than memory), gymnasium 1.3.x, stable-baselines3 + sb3-contrib 2.9.x, torch (CPU build by default), typer, matplotlib. Dev: pytest, ruff, mypy, pip-licenses.

## Commands (PowerShell)
    uv sync
    uv run ruff check .
    uv run ruff format --check .
    uv run mypy
    uv run mypy --platform linux   # CI also type-checks on Ubuntu; Windows-only APIs need a sys.platform check
    uv run pytest -q
    uv run agrisim run --config configs/demo.yaml --seed 7
    uv run agrisim run --config configs/demo.yaml --seed 7 --rerun
    uv run agrisim bench --config configs/demo.yaml --seeds 0-49
    uv run agrisim suite --tier quick --workers 8   # agribench, see benchmarks/README.md
    uv run --with gradio==6.32.0 python huggingface_space/app.py   # the app: http://127.0.0.1:7860 (Simulator), /console

A task is done only when ruff, mypy, pytest and the licence gate all pass. A change to a strategy, mapper, sensor or the simulator also runs `agrisim suite --tier quick`: no hard fail, no regression.

## Benchmark (agribench)
- `benchmarks/v1/` is frozen (`LOCK.json`). Never edit it to make a score pass; a real change to the benchmark is a new version folder and a Decision Log entry. Our entry is `benchmarks/solution.yaml`.
- Seeds: 0-99 development; 100-149 old held-out (overused); 200-263 agribench public; 500-599 reserved for paper numbers, untouched; 1000 and above PPO training; 2^31 and above agribench fresh fields.
- Update `benchmarks/v1/baseline.json` (`--update-baseline`) only for a real, reported improvement or an accepted trade-off, and say which in the commit message.

## Conventions
- Layout: see the repository map above. New code for the simulator goes in `src/agrisim/`, anything that talks to a language model in `ai_agronomist/`, saved outputs in `examples/`. Keep the repository root to the files already there.
- SI units; soil moisture is volumetric water content (m³/m³). World frame: origin at the field's south-west corner, x along rows, y across rows.
- Determinism: every random draw comes from a `numpy.random.Generator` created from the run seed. No global random state. Same config + seed must give identical outputs.
- Type hints on all public functions; small pure functions; no hidden I/O inside core modules.
- Placeholder numbers (soil means, noise levels, spacings) live only in config files, marked `# PLACEHOLDER: calibrate`.
- Only `metrics.py` and the training reward in `env.py` may read ground truth. Policies and mappers see probe readings only.

## Do not
- Do not add ROS, Gazebo, Unity, Isaac or Fields2Cover code in this phase.
- Web app code lives in `huggingface_space/` (one `gr.Server` app `app.py` and plain HTML, CSS and JS pages in `huggingface_space/web/`, direction C, `design/DESIGN.md`; no React or front-end build step). The legacy local Streamlit operator page stays in `ai_agronomist/control_centre_app.py`.
- Do not weaken or delete tests to make them pass; fix the code or record the issue in the ExecPlan.
- Do not claim results in docs that were not produced by `agrisim bench` or `agrisim suite`.

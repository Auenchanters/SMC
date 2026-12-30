# Historical Run Examples (`examples/`)

Saved outputs from earlier milestones, kept unmodified for provenance (nothing in `src/agrisim/` reads this folder).

> **Note on `case_studies/`:** `case_studies/success/` and `case_studies/failure/` predate the code-computed verdict rules in `configs/verdict_rules.yaml`. By their own `metrics.json`, the folder named `success` recorded only ~6% dry-zone recall while `failure` recorded ~34%. Both folders are retained untouched as the documented historical evidence that motivated code-computed verdicts and report validation in `src/agrisim/verdict.py` and `ai_agronomist/write_debrief.py`.

> **Note on `folderap_smc_snapshot/`:** unique leftovers from the older `smc/` copy in `apchow/folderAp` (snapshot 11 Dec 2026). Current setup lives in the root `README.md` and `HANDOVER.md`; current Ollama Modelfiles live in `ai_agronomist/modelfiles/`. The snapshot keeps `SETUP.txt`, four saved runs under `saved_runs/`, one bench under `saved_benchmarks/`, and the older Qwen 2.5 Modelfiles so that folder can be deleted without losing those files. Live `runs/` and `benchmarks_output/` stay gitignored.

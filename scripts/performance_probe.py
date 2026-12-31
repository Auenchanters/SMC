"""Time fresh deterministic surveys and verify all exported bytes against a prior run.

Run from the checkout root. Each invocation needs a new output directory. This
intentionally bypasses the web cache, keeping cold and repeat measurements distinct.
"""

import argparse
import csv
import gc
import hashlib
import json
import statistics
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from agrisim import io
from agrisim.config import load
from agrisim.sim import RunResult, run_survey
from agrisim.store import RunStore
from agrisim.verdict import RulesFile, load_rules
from agrisim.view3d import write_scene

KOLAR = "scenarios/india_kolar_tomato_v3.yaml"
PLANNED = "planned_survey"
CASES = (
    ("demo10", "demo.yaml", 10, "fixed_spacing"),
    ("demo30", "demo.yaml", 30, PLANNED),
    ("kolar30", KOLAR, 30, PLANNED),
    ("rain60", "scenarios/rain_shower.yaml", 60, PLANNED),
    ("kolar100", KOLAR, 100, PLANNED),
    ("grapes60", "scenarios/india_nashik_grapes_v3.yaml", 60, "spatial_coverage"),
)


def measure(
    store: RunStore, rules: RulesFile, field: str, stops: int, policy: str, folder: Path
) -> dict[str, float]:
    """Time the same work as a fresh saved survey, separating the plot from other files."""
    original = io.save_figure
    figure_s = 0.0

    def timed_figure(result: RunResult, path: Path) -> None:
        nonlocal figure_s
        start = perf_counter()
        original(result, path)
        figure_s = perf_counter() - start

    folder.mkdir()
    gc.collect()
    with patch.object(io, "save_figure", timed_figure):
        start = perf_counter()
        cfg = load(Path("configs") / field)
        loaded = perf_counter()
        run = run_survey(cfg, 7, policy, budget=stops)
        computed = perf_counter()
        io.save_run(run, folder)
        saved = perf_counter()
        write_scene(run, folder)
        replayed = perf_counter()
        store.add(folder, rules, field=field)
        indexed = perf_counter()
    return {
        "load": loaded - start,
        "simulate": computed - loaded,
        "figure": figure_s,
        "save_other": saved - computed - figure_s,
        "scene": replayed - saved,
        "index": indexed - replayed,
        "total": indexed - start,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New directory for raw data")
    parser.add_argument(
        "--compare", type=Path, help="Earlier hashes.json from the same environment"
    )
    args = parser.parse_args()
    reference = json.loads(args.compare.read_text(encoding="utf-8")) if args.compare else None
    root: Path = args.out
    root.mkdir(parents=True, exist_ok=False)
    rules = load_rules(Path("configs/verdict_rules.yaml"))
    store = RunStore(root / "runs")
    rows = []
    hashes = {}
    failures = []
    # Start the plotting library and font cache once. Keep that run out of the medians.
    jobs = [("cold", KOLAR, 30, PLANNED, 0)]
    jobs.extend((*case, rep) for rep in range(1, 4) for case in CASES)
    for tag, field, n, policy, rep in jobs:
        folder = store.root / f"{tag}_{rep}"
        times = measure(store, rules, field, n, policy, folder)
        rows.append({"tag": tag, "rep": rep, **times})
        files = {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir())
        }
        hashes[folder.name] = files
        if reference is not None and files != reference.get(folder.name):
            failures.append(folder.name)
    with (root / "times.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (root / "hashes.json").write_text(json.dumps(hashes, indent=2), encoding="utf-8")
    for tag, *_ in CASES:
        median = statistics.median(row["total"] for row in rows if row["tag"] == tag)
        print(f"{tag:12} {median:.4f} s")
    if failures:
        raise SystemExit("Changed or missing outputs in " + ", ".join(failures))
    if reference is not None:
        print(f"All {sum(map(len, hashes.values()))} saved files matched.")


if __name__ == "__main__":
    main()

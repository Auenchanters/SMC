"""Development comparison on India scenarios. Distinct from the locked v1 protocol."""

import argparse
import csv
import time
from pathlib import Path

from agrisim.config import load
from agrisim.irrigation import build_irrigation_plan, evaluate_water_regret
from agrisim.metrics import dry_f1
from agrisim.sim import run_survey

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seeds", type=int, default=10, choices=range(1, 101))
    p.add_argument("--budget", type=int, default=30)
    p.add_argument("--out", type=Path, default=Path("runs/v2/pilot.csv"))
    args = p.parse_args()
    if not 10 <= args.budget <= 100:
        p.error("choose a budget between 10 and 100")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "scenario",
                "seed",
                "budget",
                "policy",
                "mapper",
                "rmse",
                "dry_f1",
                "valid",
                "contacts",
                "under_l",
                "over_l",
                "regret_l",
                "uniform_regret_l",
                "cpu_s",
            ]
        )
        for config in sorted((ROOT / "configs/scenarios").glob("india_*.yaml")):
            base = load(config)
            for seed in range(args.seeds):
                for policy in ("spatial_coverage", "planned_survey"):
                    for method in ("ordinary_kriging", "ked"):
                        mapper = base.mapping.model_copy(
                            update={"method": method, "anisotropic": method == "ked"}
                        )
                        cfg = base.model_copy(update={"mapping": mapper})
                        start = time.process_time()
                        r = run_survey(cfg, seed, policy, budget=args.budget)
                        plan = build_irrigation_plan(
                            cfg, r.layout, r.grid, r.mean, r.var, segments_per_row=3
                        )
                        elapsed = time.process_time() - start
                        score = evaluate_water_regret(
                            plan, r.layout, r.grid, r.truth_grid, segments_per_row=3
                        )
                        w.writerow(
                            [
                                config.stem,
                                seed,
                                args.budget,
                                policy,
                                method,
                                r.map_metrics.rmse,
                                dry_f1(r.truth_grid, r.mean, cfg.mapping.dry_threshold),
                                r.run_metrics.valid_probes,
                                len(r.contacts),
                                score.under_litres,
                                score.over_litres,
                                score.asymmetric_regret_l,
                                score.uniform_regret_l,
                                elapsed,
                            ]
                        )
                        f.flush()
                        if r.contacts:
                            raise RuntimeError(f"contact on {config.name}, seed {seed}, {policy}")
            print(config.stem, flush=True)


if __name__ == "__main__":
    main()

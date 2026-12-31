"""Weather changes the soil. It does not change tyre grip or hardware temperature here."""

import csv
from pathlib import Path

from agrisim.config import load
from agrisim.robot import MissionExecutor, MockTransport

ROOT = Path(__file__).resolve().parents[3]


def run(path):
    scenarios = ROOT / "configs/scenarios"
    v5 = load(scenarios / "rover_v5.yaml")
    results = []
    for field in [
        "rover_v5",
        "hot_afternoon",
        "rain_shower",
        "monsoon_shower",
        "india_kolar_tomato_v3",
    ]:
        setup = load(scenarios / f"{field}.yaml")
        cfg = setup.model_copy(
            update={
                "rover": v5.rover,
                "probe": setup.probe.model_copy(
                    update={"insertion_time_s": v5.probe.insertion_time_s}
                ),
            }
        )
        for policy in ("planned_survey", "spatial_coverage", "moisture_seeker"):
            for seed in (7, 17, 37):
                for budget in (10, 30):
                    report = MissionExecutor(cfg, MockTransport(cfg, seed)).run(
                        policy, budget=budget
                    )
                    m = report.result.map_metrics
                    run = report.result.run_metrics
                    results.append(
                        dict(
                            field=field,
                            policy=policy,
                            seed=seed,
                            budget=budget,
                            status=report.status,
                            contacts=run.plant_contacts,
                            stops=run.probes_used,
                            valid=run.valid_probes,
                            travelled_m=run.path_length_m,
                            seconds=run.mission_time_s,
                            mock_soc=report.final_telemetry.battery_soc,
                            rmse=m.rmse,
                            dry_recall=m.dry_recall,
                            dry_fraction=m.truth_dry_fraction,
                        )
                    )
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("w", newline="", encoding="utf8") as out:
        writer = csv.DictWriter(out, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)
    return results


if __name__ == "__main__":
    rows = run(ROOT / "output/engineering/missions.csv")
    print(len(rows), "mock missions", sum(r["contacts"] for r in rows), "contacts")

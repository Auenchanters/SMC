from pathlib import Path

import numpy as np
import pytest
import yaml
from typer.testing import CliRunner

from agrisim.archive import archive_run, connect, verify
from agrisim.cli import app
from agrisim.config import load
from agrisim.sim import run_survey

DEMO = Path(__file__).resolve().parents[1] / "configs/demo.yaml"


def test_simulation_archive_and_drift(tmp_path):
    runner = CliRunner()
    db = tmp_path / "field.sqlite"
    out = tmp_path / "surveys"
    args = ["--store", str(db)]
    assert runner.invoke(app, ["db", "migrate", *args]).exit_code == 0
    res = runner.invoke(
        app,
        [
            "run",
            "--config",
            str(DEMO),
            "--budget",
            "4",
            "--seed",
            "7",
            "--out",
            str(out),
            "--farm",
            "campus",
            "--field",
            "north",
            *args,
        ],
    )
    assert res.exit_code == 0, res.stdout
    folder = next(out.iterdir())
    archive_run(db, folder, "campus", "north")
    assert runner.invoke(app, ["import", str(out), "--farm", "second", *args]).exit_code == 0
    assert runner.invoke(app, ["db", "verify", *args]).exit_code == 0
    with connect(db) as conn:
        for name, n in [
            ("farms", 2),
            ("fields", 2),
            ("missions", 2),
            ("readings", 8),
            ("events", 2),
        ]:
            assert conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone() == (n,)
        assert conn.execute("SELECT COUNT(*) FROM track_points").fetchone()[0] > 0
        assert conn.execute("SELECT COUNT(*) FROM plans").fetchone()[0] > 0
    (folder / "probes.csv").write_text("changed", encoding="utf8")
    assert len(verify(db)) == 2
    assert runner.invoke(app, ["db", "verify", *args]).exit_code == 1
    with pytest.raises(ValueError, match="conflict"):
        archive_run(db, folder, "campus", "north")


def test_unobserved_truth_swap_leaves_route_and_estimate_unchanged(tmp_path):
    cfg = load(DEMO)
    raw = cfg.model_dump(mode="json")
    raw["soil"]["initial_grid_path"] = "soil.npy"
    raw["mapping"].update(method="ked", covariates_path="cov.npz")
    path = tmp_path / "world.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf8")
    res = cfg.soil.grid_resolution
    grid = np.full((round(cfg.field.width_y / res), round(cfg.field.length_x / res)), 0.23)
    np.savez(
        tmp_path / "cov.npz", resolution=res, origin=[0.0, 0.0], ndvi=np.indices(grid.shape)[0]
    )
    np.save(tmp_path / "soil.npy", grid)
    a = run_survey(load(path), 7, "planned_survey", budget=10)
    # First corner of the headland is outside every probe footprint.
    grid[:2, :2] = 0.16
    np.save(tmp_path / "soil.npy", grid)
    b = run_survey(load(path), 7, "planned_survey", budget=10)
    assert not np.array_equal(a.truth_grid, b.truth_grid)
    assert a.readings == b.readings
    np.testing.assert_array_equal(a.poses, b.poses)
    np.testing.assert_array_equal(a.mean, b.mean)
    np.testing.assert_array_equal(a.var, b.var)


def test_backup_restore_survives_removal_of_original(tmp_path):
    from agrisim.io import save_run

    runner = CliRunner()
    db = tmp_path / "local.sqlite"
    folder = tmp_path / "source"
    folder.mkdir()
    save_run(run_survey(load(DEMO), 7, budget=4), folder)
    uid = archive_run(db, folder, "farm", "field")
    backup = tmp_path / "backup"
    restored = tmp_path / "restored"
    args = ["db", "backup", "--store", str(db), "--out", str(backup)]
    assert runner.invoke(app, args).exit_code == 0
    assert runner.invoke(app, args).exit_code != 0
    folder.rename(tmp_path / "unavailable")
    assert (
        runner.invoke(
            app, ["db", "restore", "--store", str(backup / "field.sqlite"), "--out", str(restored)]
        ).exit_code
        == 0
    )
    backup.rename(tmp_path / "offline")
    clone = restored / "field.sqlite"
    assert verify(clone) == []
    assert archive_run(clone, restored / "missions" / uid, "farm", "field") == uid
    (restored / "missions" / uid / "probes.csv").write_text("corrupt", encoding="utf8")
    failed = tmp_path / "failed"
    assert (
        runner.invoke(app, ["db", "backup", "--store", str(clone), "--out", str(failed)]).exit_code
        != 0
    )
    assert not (failed / "field.sqlite").exists()

"""Opt-in field archive. The web app's disposable run index stays independent."""

import csv
import hashlib
import json
import re
import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

import yaml

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS farms (id TEXT PRIMARY KEY, created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS fields (farm TEXT REFERENCES farms, name TEXT, layout TEXT NOT NULL,
    PRIMARY KEY(farm,name));
CREATE TABLE IF NOT EXISTS missions (
    id TEXT PRIMARY KEY, farm TEXT NOT NULL, field TEXT NOT NULL, folder TEXT NOT NULL,
    strategy TEXT NOT NULL, seed INTEGER, config_yaml TEXT, metrics TEXT,
    FOREIGN KEY(farm,field) REFERENCES fields(farm,name), UNIQUE(farm,field,folder));
CREATE TABLE IF NOT EXISTS readings (mission TEXT REFERENCES missions, seq INTEGER,
    t REAL, x REAL, y REAL, value REAL, valid INTEGER, sensor TEXT, source TEXT,
    PRIMARY KEY(mission,seq));
CREATE TABLE IF NOT EXISTS track_points (mission TEXT REFERENCES missions, seq INTEGER,
    t REAL, x REAL, y REAL, theta REAL, PRIMARY KEY(mission,seq));
CREATE TABLE IF NOT EXISTS artefacts (mission TEXT REFERENCES missions, file TEXT,
    sha256 TEXT NOT NULL, bytes INTEGER NOT NULL, PRIMARY KEY(mission,file));
CREATE TABLE IF NOT EXISTS zones (mission TEXT REFERENCES missions, zone TEXT,
    area REAL, x_start REAL, x_end REAL, y REAL, PRIMARY KEY(mission,zone));
CREATE TABLE IF NOT EXISTS plans (mission TEXT, zone TEXT, litres REAL, confidence REAL,
    PRIMARY KEY(mission,zone), FOREIGN KEY(mission,zone) REFERENCES zones(mission,zone));
CREATE TABLE IF NOT EXISTS events (mission TEXT REFERENCES missions, event TEXT,
    created TEXT DEFAULT CURRENT_TIMESTAMP);
INSERT OR IGNORE INTO schema_version VALUES (1);
"""


@contextmanager
def connect(path: Path) -> Iterator[sqlite3.Connection]:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=15)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
        if db.execute("SELECT max(version) FROM schema_version").fetchone()[0] != 1:
            raise ValueError("unsupported field archive version")
        yield db


def _hash(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _csv(path: Path) -> Iterator[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def archive_run(path: Path, folder: Path, farm: str, field: str) -> str:
    """Append exactly one simulation and its artefact digests in a single transaction."""
    folder = folder.resolve()
    if path.resolve().is_relative_to(folder):
        raise ValueError("store the database outside the mission folder")
    if not farm.strip() or not field.strip():
        raise ValueError("farm and field names cannot be blank")
    names = ("config.yaml", "metrics.json", "probes.csv", "path.csv")
    if not all((folder / name).is_file() for name in names):
        raise ValueError("expected a simulation folder with config, metrics, probes and path")
    files = [f for f in sorted(folder.iterdir()) if f.is_file() and not f.is_symlink()]
    if not set(names).issubset({f.name for f in files}):
        raise ValueError("required artefacts must be local files")
    hashes = [(f.name, _hash(f), f.stat().st_size) for f in files]
    uid = hashlib.sha256(json.dumps([farm, field, str(folder)]).encode()).hexdigest()
    config = (folder / "config.yaml").read_text(encoding="utf8")
    metrics = (folder / "metrics.json").read_text(encoding="utf8")
    raw = yaml.safe_load(config)
    if not isinstance(raw, dict) or not isinstance(raw.get("field"), dict):
        raise ValueError("expected a resolved field configuration")
    layout = raw["field"]
    if layout.get("geometry_path"):
        layout["geometry_digest"] = dict((n, h) for n, h, _ in hashes).get("geometry.geojson")
    layout_json = json.dumps(layout, sort_keys=True)
    result = json.loads(metrics)
    with connect(path) as db:
        db.execute("INSERT OR IGNORE INTO farms(id) VALUES (?)", (farm,))
        db.execute("INSERT OR IGNORE INTO fields VALUES (?,?,?)", (farm, field, layout_json))
        prev = db.execute(
            "SELECT layout FROM fields WHERE farm=? AND name=?", (farm, field)
        ).fetchone()
        if prev[0] != layout_json:
            raise ValueError("field layout changed, choose a different field name")
        # A copied archive preserves the original ID while relocating the files.
        existing = db.execute(
            "SELECT id FROM missions WHERE farm=? AND field=? AND folder=?",
            (farm, field, str(folder)),
        ).fetchone()
        if existing:
            uid = existing[0]
        prior = db.execute(
            "SELECT file,sha256,bytes FROM artefacts WHERE mission=?", (uid,)
        ).fetchall()
        if prior:
            if sorted(prior) != sorted(hashes):
                raise ValueError("archive conflict: mission files have changed")
            return uid
        db.execute(
            "INSERT INTO missions VALUES (?,?,?,?,?,?,?,?)",
            (uid, farm, field, str(folder), result["policy"], result["seed"], config, metrics),
        )
        db.executemany("INSERT INTO artefacts VALUES (?,?,?,?)", [(uid, *h) for h in hashes])
        from agrisim.calibrate import FieldReading

        def readings() -> Iterator[tuple[object, ...]]:
            for i, row in enumerate(_csv(folder / "probes.csv")):
                r = FieldReading.model_validate(
                    {**row, "source": "sim", "value_vwc": row["value_vwc"] or None}
                )
                if not r.valid and r.value_vwc is not None:
                    raise ValueError("failed probes must have a blank value")
                yield (uid, i, r.t_s, r.x_m, r.y_m, r.value_vwc, int(r.valid), r.sensor_id, "sim")

        db.executemany(
            "INSERT INTO readings VALUES (?,?,?,?,?,?,?,?,?)",
            readings(),
        )
        db.executemany(
            "INSERT INTO track_points VALUES (?,?,?,?,?,?)",
            (
                (uid, i, r["t_s"], r["x_m"], r["y_m"], r["theta_rad"])
                for i, r in enumerate(_csv(folder / "path.csv"))
            ),
        )
        if "irrigation_plan.csv" in {name for name, _, _ in hashes}:
            for row in _csv(folder / "irrigation_plan.csv"):
                zone = row["zone_id"]
                db.execute(
                    "INSERT INTO zones VALUES (?,?,?,?,?,?)",
                    (
                        uid,
                        zone,
                        row["area_m2"],
                        row["x_start_m"],
                        row["x_end_m"],
                        row["y_center_m"],
                    ),
                )
                db.execute(
                    "INSERT INTO plans VALUES (?,?,?,?)",
                    (uid, zone, row["litres"], row["confidence"]),
                )
        db.execute("INSERT INTO events(mission,event) VALUES (?,?)", (uid, "simulation archived"))
    return uid


def verify(path: Path) -> list[str]:
    """Reconcile every indexed file without changing the expected hashes."""
    if not path.is_file():
        raise ValueError("archive does not exist")
    bad = []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("SELECT version FROM schema_version").fetchall() != [(1,)]:
            raise ValueError("unsupported field archive version")
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            bad.append("SQLite integrity")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            bad.append("foreign key mismatch")
        sql = "SELECT folder,file,sha256 FROM missions JOIN artefacts ON missions.id=mission"
        for folder, name, expected in db.execute(sql):
            p = Path(folder) / name
            if (
                not p.is_file()
                or p.is_symlink()
                or p.resolve().parent != Path(folder)
                or _hash(p) != expected
            ):
                bad.append(str(p))
    return bad


def copy_archive(path: Path, out: Path) -> Path:
    """Snapshot a trusted local field store and the indexed artefacts into a new folder.

    Restoring is the same operation from the backup into a fresh directory. The database
    is published under its final name only after its copies pass a complete hash check.
    """
    if not path.is_file():
        raise ValueError("archive does not exist")
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    temp = out / "incomplete.sqlite"
    with (
        closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as src,
        closing(sqlite3.connect(temp)) as dst,
        dst,
    ):
        src.backup(dst)
        if dst.execute("SELECT version FROM schema_version").fetchall() != [(1,)]:
            raise ValueError("unsupported field archive version")
        for uid, folder in dst.execute("SELECT id,folder FROM missions").fetchall():
            if not re.fullmatch("[0-9a-f]{64}", uid):
                raise ValueError("invalid mission id")
            target = out / "missions" / uid
            target.mkdir(parents=True)
            for (name,) in dst.execute("SELECT file FROM artefacts WHERE mission=?", (uid,)):
                source = Path(folder) / name
                if (
                    Path(name).name != name
                    or source.is_symlink()
                    or not source.is_file()
                    or source.resolve().parent != Path(folder)
                ):
                    raise ValueError("invalid mission file")
                shutil.copyfile(source, target / name)
            dst.execute("UPDATE missions SET folder=? WHERE id=?", (str(target), uid))
        dst.commit()
        dst.execute("PRAGMA journal_mode=DELETE")
    if verify(temp):
        raise ValueError("archive copy failed verification")
    return temp.rename(out / "field.sqlite")

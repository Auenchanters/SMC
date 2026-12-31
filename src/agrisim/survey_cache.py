"""One bounded snapshot for deterministic repeats of a built-in web survey."""

from pathlib import Path

from agrisim.config import SimConfig

_MAX_BYTES = 16 * 1024 * 1024
_FILES = frozenset(
    {
        "config.yaml",
        "metrics.json",
        "truth.npy",
        "estimate.npy",
        "variance.npy",
        "probes.csv",
        "path.csv",
        "irrigation_plan.csv",
        "valve_schedule.json",
        "maps.png",
        "scene.json",
    }
)

type Key = tuple[str, str, int, int]


def survey_key(cfg: SimConfig, policy: str, stops: int, seed: int) -> Key | None:
    """A path alone cannot identify external data that may have changed in place."""
    if cfg.field.geometry_path or cfg.soil.initial_grid_path or cfg.mapping.covariates_path:
        return None
    return cfg.model_dump_json(), policy, stops, seed


class SurveyCache:
    """Use under the survey worker lock. Never reuse rules, notes, IDs or mutable files."""

    def __init__(self) -> None:
        self._key: Key | None = None
        self._files: dict[str, bytes] = {}
        self._curve: list[float | None] = []

    def remember(
        self,
        key: Key | None,
        folder: Path,
        curve: list[float | None],
        captured: dict[str, bytes] | None = None,
    ) -> None:
        if key is None or {p.name for p in folder.iterdir()} != _FILES:
            return
        if sum((folder / name).stat().st_size for name in _FILES) > _MAX_BYTES:
            return
        saved = captured or {}
        self._files = {
            name: saved[name] if name in saved else (folder / name).read_bytes() for name in _FILES
        }
        self._curve = curve.copy()
        self._key = key

    def restore(self, key: Key | None, folder: Path) -> list[float | None] | None:
        """Write an independent copy to a newly allocated run directory."""
        if key is None or key != self._key:
            return None
        for name, data in self._files.items():
            with (folder / name).open("xb") as output:
                output.write(data)
        return self._curve.copy()

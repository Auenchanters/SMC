"""Regression tests for web survey snapshot identity and independent histories."""

from pathlib import Path

import pytest

from agrisim import survey_cache
from agrisim.config import load
from agrisim.survey_cache import SurveyCache, survey_key

DEMO = Path(__file__).resolve().parents[1] / "configs" / "demo.yaml"


def test_key_includes_config_policy_budget_and_seed() -> None:
    cfg = load(DEMO)
    key = survey_key(cfg, "fixed", 10, 1)
    assert key is not None
    assert survey_key(load(DEMO), "fixed", 10, 1) == key
    assert survey_key(cfg, "planned_survey", 10, 1) != key
    assert survey_key(cfg, "fixed", 11, 1) != key
    assert survey_key(cfg, "fixed", 10, 2) != key
    assert survey_key(cfg.model_copy(update={"dt": 0.1}), "fixed", 10, 1) != key


@pytest.mark.parametrize(
    "section,source",
    [("field", "geometry_path"), ("soil", "initial_grid_path"), ("mapping", "covariates_path")],
)
def test_external_inputs_always_recompute(section: str, source: str) -> None:
    cfg = load(DEMO)
    part = getattr(cfg, section).model_copy(update={source: "external"})
    assert survey_key(cfg.model_copy(update={section: part}), "fixed", 10, 1) is None


def test_cache_preserves_outputs_without_linking_runs(tmp_path: Path) -> None:
    cache = SurveyCache()
    cfg = load(DEMO)
    key = survey_key(cfg, "fixed", 10, 1)
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    for name in survey_cache._FILES:
        (a / name).write_bytes(b"initial")
    cache.remember(key, a, [None, 0.04])
    (a / "maps.png").write_bytes(b"modified")
    (a / "notes.txt").write_text("private")
    assert cache.restore(None, b) is None
    assert cache.restore(survey_key(cfg, "fixed", 10, 2), b) is None
    assert cache.restore(key, b) == [None, 0.04]
    assert {p.name for p in b.iterdir()} == survey_cache._FILES
    assert all(p.read_bytes() == b"initial" for p in b.iterdir())
    with pytest.raises(FileExistsError):
        cache.restore(key, b)


def test_skip_unknown_or_oversized_outputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cache = SurveyCache()
    key = survey_key(load(DEMO), "fixed", 10, 1)
    cache.remember(key, tmp_path, [])
    assert cache.restore(key, tmp_path) is None
    for name in survey_cache._FILES:
        (tmp_path / name).write_bytes(b"data")
    monkeypatch.setattr(survey_cache, "_MAX_BYTES", 1)
    cache.remember(key, tmp_path, [])
    assert cache.restore(key, tmp_path) is None


def test_web_capture_matches_streamed_files(tmp_path: Path) -> None:
    from agrisim.io import save_run
    from agrisim.sim import run_survey
    from agrisim.view3d import scene_dict, write_scene_data

    cfg = load(DEMO)
    result = run_survey(cfg, 0, "moisture_seeker", budget=10)
    expected, web, repeat = (tmp_path / key for key in ("cli", "web", "repeat"))
    for folder in (expected, web, repeat):
        folder.mkdir()
    data = scene_dict(result)
    save_run(result, expected)
    write_scene_data(data, expected)
    capture: dict[str, bytes] = {}
    save_run(result, web, capture=capture)
    write_scene_data(data, web, capture=capture)
    assert len(capture) == 6
    cache = SurveyCache()
    key = survey_key(cfg, "moisture_seeker", 10, 0)
    cache.remember(key, web, data["rmse"], capture)
    assert cache.restore(key, repeat) == data["rmse"]
    for p in expected.iterdir():
        assert p.read_bytes() == (web / p.name).read_bytes() == (repeat / p.name).read_bytes()

"""Typer command-line interface: run, bench, train, eval (added milestone by milestone)."""

from pathlib import Path
from typing import TYPE_CHECKING, Annotated, cast

import typer

from agrisim import __version__

if TYPE_CHECKING:
    from agrisim.config import SimConfig

app = typer.Typer(no_args_is_help=True, add_completion=False)

ConfigOpt = Annotated[
    Path, typer.Option("--config", exists=True, dir_okay=False, help="YAML config")
]


def _load(config: Path) -> "SimConfig":
    """Load a config; report validation problems as one clean CLI error, not a traceback."""
    import yaml
    from pydantic import ValidationError

    from agrisim.config import load

    try:
        return load(config)
    except ValidationError as exc:
        msgs = "; ".join(_issue(e["loc"], e["msg"]) for e in exc.errors())
        raise typer.BadParameter(f"{config}: {msgs}", param_hint="--config") from None
    except yaml.YAMLError as exc:
        msg = f"{config} is not valid YAML: {exc}"
        raise typer.BadParameter(msg, param_hint="--config") from None
    except UnicodeDecodeError:
        raise typer.BadParameter(f"{config} is not UTF-8 text", param_hint="--config") from None
    except (OSError, TypeError, AttributeError, ValueError) as exc:  # bad extends:, non-mapping
        raise typer.BadParameter(f"{config}: {exc}", param_hint="--config") from None


def _issue(loc: tuple[int | str, ...], msg: str) -> str:
    msg = msg.removeprefix("Value error, ")
    return f"{'.'.join(map(str, loc))}: {msg}" if loc else msg


def _out_root(out: Path) -> Path:
    if out.exists() and not out.is_dir():
        raise typer.BadParameter(f"{out} is a file, not a folder", param_hint="--out")
    return out


def _check_model(model: Path, cfg: "SimConfig") -> None:
    from agrisim.env import LearnedPolicy

    try:
        LearnedPolicy.load(model, cfg)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--model") from None


def _serve(run_dir: Path, browser: bool, port: int) -> None:
    from agrisim.view3d import serve

    try:
        serve(run_dir, open_browser=browser, port=port)
    except OSError as exc:  # port taken or not allowed
        msg = f"cannot listen on port {port}: {exc}"
        raise typer.BadParameter(msg, param_hint="--port") from None


def _seeds(text: str) -> list[int]:
    from agrisim.bench import parse_seeds

    try:
        return parse_seeds(text)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--seeds") from None


@app.callback()
def main() -> None:
    """agrisim: soil-moisture survey simulator."""


@app.command()
def version() -> None:
    """Print the agrisim version."""
    typer.echo(__version__)


@app.command()
def run(
    config: ConfigOpt,
    store: Annotated[
        Path | None, typer.Option(dir_okay=False, help="Optional field archive")
    ] = None,
    farm: str = "local",
    field: str | None = None,
    seed: Annotated[int, typer.Option(min=0, help="Run seed")] = 0,
    rerun: Annotated[bool, typer.Option("--rerun", help="Open a Rerun viewer, save .rrd")] = False,
    budget: Annotated[int | None, typer.Option(help="Probe budget (default: config)")] = None,
    policy: Annotated[
        str,
        typer.Option(
            help="planned_survey (our agribench entry), fixed_spacing, spatial_coverage, "
            "greedy_variance, random, ppo, or any other agribench strategy"
        ),
    ] = "fixed_spacing",
    model: Annotated[
        Path | None, typer.Option(exists=True, dir_okay=False, help="model.zip for --policy ppo")
    ] = None,
    out: Annotated[Path, typer.Option(help="Root folder for run outputs")] = Path("runs"),
    view: Annotated[
        bool, typer.Option("--view", help="Replay the survey in 3D in your browser afterwards")
    ] = False,
    scene: Annotated[
        bool,
        typer.Option("--scene", help="Write scene.json for the 3D replay, without serving it"),
    ] = False,
) -> None:
    """Run one survey and write runs/<UTC timestamp>_seed<seed>/."""
    from agrisim.io import new_dir, run_dir_name, save_run
    from agrisim.policies import LEARNED, STRATEGIES
    from agrisim.sim import run_survey

    valid = (*STRATEGIES, LEARNED, "full_coverage")
    if policy not in valid:
        raise typer.BadParameter(f"unknown policy {policy!r}; choose from {valid}")
    if policy == LEARNED and model is None:
        raise typer.BadParameter("--policy ppo needs --model <model.zip>")
    if policy != LEARNED and model is not None:
        raise typer.BadParameter("--model is only used with --policy ppo")
    if budget is not None and budget < 1:
        raise typer.BadParameter("--budget must be at least 1")
    cfg = _load(config)
    if model is not None:
        _check_model(model, cfg)
    out_dir = new_dir(_out_root(out), run_dir_name(seed))
    rrd = out_dir / "recording.rrd"
    try:
        result = run_survey(
            cfg, seed, policy, rerun=rerun, budget=budget, rrd_path=rrd, model=model
        )
    except BaseException:
        if not any(out_dir.iterdir()):  # a failed run leaves no empty folder behind
            out_dir.rmdir()
        raise
    save_run(result, out_dir)
    m, r = result.map_metrics, result.run_metrics
    typer.echo(f"run folder     {out_dir}")
    typer.echo(f"policy         {result.policy}")
    typer.echo(f"RMSE / MAE     {m.rmse:.4f} / {m.mae:.4f} m3/m3   R2 {m.r2:.3f}")
    typer.echo(
        f"dry cells      precision {m.dry_precision:.3f}  recall {m.dry_recall:.3f}  "
        f"F1 {m.dry_f1:.3f}  (truth dry fraction {m.truth_dry_fraction:.3f})"
    )
    typer.echo(f"calibration95  {m.calibration_95:.3f}")
    typer.echo(f"probes         {r.valid_probes} valid / {r.probes_used} used")
    typer.echo(f"path / time    {r.path_length_m:.1f} m / {r.mission_time_s:.0f} s")
    typer.echo(f"lane coverage  {r.lane_coverage:.3f}")
    typer.echo(f"plant contacts {r.plant_contacts}")
    typer.echo("Note: soil and probe parameters are placeholders until calibrated.")
    if scene or view:
        from agrisim.view3d import write_scene

        write_scene(result, out_dir)
    if store:
        _archive(store, out_dir, farm, field or config.stem)
    if view:
        _serve(out_dir, True, 0)


@app.command()
def view(
    run_dir: Annotated[
        Path, typer.Argument(exists=True, file_okay=False, help="A run folder made with --view")
    ],
    port: Annotated[
        int, typer.Option(min=0, max=65535, help="Port on 127.0.0.1 (0 = any free port)")
    ] = 0,
    browser: Annotated[bool, typer.Option(help="Open the page in your browser")] = True,
) -> None:
    """Replay a finished survey in 3D in your browser (needs the run's scene.json)."""
    from agrisim.view3d import SCENE

    if not (run_dir / SCENE).is_file():
        raise typer.BadParameter(
            f"{run_dir} has no {SCENE}; make one with: agrisim run ... --view",
            param_hint="RUN_DIR",
        )
    _serve(run_dir, browser, port)


@app.command()
def bench(
    config: ConfigOpt,
    seeds: Annotated[str, typer.Option(help="Seeds, e.g. 0-49 or 1,5,9")] = "0-49",
    budget: Annotated[int, typer.Option(help="Probe budget, same for every strategy")] = 30,
    strategies: Annotated[str, typer.Option(help="Comma-separated; default all")] = "",
    workers: Annotated[int, typer.Option(min=1, help="Worker processes (1 = serial)")] = 1,
    out: Annotated[Path, typer.Option(help="Root folder for outputs")] = Path("runs"),
) -> None:
    """Run every strategy on every seed; write runs/bench_<timestamp>/results.csv and summary.md."""
    from datetime import UTC, datetime

    from agrisim.bench import run_benchmark, summary_markdown, write_results
    from agrisim.io import new_dir
    from agrisim.policies import STRATEGIES

    names = [s.strip() for s in strategies.split(",") if s.strip()] or list(STRATEGIES)
    unknown = set(names) - {*STRATEGIES, "full_coverage"}
    if unknown:
        raise typer.BadParameter(f"unknown strategies {sorted(unknown)}; choose from {STRATEGIES}")
    if budget < 1:
        raise typer.BadParameter("--budget must be at least 1")
    canonical = ["fixed_spacing" if s == "full_coverage" else s for s in names]
    if len(set(canonical)) != len(canonical):
        raise typer.BadParameter(
            "duplicate strategies, including aliases", param_hint="--strategies"
        )
    seed_list = _seeds(seeds)
    cfg = _load(config)
    out_dir = new_dir(_out_root(out), f"bench_{datetime.now(UTC):%Y%m%dT%H%M%SZ}")
    rows = run_benchmark(cfg, seed_list, budget, names, workers)
    write_results(rows, out_dir)
    text = summary_markdown(rows, f"agrisim bench: {config.name}, budget {budget}")
    (out_dir / "summary.md").write_text(text, encoding="utf-8")
    typer.echo(text)
    typer.echo(f"wrote {out_dir}")


def _ppo_fits(model: Path, cfg: "SimConfig") -> bool:
    from agrisim.env import LearnedPolicy

    try:
        LearnedPolicy.load(model, cfg)
    except (ValueError, OSError):
        return False
    return True


def _commit() -> str:
    import subprocess

    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True, timeout=10
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return out.stdout.strip()


@app.command()
def suite(
    tier: Annotated[str, typer.Option(help="quick (every push) or full")] = "quick",
    tasks: Annotated[str, typer.Option(help="Comma-separated tasks; default: the whole tier")] = "",
    suite_dir: Annotated[
        Path, typer.Option("--suite", file_okay=False, help="Frozen suite folder")
    ] = Path("benchmarks/v1"),
    solution: Annotated[Path, typer.Option(dir_okay=False, help="Our entry")] = Path(
        "benchmarks/solution.yaml"
    ),
    workers: Annotated[int, typer.Option(min=1, help="Worker processes (1 = serial)")] = 1,
    fresh_key: Annotated[
        str, typer.Option(help="Key for the fresh fields (CI: the commit); default: random")
    ] = "",
    out: Annotated[Path, typer.Option(help="Root folder for outputs")] = Path("runs"),
    fail_on: Annotated[
        str, typer.Option(help="Exit 1 at: hard, sota or saturation (strictest)")
    ] = "saturation",
    update_baseline: Annotated[
        bool, typer.Option("--update-baseline", help="Record this run as the new baseline")
    ] = False,
    write_lock: Annotated[
        bool, typer.Option("--write-lock", help="Re-hash the frozen files, then stop")
    ] = False,
) -> None:
    """Run agribench: our entry against every baseline and the oracle, on frozen worlds and on
    fresh fields; write runs/suite_<timestamp>/report.md, report.json, rows.csv and brief.md."""
    import json
    import secrets
    from datetime import UTC, datetime

    import yaml

    from agrisim import suite as sb
    from agrisim.io import new_dir

    if tier not in ("quick", "full"):
        raise typer.BadParameter("use quick or full", param_hint="--tier")
    tier_ = cast("sb.Tier", tier)
    if fail_on not in sb.FAIL_ON:
        raise typer.BadParameter(f"use one of {sorted(sb.FAIL_ON)}", param_hint="--fail-on")
    if not (suite_dir / "suite.yaml").is_file():
        raise typer.BadParameter(f"{suite_dir} has no suite.yaml", param_hint="--suite")
    if write_lock and update_baseline:
        raise typer.BadParameter("write-lock and update-baseline are separate operations")
    if not write_lock and (issues := sb.lock_problems(suite_dir)):
        typer.echo("HARD FAIL: " + "; ".join(issues), err=True)
        raise typer.Exit(1)
    key = fresh_key or secrets.token_hex(8)
    base_path = suite_dir / "baseline.json"
    try:
        spec = sb.load_suite(suite_dir)
        if write_lock:
            typer.echo(f"wrote {sb.write_lock(suite_dir)}")
            return
        sol = sb.load_solution(solution)
        only = [x.strip() for x in tasks.split(",") if x.strip()]
        if tasks and len(only) != len(tasks.split(",")):
            raise ValueError("empty task in --tasks")
        plan = sb.plan_jobs(spec, suite_dir, sol, tier_, key, _ppo_fits, only)
        old = sb.read_baseline(base_path, spec)
        if old:
            for name, seeds in plan.seeds.items():
                previous = set(old["tasks"].get(name, {}).get("seeds", []))
                public = set(seeds["public"])
                if not update_baseline and len(previous & public) < 5:
                    raise ValueError(f"baseline.json needs at least five paired seeds for {name}")
                if update_baseline and not previous <= public:
                    raise ValueError("use the full tier to avoid dropping baseline seeds")
    except (ValueError, TypeError, OSError, yaml.YAMLError) as exc:
        raise typer.BadParameter(str(exc)) from None
    out_dir = new_dir(_out_root(out), f"suite_{datetime.now(UTC):%Y%m%dT%H%M%SZ}")
    typer.echo(f"agribench v{spec.version} {tier}: {len(plan.jobs)} runs on {workers} worker(s)")
    step = max(1, len(plan.jobs) // 20)

    def progress(done: int, total: int) -> None:
        if done % step == 0 or done == total:
            typer.echo(f"  {done}/{total} runs", err=True)

    rows = sb.run_jobs(plan.jobs, workers, progress)
    meta = {
        "commit": _commit(),
        "fresh_key": key,
        "created_utc": f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}",
        "lock_problems": sb.lock_problems(suite_dir),
    }
    sb.write_rows(rows, out_dir / "rows.csv")
    try:
        report = sb.analyse(spec, sol, tier_, plan, rows, old, meta)
    except ValueError as exc:
        typer.echo(f"HARD FAIL: {exc}", err=True)
        raise typer.Exit(1) from None
    (out_dir / "report.json").write_text(
        json.dumps(sb.json_ready(report), indent=1, allow_nan=False), encoding="utf8"
    )
    text = sb.report_markdown(report)
    (out_dir / "report.md").write_text(text, encoding="utf-8")
    (out_dir / "brief.md").write_text(sb.agent_brief(report), encoding="utf-8")  # what to improve
    typer.echo(text)
    if update_baseline and sb.fails(report["status"], "hard"):
        typer.echo("Refusing to record a failed or regressed baseline.", err=True)
        raise typer.Exit(1)
    if update_baseline:
        new = sb.baseline_from(rows, spec, sol, meta, old)
        tmp = base_path.with_name(f".baseline-{secrets.token_hex(8)}.tmp")
        try:
            tmp.write_text(
                json.dumps(new, indent=1, allow_nan=False) + "\n", encoding="utf8", newline="\n"
            )
            tmp.replace(base_path)
        finally:
            tmp.unlink(missing_ok=True)
        typer.echo(f"wrote {base_path}")
    typer.echo(f"wrote {out_dir}")
    if sb.fails(report["status"], fail_on):
        raise typer.Exit(1)


@app.command()
def gate(
    report: Annotated[Path, typer.Argument(exists=True, dir_okay=False, help="report.json")],
    fail_on: Annotated[str, typer.Option(help="hard, sota or saturation")] = "saturation",
) -> None:
    """Exit 1 if a finished agribench report fails at this level (for CI)."""
    import json

    from agrisim.suite import FAIL_ON, STATUS_TEXT, fails, gate_status

    if fail_on not in FAIL_ON:
        raise typer.BadParameter(f"use one of {sorted(FAIL_ON)}", param_hint="--fail-on")
    try:
        data = json.loads(report.read_text(encoding="utf-8"))
        status = gate_status(data["gates"])
        if (
            status != data["status"]
            or not isinstance(data["tasks"], dict)
            or not data["tasks"]
            or not isinstance(data["suite"], str)
            or not data["suite"].startswith("agribench v")
            or data["tier"] not in ("quick", "full")
        ):
            raise ValueError("incomplete report or inconsistent gate result")
        text = STATUS_TEXT[status]
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
    ):  # bad JSON or not UTF-8, wrong shape, unknown status
        msg = f"{report} is not an agrisim suite report.json (malformed or inconsistent gates)"
        raise typer.BadParameter(msg, param_hint="REPORT") from None
    typer.echo(text)
    if fails(status, fail_on):
        raise typer.Exit(1)


@app.command()
def train(
    config: ConfigOpt,
    timesteps: Annotated[int, typer.Option(min=1, help="Total environment steps")] = 200_000,
    seed: Annotated[int, typer.Option(min=0, help="Training seed")] = 0,
    budget: Annotated[int, typer.Option(min=1, help="Probe budget per episode")] = 30,
    n_envs: Annotated[
        int, typer.Option(min=1, help="Parallel envs (>1 uses spawn subprocesses)")
    ] = 1,
    out: Annotated[Path, typer.Option(help="Output folder")] = Path("runs/ppo_v1"),
) -> None:
    """Train a MaskablePPO probing policy (episodes use seeds >= 1000)."""
    from agrisim.env import train as train_ppo

    cfg = _load(config)
    if out.exists() and not out.is_dir():
        raise typer.BadParameter(f"{out} is a file, not a folder", param_hint="--out")
    try:
        path = train_ppo(cfg, timesteps, seed, out, budget, n_envs)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--config") from None
    typer.echo(f"saved {path}")


@app.command(name="eval")
def evaluate(
    model: Annotated[Path, typer.Option(exists=True, dir_okay=False, help="model.zip")],
    config: ConfigOpt,
    seeds: Annotated[str, typer.Option(help="Held-out seeds (< 1000)")] = "100-149",
    budget: Annotated[int, typer.Option(help="Probe budget, same for every strategy")] = 30,
    workers: Annotated[int, typer.Option(min=1, help="Worker processes (1 = serial)")] = 1,
    out: Annotated[Path, typer.Option(help="Root folder for outputs")] = Path("runs"),
) -> None:
    """Evaluate a trained model and every baseline on the same held-out seeds and budget."""
    from datetime import UTC, datetime

    from agrisim.bench import run_benchmark, summary_markdown, write_results
    from agrisim.env import TRAIN_SEED_OFFSET
    from agrisim.io import new_dir
    from agrisim.policies import LEARNED, STRATEGIES

    seed_list = _seeds(seeds)
    if budget < 1:
        raise typer.BadParameter("--budget must be at least 1")
    if max(seed_list) >= TRAIN_SEED_OFFSET:
        raise typer.BadParameter(f"evaluation seeds must be < {TRAIN_SEED_OFFSET} (held out)")
    cfg = _load(config)
    _check_model(model, cfg)
    out_dir = new_dir(_out_root(out), f"eval_{datetime.now(UTC):%Y%m%dT%H%M%SZ}")
    names = [*STRATEGIES, LEARNED]
    rows = run_benchmark(cfg, seed_list, budget, names, workers, model=model.resolve())
    write_results(rows, out_dir)
    text = summary_markdown(rows, f"agrisim eval: {model}, {config.name}, budget {budget}")
    (out_dir / "summary.md").write_text(text, encoding="utf-8")
    typer.echo(text)
    typer.echo(f"wrote {out_dir}")


@app.command()
def calibrate(
    readings: Annotated[
        Path, typer.Option("--readings", exists=True, dir_okay=False, help="Field probes CSV")
    ],
    lab: Annotated[
        Path | None,
        typer.Option("--lab", exists=True, dir_okay=False, help="Optional paired lab CSV"),
    ] = None,
    extends: Annotated[
        str | None,
        typer.Option(help="Explicit relative YAML reference instead of embedding the base"),
    ] = None,
    base_config: Annotated[
        Path | None,
        typer.Option(exists=True, dir_okay=False, help="Profile to embed (default demo)"),
    ] = None,
    out: Annotated[Path, typer.Option(help="Output folder for calibration files")] = Path(
        "runs/calibration"
    ),
) -> None:
    """Fit a single depth from probes and paired reference values or net soil masses."""
    from agrisim.calibrate import (
        calibrate_field,
        write_calibrated_scenario_yaml,
        write_calibration_json,
    )

    try:
        report = calibrate_field(readings, lab)
    except (ValueError, OSError) as exc:
        raise typer.BadParameter(str(exc)) from None
    out_dir = _out_root(out)
    out_dir.mkdir(parents=True, exist_ok=True)
    if extends is not None and base_config is not None:
        raise typer.BadParameter("choose either --extends or --base-config")
    try:
        if extends is None:
            base = _load(base_config or Path(__file__).resolve().parents[2] / "configs/demo.yaml")
            cal_yaml = write_calibrated_scenario_yaml(
                report, out_dir / "calibrated.yaml", base=base
            )
        else:
            cal_yaml = write_calibrated_scenario_yaml(
                report, out_dir / "calibrated.yaml", extends=extends
            )
    except (ValueError, OSError) as exc:
        raise typer.BadParameter(str(exc)) from None
    cal_json = write_calibration_json(report, out_dir / "calibration.json")
    v = report.variogram
    typer.echo(
        f"readings       {report.n_readings_dedup} dedup ({v.n_valid} valid, {v.n_failed} failed)"
    )
    typer.echo(
        f"soil           mean {v.mean_vwc:.4f}, std {v.std_vwc:.4f}, "
        f"range {v.range_m if v.range_m is not None else 'n/a'} m"
    )
    if report.probe is not None:
        p = report.probe
        typer.echo(
            f"probe          bias {p.bias_vwc:+.4f} +/- {p.bias_ci95_half:.4f}, "
            f"noise_std {p.noise_std_vwc:.4f}, ubRMSE {p.ubrmse:.4f} (n={p.n_pairs})"
        )
    if report.hard_soil is not None:
        h = report.hard_soil
        typer.echo(
            f"hard soil      threshold ~{h.estimated_threshold_vwc:.3f} VWC, "
            f"dry fail rate {h.dry_failure_rate * 100:.1f}%"
        )
    typer.echo(f"wrote          {cal_json}")
    typer.echo(f"wrote          {cal_yaml}")


@app.command()
def irrigate(
    run_dir: Annotated[
        Path, typer.Argument(exists=True, file_okay=False, help="Finished agrisim run folder")
    ],
    root_depth_m: Annotated[
        float, typer.Option("--root-depth", min=0.05, max=1.0, help="Root-zone depth (m)")
    ] = 0.15,
    segments: Annotated[
        int, typer.Option(min=1, max=8, help="Irrigation segments per plant row")
    ] = 1,
    z_alpha: Annotated[
        float, typer.Option(min=0.0, max=3.0, help="Uncertainty conservatism multiplier")
    ] = 1.0,
    responses: Annotated[Path | None, typer.Option(exists=True, dir_okay=False)] = None,
    language: Annotated[
        str | None, typer.Option(help="Write an inspection note (en, kn, mr, hi, te)")
    ] = None,
    emitter_lph: Annotated[
        float | None, typer.Option(min=0.1, max=20.0, help="Override scenario emitter flow (L/h)")
    ] = None,
    emitter_spacing: Annotated[
        float | None, typer.Option(min=0.01, max=10.0, help="Override emitter spacing (m)")
    ] = None,
) -> None:
    """Compute per-zone irrigation_plan.csv, valve_schedule.json, and offline water regret."""
    import json

    import numpy as np

    from agrisim.advisor import INSPECTION_TEXT, inspection_note
    from agrisim.field import FieldLayout
    from agrisim.irrigation import (
        build_irrigation_plan,
        emitter_faults,
        evaluate_water_regret,
        write_irrigation_plan_csv,
        write_valve_schedule_json,
    )
    from agrisim.mapping import GridSpec
    from agrisim.sim import world_rngs

    cfg_path = run_dir / "config.yaml"
    est_path = run_dir / "estimate.npy"
    var_path = run_dir / "variance.npy"
    met_path = run_dir / "metrics.json"
    if not all(p.is_file() for p in (cfg_path, est_path, var_path, met_path)):
        raise typer.BadParameter(f"{run_dir} is missing config/estimate/variance/metrics files")
    cfg = _load(cfg_path)
    seed = int(json.loads(met_path.read_text(encoding="utf-8")).get("seed", 0))
    layout = FieldLayout.generate(cfg.field, world_rngs(seed)[0])
    grid = GridSpec.for_field(cfg.field, cfg.mapping.output_resolution)
    mean = np.load(est_path)
    var = np.load(var_path)
    plan = build_irrigation_plan(
        cfg,
        layout,
        grid,
        mean,
        var,
        root_depth_m=root_depth_m,
        z_alpha=z_alpha,
        segments_per_row=segments,
    )
    if language is not None and language not in INSPECTION_TEXT:
        raise typer.BadParameter("choose en, kn, mr, hi or te", param_hint="--language")
    tickets = None
    if responses:
        try:
            tickets = emitter_faults(responses)
        except (KeyError, TypeError, ValueError, OSError) as exc:
            raise typer.BadParameter(str(exc), param_hint="--responses") from None
        (run_dir / "fault_tickets.json").write_text(json.dumps(tickets, indent=2), encoding="utf-8")
        typer.echo(f"inspection flags {len(tickets)}")
    if language:
        try:
            note = inspection_note(language, plan, run_dir / "probes.csv", tickets)
        except (KeyError, TypeError, ValueError, OSError) as exc:
            raise typer.BadParameter(str(exc)) from None
        (run_dir / f"inspection_{language}.txt").write_text(note, encoding="utf-8")
    csv_path = write_irrigation_plan_csv(plan, run_dir / "irrigation_plan.csv")
    json_path = write_valve_schedule_json(
        plan,
        run_dir / "valve_schedule.json",
        cfg=cfg,
        emitter_l_per_h=emitter_lph,
        emitter_spacing_m=emitter_spacing,
    )
    typer.echo(
        f"irrigation     {plan.zones_to_irrigate}/{len(plan.zones)} zones, "
        f"total {plan.total_litres:.1f} L (target {plan.target_vwc:.3f}, z={z_alpha:.1f})"
    )
    truth_path = run_dir / "truth.npy"
    if truth_path.is_file():
        reg = evaluate_water_regret(
            plan, layout, grid, np.load(truth_path), segments_per_row=segments
        )
        typer.echo(
            f"water regret   {reg.asymmetric_regret_l:.1f} L vs uniform "
            f"{reg.uniform_regret_l:.1f} L "
            f"(saved {reg.water_saved_vs_uniform_l:.1f} L / {reg.water_saved_pct:.1f}%)"
        )
    typer.echo(f"wrote          {csv_path}")
    typer.echo(f"wrote          {json_path}")


@app.command(name="robot-run")
def robot_run(
    config: ConfigOpt,
    seed: Annotated[int, typer.Option(min=0, help="Run seed for mock transport")] = 7,
    policy: Annotated[str, typer.Option(help="Probing strategy")] = "planned_survey",
    budget: Annotated[int | None, typer.Option(help="Probe budget (default: config)")] = None,
    initial_soc: Annotated[
        float, typer.Option(min=0.05, max=1.0, help="Initial battery SoC (mock)")
    ] = 0.95,
    out: Annotated[Path, typer.Option(help="Root folder for run outputs")] = Path("runs"),
    scene: Annotated[
        bool, typer.Option("--scene", help="Also write scene.json for 3D view")
    ] = False,
) -> None:
    """Execute a mission through the Phase-2 RoverTransport + SafetyGuard mock executor."""
    from agrisim.io import new_dir, run_dir_name, save_run
    from agrisim.policies import STRATEGIES
    from agrisim.robot import MissionExecutor, MockTransport

    valid = (*STRATEGIES, "full_coverage")
    if policy not in valid:
        raise typer.BadParameter(f"unknown policy {policy!r}; choose from {valid}")
    if budget is not None and budget < 1:
        raise typer.BadParameter("--budget must be at least 1")
    cfg = _load(config)
    transport = MockTransport(cfg, seed=seed, initial_soc=initial_soc)
    report = MissionExecutor(cfg, transport).run(policy=policy, budget=budget)
    out_dir = new_dir(_out_root(out), f"robot_{run_dir_name(seed)}")
    save_run(report.result, out_dir)
    if scene:
        from agrisim.view3d import write_scene

        write_scene(report.result, out_dir)
    typer.echo(f"status         {report.status} ({report.reason})")
    typer.echo(f"commands       {report.commands_sent}")
    typer.echo(f"battery        {report.final_telemetry.battery_soc * 100:.1f}% SoC")
    typer.echo(
        f"probes / RMSE  {report.result.run_metrics.valid_probes}/"
        f"{report.result.run_metrics.probes_used}  RMSE {report.result.map_metrics.rmse:.4f}"
    )
    typer.echo(f"plant contacts {report.result.run_metrics.plant_contacts}")
    typer.echo(f"wrote          {out_dir}")


@app.command()
def debrief(
    run_dir: Annotated[
        Path, typer.Argument(exists=True, file_okay=False, help="Finished agrisim run folder")
    ],
    backend: Annotated[
        str, typer.Option(help="none (offline deterministic), ollama, or openai_compatible")
    ] = "none",
    model: Annotated[str, typer.Option(help="Model name (for ollama/openai_compatible)")] = (
        "qwen3.5:4b"
    ),
    url: Annotated[str, typer.Option(help="OpenAI-compatible base URL")] = (
        "http://localhost:11434/v1"
    ),
    store: Annotated[
        Path | None, typer.Option(file_okay=False, help="Optional run-store root for history")
    ] = None,
    output: Annotated[str, typer.Option(help="Relative markdown filename inside run_dir")] = (
        "debrief.md"
    ),
) -> None:
    """Write a verified agronomist debrief for one run folder (works offline via --backend none)."""
    from agrisim.advisor import BackendName, generate_debrief
    from agrisim.store import RunStore

    if backend not in ("none", "ollama", "openai_compatible"):
        raise typer.BadParameter(
            "choose none, ollama, or openai_compatible", param_hint="--backend"
        )
    out_rel = Path(output)
    run_resolved = run_dir.resolve()
    out_path = (run_resolved / out_rel).resolve()
    if out_rel.is_absolute() or not out_path.is_relative_to(run_resolved):
        raise typer.BadParameter("output must stay inside run_dir", param_hint="--output")
    run_store = RunStore(store) if store is not None else None
    try:
        res = generate_debrief(
            run_dir,
            backend=cast(BackendName, backend),
            model=model,
            base_url=url,
            store=run_store,
        )
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        raise typer.BadParameter(str(exc)) from None
    out_path.write_text(res.markdown, encoding="utf-8")
    typer.echo(f"verdict        {res.verdict} (backend={res.backend}, cached={res.cached})")
    typer.echo(f"issues         {len(res.issues)}")
    typer.echo(f"wrote          {out_path}")


@app.command()
def doctor(
    root: Annotated[Path, typer.Option(file_okay=False, help="Repository root")] = Path("."),
    store: Annotated[Path | None, typer.Option(file_okay=False, help="Run-store root")] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Emit JSON output")] = False,
) -> None:
    """Verify configs, frozen agribench LOCK.json, PPO SHA-256, Rover V3 sync, and store DB."""
    from agrisim.doctor import format_doctor_report, run_doctor

    report = run_doctor(root, store)
    typer.echo(format_doctor_report(report, as_json=as_json))
    if not report.ok:
        raise typer.Exit(1)


@app.command()
def walk(
    config: ConfigOpt,
    readings: Annotated[Path | None, typer.Option(exists=True, dir_okay=False)] = None,
    budget: Annotated[int, typer.Option(min=1, max=500)] = 30,
    seed: Annotated[int, typer.Option(min=0)] = 7,
) -> None:
    """Suggest the next handheld probe coordinate. Append a reading to the CSV and rerun."""
    from agrisim.calibrate import load_readings_csv
    from agrisim.walk import next_stop

    cfg = _load(config)
    try:
        rows = load_readings_csv(readings) if readings else []
        site = next_stop(cfg, rows, budget, seed)
    except (OSError, ValueError) as exc:
        raise typer.BadParameter(str(exc)) from None
    if site is None:
        typer.echo("Walk complete. Budget reached or all candidate sites visited.")
    else:
        typer.echo(
            f"Stop {len(rows) + 1}/{budget}  x={site.x:.3f} m  y={site.y:.3f} m  "
            f"lane {site.lane + 1} from the south. Verify clearance on site."
        )


digitize = typer.Typer(no_args_is_help=True)
app.add_typer(digitize, name="digitize", help="Build and verify simulation inputs.")


@digitize.command("priors")
def digitize_priors(
    config: ConfigOpt,
    out: Annotated[Path, typer.Option()],
    power: Path | None = None,
    lat: float | None = None,
    lon: float | None = None,
    end: str | None = None,
) -> None:
    """Spin up a profile from 14 days of hourly NASA POWER data or a saved response."""
    import json
    from datetime import date

    from agrisim.farm2sim.priors import fetch, priors

    try:
        if power:
            data = json.loads(power.read_text(encoding="utf8"))
        elif lat is not None and lon is not None and end:
            data = fetch(lat, lon, date.fromisoformat(end))
        else:
            raise ValueError("give --power file.json or --lat, --lon and --end YYYY-MM-DD")
        typer.echo(priors(_load(config), data, out))
    except (OSError, KeyError, ValueError, TypeError) as exc:
        raise typer.BadParameter(str(exc)) from None


@digitize.command("build")
def digitize_build(
    config: ConfigOpt,
    image: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    out: Annotated[Path, typer.Option()],
    gsd: Annotated[float, typer.Option()],
    epsg: Annotated[int, typer.Option()],
    east: Annotated[float, typer.Option()],
    north: Annotated[float, typer.Option()],
    terrain: Path | None = None,
) -> None:
    """Compile horizontal crop rows from north-up RGB. Supply SW origin and metres per pixel."""
    from agrisim.farm2sim.package import build

    try:
        typer.echo(build(_load(config), image, out, gsd, epsg, east, north, terrain))
        typer.echo("Simulation only. See audit_report.json and verify obstacles separately.")
    except (OSError, KeyError, ValueError, TypeError) as exc:
        raise typer.BadParameter(str(exc)) from None


@digitize.command("check")
def digitize_check(folder: Path) -> None:
    """Validate a compiled world and check its asset hashes."""
    from agrisim.farm2sim.package import check

    try:
        check(folder)
        typer.echo("Package integrity OK. See audit_report.json for separate terrain results.")
    except (OSError, KeyError, ValueError, TypeError) as exc:
        raise typer.BadParameter(str(exc)) from None


db_app = typer.Typer(no_args_is_help=True)
app.add_typer(db_app, name="db", help="Manage the optional offline field archive.")
ArchiveOpt = Annotated[Path, typer.Option("--store", dir_okay=False)]


def _archive(store: Path, folder: Path, farm: str, field: str) -> None:
    import sqlite3

    import yaml

    from agrisim.archive import archive_run

    try:
        typer.echo(archive_run(store, folder, farm, field))
    except (ValueError, TypeError, OSError, KeyError, sqlite3.Error, yaml.YAMLError) as exc:
        raise typer.BadParameter(str(exc)) from None


@db_app.command("migrate")
def db_migrate(store: ArchiveOpt) -> None:
    """Initialise the field archive."""
    from agrisim.archive import connect

    with connect(store):
        typer.echo("Archive schema version 1")


@db_app.command("backup")
@db_app.command("restore")
def db_copy(store: ArchiveOpt, out: Annotated[Path, typer.Option("--out")]) -> None:
    """Copy a local archive and indexed files to a fresh folder and verify every hash."""
    import sqlite3

    from agrisim.archive import copy_archive

    try:
        typer.echo(copy_archive(store, out))
    except (ValueError, OSError, sqlite3.Error) as exc:
        raise typer.BadParameter(str(exc)) from None


@db_app.command("verify")
def db_verify(store: ArchiveOpt) -> None:
    """Check the local archive and its indexed file hashes."""
    import sqlite3

    from agrisim.archive import verify

    try:
        bad = verify(store)
    except (ValueError, OSError, sqlite3.Error) as exc:
        raise typer.BadParameter(str(exc)) from None
    if bad:
        typer.echo("\n".join(bad))
        raise typer.Exit(1)
    typer.echo("Archive integrity OK")


@app.command("import")
def import_run(
    folder: Annotated[Path, typer.Argument(exists=True, file_okay=False)],
    store: ArchiveOpt,
    farm: str = "local",
    field: str | None = None,
) -> None:
    """Archive one run or a directory of simulation runs. Repeated imports are idempotent."""
    runs = (
        [folder]
        if (folder / "metrics.json").exists()
        else [
            p.parent
            for p in sorted(folder.rglob("metrics.json"))
            if (p.parent / "probes.csv").is_file()
        ]
    )
    if not runs:
        raise typer.BadParameter("no simulation runs found")
    for run_dir in runs:
        _archive(store, run_dir, farm, field or run_dir.name)


if __name__ == "__main__":
    app()

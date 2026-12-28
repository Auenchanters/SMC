"""Regenerate the README images and the replay video from real simulator output.

    uv run python scripts/make_media.py --model models/ppo_v1/model.zip
    uv run python scripts/make_media.py --results runs/eval_<time>/results.csv

Writes docs/img/{hero.png, maps.png, strategies.png, results.png, agribench_leaderboard.png,
survey.gif} and docs/media/survey.mp4 (MP4 needs ffmpeg on PATH; skipped with a message
otherwise). --results defaults to the newest runs/eval_*/results.csv (else runs/bench_*);
--model is optional. Every number drawn comes from a real run made here, from the given
results file, or from the recorded agribench v1 full-tier run (commit 6690e33).
"""

import argparse
import csv
import math
import shutil
from collections import defaultdict
from pathlib import Path

import numpy as np
from matplotlib import animation
from matplotlib.collections import LineCollection, PatchCollection
from matplotlib.figure import Figure
from matplotlib.patches import Circle, Polygon, Rectangle
from scipy import stats

from agrisim.config import SimConfig, load
from agrisim.io import save_figure
from agrisim.mapping import make_mapper
from agrisim.metrics import map_metrics
from agrisim.rover import RoverState, footprint
from agrisim.sim import RunResult, run_survey

ROOT = Path(__file__).resolve().parents[1]
IMG, MEDIA = ROOT / "docs" / "img", ROOT / "docs" / "media"
SEED = 7
INK, INK2, GRID = "#111827", "#4b5563", "#e2e5ea"
BLUE = "#2563eb"
TEAL = "#0f766e"
MUTED = "#94a3b8"
AMBER = "#d97706"
PLANT, PLANT_EDGE, SOIL = "#8fc98b", "#468942", "#f6f4ee"
ROVER = "#dc2626"

# Representative 5 strategies for the 2x3 strategies comparison panel (5 strategies + hidden truth).
SHOWCASE_STRATEGIES = (
    ("planned_survey", "planned_survey (ours)"),
    ("spatial_coverage", "spatial_coverage (Walvoort 2010)"),
    ("fixed_spacing", "fixed_spacing (lawnmower)"),
    ("moisturemapper_a2", "moisturemapper_a2 (CASE 2025)"),
    ("greedy_variance", "greedy_variance (JFR 2020)"),
)

# Recorded agribench v1 full-tier results (commit 6690e33, 18 Oct 2026, 15,232 surveys,
# 64 unseen fresh fields per task, 0 plant contacts).
AGRIBENCH_LEADERBOARD = (
    ("oracle_rmse (ceiling)", 97.9, None, None, "oracle"),
    ("planned_survey (ours)", 75.2, 70.6, 80.7, "ours"),
    ("oracle_dry (ceiling)", 68.4, None, None, "oracle"),
    ("spatial_coverage", 59.7, None, None, "base"),
    ("fixed_plus_recheck", 54.4, None, None, "base"),
    ("fixed_spacing", 52.6, None, None, "base"),
    ("moisturemapper_a2", 49.8, None, None, "base"),
    ("moisturemapper_a1", 49.4, None, None, "base"),
    ("dov (Robotics 2025)", 47.8, None, None, "base"),
    ("greedy_variance", 30.9, None, None, "base"),
    ("mi_greedy", 29.1, None, None, "base"),
    ("recheck", 28.9, None, None, "base"),
    ("greedy_variance_per_cost", 18.8, None, None, "base"),
    ("random (floor)", 0.0, None, None, "floor"),
)

# Per-task normalised scores for planned_survey on the same full-tier run:
# (task, dry_f1, dry_lo, dry_hi, dry_won_all, rmse, rmse_lo, rmse_hi)
AGRIBENCH_TASKS = (
    ("demo_b30", 72.8, 50.5, 97.0, True, 54.7, 44.5, 64.0),
    ("demo_b60", 97.9, 85.7, 114.0, True, 72.0, 65.4, 79.0),
    ("v2_b30", 68.6, 51.6, 87.5, True, 46.0, 34.2, 57.2),
    ("rain_b60", 63.2, 41.3, 86.2, True, 49.5, 38.9, 60.7),
    ("drying_b60", 96.0, 82.2, 111.0, True, 62.9, 55.5, 70.0),
    ("rough_b60", 71.7, 50.5, 96.5, True, 48.5, 36.9, 59.0),
    ("large_b60", 78.8, 64.4, 93.6, True, 66.3, 60.2, 72.8),
    ("harsh_b60", 56.9, 39.3, 79.3, False, 63.5, 53.2, 73.6),
)


def _style(ax, title: str, fontsize: float = 10.0) -> None:
    ax.set_title(title, loc="left", fontsize=fontsize, color=INK, pad=7)
    ax.tick_params(colors=INK2, labelsize=8.5)
    for s in ax.spines.values():
        s.set_color(GRID)
        s.set_linewidth(0.9)


def draw_field(ax, res: RunResult) -> None:
    """Field, headlands, lanes and canopies (static layers)."""
    f, lay = res.cfg.field, res.layout
    ax.set_facecolor(SOIL)
    for x0 in (0.0, f.length_x - f.headland):
        ax.add_patch(Rectangle((x0, 0), f.headland, f.width_y, color="#ebe5d5", lw=0))
    ax.add_collection(
        LineCollection([list(line.coords) for line in lay.lanes], colors=GRID, lw=0.6)
    )
    discs = [Circle(tuple(c), r) for c, r in zip(lay.stems, lay.canopy_radius, strict=True)]
    ax.add_collection(PatchCollection(discs, facecolor=PLANT, edgecolor=PLANT_EDGE, lw=0.2))
    ax.set_xlim(0, f.length_x)
    ax.set_ylim(0, f.width_y)
    ax.set_aspect("equal")
    ax.set_xlabel("x (m), along rows", fontsize=8.5, color=INK2, labelpad=4)
    ax.set_ylabel("y (m)", fontsize=8.5, color=INK2, labelpad=4)


def estimates_by_probe(res: RunResult) -> list[tuple[np.ndarray, float]]:
    """Map mean and RMSE after 0, 1, ..., n probes (same mapper as the run)."""
    out, mapper = [], make_mapper(res.cfg.mapping)
    lo = res.cfg.soil.mean_vwc
    for k in range(len(res.readings) + 1):
        if k:
            mapper.update(res.readings[k - 1])
        mean, var = mapper.estimate(res.grid)
        mean = np.where(np.isfinite(mean), mean, lo)
        out.append((mean, map_metrics(res.truth_grid, mean, var, 0.0).rmse))
    return out


def replay(res: RunResult, n_frames: int = 140):  # type: ignore[no-untyped-def]
    """Figure, animation and the frame-update function (for drawing a single frame)."""
    cfg = res.cfg
    lo, hi = cfg.soil.vwc_clip
    ext = (0, cfg.field.length_x, 0, cfg.field.width_y)
    fig = Figure(figsize=(16.5, 5.1), facecolor="white")
    fig.subplots_adjust(left=0.045, right=0.905, top=0.82, bottom=0.14, wspace=0.16)
    a_field, a_est, a_truth = fig.subplots(1, 3)
    draw_field(a_field, res)
    est = estimates_by_probe(res)
    im = a_est.imshow(est[0][0], origin="lower", extent=ext, cmap="viridis", vmin=lo, vmax=hi)
    a_truth.imshow(res.truth_grid, origin="lower", extent=ext, cmap="viridis", vmin=lo, vmax=hi)
    _style(a_truth, "Hidden truth (scoring only)")
    cax = fig.add_axes((0.92, 0.17, 0.015, 0.62))
    cb = fig.colorbar(im, cax=cax)
    cb.set_label("Soil moisture, VWC (m³/m³)", fontsize=9, color=INK2, labelpad=8)
    cb.ax.tick_params(labelsize=8.5, colors=INK2)
    for ax in (a_est, a_truth):
        ax.set_xlabel("x (m)", fontsize=8.5, color=INK2, labelpad=4)
        ax.tick_params(colors=INK2, labelsize=8.5)
    (trail,) = a_field.plot([], [], color=BLUE, lw=1.1, alpha=0.85)
    body = Polygon(np.zeros((4, 2)), closed=True, color=ROVER, zorder=5)
    a_field.add_patch(body)
    probes_f = a_field.scatter(
        [],
        [],
        s=24,
        c=[],
        cmap="viridis",
        vmin=lo,
        vmax=hi,
        edgecolors=INK,
        linewidths=0.45,
        zorder=4,
    )
    probes_e = a_est.scatter([], [], s=11, c="white", edgecolors=INK, linewidths=0.45)
    xy = np.array([(r.x, r.y) for r in res.readings])
    vals = np.array([r.value if r.value is not None else np.nan for r in res.readings])
    rt = np.array([r.t for r in res.readings])
    t_end = float(res.times[-1])
    frame_t = np.linspace(0, t_end, n_frames)
    frame_t = np.concatenate([frame_t, np.full(22, t_end)])

    def update(i: int):  # type: ignore[no-untyped-def]
        t = frame_t[i]
        j = int(np.searchsorted(res.times, t, side="right")) - 1
        k = int((rt <= t).sum())
        p = res.poses[j]
        body.set_xy(np.array(footprint(RoverState(*p), cfg.rover).exterior.coords))
        trail.set_data(res.poses[: j + 1 : 5, 0], res.poses[: j + 1 : 5, 1])
        probes_f.set_offsets(xy[:k] if k else np.empty((0, 2)))
        probes_f.set_array(vals[:k])
        probes_e.set_offsets(xy[:k] if k else np.empty((0, 2)))
        im.set_data(est[k][0])
        _style(a_field, f"Rover survey  ·  t = {t / 60:4.1f} min  ·  {k} probes")
        _style(a_est, f"Map from probes only  ·  RMSE {est[k][1]:.4f}")
        return body, trail, probes_f, probes_e, im

    update(0)
    title_policy = res.policy if res.policy.endswith("survey") else f"{res.policy} survey"
    fig.suptitle(
        f"agrisim: {title_policy}, seed {res.seed} (placeholder soil parameters)",
        fontsize=12,
        fontweight="bold",
        color=INK,
        y=0.95,
    )
    anim = animation.FuncAnimation(fig, update, frames=len(frame_t), blit=False)
    return fig, anim, update, len(frame_t)


def strategies_figure(cfg: SimConfig, budget: int) -> Figure:
    """Clean 2x3 panel: 5 representative strategies plus hidden truth, zero text collisions."""
    fig = Figure(figsize=(16.8, 10.2), facecolor="white")
    fig.subplots_adjust(left=0.045, right=0.915, top=0.885, bottom=0.07, wspace=0.16, hspace=0.40)
    axes = fig.subplots(2, 3)
    res = None
    for ax, (name, label) in zip(axes.flat, SHOWCASE_STRATEGIES, strict=False):
        res = run_survey(cfg, SEED, name, budget=budget)
        draw_field(ax, res)
        line_color = TEAL if name == "planned_survey" else BLUE
        ax.plot(res.poses[::5, 0], res.poses[::5, 1], color=line_color, lw=1.05, alpha=0.9)
        p = np.array([(r.x, r.y) for r in res.readings])
        ax.scatter(p[:, 0], p[:, 1], s=20, color=INK, edgecolors="white", linewidths=0.4, zorder=4)
        r, m = res.run_metrics, res.map_metrics
        _style(
            ax,
            f"{label}\nRMSE {m.rmse:.4f} · {r.path_length_m:.0f} m · "
            f"{r.mission_time_s / 60:.0f} min · contacts {r.plant_contacts}",
            fontsize=9.5,
        )
    last = axes.flat[5]
    if res is not None:
        lo, hi = cfg.soil.vwc_clip
        f = cfg.field
        im = last.imshow(
            res.truth_grid,
            origin="lower",
            extent=(0, f.length_x, 0, f.width_y),
            cmap="viridis",
            vmin=lo,
            vmax=hi,
        )
        last.set_aspect("equal")
        last.set_xlabel("x (m), along rows", fontsize=8.5, color=INK2, labelpad=4)
        last.set_ylabel("y (m)", fontsize=8.5, color=INK2, labelpad=4)
        _style(last, "Hidden soil-moisture truth (seed 7)\nScoring only; never seen by rover", 9.5)
        cax = fig.add_axes((0.93, 0.09, 0.014, 0.34))
        cb = fig.colorbar(im, cax=cax)
        cb.set_label("VWC (m³/m³)", fontsize=8.5, color=INK2, labelpad=6)
        cb.ax.tick_params(labelsize=8, colors=INK2)
    fig.suptitle(
        f"Same field (seed {SEED}), same {budget}-probe budget: "
        "where each strategy drives and probes",
        fontsize=13,
        fontweight="bold",
        color=INK,
        y=0.965,
    )
    return fig


def results_figure(csv_path: Path) -> Figure:
    """Held-out evaluation bar chart with clean margins and zero label clipping."""
    with csv_path.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    by = defaultdict(list)
    for r in rows:
        by[r["strategy"]].append(r)
    seeds = sorted({int(r["seed"]) for r in rows})
    budget = rows[0]["budget"]

    def ci(name: str, key: str) -> tuple[float, float]:
        v = np.array([float(r[key]) for r in by[name] if r[key] not in ("", "nan")])
        if len(v) == 0:
            return 0.0, 0.0
        if len(v) == 1:
            return float(v[0]), 0.0
        half = stats.t.ppf(0.975, len(v) - 1) * v.std(ddof=1) / math.sqrt(len(v))
        return float(v.mean()), float(half)

    order = sorted(by, key=lambda n: ci(n, "rmse")[0])
    fig = Figure(figsize=(14.5, 0.72 * len(order) + 2.2), facecolor="white")
    fig.subplots_adjust(left=0.16, right=0.97, top=0.82, bottom=0.14, wspace=0.14)
    axes = fig.subplots(1, 3, sharey=True)
    panels = [
        ("rmse", "Map error, RMSE (VWC) — lower is better", "{:.4f}", True),
        ("path_length_m", "Distance driven (m) — lower is cheaper", "{:.0f} m", True),
        ("dry_f1", "Dry-zone detection F1 — higher is better", "{:.2f}", False),
    ]
    y = np.arange(len(order))[::-1]
    for ax, (key, title, fmt, lower_better) in zip(axes, panels, strict=True):
        m = [ci(n, key) for n in order]
        means, halves = [a for a, _ in m], [b for _, b in m]
        best = min(means) if lower_better else max(means)
        colors = [TEAL if abs(mv - best) < 1e-12 else BLUE for mv in means]
        ax.barh(y, means, height=0.56, color=colors, zorder=2)
        ax.errorbar(means, y, xerr=halves, fmt="none", ecolor=INK2, capsize=3.5, lw=1.2, zorder=3)
        max_x = max(a + b for a, b in m) or 1.0
        pad = max_x * 0.03
        for yi, mv, hv in zip(y, means, halves, strict=True):
            ax.text(
                mv + hv + pad,
                yi,
                fmt.format(mv),
                va="center",
                ha="left",
                fontsize=8.5,
                fontweight="bold" if abs(mv - best) < 1e-12 else "normal",
                color=INK,
            )
        ax.set_yticks(y, order, fontsize=9.5, color=INK)
        ax.grid(axis="x", color=GRID, lw=0.7, zorder=0)
        ax.set_xlim(0, max_x * 1.34)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        _style(ax, title, fontsize=9.5)
    hits = sum(int(r["plant_contacts"]) for r in rows)
    touched = (
        "Zero plant contacts in every run."
        if hits == 0
        else f"{hits} plant contacts in {sum(int(r['plant_contacts']) > 0 for r in rows)} runs."
    )
    fig.suptitle(
        f"Held-out evaluation (seeds {seeds[0]}-{seeds[-1]}, n = {len(seeds)}, {budget} probes); "
        f"bars = mean, whiskers = 95% CI. {touched}",
        fontsize=11,
        fontweight="bold",
        color=INK,
        y=0.95,
    )
    return fig


def agribench_figure() -> Figure:
    """Two-panel agribench v1 full-tier chart: overall leaderboard + per-task breakdown."""
    fig = Figure(figsize=(15.5, 7.2), facecolor="white")
    fig.subplots_adjust(left=0.175, right=0.97, top=0.83, bottom=0.16, wspace=0.28)
    ax_l, ax_r = fig.subplots(1, 2, gridspec_kw={"width_ratios": [1.15, 1.0]})

    # Left panel: Overall leaderboard
    labels = [r[0] for r in AGRIBENCH_LEADERBOARD]
    scores = [r[1] for r in AGRIBENCH_LEADERBOARD]
    y = np.arange(len(labels))[::-1]
    palette = {"ours": TEAL, "oracle": AMBER, "base": BLUE, "floor": MUTED}
    colors = [palette[r[4]] for r in AGRIBENCH_LEADERBOARD]
    bars = ax_l.barh(y, scores, height=0.62, color=colors, zorder=2)
    for bar, row in zip(bars, AGRIBENCH_LEADERBOARD, strict=True):
        if row[4] == "oracle":
            bar.set_alpha(0.35)
            bar.set_edgecolor(AMBER)
            bar.set_linewidth(1.2)
            bar.set_linestyle("--")
    for yi, (_, sc, lo, hi, kind) in zip(y, AGRIBENCH_LEADERBOARD, strict=True):
        if lo is not None and hi is not None:
            ax_l.errorbar(
                sc,
                yi,
                xerr=[[sc - lo], [hi - sc]],
                fmt="none",
                ecolor=INK,
                capsize=4,
                lw=1.4,
                zorder=4,
            )
            txt = f"{sc:.1f}  [{lo:.1f}, {hi:.1f}]"
            x_txt = hi + 2.0
        else:
            txt = f"{sc:.1f}"
            x_txt = sc + 2.0
        ax_l.text(
            x_txt,
            yi,
            txt,
            va="center",
            ha="left",
            fontsize=8.5,
            fontweight="bold" if kind == "ours" else "normal",
            color=INK if kind != "floor" else INK2,
        )
    ax_l.set_yticks(y, labels, fontsize=9, color=INK)
    ax_l.set_xlim(0, 118)
    ax_l.set_xlabel(
        "Normalised score (0 = random, 100 = clairvoyant oracle)", fontsize=9, color=INK2
    )
    ax_l.grid(axis="x", color=GRID, lw=0.7, zorder=0)
    ax_l.spines["top"].set_visible(False)
    ax_l.spines["right"].set_visible(False)
    _style(ax_l, "Overall leaderboard (fresh fields, 8 tasks)", fontsize=10.5)

    # Right panel: planned_survey per-task Dry-zone F1 vs Map Error (RMSE)
    t_names = [t[0] for t in AGRIBENCH_TASKS]
    yt = np.arange(len(t_names))[::-1]
    h = 0.34
    dry_vals = [t[1] for t in AGRIBENCH_TASKS]
    dry_err = [[t[1] - t[2] for t in AGRIBENCH_TASKS], [t[3] - t[1] for t in AGRIBENCH_TASKS]]
    rmse_vals = [t[5] for t in AGRIBENCH_TASKS]
    rmse_err = [[t[5] - t[6] for t in AGRIBENCH_TASKS], [t[7] - t[5] for t in AGRIBENCH_TASKS]]

    ax_r.barh(
        yt + h / 2,
        dry_vals,
        height=h,
        color=TEAL,
        label="Dry-zone F1 (★ beats all baselines)",
        zorder=2,
    )
    ax_r.errorbar(
        dry_vals, yt + h / 2, xerr=dry_err, fmt="none", ecolor=INK, capsize=3, lw=1.1, zorder=3
    )
    ax_r.barh(
        yt - h / 2, rmse_vals, height=h, color=BLUE, alpha=0.82, label="Map error (RMSE)", zorder=2
    )
    ax_r.errorbar(
        rmse_vals, yt - h / 2, xerr=rmse_err, fmt="none", ecolor=INK2, capsize=3, lw=1.1, zorder=3
    )
    for yi, t in zip(yt, AGRIBENCH_TASKS, strict=True):
        star = " ★" if t[4] else ""
        ax_r.text(
            t[3] + 2.0,
            yi + h / 2,
            f"{t[1]:.1f}{star}",
            va="center",
            ha="left",
            fontsize=8.2,
            fontweight="bold" if t[4] else "normal",
            color=TEAL if t[4] else INK,
        )
        ax_r.text(
            t[7] + 2.0,
            yi - h / 2,
            f"{t[5]:.1f}",
            va="center",
            ha="left",
            fontsize=8.0,
            color=INK2,
        )
    ax_r.axvline(100, color=AMBER, ls="--", lw=1.0, alpha=0.7, zorder=1)
    ax_r.set_yticks(yt, t_names, fontsize=9, color=INK)
    ax_r.set_xlim(0, 134)
    ax_r.set_xlabel(
        "Normalised task score with 95% CI (64 unseen fields / task)", fontsize=9, color=INK2
    )
    ax_r.grid(axis="x", color=GRID, lw=0.7, zorder=0)
    ax_r.spines["top"].set_visible(False)
    ax_r.spines["right"].set_visible(False)
    ax_r.legend(
        loc="upper center",
        bbox_to_anchor=(0.48, -0.15),
        ncol=2,
        frameon=True,
        facecolor="white",
        edgecolor=GRID,
        fontsize=8.5,
    )
    _style(ax_r, "planned_survey per task (7 of 8 dry-zone F1 wins)", fontsize=10.5)

    fig.suptitle(
        "agribench v1 full tier (commit 6690e33 · 15,232 surveys · 0 plant contacts)",
        fontsize=12.5,
        fontweight="bold",
        color=INK,
        y=0.955,
    )
    return fig


def newest(pattern: str) -> Path | None:
    hits = sorted((ROOT / "runs").glob(pattern))
    return hits[-1] if hits else None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", type=Path, default=ROOT / "configs" / "demo.yaml")
    ap.add_argument("--results", type=Path, default=None)
    ap.add_argument("--model", type=Path, default=None)
    ap.add_argument("--policy", type=str, default="planned_survey")
    ap.add_argument("--budget", type=int, default=30)
    ap.add_argument("--skip-video", action="store_true", help="Skip survey.gif / survey.mp4")
    args = ap.parse_args()
    results = args.results or newest("eval_*/results.csv") or newest("bench_*/results.csv")
    IMG.mkdir(parents=True, exist_ok=True)
    MEDIA.mkdir(parents=True, exist_ok=True)
    cfg = load(args.config)

    res = run_survey(cfg, SEED, args.policy)
    save_figure(res, IMG / "maps.png")
    fig, anim, update, n = replay(res)
    if not args.skip_video:
        anim.save(IMG / "survey.gif", writer=animation.PillowWriter(fps=16), dpi=64)
        if shutil.which("ffmpeg"):
            anim.save(
                MEDIA / "survey.mp4", writer=animation.FFMpegWriter(fps=16, bitrate=2400), dpi=110
            )
        else:
            print("ffmpeg not on PATH: skipped docs/media/survey.mp4")
    update(n - 1)
    fig.savefig(IMG / "hero.png", dpi=130, bbox_inches="tight", pad_inches=0.22)

    strategies_figure(cfg, args.budget).savefig(
        IMG / "strategies.png", dpi=130, bbox_inches="tight", pad_inches=0.24
    )
    agribench_figure().savefig(
        IMG / "agribench_leaderboard.png", dpi=140, bbox_inches="tight", pad_inches=0.24
    )
    if results:
        results_figure(results).savefig(
            IMG / "results.png", dpi=130, bbox_inches="tight", pad_inches=0.24
        )
        print(f"results.png from {results}")
    else:
        print("no runs/eval_* or runs/bench_* results.csv: skipped results.png")
    print(f"wrote {IMG} and {MEDIA}")


if __name__ == "__main__":
    main()

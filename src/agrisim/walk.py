"""Resume a handheld survey from CSV. No simulated readings or hidden moisture grid."""

from collections.abc import Sequence

import numpy as np

from agrisim.calibrate import FieldReading
from agrisim.config import SimConfig
from agrisim.field import FieldLayout, ProbeSite
from agrisim.planning import LaneGraph
from agrisim.policies import Context, PlannedSurvey
from agrisim.sensor import ProbeReading
from agrisim.sim import world_rngs


def next_stop(
    cfg: SimConfig, rows: Sequence[FieldReading], budget: int, seed: int
) -> ProbeSite | None:
    """Keep the initial coverage route across invocations, then adapt to the observed readings."""
    if budget < 1 or seed < 0:
        raise ValueError("budget must be positive and seed non-negative")
    rng, _, _, policy_rng, _, _ = world_rngs(seed)
    layout = FieldLayout.generate(cfg.field, rng)
    graph = LaneGraph.from_layout(layout)
    spacing = cfg.survey.candidate_spacing
    sites = tuple(layout.candidate_probe_sites(spacing))
    xy = np.array([(s.x, s.y) for s in sites])
    visited = np.zeros(len(sites), dtype=bool)
    if not sites:
        return None
    here = graph.start_site()
    observations: list[ProbeReading] = []
    policy = PlannedSurvey(cfg, policy_rng)

    def choose() -> ProbeSite:
        ctx = Context(
            here,
            sites,
            xy,
            visited,
            tuple(observations),
            graph,
            budget,
            observations[-1].t if observations else 0.0,
            float("inf"),
        )
        return sites[policy.choose(ctx)]

    first = choose()
    for r in sorted(rows, key=lambda x: x.t_s):
        if not (0 <= r.x_m <= cfg.field.length_x and 0 <= r.y_m <= cfg.field.width_y):
            raise ValueError("reading outside the field, expected metres from the southwest corner")
        if r.depth_m != rows[0].depth_m:
            raise ValueError("use readings from a single depth")
        dist = np.hypot(xy[:, 0] - r.x_m, xy[:, 1] - r.y_m)
        i = int(dist.argmin())
        here = sites[i]
        if dist[i] <= spacing / 2:
            visited[i] = True
        observations.append(ProbeReading(r.x_m, r.y_m, r.t_s, r.value_vwc, r.valid, r.sensor_id))
    if len(rows) >= budget or visited.all():
        return None
    return choose() if rows else first

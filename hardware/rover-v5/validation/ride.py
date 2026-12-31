"""Obstacle response sensitivity, independent single-wheel vertical oscillator in SI units."""

from functools import cache
from itertools import pairwise, product

import numpy as np


@cache
def road(radius, height, width):
    # Raise a rolling circle until it just clears a half-cosine ridge.
    x = np.arange(-radius - 0.01, width + radius + 0.01, 0.0005)
    dx = np.arange(-radius, radius + 1e-8, 0.0005)
    surface = x[:, None] + dx
    z = 0.5 * height * (1 - np.cos(2 * np.pi * np.clip(surface / width, 0, 1)))
    centre = np.max(z + np.sqrt(np.maximum(0, radius**2 - dx**2)), axis=1) - radius
    return x, centre


def response(raw, dt):
    # Parallel independent cases for uncertain foam stiffness, damping, obstacle and speed.
    cases = list(
        product([0.25, 0.5, 0.75], [10, 30, 60], [100, 200, 400], [15, 30, 60], [0.1, 0.25, 0.4])
    )
    speed, _, _, stiffness, ratio = np.array(cases).T
    m = raw["full"]["kg"] / 4
    radius = raw["D"]["wheel"]["r"] / 1000
    time = np.arange(0, (2 * radius + 0.42) / speed.min() + 0.5, dt)
    k = stiffness * 1000
    damping = 2 * ratio * np.sqrt(m * k)
    track = np.stack(
        [
            np.interp(v * time - radius - 0.01, *road(radius, h / 1000, w / 1000))
            for v, h, w in sorted(set(case[:3] for case in cases))
        ]
    )
    # Each road is shared by all nine spring and damper combinations.
    profiles = np.repeat(track, len(cases) // len(track), axis=0).T
    y, vel, peak, loss, rise = (np.zeros(len(cases)) for _ in range(5))
    static = m * 9.81 / k

    def contact(relative, diff):
        return np.where(relative > 0, np.maximum(0, k * relative + damping * diff), 0)

    for r0, r1 in pairwise(profiles):
        rate = (r1 - r0) / dt
        f0 = contact(static + r0 - y, rate - vel)
        v_mid = vel + (f0 / m - 9.81) * dt / 2
        f = contact(static + (r0 + r1) / 2 - (y + vel * dt / 2), rate - v_mid)
        y += v_mid * dt
        vel += (f / m - 9.81) * dt
        peak = np.maximum(peak, f)
        rise = np.maximum(rise, y)
        loss += (f == 0) * dt

    return [
        dict(
            speed_m_s=v,
            ridge_mm=h,
            width_mm=w,
            k_N_mm=s,
            zeta=z,
            peak_ratio=peak[i] / (m * 9.81),
            rise_mm=rise[i] * 1000,
            unloaded_ms=loss[i] * 1000,
        )
        for i, (v, h, w, s, z) in enumerate(cases)
    ]


def sweep(raw):
    coarse = response(raw, 0.0005)
    fine = response(raw, 0.00025)
    for c, f in zip(coarse, fine, strict=True):
        f["step_change"] = abs(f["peak_ratio"] - c["peak_ratio"]) / f["peak_ratio"]
    return fine

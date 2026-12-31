"""Linear thin-plate screen, units N and mm. Each corner carries w, dw/dx, dw/dz.

Rectangular nonconforming Adini element. No membrane, joint or contact stiffness.
The pivot transmits a transverse force and a couple through a square bearing patch.
"""

import itertools
from functools import cache
from math import ceil, factorial

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu

E = 69_000.0
NU = 0.33
POWERS = [(i, k - i) for k in range(4) for i in range(k + 1)] + [(3, 1), (1, 3)]
GAUSS, WEIGHTS = np.polynomial.legendre.leggauss(3)


@cache
def element(dx, dz, t, nu):
    def row(x, z, a=0, b=0):
        def diff(v, n, d, size):
            if n < d:
                return 0
            return factorial(n) / factorial(n - d) * v ** (n - d) * (2 / size) ** d

        return np.array([diff(x, i, a, dx) * diff(z, j, b, dz) for i, j in POWERS])

    corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    inv = np.linalg.inv([row(x, z, a, b) for x, z in corners for a, b in [(0, 0), (1, 0), (0, 1)]])
    elastic = E / (1 - nu**2) * np.array([[1, nu, 0], [nu, 1, 0], [0, 0, (1 - nu) / 2]])

    def curvature(x, z):
        return np.array([row(x, z, 2), row(x, z, 0, 2), 2 * row(x, z, 1, 1)]) @ inv

    k = np.zeros((12, 12))
    loads = np.zeros((12, 2))
    for i, x in enumerate(GAUSS):
        for j, z in enumerate(GAUSS):
            da = WEIGHTS[i] * WEIGHTS[j] * dx * dz / 4
            b = curvature(x, z)
            k += b.T @ elastic @ b * (da * t**3 / 12)
            loads += np.outer(row(x, z) @ inv, [1, z * dz / 2]) * da
    return k, (t / 2) * elastic @ curvature(0, 0), loads


def grid(points, h):
    return np.concatenate(
        [
            np.linspace(a, b, ceil((b - a) / h), endpoint=False)
            for a, b in itertools.pairwise(points)
        ]
        + [points[-1:]]
    )


def assemble(xs, zs, t, keep, nu=NU):
    x, z = (a.ravel() for a in np.meshgrid(xs, zs))
    ids = np.arange(len(x)).reshape(len(zs), -1)
    cells = np.stack(
        [v.ravel() for v in (ids[:-1, :-1], ids[:-1, 1:], ids[1:, 1:], ids[1:, :-1])], axis=1
    )
    cells = cells[keep(x[cells].mean(1), z[cells].mean(1))]
    idx = (3 * cells[:, :, None] + np.arange(3)).reshape(-1, 12)
    matrices = [
        element(round(x[b] - x[a], 8), round(z[c] - z[a], 8), t, nu) for a, b, c, _ in cells
    ]
    ke, stress, load = map(np.stack, zip(*matrices, strict=True))
    n = len(x) * 3
    k = coo_matrix(
        (ke.ravel(), (idx.repeat(12, axis=1).ravel(), np.tile(idx, (1, 12)).ravel())), shape=(n, n)
    ).tocsc()
    return x, z, idx, k, stress, load


def solve(k, free, f):
    u = np.zeros_like(f)
    u[free] = splu(k[free, :][:, free].tocsc()).solve(f[free])
    return u


def plate(d, h, braced):
    p, w, pivot = d["plate"], d["window"], d["pivot"]
    t = p["y1"] - p["y0"]
    r, zc = pivot["r"], pivot["z"]
    left = d["rear"]["x1"]
    right = w["x0"] if braced else d["front"]["x0"]
    xs = grid(sorted({left, -r, 0, r, w["x0"], right}), h)
    zs = grid([p["z0"], w["z0"], zc - r, zc, zc + r, w["z1"], p["z1"]], h)

    def keep(x, z):
        return (x < w["x0"]) | (z < w["z0"]) | (z > w["z1"])

    x, z, idx, k, stress, load = assemble(xs, zs, t, keep)
    corners = idx[:, ::3] // 3
    xc = x[corners].mean(1)
    offset = z[corners].mean(1) - zc
    patch = (abs(xc) < r) & (abs(offset) < r)
    # Constant pressure + linear gradient. Unit force and unit moment about the patch.
    load[:, :, 1] += offset[:, None] * load[:, :, 0]
    load /= [(2 * r) ** 2, (2 * r) ** 4 / 12]
    f = np.zeros((3 * len(x), 2))
    np.add.at(f, idx[patch], load[patch])
    free = np.repeat((x != left) & (x != right), 3) & (k.diagonal() != 0)
    u = solve(k, free, f)
    # Virtual rigid displacement and rotation integrate forces and couples at supports.
    modes = np.zeros_like(f)
    modes[::3, 0] = modes[2::3, 1] = 1
    modes[::3, 1] = z - zc
    reactions = k @ u - f
    reactions[free] = 0
    err = max(abs(modes.T @ f - np.eye(2)).max(), abs(modes.T @ reactions + np.eye(2)).max())
    if not err < 1e-5:
        raise ArithmeticError(f"Patch load or reaction imbalance {err}")
    return dict(cells=corners, x=x, z=z, u=u[::3], stress=stress @ u[idx], error=err)


def evaluate(mesh, t0, t, force, moment):
    case = [force, moment]
    disp = mesh["u"] @ case * (t0 / t) ** 3
    sx, sz, tau = (mesh["stress"] @ case * (t0 / t) ** 2).T
    vm = np.sqrt(sx * sx + sz * sz - sx * sz + 3 * tau * tau)
    return disp, vm


def verify():
    # Cantilever under pure edge moment with Poisson ratio zero.
    length, width, t, moment = 120, 40, 3, 500
    x, z, idx, k, stress, _ = assemble(
        np.linspace(0, length, 13), np.linspace(0, width, 6), t, lambda x, z: x >= 0, nu=0
    )
    f = np.zeros(len(x) * 3)
    end = np.flatnonzero(x == length)
    f[end * 3 + 1] = moment / (len(end) - 1)
    f[end[[0, -1]] * 3 + 1] *= 0.5
    u = solve(k, np.repeat(x > 0, 3), f)
    exact = moment * length**2 / (2 * E * width * t**3 / 12)
    np.testing.assert_allclose(u[end * 3], exact, rtol=1e-8)
    np.testing.assert_allclose(
        (stress @ u[idx][..., None])[:, 0, 0], 6 * moment / (width * t * t), rtol=1e-8
    )
    rigid = np.column_stack((1 + 2 * x - 3 * z, np.full_like(x, 2), np.full_like(z, -3))).ravel()
    np.testing.assert_allclose(k @ rigid, 0, atol=1e-7)
    return dict(theory_mm=exact, computed_mm=u[end[0] * 3])

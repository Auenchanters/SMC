"""Map reconstruction from probe readings. Mappers never see the ground truth."""

import logging
import math
import warnings
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Protocol

import numpy as np
import numpy.typing as npt
from pykrige.ok import OrdinaryKriging
from scipy.linalg import cho_solve
from scipy.ndimage import map_coordinates
from scipy.optimize import minimize
from scipy.spatial.distance import cdist

from agrisim.config import CensoredConfig, FieldConfig, MappingConfig
from agrisim.sensor import ProbeReading

FloatArray = npt.NDArray[np.float64]
log = logging.getLogger(__name__)


@dataclass(frozen=True)
class GridSpec:
    nx: int
    ny: int
    resolution: float
    origin: tuple[float, float] = (0.0, 0.0)

    @classmethod
    def for_field(cls, field: FieldConfig, resolution: float) -> "GridSpec":
        return cls(
            round(field.length_x / resolution), round(field.width_y / resolution), resolution
        )

    @property
    def x_centres(self) -> FloatArray:
        return self.origin[0] + (np.arange(self.nx, dtype=np.float64) + 0.5) * self.resolution

    @property
    def y_centres(self) -> FloatArray:
        return self.origin[1] + (np.arange(self.ny, dtype=np.float64) + 0.5) * self.resolution


class Mapper(Protocol):
    def update(self, reading: ProbeReading) -> None: ...

    def estimate(self, grid: GridSpec) -> tuple[FloatArray, FloatArray]:
        """(mean, variance), each of shape (grid.ny, grid.nx)."""
        ...


class _Readings:
    """Keeps the valid readings; failed probes are ignored unless censoring is enabled."""

    def __init__(self, censored: CensoredConfig | None = None) -> None:
        self._xyz: list[tuple[float, float, float]] = []  # valid readings
        self._failed: list[tuple[float, float]] = []  # failed insertions, kept when censoring
        self._censored = censored
        self._version = 0
        self._xyz_cache: tuple[int, FloatArray] | None = None

    def update(self, reading: ProbeReading) -> None:
        if reading.valid and reading.value is not None:
            self._xyz.append((reading.x, reading.y, reading.value))
            self._version += 1
        elif self._censored is not None:
            self._failed.append((reading.x, reading.y))
            self._version += 1

    def _censored_value(self, c: CensoredConfig) -> float:
        """E[theta | theta < threshold] for a normal prior fitted to the valid readings.

        A failed insertion is evidence of dry, hard soil, so the reading is placed at the
        truncated-normal mean below the threshold (research.md WP4). With too few readings to
        fit a prior, the threshold less one sigma is used instead. Every failed insertion gets
        the same value, from the valid readings only: the order of the readings does not matter,
        and one censored value never shifts the next.
        """
        z = np.array([value for _, _, value in self._xyz], dtype=np.float64)
        if len(z) < max(2, c.min_readings):
            return float(c.threshold - c.sigma_floor)
        mu = float(z.mean())
        raw_sd = float(z.std(ddof=1))
        sd = raw_sd if math.isfinite(raw_sd) and raw_sd > c.sigma_floor else c.sigma_floor
        alpha = (c.threshold - mu) / sd
        pdf = math.exp(-0.5 * alpha * alpha) / math.sqrt(2.0 * math.pi)
        cdf = 0.5 * (1.0 + math.erf(alpha / math.sqrt(2.0)))
        if cdf < 1e-9:  # "drier than the threshold" is all but impossible a priori
            return float(min(mu, math.nextafter(c.threshold, 0.0)))
        # Strictly below the threshold: the reading says "drier than this", never equal to it.
        return float(min(mu - sd * pdf / cdf, math.nextafter(c.threshold, 0.0)))

    @property
    def xyz(self) -> FloatArray:
        """(n, 3) x, y, value: the valid readings, then any censored ones."""
        if self._xyz_cache is not None and self._xyz_cache[0] == self._version:
            return self._xyz_cache[1]
        rows = list(self._xyz)
        if self._censored is not None and self._failed:
            value = self._censored_value(self._censored)
            rows += [(x, y, value) for x, y in self._failed]
        arr = np.array(rows, dtype=np.float64).reshape(-1, 3)
        self._xyz_cache = (self._version, arr)
        return arr


def _global_mean(z: FloatArray, grid: GridSpec) -> tuple[FloatArray, FloatArray]:
    mean = float(z.mean()) if len(z) else np.nan
    var = float(z.var(ddof=1)) if len(z) > 1 else np.nan
    shape = (grid.ny, grid.nx)
    return np.full(shape, mean), np.full(shape, var)


class GlobalMeanMapper(_Readings):
    """Baseline: sample mean everywhere; variance = sample variance (NaN with < 2 readings)."""

    def estimate(self, grid: GridSpec) -> tuple[FloatArray, FloatArray]:
        return _global_mean(self.xyz[:, 2], grid)


class IDWMapper(_Readings):
    """Baseline: inverse-distance weighting (power 2, all readings).

    IDW has no uncertainty model, so the variance is NaN everywhere by design.
    """

    def __init__(self, power: float = 2.0) -> None:
        super().__init__()
        self.power = power

    def estimate(self, grid: GridSpec) -> tuple[FloatArray, FloatArray]:
        xyz = self.xyz
        shape = (grid.ny, grid.nx)
        if len(xyz) == 0:
            return np.full(shape, np.nan), np.full(shape, np.nan)
        gx, gy = np.meshgrid(grid.x_centres, grid.y_centres)
        pts = np.column_stack([gx.ravel(), gy.ravel()])
        d = cdist(pts, xyz[:, :2])
        w = 1.0 / np.maximum(d, 1e-9) ** self.power
        mean = ((w @ xyz[:, 2]) / w.sum(axis=1)).reshape(shape)
        return mean, np.full(shape, np.nan)


class KrigingMapper(_Readings):
    """Ordinary kriging (PyKrige) with an automatically fitted variogram.

    Falls back to the global mean (and its variance) with fewer than `min_readings` valid
    readings, or if PyKrige fails on a degenerate sample; it never crashes a run.
    """

    def __init__(self, cfg: MappingConfig) -> None:
        super().__init__(cfg.censored)
        self.cfg = cfg
        self._fit_cache: tuple[int, OrdinaryKriging | None] | None = None

    def _fit(self) -> OrdinaryKriging | None:
        """The fitted kriging model, or None when the fallback applies."""
        if self._fit_cache is not None and self._fit_cache[0] == self._version:
            return self._fit_cache[1]
        xyz = self.xyz
        if len(xyz) < self.cfg.min_readings or np.ptp(xyz[:, 2]) == 0:
            self._fit_cache = (self._version, None)
            return None
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                ok: OrdinaryKriging | None = OrdinaryKriging(
                    xyz[:, 0],
                    xyz[:, 1],
                    xyz[:, 2],
                    variogram_model=self.cfg.variogram_model,
                    pseudo_inv=True,
                )
        except (ValueError, np.linalg.LinAlgError) as exc:
            log.warning("kriging failed (%s); using global mean", exc)
            ok = None
        self._fit_cache = (self._version, ok)
        return ok

    def covariance(self) -> Callable[[FloatArray], FloatArray] | None:
        """C(h) = sill - gamma(h) of the fitted variogram (C(0) = sill, nugget included), or None
        before kriging is usable or for a variogram with no sill (linear, power)."""
        ok = self._fit()
        if ok is None or self.cfg.variogram_model in ("linear", "power"):
            return None
        params = np.asarray(ok.variogram_model_parameters, dtype=np.float64)
        sill = float(params[0] + params[-1])  # partial sill + nugget
        fn = ok.variogram_function

        def cov(h: FloatArray) -> FloatArray:
            return np.where(h > 0, sill - fn(params, h), sill)

        return cov

    def _krige(
        self, style: str, x: FloatArray, y: FloatArray
    ) -> tuple[FloatArray, FloatArray] | None:
        """Kriging mean and variance, or None when the fallback applies."""
        ok = self._fit()
        if ok is None:
            return None
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                z, ss = ok.execute(style, x, y)
        except (ValueError, np.linalg.LinAlgError) as exc:
            log.warning("kriging failed (%s); using global mean", exc)
            return None
        mean = np.asarray(z, dtype=np.float64)
        var = np.maximum(np.asarray(ss, dtype=np.float64), 0.0)
        if not (np.isfinite(mean).all() and np.isfinite(var).all()):
            log.warning("kriging returned non-finite values; using global mean")
            return None
        return mean, var

    def estimate(self, grid: GridSpec) -> tuple[FloatArray, FloatArray]:
        out = self._krige("grid", grid.x_centres, grid.y_centres)
        return out if out is not None else _global_mean(self.xyz[:, 2], grid)

    def predict_points(self, x: FloatArray, y: FloatArray) -> tuple[FloatArray, FloatArray] | None:
        """Kriging mean and variance at points, or None if kriging is not usable yet."""
        return self._krige("points", x, y)


@dataclass(frozen=True)
class CovariateStack:
    """Observable layers in local metres, cell-centred, row zero at south."""

    layers: Mapping[str, FloatArray]
    resolution: float
    origin: tuple[float, float] = (0.0, 0.0)

    def __post_init__(self) -> None:
        if (
            not self.layers
            or not math.isfinite(self.resolution)
            or self.resolution <= 0
            or len(self.origin) != 2
            or not np.isfinite(self.origin).all()
        ):
            raise ValueError("invalid covariate raster metadata")
        arrays = {}
        for name, layer in self.layers.items():
            if any(token in name.lower() for token in ("truth", "vwc", "moisture", "initial_grid")):
                raise ValueError("hidden moisture cannot be a covariate")
            a = np.array(layer, dtype=float, copy=True)
            if a.ndim != 2 or min(a.shape) < 2 or not np.isfinite(a).all():
                raise ValueError(f"invalid covariate {name}")
            a.flags.writeable = False
            arrays[name] = a
        if len({a.shape for a in arrays.values()}) != 1:
            raise ValueError("covariates must be aligned")
        object.__setattr__(self, "layers", MappingProxyType(arrays))

    @classmethod
    def from_npz(cls, path: Path) -> "CovariateStack":
        with np.load(path, allow_pickle=False) as z:
            layers = {k: z[k] for k in z.files if k not in ("resolution", "origin")}
            return cls(layers, float(z["resolution"].item()), tuple(z["origin"]))

    def sample(self, x: npt.ArrayLike, y: npt.ArrayLike) -> FloatArray:
        xx, yy = np.broadcast_arrays(x, y)
        xy = np.vstack(
            [
                (yy.ravel() - self.origin[1]) / self.resolution - 0.5,
                (xx.ravel() - self.origin[0]) / self.resolution - 0.5,
            ]
        )
        return np.column_stack(
            [map_coordinates(v, xy, order=1, mode="nearest") for v in self.layers.values()]
        ).reshape((*xx.shape, len(self.layers)))


class KEDMapper(KrigingMapper):
    """Ridge trend with profiled spatial residuals. Constant predictors are unidentifiable."""

    def __init__(
        self,
        cfg: MappingConfig,
        covariates: CovariateStack | None = None,
        field: FieldConfig | None = None,
    ) -> None:
        super().__init__(cfg)
        self.stack = covariates
        self.field = field
        self._parameters: tuple[int, FloatArray, float, float] | None = None

    def _features(self, x: FloatArray, y: FloatArray) -> FloatArray:
        cols = [np.ones_like(x)]
        if self.stack:
            cols.extend(self.stack.sample(x, y).T)
        f = self.field
        if f and not f.geometry_path:
            n = math.floor(f.width_y / f.row_spacing + 1e-9) - 1
            start = (f.width_y - (n - 1) * f.row_spacing) / 2
            d = np.abs(y[:, None] - (start + f.row_spacing * np.arange(n))).min(axis=1)
            planted = (x >= f.headland) & (x <= f.length_x - f.headland)
            cols.append(planted * np.cos(np.pi * np.minimum(d / f.row_spacing, 0.5)) ** 2)
        return np.column_stack(cols)

    def _predict(self, points: FloatArray) -> tuple[FloatArray, FloatArray] | None:
        xy = self.xyz[:, :2]
        z = self.xyz[:, 2]
        n = len(z)
        if n < self.cfg.min_readings or np.ptp(z) < 1e-12:
            return None
        raw = self._features(xy[:, 0], xy[:, 1])
        keep = np.std(raw, axis=0) > 1e-7
        if n < int(keep.sum()) + 4:
            return None
        centre = raw[:, keep].mean(axis=0)
        scale = raw[:, keep].std(axis=0)

        def design(a: FloatArray) -> FloatArray:
            return np.column_stack((np.ones(len(a)), (a[:, keep] - centre) / scale))

        f = design(raw)
        target = design(self._features(points[:, 0], points[:, 1]))
        ridge = self.cfg.ked_ridge * np.diag([0.0, *([1.0] * (f.shape[1] - 1))])
        eye = np.eye(n)
        extent = max(float(np.ptp(xy, axis=0).max()), 1e-4)

        def fit(
            params: FloatArray,
        ) -> tuple[float, FloatArray, FloatArray, FloatArray, FloatArray, float]:
            length = np.exp(params[:-1])
            c = np.exp(-cdist(xy / length, xy / length)) + math.exp(params[-1]) * eye
            chol = np.linalg.cholesky(c)
            ci_f = np.asarray(cho_solve((chol, True), f))
            normal = f.T @ ci_f + ridge
            beta = np.linalg.solve(normal, ci_f.T @ z)
            residual = z - f @ beta
            alpha = np.asarray(cho_solve((chol, True), residual))
            df = max(1, n - f.shape[1])
            s2 = max(float(residual @ alpha + beta @ ridge @ beta) / df, 1e-12)
            log_det = 2 * np.log(chol.diagonal()).sum()
            loss = df * math.log(s2) + log_det + np.linalg.slogdet(normal)[1]
            return float(loss), chol, beta, alpha, normal, s2

        dims = 2 if self.cfg.anisotropic else 1
        bounds = [(math.log(extent / 100), math.log(extent * 2))] * dims + [(-9.0, 2.0)]
        init = np.log([extent / 4] * dims + [0.1])

        def objective(p: np.ndarray[tuple[int], np.dtype[np.float64]]) -> float:
            return fit(p)[0]

        opt = minimize(objective, init, bounds=bounds, method="L-BFGS-B")
        params = opt.x if opt.success else init
        _, chol, beta, alpha, normal, s2 = fit(params)
        length = np.exp(params[:-1])
        nugget = math.exp(params[-1])
        self._parameters = (self._version, length, nugget, s2)
        k = np.exp(-cdist(points / length, xy / length))
        weights = cho_solve((chol, True), k.T).T
        delta = target - weights @ f
        trend_var = (delta * np.linalg.solve(normal, delta.T).T).sum(axis=1)
        var = s2 * (1 + nugget - (weights * k).sum(axis=1) + trend_var)
        return np.clip(target @ beta + k @ alpha, 0.0, 1.0), np.maximum(var, 0.0)

    def covariance(self) -> Callable[[FloatArray], FloatArray] | None:
        if self._parameters is None or self._parameters[0] != self._version:
            self.predict_points(np.zeros(1), np.zeros(1))
        if self._parameters is None or self._parameters[0] != self._version:
            return super().covariance()
        _, length, nugget, s2 = self._parameters

        def cov(h: FloatArray) -> FloatArray:
            return np.asarray(s2 * (np.exp(-h / length[0]) + nugget * (h == 0)))

        return cov

    def predict_points(self, x: FloatArray, y: FloatArray) -> tuple[FloatArray, FloatArray] | None:
        try:
            pair = self._predict(np.column_stack([x.ravel(), y.ravel()]))
            if pair is not None:
                return pair[0].reshape(x.shape), pair[1].reshape(y.shape)
        except np.linalg.LinAlgError:
            log.warning("degenerate trend fit, falling back to ordinary kriging")
        return super().predict_points(x, y)

    def estimate(self, grid: GridSpec) -> tuple[FloatArray, FloatArray]:
        x, y = np.meshgrid(grid.x_centres, grid.y_centres)
        result = self.predict_points(x.ravel(), y.ravel())
        if result is None:
            return _global_mean(self.xyz[:, 2], grid)
        return result[0].reshape(x.shape), result[1].reshape(x.shape)


def make_mapper(cfg: MappingConfig, field: FieldConfig | None = None) -> Mapper:
    if cfg.method == "ked":
        stack = CovariateStack.from_npz(Path(cfg.covariates_path)) if cfg.covariates_path else None
        return KEDMapper(cfg, stack, field)
    if cfg.method == "ordinary_kriging":
        return KrigingMapper(cfg)
    if cfg.method == "idw":
        return IDWMapper()
    return GlobalMeanMapper()

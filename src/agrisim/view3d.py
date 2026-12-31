"""3D replay of one survey in the browser (three.js page in viewer3d/).

`write_scene` turns a finished run into scene.json: the field, the plants, the rover's path, every
probe reading, and the map after each reading. `serve` hosts the viewer page and that file on
127.0.0.1 and opens the browser. The page only replays what the simulator produced.
"""

import gzip
import json
import math
import os
import socket
import sys
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt

from agrisim.io import metrics_dict
from agrisim.metrics import truth_on_grid
from agrisim.sim import map_now, same_weather_step
from agrisim.weather import rain_mm

if TYPE_CHECKING:
    from agrisim.config import SimConfig
    from agrisim.sim import RunResult

VIEWER = Path(__file__).resolve().parent / "viewer3d"
SCENE = "scene.json"
PATH_EVERY = 4  # keep every 4th drive step (0.2 s at dt = 0.05 s), plus every stop and start


def _milli(values: npt.ArrayLike) -> list[Any]:
    """Grid values as integer thousandths (VWC 0.213 -> 213); NaN -> None. Keeps the JSON small."""
    v = np.asarray(values, dtype=np.float64).ravel()
    finite = np.isfinite(v)
    rounded = np.rint(np.where(finite, v, 0.0) * 1000.0).astype(np.int64)
    out: list[Any] = rounded.tolist()
    if not bool(finite.any()):
        return [None] * len(v)
    if not bool(finite.all()):
        for idx in np.flatnonzero(~finite):
            out[int(idx)] = None
    return out


def _path_samples(times: npt.NDArray[np.float64], dt: float) -> npt.NDArray[np.intp]:
    """Indices to keep: every PATH_EVERY-th step, both ends, and both sides of every pause."""
    n = len(times)
    if n == 0:
        return np.arange(0, dtype=np.intp)
    keep = np.zeros(n, dtype=bool)
    keep[::PATH_EVERY] = True
    keep[[0, -1]] = True
    if n > 1:
        gap = np.diff(times) > 1.5 * dt  # the rover stood still here (probing)
        keep[:-1] |= gap
        keep[1:] |= gap
    return np.flatnonzero(keep)


def _weather_timeline(
    cfg: "SimConfig", result: "RunResult"
) -> tuple[list[float], list[list[Any]]] | None:
    """Evenly sampled moisture grids across the mission for smooth 3D wetting/drying playback."""
    w = cfg.weather
    if w is None or len(result.times) == 0:
        return None
    t_end = float(result.times[-1])
    if t_end <= 1e-6:
        sample_t = [0.0]
    else:
        step = max(float(w.step_s), 1.0)
        n_steps = max(1, int(np.ceil(t_end / step)))
        if n_steps < 64:
            sample_t = [min(i * step, t_end) for i in range(n_steps + 1)]
            if sample_t[-1] < t_end - 1e-6:
                sample_t.append(t_end)
        else:
            sample_t = [float(x) for x in np.linspace(0.0, t_end, 64)]
    frames = [_milli(truth_on_grid(result.truth_at(t), result.grid)) for t in sample_t]
    return [round(t, 2) for t in sample_t], frames


def scene_dict(result: "RunResult") -> dict[str, Any]:
    """Everything the 3D page needs, from one finished run."""
    cfg, lay = result.cfg, result.layout
    idx = _path_samples(result.times, cfg.dt)
    p = result.poses[idx]

    # The map as it stood after each reading, rebuilt from the readings in order. With weather,
    # the truth changes too: truth_k[k] is the real moisture when reading k was taken.
    readings = result.readings
    est: list[list[Any]] = []
    sd: list[list[Any]] = []
    rmse: list[float | None] = []
    truth_k: list[list[Any]] = []
    for k in range(len(readings) + 1):
        t = readings[k - 1].t if k else 0.0
        # An ignored failure in the same time step leaves both grids and the error unchanged.
        if (
            k
            and not readings[k - 1].valid
            and cfg.mapping.censored is None
            and same_weather_step(cfg, t, readings[k - 2].t if k > 1 else 0.0)
        ):
            est.append(est[-1])
            sd.append(sd[-1])
            rmse.append(rmse[-1])
            if cfg.weather:
                truth_k.append(truth_k[-1])
            continue
        if k == len(readings) and same_weather_step(cfg, t, result.times[-1]):
            mean, var = result.mean, result.var
        else:
            mean, var = map_now(cfg, result.grid, readings[:k], t)
        tg = truth_on_grid(result.truth_at(t), result.grid) if cfg.weather else result.truth_grid
        est.append(_milli(mean))
        sd.append(_milli(np.sqrt(var)))
        e = float(np.sqrt(((mean - tg) ** 2).mean()))
        rmse.append(round(e, 5) if np.isfinite(e) else None)
        if cfg.weather:
            truth_k.append(_milli(tg))
    # A reading taken beside an earlier one is a recheck; say why the rover went back.
    again: list[str | None] = []
    near = cfg.survey.candidate_spacing / 2
    for k, r in enumerate(readings):
        before = [q for q in readings[:k] if math.hypot(q.x - r.x, q.y - r.y) < near]
        if not before:
            again.append(None)
            continue
        wet = cfg.weather is not None and rain_mm(cfg.weather, before[-1].t, r.t) > 0.5
        again.append("rain" if wet else "check")

    weather_tl = _weather_timeline(cfg, result)
    return {
        "version": 2,
        "seed": result.seed,
        "policy": result.policy,
        "field": cfg.field.model_dump(exclude={"geometry_path"}),
        **(
            {
                "boundary_poly": list(lay.boundary.exterior.coords),
                "obstacles": [
                    {"kind": o.kind, "polygon": list(o.polygon.exterior.coords)}
                    for o in lay.obstacles
                ],
                "lanes_xy": [list(line.coords) for line in lay.lanes],
            }
            if lay.imported
            else {}
        ),
        "rover": cfg.rover.model_dump(),
        "probe_time_s": cfg.probe.insertion_time_s,
        "dry_threshold": cfg.mapping.dry_threshold,
        "vwc_range": list(cfg.soil.vwc_clip),
        "std_vwc": cfg.soil.std_vwc,
        "stems": np.round(lay.stems, 3).tolist(),
        "canopy": np.round(lay.canopy_radius, 3).tolist(),
        "rows_y": np.round(lay.row_y, 3).tolist(),
        "lanes_y": np.round(lay.lane_y, 3).tolist(),
        "path": {
            "t": np.round(result.times[idx], 2).tolist(),
            "x": np.round(p[:, 0], 3).tolist(),
            "y": np.round(p[:, 1], 3).tolist(),
            "th": np.round(p[:, 2], 4).tolist(),
        },
        "probes": [
            {
                "t": round(r.t, 2),
                "x": round(r.x, 3),
                "y": round(r.y, 3),
                "v": None if r.value is None else round(r.value, 5),
                "again": a,
            }
            for r, a in zip(readings, again, strict=True)
        ],
        "grid": {"nx": result.grid.nx, "ny": result.grid.ny, "res": result.grid.resolution},
        "truth": _milli(result.truth_grid),  # at the end of the mission
        "truth_k": truth_k if cfg.weather else None,
        "weather_t": weather_tl[0] if weather_tl else None,
        "weather_vwc": weather_tl[1] if weather_tl else None,
        "rain": [e.model_dump() for e in cfg.weather.rain] if cfg.weather else [],
        "evap_mm_per_h": cfg.weather.evapotranspiration_mm_per_h if cfg.weather else None,
        "physics": _physics(cfg, result, [0.0, *(r.t for r in readings)]),
        "estimate": est,  # estimate[k] = map after k readings
        "sd": sd,  # kriging standard deviation after k readings (None where undefined)
        "rmse": rmse,
        "metrics": metrics_dict(result),
        "contacts": [
            {"t": round(float(result.times[c.step]), 2), "x": round(c.x, 3), "y": round(c.y, 3)}
            for c in result.contacts
        ],
    }


def _physics(cfg: "SimConfig", result: "RunResult", times: list[float]) -> dict[str, Any] | None:
    """The physical soil model's numbers for the page: the soil, the drip runs, and the field's
    real state at each reading (mean moisture, share too dry, drying rate)."""
    w = cfg.weather
    if w is None or w.physical is None:
        return None
    p = w.physical
    wp, fc = p.limits()
    ts, ks, _, _ = p.hydraulics()
    mean, dry = [], []
    for t in times:
        g = truth_on_grid(result.truth_at(t), result.grid)
        mean.append(round(float(g.mean()), 4))
        dry.append(round(float((g < cfg.mapping.dry_threshold).mean()), 4))
    return {
        "texture": p.texture.replace("_", " "),
        "porosity": round(ts, 3),
        "field_capacity": round(fc, 3),
        "wilting_point": round(wp, 3),
        "ks_mm_per_h": round(ks, 2),
        "start_hour": p.start_hour,
        "et0_mm_per_day": p.et0_mm_per_day,
        "kc": p.crop_coefficient,
        "diurnal": p.diurnal,
        "irrigation": [e.model_dump() for e in p.irrigation],
        "mean_k": mean,
        "dry_k": dry,
    }


def write_scene(result: "RunResult", out_dir: Path) -> Path:
    return write_scene_data(scene_dict(result), out_dir)


def write_scene_data(
    data: dict[str, Any], out_dir: Path, *, capture: dict[str, bytes] | None = None
) -> Path:
    """Persist a prepared scene atomically, without rebuilding its replay frames."""
    path = out_dir / SCENE
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False)
    tmp = path.with_suffix(".json.tmp")
    raw = payload.encode("utf-8")
    tmp.write_bytes(raw)
    os.replace(tmp, path)
    if capture is not None:
        capture[SCENE] = raw
    return path


_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "[::1]"})
_LOCAL_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; "
    "base-uri 'self'; frame-ancestors 'self'"
)


class _Handler(SimpleHTTPRequestHandler):
    """Serves the viewer files; /run/<file> comes from the run folder instead."""

    timeout = 30

    def __init__(self, *args: Any, run_dir: Path, **kwargs: Any) -> None:
        self.run_dir = run_dir.resolve()
        self._viewer_root = VIEWER.resolve()
        self._req_path = ""
        # Explicit types: some Windows registries map .js to text/plain, which browsers refuse
        # to run as a module.
        self.extensions_map = {
            ".html": "text/html",
            ".js": "text/javascript",
            ".mjs": "text/javascript",
            ".json": "application/json",
            ".css": "text/css",
            ".txt": "text/plain",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".svg": "image/svg+xml",
            ".hdr": "application/octet-stream",
        }
        super().__init__(*args, directory=str(VIEWER), **kwargs)

    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        if not host:
            return True
        name = host.split("]", 1)[0] + "]" if host.startswith("[") else host.split(":", 1)[0]
        return name in _LOCAL_HOSTS

    def do_GET(self) -> None:
        if not self._host_ok():
            self.send_error(403, "Forbidden Host header")
            return
        self._req_path = self.path.split("#", 1)[0].split("?", 1)[0]
        if self._req_path == "/run/" + SCENE and "gzip" in self.headers.get("Accept-Encoding", ""):
            scene_path = (self.run_dir / SCENE).resolve()
            if scene_path.is_relative_to(self.run_dir) and scene_path.is_file():
                raw = scene_path.read_bytes()
                gz = gzip.compress(raw, compresslevel=5)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Vary", "Accept-Encoding")
                self.send_header("Content-Length", str(len(gz)))
                self.end_headers()
                self.wfile.write(gz)
                return
        super().do_GET()

    def list_directory(self, path: str | os.PathLike[str]) -> Any:
        self.send_error(403, "Directory listing disabled")
        return None

    def end_headers(self) -> None:
        # /run/scene.json is the same URL for every run: never cache it across runs.
        if self._req_path == "/run/" + SCENE or self._req_path in ("/", "/index.html"):
            self.send_header("Cache-Control", "no-cache")
        else:
            self.send_header("Cache-Control", "public, max-age=3600")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", _LOCAL_CSP)
        super().end_headers()

    def translate_path(self, path: str) -> str:
        clean = path.split("#", 1)[0].split("?", 1)[0]
        if clean == "/run/" + SCENE:
            target = (self.run_dir / SCENE).resolve()
            if target.is_relative_to(self.run_dir):
                return str(target)
            return str(self.run_dir / "__forbidden__")
        resolved = Path(super().translate_path(clean)).resolve()
        if resolved == self._viewer_root or resolved.is_relative_to(self._viewer_root):
            return str(resolved)
        return str(self._viewer_root / "__forbidden__")

    def log_message(self, format: str, *args: Any) -> None:
        pass


class _Server(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets a second server bind a port that is already in use (and the
    # two then share requests). Claim the port exclusively there instead.
    allow_reuse_address = sys.platform != "win32"

    def server_bind(self) -> None:
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def make_server(run_dir: Path, port: int = 0) -> ThreadingHTTPServer:
    """A server on 127.0.0.1 (port 0 = any free port); call serve_forever() to run it."""
    return _Server(("127.0.0.1", port), partial(_Handler, run_dir=run_dir))


def serve(run_dir: Path, open_browser: bool = True, port: int = 0) -> None:
    """Host the 3D viewer for one run folder until Ctrl+C."""
    server = make_server(run_dir, port)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"3D viewer: {url}  (press Ctrl+C to stop)", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

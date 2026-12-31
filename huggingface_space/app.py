"""SMC app: the Simulator and Console pages (web/) and the JSON routes they call, on gr.Server.

Laptop, from the repository root (then open http://127.0.0.1:7860):

    uv run --with gradio==6.32.0 python huggingface_space/app.py

Runs are kept in the run store (`runs/` on the laptop, or the folder in SMC_RUNS): one folder per
run plus `runs.sqlite`. The verdict is decided in code (agrisim.verdict), never by a model.
"""

import csv
import gzip
import hmac
import json
import mimetypes
import os
import secrets
import sys
import threading
import time
import uuid
from collections import deque
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE if (HERE / "configs").is_dir() else HERE.parent  # Space layout, else the repository
sys.path.insert(0, str(HERE))  # on the Space the deploy script puts agrisim/ next to this file

from fastapi import Header, HTTPException, Request  # noqa: E402
from fastapi.middleware.gzip import GZipMiddleware  # noqa: E402
from fastapi.responses import FileResponse, Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from gradio import Server  # noqa: E402
from pydantic import BaseModel, Field, ValidationError  # noqa: E402

from agrisim.config import load  # noqa: E402
from agrisim.io import new_dir, run_dir_name, save_run  # noqa: E402
from agrisim.policies import STRATEGIES  # noqa: E402
from agrisim.sim import run_survey  # noqa: E402
from agrisim.store import RunStore  # noqa: E402
from agrisim.survey_cache import SurveyCache, survey_key  # noqa: E402
from agrisim.verdict import Rules, RulesFile, load_rules, save_rules  # noqa: E402
from agrisim.view3d import VIEWER, scene_dict, write_scene_data  # noqa: E402

# Some Windows registries map .js to text/plain, which browsers refuse to run as a module.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")

WEB = HERE / "web"
CONFIGS = ROOT / "configs"
FIELDS = sorted(
    p.relative_to(CONFIGS).as_posix()
    for p in CONFIGS.rglob("*.yaml")
    if p.parent in (CONFIGS, CONFIGS / "scenarios") and p.name != "verdict_rules.yaml"
)
STORE = RunStore(Path(os.environ.get("SMC_RUNS", ROOT / "runs")))
SAVED_RULES = STORE.root / "verdict_rules.yaml"
ADMIN_PASSWORD = os.environ.get("SMC_ADMIN_PASSWORD", "")
ON_SPACE = "SPACE_ID" in os.environ

MAX_QUEUED_JOBS = 4
MAX_RETAINED_JOBS = 200
JOB_TTL_S = 3600.0
RUN_RATE_LIMIT = (10, 60.0)  # max 10 POST /api/runs per 60 s per client IP
AUTH_FAIL_LIMIT = (5, 300.0)  # max 5 bad admin password attempts per 5 min per client IP
CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "connect-src 'self'; "
    "font-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'self' https://huggingface.co https://*.hf.space"
)

JOBS: dict[str, dict[str, Any]] = {}
JOBS_LOCK = threading.Lock()
ONE_AT_A_TIME = threading.Lock()  # a survey takes most of a CPU and a few hundred MB
RULES_LOCK = threading.Lock()
EXAMPLE_LOCK = threading.Lock()
_EXAMPLE_BYTES: bytes | None = None
_SURVEY_CACHE = SurveyCache()
_RMSE_CACHE: dict[tuple[str, int], list[float | None]] = {}
_RATE_LOCK = threading.Lock()
_RUN_HITS: dict[str, deque[float]] = {}
_AUTH_FAILS: dict[str, deque[float]] = {}


def rules() -> RulesFile:
    """The admin's saved rules, else the defaults in configs/."""
    return load_rules(SAVED_RULES if SAVED_RULES.is_file() else CONFIGS / "verdict_rules.yaml")


STORE.backfill(rules())


def _prune_jobs(now: float) -> None:
    """Evict expired finished jobs and cap retained job records (caller holds JOBS_LOCK)."""
    expired = [
        jid
        for jid, info in JOBS.items()
        if info["state"] in ("done", "error") and now - info["updated"] > JOB_TTL_S
    ]
    for jid in expired:
        JOBS.pop(jid, None)
    if len(JOBS) > MAX_RETAINED_JOBS:
        finished = sorted(
            (
                (info["updated"], jid)
                for jid, info in JOBS.items()
                if info["state"] in ("done", "error")
            ),
        )
        for _, jid in finished[: max(0, len(JOBS) - MAX_RETAINED_JOBS)]:
            JOBS.pop(jid, None)


def _check_rate(buckets: dict[str, deque[float]], key: str, limit: int, window_s: float) -> bool:
    """Sliding-window rate check; returns True if the request is allowed."""
    now = time.monotonic()
    with _RATE_LOCK:
        dq = buckets.setdefault(key, deque())
        while dq and now - dq[0] > window_s:
            dq.popleft()
        if len(dq) >= limit:
            return False
        dq.append(now)
        if len(buckets) > 2048:
            stale = [k for k, v in buckets.items() if not v or now - v[-1] > window_s]
            for k in stale:
                buckets.pop(k, None)
        return True


def _client_key(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "unknown")[:64]


def _check_origin(request: Request) -> None:
    """Reject cross-origin browser POSTs (CSRF defense-in-depth)."""
    origin = request.headers.get("origin")
    if not origin:
        return
    parsed = urlparse(origin)
    host = request.headers.get("host", "")
    if parsed.netloc and host and parsed.netloc.lower() != host.lower():
        raise HTTPException(403, "Cross-origin state-changing request denied.")


def _rmse_series(run_id: str, scene: Path) -> list[float | None]:
    """Read and cache only the rmse curve from scene.json, keyed by (run_id, mtime_ns)."""
    if not scene.is_file():
        return []
    mtime_ns = scene.stat().st_mtime_ns
    cache_key = (run_id, mtime_ns)
    cached = _RMSE_CACHE.get(cache_key)
    if cached is not None:
        return cached
    data = json.loads(scene.read_text(encoding="utf-8")).get("rmse", [])
    _remember_curve(cache_key, data)
    return data


def _remember_curve(cache_key: tuple[str, int], data: list[float | None]) -> None:
    if len(_RMSE_CACHE) >= 256:
        _RMSE_CACHE.clear()
    _RMSE_CACHE[cache_key] = data


def _safe_error_text(exc: Exception) -> str:
    """Return a diagnostic message without leaking local server filesystem paths."""
    msg = str(exc)
    root_s = str(ROOT)
    store_s = str(STORE.root)
    if root_s in msg or store_s in msg:
        return f"{type(exc).__name__}: survey execution failed."
    return f"{type(exc).__name__}: {msg[:200]}"


class SurveyRequest(BaseModel):
    field: str
    policy: str
    stops: int = Field(ge=10, le=100)
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)


class RulesRequest(BaseModel):
    rules: dict[str, Any]
    by: str = Field(min_length=1, max_length=80)
    note: str = Field(default="", max_length=500)


def _survey(job: str, req: SurveyRequest, seed: int) -> None:
    """Worker thread: run, save, write the 3D scene, store with the current rules."""
    try:
        with ONE_AT_A_TIME:
            with JOBS_LOCK:
                JOBS[job].update(state="running", updated=time.monotonic())
            cfg = load(CONFIGS / req.field)
            key = survey_key(cfg, req.policy, req.stops, seed)
            out_dir = new_dir(STORE.root / "app", run_dir_name(seed))
            curve = _SURVEY_CACHE.restore(key, out_dir)
            if curve is None:
                result = run_survey(cfg, seed, req.policy, budget=req.stops)
                captured: dict[str, bytes] | None = {} if key is not None else None
                save_run(result, out_dir, capture=captured)
                data = scene_dict(result)
                write_scene_data(data, out_dir, capture=captured)
                curve = data["rmse"]
                _SURVEY_CACHE.remember(key, out_dir, curve, captured)
            # Even an identical run receives a new ID and the current rules.
            with RULES_LOCK:
                cur_rules = rules()
            run_id = STORE.add(out_dir, cur_rules, field=req.field)
            _remember_curve((run_id, (out_dir / "scene.json").stat().st_mtime_ns), curve)
            with JOBS_LOCK:
                JOBS[job].update(state="done", run=run_id, updated=time.monotonic())
    except Exception as exc:  # the page must hear about any failure, not poll forever
        with JOBS_LOCK:
            JOBS[job].update(state="error", error=_safe_error_text(exc), updated=time.monotonic())


def _file(
    folder: Path, name: str, download: str | None = None, cache: str = "no-cache"
) -> FileResponse:
    path = folder / name
    if not path.is_file():
        raise HTTPException(404, f"This run has no {name}.")
    return FileResponse(path, filename=download, headers={"Cache-Control": cache})


def _row_and_folder(run_id: str) -> tuple[dict[str, Any], Path]:
    result = STORE.get_with_folder(run_id)
    if result is None:
        raise HTTPException(404, "No such run.")
    return result


app = Server(title="SMC soil survey", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=3)


@app.middleware("http")
async def _security_and_cache_headers(request: Request, call_next: Any) -> Response:
    response: Response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Content-Security-Policy", CSP)
    path = request.url.path
    if path.startswith(("/web/", "/viewer/")):
        response.headers.setdefault("Cache-Control", "public, max-age=3600")
    return response


app.mount("/web", StaticFiles(directory=WEB), name="web")
app.mount("/viewer", StaticFiles(directory=VIEWER, html=True), name="viewer")


@app.get("/", include_in_schema=False)
def simulator_page() -> FileResponse:
    return FileResponse(WEB / "simulator.html", headers={"Cache-Control": "no-cache"})


@app.get("/console", include_in_schema=False)
def console_page() -> FileResponse:
    return FileResponse(WEB / "console.html", headers={"Cache-Control": "no-cache"})


@app.post("/api/runs")
def start_run(req: SurveyRequest, request: Request) -> dict[str, str]:
    """Start one survey in the background; poll /api/jobs/<job> for its progress."""
    _check_origin(request)
    if req.field not in FIELDS or req.policy not in STRATEGIES:
        raise HTTPException(422, "Unknown field or strategy.")
    if not _check_rate(_RUN_HITS, _client_key(request), *RUN_RATE_LIMIT):
        raise HTTPException(429, "Too many survey requests. Please wait a minute.")
    seed = secrets.randbelow(100) if req.seed is None else req.seed  # 0-99: development seeds
    job = uuid.uuid4().hex
    now = time.monotonic()
    with JOBS_LOCK:
        _prune_jobs(now)
        active = sum(1 for info in JOBS.values() if info["state"] in ("queued", "running"))
        if active >= MAX_QUEUED_JOBS:
            raise HTTPException(429, "Survey queue is full. Please try again shortly.")
        JOBS[job] = {"state": "queued", "seed": seed, "updated": now}
    threading.Thread(target=_survey, args=(job, req, seed), daemon=True).start()
    return {"job": job}


@app.get("/api/jobs/{job}")
def job_progress(job: str) -> dict[str, Any]:
    """queued, running, done (with the run id) or error (with the reason)."""
    with JOBS_LOCK:
        info = JOBS.get(job)
        if info is None:
            raise HTTPException(404, "No such job.")
        return {k: v for k, v in info.items() if k != "updated"}


@app.get("/api/runs")
def list_runs(limit: int = 500) -> dict[str, Any]:
    """Every stored run, newest first, with the verdict it was given when it was stored."""
    cap = max(1, min(limit, 1000))
    return {"runs": STORE.runs(limit=cap), "fields": FIELDS, "busy": ONE_AT_A_TIME.locked()}


@app.get("/api/run")
def one_run(id: str) -> dict[str, Any]:
    """One run, its probe stops in order ([t_s, x_m, y_m, value or null]) and what files it has."""
    row, folder = _row_and_folder(id)
    stops: list[list[float | None]] = []
    probes = folder / "probes.csv"
    if probes.is_file():
        with probes.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.reader(fh))[1:]
        for line in rows:
            if len(line) < 5:
                continue
            try:
                t, x, y, value, valid = line[0], line[1], line[2], line[3], line[4]
                ok = valid == "True" and value != ""
                stops.append([float(t), float(x), float(y), float(value) if ok else None])
            except ValueError:
                continue
    debrief = next(
        (f for f in ("debrief.md", "executive_report.md") if (folder / f).is_file()), None
    )
    scene = folder / "scene.json"
    valve_path = folder / "valve_schedule.json"
    valve_summary: dict[str, Any] | None = None
    if valve_path.is_file():
        try:
            raw_v = json.loads(valve_path.read_text(encoding="utf-8"))
            if isinstance(raw_v, dict):
                valve_summary = {
                    "total_litres": raw_v.get("total_litres"),
                    "zones_to_irrigate": raw_v.get("zones_to_irrigate"),
                    "zone_count": len(raw_v.get("valves", [])),
                }
        except (OSError, ValueError):
            valve_summary = None
    return {
        **row,
        "stops": stops,
        "scene": scene.is_file(),
        "rmse": _rmse_series(id, scene),
        "maps": (folder / "maps.png").is_file(),
        "irrigation_plan": (folder / "irrigation_plan.csv").is_file(),
        "valve_schedule": valve_summary,
        "debrief": (folder / debrief).read_text(encoding="utf-8") if debrief else None,
    }


@app.get("/api/run/readings.csv")
def readings_csv(id: str) -> FileResponse:
    _, folder = _row_and_folder(id)
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in id)
    return _file(
        folder,
        "probes.csv",
        download=f"readings_{safe_name}.csv",
        cache="private, max-age=3600",
    )


@app.get("/api/run/irrigation_plan.csv")
def irrigation_plan_csv(id: str) -> FileResponse:
    _, folder = _row_and_folder(id)
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in id)
    return _file(
        folder,
        "irrigation_plan.csv",
        download=f"irrigation_plan_{safe_name}.csv",
        cache="private, max-age=3600",
    )


@app.get("/api/run/valve_schedule.json")
def valve_schedule_json(id: str) -> FileResponse:
    _, folder = _row_and_folder(id)
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in id)
    return _file(
        folder,
        "valve_schedule.json",
        download=f"valve_schedule_{safe_name}.json",
        cache="private, max-age=3600",
    )


@lru_cache(maxsize=2)
def _compressed_scene(raw: bytes) -> bytes:
    # Identical reruns have different IDs. Key by content so edits also invalidate.
    return gzip.compress(raw, compresslevel=6, mtime=0)


@app.get("/api/run/scene.json")
def scene_json(id: str, request: Request) -> Response:
    _, folder = _row_and_folder(id)
    cache = "private, max-age=3600"
    path = folder / "scene.json"
    encodings = request.headers.get("accept-encoding", "").lower().split(",")
    if (
        "range" not in request.headers
        and "gzip" in (e.strip() for e in encodings)
        and path.is_file()
        and path.stat().st_size <= 8 * 1024 * 1024
    ):
        return Response(
            _compressed_scene(path.read_bytes()),
            media_type="application/json",
            headers={"Cache-Control": cache, "Content-Encoding": "gzip", "Vary": "Accept-Encoding"},
        )
    response = _file(folder, "scene.json", cache=cache)
    response.headers["Vary"] = "Accept-Encoding"
    return response


def _example_json_bytes() -> bytes:
    """Build and cache the serialized demonstration scene JSON once."""
    global _EXAMPLE_BYTES
    if _EXAMPLE_BYTES is not None:
        return _EXAMPLE_BYTES
    with EXAMPLE_LOCK:
        if _EXAMPLE_BYTES is None:
            with ONE_AT_A_TIME:
                data = scene_dict(
                    run_survey(load(CONFIGS / "demo.yaml"), 7, "planned_survey", budget=20)
                )
                _EXAMPLE_BYTES = json.dumps(data, separators=(",", ":")).encode("utf-8")
        return _EXAMPLE_BYTES


@app.get("/api/example/scene.json")
def example_scene() -> Response:
    """Return the demonstration scene JSON without blocking behind user surveys once cached."""
    return Response(
        content=_example_json_bytes(),
        media_type="application/json",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.get("/api/run/maps.png")
def maps_png(id: str) -> FileResponse:
    _, folder = _row_and_folder(id)
    return _file(folder, "maps.png", cache="private, max-age=3600")


@app.get("/api/rules")
def get_rules() -> dict[str, Any]:
    """The verdict rules new runs are judged with, their version and change log."""
    with RULES_LOCK:
        current = rules()
    return {
        **current.model_dump(),
        "version": current.version,
        "locked": _locked(),
        "password": bool(ADMIN_PASSWORD),
    }


def _locked() -> bool:
    """Rule changes need the admin password on a public Space; the laptop is local only."""
    return ON_SPACE and not ADMIN_PASSWORD


def _password_ok(supplied: str) -> bool:
    return hmac.compare_digest(supplied.encode("utf-8"), ADMIN_PASSWORD.encode("utf-8"))


@app.post("/api/rules")
def set_rules(
    req: RulesRequest,
    request: Request,
    x_admin_password: str = Header(default=""),
) -> dict[str, Any]:
    """Save new verdict rules; they apply to runs started after this, never to stored runs."""
    _check_origin(request)
    if _locked():
        raise HTTPException(403, "Changing the rules needs the admin password.")
    if ADMIN_PASSWORD and not _password_ok(x_admin_password):
        if not _check_rate(_AUTH_FAILS, _client_key(request), *AUTH_FAIL_LIMIT):
            raise HTTPException(429, "Too many failed password attempts. Try again later.")
        raise HTTPException(403, "Changing the rules needs the admin password.")
    try:
        new = Rules(**req.rules)
    except ValidationError as exc:
        raise HTTPException(422, exc.errors(include_url=False)) from exc
    with RULES_LOCK:
        save_rules(SAVED_RULES, rules(), new, req.by, req.note)
    return get_rules()


demo = app  # the Hugging Face runtime looks for `demo`
if __name__ == "__main__":
    demo.launch(ssr_mode=False)

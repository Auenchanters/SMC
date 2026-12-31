"""NASA POWER hourly LST forcing and a local-profile hydrological spin-up."""

import json
import math
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
import yaml

from agrisim.config import SimConfig, load
from agrisim.weather import water_balance

PARAMETERS = ("PRECTOTCORR", "T2M", "RH2M", "WS2M", "ALLSKY_SFC_SW_DWN")


def fetch(lat: float, lon: float, end: date) -> dict[str, Any]:
    if not (6 <= lat <= 38 and 68 <= lon <= 98):
        raise ValueError("coordinates outside the India study region")
    query = urlencode(
        dict(
            parameters=",".join(PARAMETERS),
            community="AG",
            latitude=lat,
            longitude=lon,
            start=(end - timedelta(days=13)).strftime("%Y%m%d"),
            end=end.strftime("%Y%m%d"),
            format="JSON",
            **{"time-standard": "LST"},
        )
    )
    with urlopen("https://power.larc.nasa.gov/api/temporal/hourly/point?" + query, timeout=60) as r:
        data: dict[str, Any] = json.load(r)
    return data


def hourly_et0(
    t: float, rh: float, wind: float, net_mj: float, heat_mj: float, elevation: float
) -> float:
    """FAO-56 hourly short reference crop. Energy inputs in MJ per m² per hour."""
    es = 0.6108 * math.exp(17.27 * t / (t + 237.3))
    delta = 4098 * es / (t + 237.3) ** 2
    gamma = 0.000665 * 101.3 * ((293 - 0.0065 * elevation) / 293) ** 5.26
    num = 0.408 * delta * (net_mj - heat_mj) + gamma * 37 / (t + 273) * wind * es * (1 - rh / 100)
    return max(0.0, float(num / (delta + gamma * (1 + 0.34 * wind))))


def priors(cfg: SimConfig, data: dict[str, Any], out: Path) -> Path:
    """Take the last 14 complete days at a point. No inference of within-plot variation."""
    w = cfg.weather
    if (
        not w
        or not w.physical
        or w.physical.subsurface
        or cfg.field.geometry_path
        or cfg.mapping.covariates_path
    ):
        raise ValueError("choose a procedural field profile with a single physical layer")
    p = w.physical
    params = data["properties"]["parameter"]
    keys = sorted(params["T2M"])
    if len(keys) != 336:
        raise ValueError("expected 336 hourly samples")
    from datetime import datetime

    start = datetime.strptime(keys[0], "%Y%m%d%H")
    if start.hour or keys != [
        (start + timedelta(hours=h)).strftime("%Y%m%d%H") for h in range(336)
    ]:
        raise ValueError("incomplete local days")
    unit = data["parameters"]["ALLSKY_SFC_SW_DWN"]["units"]
    if unit not in ("MJ/hr", "Wh/m^2"):
        raise ValueError("unknown solar radiation units")
    elevation = float(data["geometry"]["coordinates"][2])
    if not -500 < elevation < 9000:
        raise ValueError("invalid elevation")
    level = np.array([cfg.soil.mean_vwc])
    total_rain = total_et = 0.0
    for key in keys:
        rain, t, rh, u, sw = (float(params[name][key]) for name in PARAMETERS)
        if not (
            0 <= rain < 500 and -60 < t < 65 and 0 <= rh <= 100 and 0 <= u < 100 and 0 <= sw < 2000
        ):
            raise ValueError(f"missing or implausible POWER data at {key}")
        # Screening approximation: shortwave albedo 0.23, no net longwave correction.
        net = 0.77 * sw * (0.0036 if unit.startswith("Wh") else 1.0)
        et = hourly_et0(t, rh, u, net, 0.1 * net, elevation)
        level = water_balance(level, rain, et, 1.0, w.layer_depth, p)
        total_rain += rain
        total_et += et
    out.mkdir(parents=True, exist_ok=False)
    res = cfg.soil.grid_resolution
    shape = round(cfg.field.width_y / res), round(cfg.field.length_x / res)
    grid = np.full(shape, np.clip(level[0], *cfg.soil.vwc_clip))
    np.save(out / "soil_prior.npy", grid)
    raw = cfg.model_dump(mode="json", exclude_none=True)
    raw["soil"]["initial_grid_path"] = "soil_prior.npy"
    raw["weather"]["physical"]["et0_mm_per_day"] = total_et / 14
    header = (
        "# PRIOR: site profile and uniform initial grid, no irrigation in spin-up.\n"
        "# SOURCE: NASA POWER hourly forcing. ET0 approximates net radiation.\n"
        "# PLACEHOLDER: calibrate all profile and mission settings on site.\n"
    )
    path = out / "world.yaml"
    path.write_text(header + yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    (out / "forcing.json").write_text(json.dumps(data, allow_nan=False), encoding="utf-8")
    (out / "spinup.json").write_text(
        json.dumps(
            dict(
                first=keys[0],
                last=keys[-1],
                rain_mm=total_rain,
                reference_et_mm=total_et,
                initial_vwc=float(grid[0, 0]),
                coordinates=data["geometry"]["coordinates"],
            ),
            indent=2,
        ),
        encoding="utf8",
    )
    load(path)
    return path

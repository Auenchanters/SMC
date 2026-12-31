"""Temporal sensor cross-check on EcoIrrigate v1 (Kolkata, CC BY 4.0).

The published VWC is already calibrated. It cannot replace independent lab cores.
"""

import argparse
import csv
import hashlib
import io
import urllib.request
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np

from agrisim.calibrate import LabPair, fit_probe_calibration

URL = "https://data.mendeley.com/public-api/zip/8x4v7yy3ds/download/1"
NAME = "kolkata_unified_dataset.csv"
DIGEST = "1f12bac2a35f78b8f2c6af0fe56142f2301471d9ef2203a3983a5a60444d6319"


def dataset(folder: Path) -> Path:
    path = folder / NAME
    if path.exists():
        data = path.read_bytes()
    else:
        with (
            urllib.request.urlopen(URL, timeout=60) as response,
            zipfile.ZipFile(io.BytesIO(response.read(10_000_000))) as archive,
        ):
            entry = next(f for f in archive.infolist() if Path(f.filename).name == NAME)
            with archive.open(entry) as src:
                data = src.read(5_000_000)
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("CSV does not match EcoIrrigate v1 published SHA-256")
    if not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return path


def report(path: Path) -> str:
    farms: dict[str, list[tuple[datetime, float, float]]] = defaultdict(list)
    with path.open(encoding="utf8", newline="") as f:
        for r in csv.DictReader(f):
            farms[r["Farm_ID"]].append(
                (
                    datetime.fromisoformat(r["Timestamp"]),
                    float(r["Raw_Capacitive_ADC"]),
                    float(r["Volumetric_Moisture_Pct"]) / 100,
                )
            )
    lines = [
        "# Kolkata sensor cross-check",
        "",
        "Source — [EcoIrrigate v1](https://doi.org/10.17632/8x4v7yy3ds.1), CC BY 4.0.",
        "Fit ADC to published VWC on the first 70% of each series. Evaluate on the last 30%.",
        "These residuals describe agreement with an existing calibration. Independent probe "
        "accuracy and physical drift require reference cores. Units are m³/m³.",
        "",
        "| Farm | Rows | Test rows | Bias | Residual SD | ubRMSE | Slope flag | "
        "15 min drying intervals | Drying change RMSE |",
        "|---|---:|---:|---:|---:|---:|---|---:|---:|",
    ]
    for farm, rows in sorted(farms.items()):
        rows.sort()
        t, adc, y = zip(*rows, strict=True)
        split = int(len(t) * 0.7)
        if split < 3 or len(t) - split < 2 or np.ptp(adc[:split]) == 0:
            raise ValueError("need a longer series with varying ADC counts")
        pred = np.polyval(np.polyfit(adc[:split], y[:split], 1), adc[split:])
        obs = np.array(y[split:])
        # LabPair is the calibration API's pair container, not evidence of oven-dried cores.
        fit = fit_probe_calibration(
            [LabPair(x_m=0, y_m=0, probe_vwc=a, lab_vwc=b) for a, b in zip(pred, obs, strict=True)]
        )
        gap = np.diff(np.array(t[split:], dtype="datetime64[s]"))
        dry = (gap == np.timedelta64(15, "m")) & (np.diff(obs) < 0)
        delta = np.diff(pred - obs)[dry]
        rms = f"{np.sqrt(np.mean(delta**2)):.6f}" if len(delta) else "n/a"
        lines.append(
            f"| {farm} | {len(rows)} | {len(obs)} | {fit.bias_vwc} | "
            f"{fit.noise_std_vwc} | {fit.ubrmse} | {fit.drift_flag} | {len(delta)} | {rms} |"
        )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/ecoirrigate"))
    parser.add_argument("--out", type=Path, default=Path("runs/ecoirrigate/report.md"))
    args = parser.parse_args()
    result = report(dataset(args.data))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(result, encoding="utf8")
    print(args.out)

"""Extract a row-aligned plot from a scale-calibrated RGB crop (north up)."""

from pathlib import Path

import numpy as np
import numpy.typing as npt
from PIL import Image
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks

Array = npt.NDArray[np.float64]


def detect(path: Path, gsd: float) -> tuple[Array, Array, Array]:
    """Return ExG, centres and optical half widths, south to north in metres."""
    if not 0.01 <= gsd <= 0.05:
        raise ValueError("scale must be 1 to 5 cm per pixel")
    with Image.open(path) as im:
        if im.width * im.height > 16_000_000:
            raise ValueError("crop to a single plot before import")
        rgb = np.asarray(im.convert("RGB"), dtype=float)[::-1]
    red, green, blue = rgb.transpose(2, 0, 1)
    exg = (2 * green - red - blue) / np.maximum(1.0, red + green + blue)
    cover = (exg > 0.12).mean(axis=1)
    signal = gaussian_filter1d(cover, 0.06 / gsd)
    peaks, props = find_peaks(
        signal, prominence=0.12, distance=0.5 / gsd, width=0.08 / gsd, plateau_size=(1, None)
    )
    if len(peaks) < 3:
        raise ValueError("need at least three distinct horizontal rows")
    positions = np.asarray((peaks + 0.5) * gsd, dtype=np.float64)
    if np.ptp(np.diff(positions)) > 0.12:
        raise ValueError("irregular or missing rows, inspect and supply surveyed geometry")
    return exg, positions, np.asarray(props["widths"] * gsd / 2)

"""Download CC0 PBR textures (Poly Haven) and re-encode them compactly for the 3D replay.

For each texture set it writes into src/agrisim/viewer3d/assets/<folder>/:
  <id>_color.jpg   colour (albedo), 2K for soils, 1K for bark/wood
  <id>_normal.jpg  1K normal map (OpenGL convention)
  <id>_arh.jpg     1K packed: R = ambient occlusion, G = roughness, B = height (displacement)
Downloads are cached in runs/asset_src/. Run from the repository root:
    uv run python scripts/assets/make_soil.py
"""

import json
import urllib.request
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parents[2]
CACHE = REPO / "runs" / "asset_src"
ASSETS = REPO / "src" / "agrisim" / "viewer3d" / "assets"
# (asset_id, target_subfolder, color_res, color_quality)
SETS = (
    ("farm_soil", "soil", "2k", 82),
    ("brown_mud_02", "soil", "2k", 82),
    ("cracked_red_ground", "soil", "2k", 80),
    ("dry_ground_01", "soil", "1k", 80),
    ("bark_brown_02", "wood", "1k", 80),
)
AGENT = {"User-Agent": "agrisim-assets/1.0"}


def fetch(url: str) -> Path:
    path = CACHE / url.rsplit("/", 1)[1]
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        print(f"  downloading {path.name}...", flush=True)
        with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=25) as r:
            path.write_bytes(r.read())
    return path


def main() -> None:
    for asset_id, folder, col_res, col_q in SETS:
        out = ASSETS / folder
        out.mkdir(parents=True, exist_ok=True)
        col_path = out / f"{asset_id}_color.jpg"
        nor_path = out / f"{asset_id}_normal.jpg"
        arh_path = out / f"{asset_id}_arh.jpg"
        if col_path.exists() and nor_path.exists() and arh_path.exists():
            print(f"cached: {folder}/{asset_id}")
            continue
        req = urllib.request.Request(f"https://api.polyhaven.com/files/{asset_id}", headers=AGENT)
        with urllib.request.urlopen(req, timeout=30) as r:
            files = json.load(r)

        def url(kind: str, res: str, files: dict = files) -> str:
            return str(files[kind][res]["jpg"]["url"])

        color = Image.open(fetch(url("Diffuse", col_res))).convert("RGB")
        color.save(col_path, quality=col_q, optimize=True)
        normal = Image.open(fetch(url("nor_gl", "1k"))).convert("RGB")
        normal.save(nor_path, quality=88, optimize=True)
        ao, rough, height = (
            Image.open(fetch(url(kind, "1k"))).convert("L").resize(normal.size)
            for kind in ("AO", "Rough", "Displacement")
        )
        Image.merge("RGB", (ao, rough, height)).save(arh_path, quality=88, optimize=True)
        sizes = ", ".join(
            f"{p.name} {p.stat().st_size / 1e6:.2f} MB" for p in (col_path, nor_path, arh_path)
        )
        print(f"{folder}: {sizes}")


if __name__ == "__main__":
    main()

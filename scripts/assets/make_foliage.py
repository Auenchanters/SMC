"""Deterministically synthesize botanical PBR foliage texture atlases for the 3D replay.

Writes into src/agrisim/viewer3d/assets/foliage/ (all project-authored CC0):
  tomato_leaf_albedo.png   1024x1024 RGBA odd-pinnate compound tomato leaf (serrated, veined)
  tomato_leaf_normal.jpg   1024x1024 OpenGL tangent-space normal map (recessed veins + rugose puff)
  tomato_leaf_rtt.jpg      1024x1024 packed PBR: R = roughness, G = SSS translucency, B = AO
  tree_leaf_albedo.png      512x512  RGBA dryland compound foliage branchlet cluster
  tree_leaf_normal.jpg      512x512  OpenGL tangent-space normal map

Run from the repository root:
    uv run python scripts/assets/make_foliage.py
"""

from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "src" / "agrisim" / "viewer3d" / "assets" / "foliage"


def _fbm(h: int, w: int, rng: np.random.Generator, sigmas: tuple[float, ...]) -> np.ndarray:
    """Multi-scale smooth value noise normalized to [0, 1]."""
    acc = np.zeros((h, w), dtype=np.float32)
    weight = 1.0
    total = 0.0
    for s in sigmas:
        base = rng.standard_normal((h, w)).astype(np.float32)
        acc += gaussian_filter(base, sigma=s) * weight
        total += weight
        weight *= 0.55
    acc /= max(total, 1e-6)
    lo, hi = float(acc.min()), float(acc.max())
    return (acc - lo) / max(hi - lo, 1e-6)


def _normal_from_height(height: np.ndarray, strength: float) -> np.ndarray:
    """Convert scalar height field into OpenGL tangent-space normal RGB uint8."""
    gy, gx = np.gradient(height)
    # OpenGL normal convention: +X right, +Y up (image row decreases upward -> negate gy).
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(height, dtype=np.float32)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack([nx * inv * 0.5 + 0.5, ny * inv * 0.5 + 0.5, nz * inv * 0.5 + 0.5], axis=-1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def _dilate_rgb(rgb: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """Bleed edge colours into transparent pixels so mipmapping never pulls black halos."""
    mask = alpha > 0.05
    if mask.all() or not mask.any():
        return rgb
    _, idx = distance_transform_edt(~mask, return_indices=True)
    return rgb[idx[0], idx[1]]


def _draw_segment(
    xx: np.ndarray,
    yy: np.ndarray,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    r0: float,
    r1: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Signed distance and normalized parameter t along a tapered capsule segment."""
    dx, dy = x1 - x0, y1 - y0
    l2 = dx * dx + dy * dy + 1e-9
    t = np.clip(((xx - x0) * dx + (yy - y0) * dy) / l2, 0.0, 1.0)
    px = x0 + t * dx
    py = y0 + t * dy
    dist = np.hypot(xx - px, yy - py)
    rad = r0 + (r1 - r0) * t
    return dist - rad, t


def _add_tomato_leaflet(
    xx: np.ndarray,
    yy: np.ndarray,
    cx: float,
    cy: float,
    angle: float,
    length: float,
    width: float,
    lobe_seed: float,
    asym: float,
    mask_acc: np.ndarray,
    vein_acc: np.ndarray,
    height_acc: np.ndarray,
    shade_acc: np.ndarray,
    ao_acc: np.ndarray,
) -> None:
    """Stamp one deeply lobed, coarsely serrated Solanum lycopersicum leaflet."""
    ca, sa = np.cos(-angle), np.sin(-angle)
    dx = xx - cx
    dy = yy - cy
    # Local frame: u along leaflet axis [0 .. length], v across [-width .. width]
    u = dx * ca - dy * sa
    v = dx * sa + dy * ca
    # Slight natural banana curvature along the leaflet
    u_n = u / max(length, 1e-6)
    v_bent = v - asym * length * 0.14 * (u_n * u_n)

    in_box = (u_n > -0.08) & (u_n < 1.08) & (np.abs(v_bent) < width * 1.45)
    if not np.any(in_box):
        return

    ui = u_n[in_box]
    vi = v_bent[in_box]
    # Botanical tomato leaflet outline: ovate-lanceolate with deep basal lobes & coarse teeth.
    u_c = np.clip(ui, 0.0, 1.0)
    base_prof = np.sin(np.pi * np.power(u_c, 0.72)) * (1.0 - 0.18 * u_c)
    # 3-4 deep irregular tomato lobes along each margin
    side = np.where(vi >= 0.0, 1.0, -1.0)
    phase = lobe_seed + side * 0.55
    deep_lobes = (
        0.22 * np.sin(u_c * np.pi * 5.2 + phase)
        + 0.14 * np.sin(u_c * np.pi * 10.5 + phase * 1.7)
        + 0.07 * np.cos(u_c * np.pi * 17.0 - phase * 0.8)
    )
    # Suppress serration at very base and pointed tip so leaflet has a clean acuminate apex
    tooth_env = np.sin(np.pi * u_c) ** 0.75 * np.clip((u_c - 0.06) / 0.14, 0.0, 1.0)
    half_w = width * np.maximum(0.0, base_prof * (0.86 + deep_lobes * tooth_env))
    edge_dist = half_w - np.abs(vi)
    # Smooth anti-aliased alpha edge with crisp botanical base (no blurry fade at petiolule)
    aa = 0.0028
    in_span = (ui >= 0.0) & (ui <= 1.0)
    alpha = np.where(in_span, np.clip(edge_dist / aa, 0.0, 1.0), 0.0)

    # Midrib vein + alternating pinnate lateral veins curving toward lobe tips
    vn = vi / np.maximum(half_w, 1e-4)
    mid_w = 0.011 * (1.0 - 0.75 * u_c)
    midrib = np.exp(-((vi / np.maximum(mid_w * length, 1e-4)) ** 2))

    # Pinnate secondary veins arching outward from midrib
    vein_field = np.zeros_like(ui)
    for k in range(6):
        u0 = 0.10 + k * 0.135
        for s_dir in (-1.0, 1.0):
            u_off = u0 + (0.035 if s_dir > 0 else 0.0)
            du = ui - u_off
            # Vein curves forward as |v| grows
            v_expect = s_dir * np.maximum(0.0, du) * (width / max(length, 1e-6)) * 2.45
            # Bend slightly back near margin
            v_curve = v_expect * (1.0 - 0.18 * np.abs(vn))
            d_vein = np.abs(vi - v_curve) / np.maximum(
                length * 0.0065 * (1.0 - 0.45 * np.abs(vn)), 1e-4
            )
            v_env = (du > -0.01) & (np.abs(vn) < 0.92)
            vein_field = np.maximum(vein_field, np.where(v_env, np.exp(-(d_vein * d_vein)), 0.0))

    # Organic bullate/rugose lamina doming between veins (no regular sinusoidal stripes)
    vein_tot = np.clip(midrib * 1.15 + vein_field * 0.72, 0.0, 1.0)

    # Height profile: cupped V-fold along midrib, recessed vein channels, smooth natural lamina
    cup = 0.36 * np.sqrt(np.clip(np.abs(vn), 0.0, 1.0))
    doming = np.clip(edge_dist / max(width * 0.28, 1e-4), 0.0, 1.0) ** 0.55
    h_local = 0.38 * doming - 0.24 * vein_field + 0.16 * midrib + 0.14 * cup

    # Subtle shade variation per leaflet + margin darkening + vein highlights
    ao_local = np.clip(1.0 - 0.28 * vein_field - 0.22 * np.exp(-u_c * 6.0), 0.45, 1.0)
    shade_local = np.clip(0.92 + 0.14 * np.cos(lobe_seed * 3.1) - 0.12 * u_c * u_c, 0.75, 1.12)

    cur_a = mask_acc[in_box]
    better = alpha > cur_a * 0.85
    mask_acc[in_box] = np.maximum(cur_a, alpha)
    vein_acc[in_box] = np.where(better, vein_tot * alpha, vein_acc[in_box])
    height_acc[in_box] = np.where(better, h_local, height_acc[in_box])
    shade_acc[in_box] = np.where(better, shade_local, shade_acc[in_box])
    ao_acc[in_box] = np.where(better, ao_local, ao_acc[in_box])


def make_tomato_leaf_atlas(size: int = 1024) -> None:
    """Generate a high-resolution odd-pinnate compound tomato leaf PBR texture set."""
    rng = np.random.default_rng(4207)
    lin = np.linspace(0.0, 1.0, size, dtype=np.float32)
    # Image row 0 = top (UV v=1), row size-1 = bottom (UV v=0, petiole base).
    xx, yy = np.meshgrid(lin, lin[::-1])

    mask = np.zeros((size, size), dtype=np.float32)
    vein = np.zeros((size, size), dtype=np.float32)
    height = np.zeros((size, size), dtype=np.float32)
    shade = np.ones((size, size), dtype=np.float32)
    ao = np.ones((size, size), dtype=np.float32)
    is_stem = np.zeros((size, size), dtype=np.float32)

    # Central rachis (slightly curved main leaf rib from bottom y=0.02 to y=0.69)
    rachis_pts = [
        (0.500, 0.02),
        (0.504, 0.18),
        (0.498, 0.36),
        (0.503, 0.54),
        (0.500, 0.70),
    ]
    for i in range(len(rachis_pts) - 1):
        x0, y0 = rachis_pts[i]
        x1, y1 = rachis_pts[i + 1]
        r0 = 0.0115 * (1.0 - 0.18 * i)
        r1 = 0.0115 * (1.0 - 0.18 * (i + 1))
        d, _ = _draw_segment(xx, yy, x0, y0, x1, y1, r0, r1)
        a = np.clip(-d / 0.0025, 0.0, 1.0)
        cyl_h = np.sqrt(np.clip(1.0 - np.clip((d + r0) / max(r0, 1e-4), 0.0, 1.0) ** 2, 0.0, 1.0))
        mask = np.maximum(mask, a)
        is_stem = np.maximum(is_stem, a)
        height = np.where(a > 0.3, 0.45 + 0.35 * cyl_h, height)

    # Leaflet layout: (anchor_y, side, angle_rad, length, width, seed, asym)
    # 0 rad = +X (right), pi/2 = +Y (up toward terminal tip).
    leaflets = [
        # Terminal apical leaflet
        (0.67, 0, np.pi / 2 + 0.02, 0.30, 0.135, 0.7, 0.12),
        # Upper lateral pair
        (0.56, 1, 0.56, 0.28, 0.115, 1.9, -0.18),
        (0.54, -1, np.pi - 0.52, 0.27, 0.112, 3.1, 0.16),
        # Middle major lateral pair (widest span of the compound leaf)
        (0.36, 1, 0.30, 0.37, 0.138, 4.4, -0.22),
        (0.34, -1, np.pi - 0.28, 0.36, 0.136, 5.8, 0.20),
        # Lower lateral pair
        (0.17, 1, 0.12, 0.31, 0.118, 7.2, -0.15),
        (0.16, -1, np.pi - 0.14, 0.30, 0.114, 8.6, 0.18),
        # Small intercalary folioles along the rachis (classic tomato leaf signature)
        (0.46, 1, 0.42, 0.12, 0.056, 10.1, -0.1),
        (0.44, -1, np.pi - 0.40, 0.11, 0.054, 11.5, 0.1),
        (0.26, 1, 0.24, 0.11, 0.052, 12.9, -0.1),
        (0.25, -1, np.pi - 0.25, 0.11, 0.052, 14.2, 0.1),
    ]
    for ay, side, ang, length, width, seed, asym in leaflets:
        rx = 0.50 + 0.004 * np.sin(ay * 10.0)
        if side != 0:
            # Petiolule stem connecting rachis to leaflet base
            px1 = rx + np.cos(ang) * 0.042
            py1 = ay + np.sin(ang) * 0.042
            d, _ = _draw_segment(xx, yy, rx, ay, px1, py1, 0.0055, 0.004)
            a = np.clip(-d / 0.0022, 0.0, 1.0)
            mask = np.maximum(mask, a)
            is_stem = np.maximum(is_stem, a)
            height = np.where(a > 0.3, 0.52, height)
            cx, cy = px1 - np.cos(ang) * 0.008, py1 - np.sin(ang) * 0.008
        else:
            cx, cy = rx, ay
        _add_tomato_leaflet(
            xx, yy, cx, cy, ang, length, width, seed, asym, mask, vein, height, shade, ao
        )

    # Organic micro-noise for chlorophyll variation, bullate lamina cells, and subtle desert dust
    n_macro = _fbm(size, size, rng, (24.0, 9.0, 3.0))
    n_cells = _fbm(size, size, rng, (8.0, 4.0, 2.0))
    n_micro = _fbm(size, size, rng, (2.6, 1.1))
    # Dilate height BEFORE taking gradients so transparent borders never create cliff normals!
    height = height + ((n_cells - 0.5) * 0.26 + (n_micro - 0.5) * 0.10) * (1.0 - vein * 0.7) * mask
    height_bled = _dilate_rgb(height[..., None], mask)[..., 0]
    height_bled = gaussian_filter(height_bled, sigma=0.8)

    # Botanical chlorophyll palette (sRGB): deep olive-tomato green with pale yellow-green veins
    base_lamina = np.array([0.23, 0.37, 0.14], dtype=np.float32)
    warm_lamina = np.array([0.33, 0.46, 0.18], dtype=np.float32)
    vein_col = np.array([0.46, 0.56, 0.25], dtype=np.float32)
    stem_col = np.array([0.39, 0.49, 0.22], dtype=np.float32)
    dust_col = np.array([0.52, 0.46, 0.33], dtype=np.float32)

    mottle = np.clip((n_macro - 0.3) * 1.4, 0.0, 1.0)[..., None]
    rgb = base_lamina * (1.0 - mottle) + warm_lamina * mottle
    rgb *= shade[..., None] * (0.90 + 0.20 * n_micro[..., None])
    rgb = rgb * (1.0 - vein[..., None] * 0.65) + vein_col * (vein[..., None] * 0.65)
    rgb = rgb * (1.0 - is_stem[..., None]) + stem_col * is_stem[..., None]
    # Subtle sun-baked dust flecking near outer leaflet tips
    dust_mask = np.clip((n_macro - 0.62) * 2.2, 0.0, 0.18)[..., None]
    rgb = rgb * (1.0 - dust_mask) + dust_col * dust_mask
    rgb *= np.clip(0.84 + 0.16 * ao[..., None], 0.0, 1.0)
    rgb = np.clip(rgb, 0.0, 1.0)
    rgb_bled = _dilate_rgb(rgb, mask)

    rgba = np.concatenate(
        [
            np.clip(rgb_bled * 255.0, 0, 255).astype(np.uint8),
            np.clip(mask * 255.0, 0, 255).astype(np.uint8)[..., None],
        ],
        axis=-1,
    )
    Image.fromarray(rgba, mode="RGBA").save(OUT / "tomato_leaf_albedo.png", optimize=True)

    normal_rgb = _normal_from_height(height_bled, strength=14.0)
    Image.fromarray(normal_rgb, mode="RGB").save(
        OUT / "tomato_leaf_normal.jpg", quality=90, optimize=True
    )

    # Packed RTT: R = roughness, G = SSS translucency, B = AO
    rough = np.clip(0.62 + 0.14 * n_micro - 0.16 * vein + 0.12 * is_stem, 0.35, 0.92)
    trans = np.clip(
        (0.88 - 0.62 * vein) * (1.0 - 0.82 * is_stem) * (0.85 + 0.2 * n_macro), 0.08, 0.98
    )
    ao_ch = np.clip(ao * (1.0 - 0.12 * is_stem), 0.35, 1.0)
    rtt = np.stack([rough, trans, ao_ch], axis=-1)
    rtt_bled = _dilate_rgb(rtt, mask)
    Image.fromarray(np.clip(rtt_bled * 255.0, 0, 255).astype(np.uint8), mode="RGB").save(
        OUT / "tomato_leaf_rtt.jpg", quality=88, optimize=True
    )


def make_tree_foliage_atlas(size: int = 512) -> None:
    """Generate a dryland compound pinnate tree branchlet cluster (neem/acacia style)."""
    rng = np.random.default_rng(9103)
    lin = np.linspace(0.0, 1.0, size, dtype=np.float32)
    xx, yy = np.meshgrid(lin, lin[::-1])

    mask = np.zeros((size, size), dtype=np.float32)
    height = np.zeros((size, size), dtype=np.float32)
    tint = np.zeros((size, size), dtype=np.float32)

    # 3 radiating twigs with dozens of tiny lanceolate dryland leaflets
    twigs = [
        (0.50, 0.05, 0.50, 0.88, 12),
        (0.50, 0.26, 0.18, 0.72, 9),
        (0.50, 0.28, 0.82, 0.74, 9),
        (0.50, 0.50, 0.26, 0.86, 7),
        (0.50, 0.52, 0.75, 0.85, 7),
    ]
    for x0, y0, x1, y1, pairs in twigs:
        d, _ = _draw_segment(xx, yy, x0, y0, x1, y1, 0.008, 0.003)
        a = np.clip(-d / 0.003, 0.0, 1.0)
        mask = np.maximum(mask, a)
        height = np.where(a > 0.3, 0.4, height)
        base_ang = np.arctan2(y1 - y0, x1 - x0)
        for k in range(pairs):
            t = 0.14 + 0.82 * (k / max(pairs - 1, 1))
            bx = x0 + (x1 - x0) * t
            by = y0 + (y1 - y0) * t
            for side in (-1.0, 1.0):
                ang = base_ang + side * (0.95 + rng.uniform(-0.18, 0.18))
                L = rng.uniform(0.065, 0.115) * (1.0 - 0.3 * t)
                W = L * rng.uniform(0.28, 0.38)
                ca, sa = np.cos(-ang), np.sin(-ang)
                u = (xx - bx) * ca - (yy - by) * sa
                v = (xx - bx) * sa + (yy - by) * ca
                un = u / L
                in_b = (un > 0.0) & (un < 1.0) & (np.abs(v) < W * 1.1)
                if not np.any(in_b):
                    continue
                ui = un[in_b]
                vi = v[in_b]
                hw = W * np.sin(np.pi * np.power(ui, 0.78))
                la = np.clip((hw - np.abs(vi)) / 0.0035, 0.0, 1.0)
                lh = 0.3 + 0.45 * np.clip((hw - np.abs(vi)) / max(W, 1e-4), 0.0, 1.0)
                lt = float(rng.uniform(0.0, 1.0))
                better = la > mask[in_b] * 0.8
                mask[in_b] = np.maximum(mask[in_b], la)
                height[in_b] = np.where(better, lh, height[in_b])
                tint[in_b] = np.where(better, lt, tint[in_b])

    n = _fbm(size, size, rng, (12.0, 4.0, 1.5))
    c_dark = np.array([0.21, 0.29, 0.15], dtype=np.float32)
    c_sun = np.array([0.36, 0.43, 0.22], dtype=np.float32)
    mix_k = np.clip(0.55 * tint + 0.45 * n, 0.0, 1.0)[..., None]
    rgb = _dilate_rgb(c_dark * (1.0 - mix_k) + c_sun * mix_k, mask)
    rgba = np.concatenate(
        [
            np.clip(rgb * 255.0, 0, 255).astype(np.uint8),
            np.clip(mask * 255.0, 0, 255).astype(np.uint8)[..., None],
        ],
        axis=-1,
    )
    Image.fromarray(rgba, mode="RGBA").save(OUT / "tree_leaf_albedo.png", optimize=True)
    nor = _normal_from_height(gaussian_filter(height, sigma=0.7), strength=14.0)
    Image.fromarray(nor, mode="RGB").save(OUT / "tree_leaf_normal.jpg", quality=86, optimize=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    make_tomato_leaf_atlas(1024)
    make_tree_foliage_atlas(512)
    for p in sorted(OUT.glob("*")):
        print(f"{p.name}: {p.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()

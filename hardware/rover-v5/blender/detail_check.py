"""Clearance check for the detailed V5 rover built by build.py.

Read-only: build.py and parts.json are only read. Nothing is saved or rendered.
Run: blender.exe --background --factory-startup --python detail_check.py -- <folder> none 0.25
"""

import json
import math
import re
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

ARGS = sys.argv[sys.argv.index("--") + 1 :]
FOLDER = Path(ARGS[0])
BUILD = FOLDER / "build.py"
PARTS = json.loads((FOLDER / "parts.json").read_text(encoding="utf-8"))

ENV = {"x": (-290.0, 307.0), "y": (-196.0, 196.0), "z": (0.0, 439.0)}
PIVOT = (0.0, 0.0, 215.0)  # sweep axis: parallel to y, through x=0, z=215 (mm)
SWEEP_DEG = list(range(-15, 16, 3))
GAP_LIMIT = 3.0
OVER_LIMIT = 0.5

ROCKER = (
    "rocker beam",
    "axle bracket",
    "stub axle",
    "wheel",
    "tread",
    "rim",
    "ring",
    "hub",
    "beam pocket",
    "pivot cap",
    "pivot ring",
    "spokes",
    "pivot bolt",
    "bar pin cap",
    "bracket bolt",
)
LEFT_OUT = ("balance bar", "bar pin")  # checked after ROCKER, so "bar pin cap" stays rocker-mounted

# 1. Run the build up to (not including) the ground line, so no ground and nothing rendered.
SRC = BUILD.read_text(encoding="utf-8").splitlines(keepends=True)
CUT = [i for i, line in enumerate(SRC) if line.startswith("ground(field)")]
assert len(CUT) == 1, f"expected one 'ground(field)' line, found {len(CUT)}"
NS = {"__name__": "blender_build_cut"}
exec(compile("".join(SRC[: CUT[0]]), str(BUILD), "exec"), NS)
park = NS["park"]
print("Blender", bpy.app.version_string, "| build cut before line", CUT[0] + 1, flush=True)

PART_NAMES = {p["name"] for key in ("park", "probe") for p in PARTS[key]}
dg = bpy.context.evaluated_depsgraph_get()


def base_name(name):
    return re.sub(r"\.\d{3}$", "", name)


def world_mm(ob):
    """World-space vertices in mm from the evaluated (modifiers applied) mesh."""
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        M = ev.matrix_world.copy()
        return [(M @ v.co) * 1000.0 for v in me.vertices]
    finally:
        ev.to_mesh_clear()


def aabb(pts):
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


visible = [ob for ob in park.objects if not ob.hide_viewport]
hidden = [ob.name for ob in park.objects if ob.hide_viewport]
print(
    "objects in park:",
    len(park.objects),
    "| visible:",
    len(visible),
    "| skipped (hide_viewport):",
    hidden,
    flush=True,
)

data = {}
for ob in visible:
    pts = world_mm(ob)
    if not pts:
        print("WARNING no vertices:", ob.name)
        continue
    data[ob.name] = (pts, *aabb(pts))

# ---- 1. overall box and overshoot vs checked envelope
lo = Vector(
    (
        min(v[1].x for v in data.values()),
        min(v[1].y for v in data.values()),
        min(v[1].z for v in data.values()),
    )
)
hi = Vector(
    (
        max(v[2].x for v in data.values()),
        max(v[2].y for v in data.values()),
        max(v[2].z for v in data.values()),
    )
)
print("\n== 1. OVERALL BOX (mm, all visible park objects)")
print(f"x {lo.x:.2f} .. {hi.x:.2f}   y {lo.y:.2f} .. {hi.y:.2f}   z {lo.z:.2f} .. {hi.z:.2f}")
print(f"checked envelope: x {ENV['x']}  y {ENV['y']}  z {ENV['z']}")


def overshoot(mn, mx):
    out = {}
    for ax, i in (("x", 0), ("y", 1), ("z", 2)):
        a, b = ENV[ax]
        over_lo = max(0.0, a - mn[i])
        over_hi = max(0.0, mx[i] - b)
        if over_lo > 0 or over_hi > 0:
            out[ax] = (round(over_lo, 2), round(over_hi, 2))
    return out


over_all = {}
for name, (_, mn, mx) in data.items():
    o = overshoot(mn, mx)
    if any(max(v) > OVER_LIMIT for v in o.values()):
        over_all[name] = o
print("objects outside envelope by > 0.5 mm (axis: (below min, above max) mm):")
for name, o in sorted(over_all.items()):
    print("  ", name, o)
if not over_all:
    print("   none")

WHEEL_RE = re.compile(r"^wheel (front|rear) (left|right)$")
wheels = {n: v for n, v in data.items() if WHEEL_RE.match(base_name(n))}
treads = {n: v for n, v in data.items() if base_name(n).endswith(" tread")}
for label, group in (("wheel bodies (lathe tyre)", wheels), ("tread blocks", treads)):
    print(f"-- {label}: {len(group)} objects")
    worst = {}
    for ax in "xyz":
        best = (0.0, None)
        for name, (_, mn, mx) in group.items():
            o = overshoot(mn, mx).get(ax, (0.0, 0.0))
            v = max(o)
            if v > best[0]:
                best = (v, name)
        worst[ax] = best
    for ax, (v, name) in worst.items():
        print(f"   max overshoot {ax}: {v:.2f} mm" + (f" ({name})" if name else ""))
    if not group:
        print("   none found")


# ---- 2. sweep of rocker-mounted parts
def rocker_like(name):
    b = base_name(name)
    if b.startswith("bar pin cap"):
        return True
    return b.startswith(ROCKER)


left_out = sorted(n for n in data if base_name(n).startswith(LEFT_OUT) and not rocker_like(n))
rockers = sorted(n for n in data if rocker_like(n))
details = sorted(
    n
    for n in data
    if not rocker_like(n)
    and not base_name(n).startswith(LEFT_OUT)
    and base_name(n) not in PART_NAMES
)
print("\n== 2. SUSPENSION SWEEP")
print(f"rocker-mounted objects: {len(rockers)} | left out (balance bar / bar pin): {left_out}")
print(f"body-fixed details (not a parts.json name): {len(details)}")

# Per angle x-z boxes of rocker objects, rotated about the y axis through PIVOT.
pivot = Vector(PIVOT)
sweep_xz = {}  # name -> {angle: (xmin, xmax, zmin, zmax)}
for deg in SWEEP_DEG:
    R = (
        Matrix.Translation(pivot)
        @ Matrix.Rotation(math.radians(deg), 4, "Y")
        @ Matrix.Translation(-pivot)
    )
    for name in rockers:
        pts = [R @ p for p in data[name][0]]
        mn, mx = aabb(pts)
        sweep_xz.setdefault(name, {})[deg] = (mn.x, mx.x, mn.z, mx.z)

# Each detail: smallest y gap to any rocker object whose x-z box overlaps the detail's
# x-z box at some sweep angle. Rotation about y leaves y unchanged, so the y gap is fixed.
print("\nper detail (min y gap over rocker objects that can overlap it in x-z during the sweep):")
flagged = []
for dname in details:
    dpts, dmn, dmx = data[dname]
    best = None
    for rname in rockers:
        _, rmn, rmx = data[rname]
        hit = [
            deg
            for deg, (x0, x1, z0, z1) in sweep_xz[rname].items()
            if x0 <= dmx.x and x1 >= dmn.x and z0 <= dmx.z and z1 >= dmn.z
        ]
        if not hit:
            continue
        gap = max(dmn.y - rmx.y, rmn.y - dmx.y)
        if best is None or gap < best[0]:
            best = (gap, rname, hit)
    if best is None:
        print(f"   {dname}: no rocker object x-z overlaps it at any sweep angle")
        continue
    gap, rname, hit = best
    print(
        f"   {dname}: min y gap {gap:.2f} mm to '{rname}' "
        f"(x-z overlap at {len(hit)} of {len(SWEEP_DEG)} angles)"
    )
    if gap < GAP_LIMIT:
        flagged.append((dname, rname, round(gap, 2)))

# Bound that does not depend on the 3-degree sampling: smallest y gap over ALL detail/rocker pairs.
all_pairs = []
for dname in details:
    _, dmn, dmx = data[dname]
    for rname in rockers:
        _, rmn, rmx = data[rname]
        all_pairs.append((max(dmn.y - rmx.y, rmn.y - dmx.y), dname, rname))
close = [(g, d, r) for g, d, r in all_pairs if g < GAP_LIMIT]
print(
    f"\npairs with y gap < {GAP_LIMIT} mm (any x-z): {len(close)}; "
    f"checked at 0.1 deg steps over -15..15:"
)
fine_hits = []
for g, d, r in close:
    dpts, dmn, dmx = data[d]
    rpts = data[r][0]
    hit = False
    for k in range(301):
        deg = -15 + 0.1 * k
        R = (
            Matrix.Translation(pivot)
            @ Matrix.Rotation(math.radians(deg), 4, "Y")
            @ Matrix.Translation(-pivot)
        )
        pts = [R @ p for p in rpts]
        rmn, rmx = aabb(pts)
        if rmn.x <= dmx.x and rmx.x >= dmn.x and rmn.z <= dmx.z and rmx.z >= dmn.z:
            hit = True
            break
    if hit:
        fine_hits.append((round(g, 2), d, r))
print("    pairs that do x-z overlap at some 0.1 deg step:", fine_hits if fine_hits else "none")

print(f"\ndetails with y gap < {GAP_LIMIT} mm: ")
for f in flagged:
    print("   ", f)
if not flagged:
    print("    none")

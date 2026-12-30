"""Build the detailed V5 rover in Blender from parts.json. The README gives the command."""

import ctypes
import json
import math
import random
import sys
import time
from itertools import pairwise
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

STARTED = time.time()


def full_speed():
    """Windows slows programs without a window: a render took 6 minutes instead of 26 seconds."""
    if sys.platform != "win32":
        return
    kernel = ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.SetProcessInformation.argtypes = [
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_ulong,
    ]
    off = (ctypes.c_ulong * 3)(1, 1, 0)  # version 1, control execution speed, throttling off
    kernel.SetProcessInformation(kernel.GetCurrentProcess(), 4, off, ctypes.sizeof(off))


full_speed()


def say(*words):
    print("STEP", round(time.time() - STARTED, 1), *words, flush=True)


def side_span(s, base, a, b):
    """The y range from `base + a` to `base + b`, mirrored for the right side (s = -1)."""
    return (base + a, base + b) if s > 0 else (-base - b, -base - a)


HERE = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
SHOTS = sys.argv[sys.argv.index("--") + 2].split(",")
DATA = json.loads((HERE / "parts.json").read_text(encoding="utf-8"))
H = DATA["shell"]
K = 0.001
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def mat(name, rgb, metal=0.0, rough=0.5, coat=0.0, bump=0.0, scale=400.0, emit=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n, links = m.node_tree.nodes, m.node_tree.links
    b = n["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = 0.12
    if emit:
        b.inputs["Emission Color"].default_value = (*rgb, 1)
        b.inputs["Emission Strength"].default_value = emit
    if bump:
        t = n.new("ShaderNodeTexNoise")
        t.inputs["Scale"].default_value = scale
        t.inputs["Detail"].default_value = 4
        c = n.new("ShaderNodeTexCoord")
        u = n.new("ShaderNodeBump")
        u.inputs["Strength"].default_value = bump
        u.inputs["Distance"].default_value = 0.0006
        links.new(c.outputs["Object"], t.inputs["Vector"])
        links.new(t.outputs["Fac"], u.inputs["Height"])
        links.new(u.outputs["Normal"], b.inputs["Normal"])
    return m


WHITE = (0.80, 0.82, 0.83)
AMBER, GRAPH = (0.80, 0.30, 0.012), (0.022, 0.026, 0.031)
L = dict(
    paint=mat("Frame graphite", GRAPH, 0.3, 0.42, 0.2, 0.15, 900),
    shell=mat("Cover cool white", WHITE, 0, 0.30, 0.7, 0.03, 700),
    alloy=mat("Machined alloy", (0.52, 0.55, 0.58), 1, 0.3, 0, 0.08, 1200),
    steel=mat("Steel", (0.42, 0.44, 0.46), 1, 0.24),
    tyre=mat("Tyre", (0.014, 0.014, 0.015), 0, 0.86, 0, 0.5, 260),
    cell=mat("Cells", (0.04, 0.2, 0.52), 0, 0.35),
    board=mat("Board", (0.01, 0.16, 0.06), 0, 0.5),
    dark=mat("Dark box", (0.03, 0.034, 0.04), 0.2, 0.48, 0, 0.2, 900),
    tank=mat("Tank", (0.35, 0.62, 0.74), 0, 0.3),
    rubber=mat("Rubber", (0.012, 0.012, 0.013), 0, 0.75),
    white=mat("White", (0.8, 0.8, 0.77), 0, 0.4),
    yellow=mat("E-stop base", (0.85, 0.55, 0.01), 0, 0.4),
    red=mat("E-stop", (0.6, 0.008, 0.006), 0, 0.28, 0.5),
    glass=mat("Lens glass", (0.004, 0.005, 0.008), 0, 0.05, 1),
    light=mat("Status light", (0.35, 0.95, 0.5), 0, 0.3, 0, 0, 1, 2.2),
    sill=mat("Satin graphite", (0.03, 0.034, 0.04), 0.2, 0.36, 0.4),
    visor=mat("Gloss black", (0.006, 0.007, 0.009), 0, 0.08, 1),
    amber=mat("Accent", AMBER, 0, 0.35, 0.5),
)


def put(ob, look, group):
    group.objects.link(ob)
    ob.data.materials.append(L[look])
    return ob


def bevel(ob, w, seg=3):
    b = ob.modifiers.new("Bevel", "BEVEL")
    b.width = w
    b.segments = seg
    b.limit_method = "ANGLE"
    b.angle_limit = math.radians(40)
    for p in ob.data.polygons:
        p.use_smooth = True
    n = ob.modifiers.new("Normals", "WEIGHTED_NORMAL")
    n.keep_sharp = False


def box(name, x, y, z, look, g, r=2.0):
    s = [x[1] - x[0], y[1] - y[0], z[1] - z[0]]
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=[v * K for v in s], verts=bm.verts)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = put(bpy.data.objects.new(name, me), look, g)
    ob.location = [(a[0] + a[1]) / 2 * K for a in (x, y, z)]
    if r:
        bevel(ob, min(r, min(s) * 0.3) * K)
    return ob


ROT = dict(x=(0, math.pi / 2, 0), y=(math.pi / 2, 0, 0), z=(0, 0, 0))


def cyl(name, axis, c, r, ln, look, g, seg=48, r2=None, soft=0.8):
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        segments=seg,
        radius1=r * K,
        radius2=(r if r2 is None else r2) * K,
        depth=ln * K,
    )
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = put(bpy.data.objects.new(name, me), look, g)
    ob.location = [v * K for v in c]
    ob.rotation_euler = ROT[axis]
    if soft:
        bevel(ob, min(soft, ln * 0.3, r * 0.3) * K, 2)
    return ob


def lathe(name, prof, look, g, seg=72):
    """Turn (radius, width) points about the wheel axis (y)."""
    bm = bmesh.new()
    rings = [
        [bm.verts.new((r * K * math.cos(a), w * K, r * K * math.sin(a))) for r, w in prof]
        for a in (2 * math.pi * i / seg for i in range(seg))
    ]
    for i in range(seg):
        a, b = rings[i], rings[(i + 1) % seg]
        for j in range(len(prof) - 1):
            bm.faces.new((a[j], b[j], b[j + 1], a[j + 1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    ob = put(bpy.data.objects.new(name, me), look, g)
    m = ob.modifiers.new("Edges", "EDGE_SPLIT")
    m.split_angle = math.radians(38)
    return ob


def wheel(p, g):
    c, R, W, s = p["c"], p["r"], p["len"], 1 if p["c"][1] > 0 else -1
    hw = W / 2
    obs = []
    base = R - 7
    obs.append(
        lathe(
            p["name"],
            [
                (60, -hw + 5),
                (66, -hw + 1),
                (80, -hw),
                (base - 9, -hw + 1.5),
                (base - 2, -hw + 6),
                (base, -hw + 13),
                (base, hw - 13),
                (base - 2, hw - 6),
                (base - 9, hw - 1.5),
                (80, hw),
                (66, hw - 1),
                (60, hw - 5),
            ],
            "tyre",
            g,
        )
    )
    bm = bmesh.new()
    N = 20
    for i in range(N):
        for q in (1, -1):
            a = 2 * math.pi * (i + (0 if q > 0 else 0.5)) / N
            r = bmesh.ops.create_cube(bm, size=1)["verts"]
            M = (
                Matrix.Rotation(-a, 4, "Y")
                @ Matrix.Translation(((R - 5.2) * K, q * W * 0.245 * K, 0))
                @ Matrix.Rotation(q * math.radians(24), 4, "X")
                @ Matrix.Diagonal((9.6 * K, W * 0.5 * K, 11 * K, 1))
            )
            bmesh.ops.transform(bm, matrix=M, verts=r)
    me = bpy.data.meshes.new("tread")
    bm.to_mesh(me)
    bm.free()
    t = put(bpy.data.objects.new(p["name"] + " tread", me), "tyre", g)
    bevel(t, 1.4 * K, 2)
    obs.append(t)
    f = s * hw
    dish = [(61, -f * 0.8), (61, f - s * 2), (59, f - s * 0.8), (56, f - s * 2.5)]
    dish += [(54, f - s * 13), (20, f - s * 11), (0.01, f - s * 11)]
    obs.append(lathe("rim", dish, "sill", g))
    back = [(61, -f * 0.8), (55, -s * (hw - 8)), (0.01, -s * (hw - 8))]
    obs.append(lathe("rim back", back, "paint", g))
    ring = [(57.2, f - s * 0.9), (57.2, f + s * 0.2), (59.2, f + s * 0.2), (59.2, f - s * 0.9)]
    obs.append(lathe("ring", ring, "amber", g))
    bm = bmesh.new()
    for k in range(5):  # five pairs of machined spokes
        for lean in (-1, 1):
            a = 2 * math.pi * k / 5
            v = bmesh.ops.create_cube(bm, size=1)["verts"]
            for q in v:  # narrower at the rim, and sloping in towards the hub
                q.co.z *= 1.0 if q.co.x < 0 else 0.7
                q.co.y += -s * 0.25 if q.co.x < 0 else 0
            m = Matrix.Rotation(-a - lean * 0.17, 4, "Y") @ Matrix.Translation((35 * K, 0, 0))
            m = Matrix.Translation((0, (f - s * 6.5) * K, 0)) @ m
            bmesh.ops.transform(bm, matrix=m @ Matrix.Diagonal((41 * K, 6 * K, 7 * K, 1)), verts=v)
    me = bpy.data.meshes.new("spokes")
    bm.to_mesh(me)
    bm.free()
    spokes = put(bpy.data.objects.new("spokes", me), "alloy", g)
    bevel(spokes, 1.2 * K, 2)
    obs.append(spokes)
    obs.append(cyl("hub cap", "y", (0, f - s * 5.6, 0), 16, 10, "sill", g, 56, soft=2))
    obs.append(cyl("hub badge", "y", (0, f - s * 0.6, 0), 7, 0.8, "amber", g, 40, soft=0.2))
    for o in obs:
        o.location = Vector(o.location) + Vector([v * K for v in c])


def rolled(d, r):
    """How far a rounded edge of radius r has fallen away at distance d from its end."""
    return r - math.sqrt(max(0.0, r * r - (r - d) ** 2)) if d < r else 0.0


def roof_z(x):
    line = H["line"]
    for (xa, za), (xb, zb) in pairwise(line):
        if xa <= x <= xb:
            return za + (zb - za) * (x - xa) / (xb - xa)
    return line[0][1] if x < line[0][0] else line[-1][1]


def half_width(x):
    return H["y1"] - max(
        rolled(x - H["x0"], H["plan"]["tail"]), rolled(H["x1"] - x, H["plan"]["nose"])
    )


SILL, STRIPE = 294, 296.5  # the graphite lower band of the cover, and the amber line above it


def cover_ring(x, foot):
    """One cross-section of the cover, right foot round to left foot, always with 26 points."""
    w = half_width(x)
    top = (
        roof_z(x) - rolled(x - H["x0"], H["roll"]["tail"]) - rolled(H["x1"] - x, H["roll"]["nose"])
    )
    e = min(H["edge"], (top - foot) * 0.75)
    side = [(w, foot), (w, max(foot, SILL)), (w, max(foot, STRIPE))]
    arc = [(k * math.pi / 2) / 9 for k in range(10)]
    side += [(w - e + e * math.cos(a), top - e + e * math.sin(a)) for a in arc]
    return [(x, -y, z) for y, z in side] + [(x, y, z) for y, z in reversed(side)]


def cuts_mesh(name, g, blocks):
    """Boxes to cut from the cover: (centre, size, lean) in mm, leaning about the y axis."""
    bm = bmesh.new()
    for c, size, lean in blocks:
        v = bmesh.ops.create_cube(bm, size=1)["verts"]
        m = Matrix.Translation([q * K for q in c]) @ Matrix.Rotation(lean, 4, "Y")
        bmesh.ops.transform(bm, matrix=m @ Matrix.Diagonal([q * K for q in size] + [1]), verts=v)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(L["rubber"])
    ob = bpy.data.objects.new(name, me)
    g.objects.link(ob)
    ob.hide_render = ob.hide_viewport = True
    return ob


def light_line(name, x_at, z, half, look, g, r=1.1):
    """A thin light that follows the curved edge of the cover."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = "3D", r * K, 3, True
    sp = cu.splines.new("POLY")
    ys = [half * (k / 24 - 1) for k in range(49)]
    sp.points.add(len(ys) - 1)
    for q, y in zip(sp.points, ys, strict=True):
        q.co = (x_at(y) * K, y * K, z * K, 1)
    cu.materials.append(L[look])
    g.objects.link(bpy.data.objects.new(name, cu))


def edge_x(y, nose):
    """Where the cover's plan outline is, at sideways position y."""
    end, r = (H["x1"], H["plan"]["nose"]) if nose else (H["x0"], H["plan"]["tail"])
    over = abs(y) - (H["y1"] - r)
    d = r - math.sqrt(max(0.0, r * r - over * over)) if over > 0 else 0.0
    return end - d if nose else end + d


def cover(g):
    """The one-piece cover, lofted along the roof line that model.mjs checks."""
    x0, x1, front = H["x0"], H["x1"], H["front"]
    near = [0, 0.4, 1.2, 2.5, 4.5, 7, 10, 14, 19, 24]
    far = [0, 0.3, 0.9, 2, 3.5, 5, 8, 13, 20, 29, 40, 55]
    xs = {round(x0 + d, 3) for d in near} | {round(x1 - d, 3) for d in far}
    xs |= {round(q[0], 3) for q in H["line"]}
    rings = [cover_ring(x, H["z0"] + 3) for x in sorted(xs) if x <= front]
    step = len(rings) - 1
    rings += [cover_ring(x, H["chin"] - H["wall"]) for x in sorted(xs) if x >= front]
    bm = bmesh.new()
    vs = [[bm.verts.new([q * K for q in p]) for p in ring] for ring in rings]
    n = len(vs[0])
    looks = ["shell", "sill", "amber", "visor"]
    for i in range(len(vs) - 1):
        for k in range(n):
            a, b = k, (k + 1) % n
            f = bm.faces.new((vs[i][a], vs[i][b], vs[i + 1][b], vs[i + 1][a]))
            band = min(k, n - 2 - k)
            f.material_index = 3 if i == step else band + 1 if band in (0, 1) and i < step else 0
    for ring in (vs[0], vs[-1]):  # the tail panel, in three bands, and the nose tip
        for k in range(n // 2 - 1):
            f = bm.faces.new((ring[k], ring[k + 1], ring[n - 2 - k], ring[n - 1 - k]))
            f.material_index = k + 1 if ring is vs[0] and k < 2 else 0
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-7)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("cover")
    bm.to_mesh(me)
    bm.free()
    for q in me.polygons:
        q.use_smooth = True
    ob = bpy.data.objects.new("Moulded cover", me)
    g.objects.link(ob)
    for q in looks:
        me.materials.append(L[q])
    top, w = H["top"], 1.6
    hx, hy = (-86, 34), 58
    blocks = [(((hx[0] + hx[1]) / 2, y, top), (hx[1] - hx[0] + w, w, 5), 0) for y in (-hy, hy)]
    blocks += [((x, 0, top), (w, 2 * hy, 5), 0) for x in hx]
    vents = H["vents"]
    for v in (vents["fan"], vents["front"]):
        for k in range(v["n"]):
            for side in (1, -1):
                at = (v["x"] + k * v["pitch"], side * H["y1"], v["z"])
                blocks.append((at, (v["w"], 9, v["h"]), math.radians(v["lean"])))
    tail = vents["tail"]
    blocks += [((x0, 0, z), (9, 2 * tail["half"], tail["h"]), 0) for z in tail["z"]]
    m = ob.modifiers.new("Cuts", "BOOLEAN")
    m.object, m.operation, m.solver = cuts_mesh("cover cuts", g, blocks), "DIFFERENCE", "EXACT"
    m.use_self, m.material_mode = True, "TRANSFER"
    ob.modifiers.new("Split", "EDGE_SPLIT").split_angle = math.radians(35)
    seal = (H["x0"] + 4, front - 2)
    box("cover seal", seal, (-H["y1"] + 3, H["y1"] - 3), (272, 275.4), "rubber", g, 0.6)
    for y in (-34, 34):  # flush quarter-turn latches
        cyl("hatch latch", "z", (22, y, top + 0.1), 7, 1.2, "sill", g, 40, soft=0.4)
        box("latch slot", (17, 27), (y - 0.9, y + 0.9), (top + 0.5, top + 0.95), "rubber", g, 0)
    light_line("status light", lambda y: edge_x(y, True) + 0.1, 331.5, 82, "light", g)
    light_line("tail light", lambda y: edge_x(y, False) - 0.1, 384, 84, "red", g)
    for s in (1, -1):
        for x in (-262, -90, 82, 236):
            at = (x, s * (H["y1"] + 0.1), 284)
            cyl("flush fastener", "y", at, 5, 1.2, "alloy", g, 32, soft=0.4)
        cu = bpy.data.curves.new("name", "FONT")
        cu.body, cu.size, cu.extrude, cu.space_character = "AGRIROVER", 0.024, 0.0002, 1.45
        cu.align_x = cu.align_y = "CENTER"
        cu.materials.append(L["sill"])
        t = bpy.data.objects.new("name plate", cu)
        g.objects.link(t)
        t.location = (-150 * K, s * (H["y1"] + 0.15) * K, 322 * K)
        t.rotation_euler = (math.pi / 2, 0, math.pi if s > 0 else 0)


def fins(p, g):
    """The separate cooling fins inside one fin block of the model."""
    top = "top" in p["name"]
    spec = DATA["fins"]["drives" if "motor drive" in p["name"] else "compute"][1 if top else 0]
    count, span = spec["n"] if top else spec["n"] // 2, p["y"] if top else p["z"]
    for k in range(count):
        c = span[0] + (span[1] - span[0]) * (k + 0.5) / count
        slot = (c - 0.75, c + 0.75)
        box("fin", p["x"], slot if top else p["y"], p["z"] if top else slot, "alloy", g, 0.3)


def slab(name, outline, y, look, g, soft):
    """A flat plate cut to an outline of (x, z) points, y[0] to y[1] thick."""
    bm = bmesh.new()
    a, b = ([bm.verts.new((x * K, q * K, z * K)) for x, z in outline] for q in y)
    bm.faces.new(a)
    bm.faces.new(b[::-1])
    for i in range(len(a)):
        k = (i + 1) % len(a)
        bm.faces.new((a[i], b[i], b[k], a[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = put(bpy.data.objects.new(name, me), look, g)
    if soft:
        bevel(ob, soft * K, 2)
    return ob


def rounded(x, z, r, steps=8):
    """A rectangle with rounded corners, as (x, z) points."""
    out = []
    for cx, cz, a0 in ((1, 1, 0), (0, 1, 90), (0, 0, 180), (1, 0, 270)):
        px, pz = x[cx] + (-r if cx else r), z[cz] + (-r if cz else r)
        for k in range(steps + 1):
            a = math.radians(a0 + 90 * k / steps)
            out.append((px + r * math.cos(a), pz + r * math.sin(a)))
    return out


def rocker(p, s, g):
    """A rocker beam with the pockets that model.mjs lists, and its bolts and caps."""
    f = s * 124
    ob = slab(p["name"], rounded(p["x"], p["z"], 16), p["y"], "sill", g, 1.2)
    pockets = p.get("pockets", [])
    if pockets:
        bm = bmesh.new()
        for q in pockets:
            y = side_span(s, 124, -q["deep"], 4)
            pts = rounded(q["x"], q["z"], q["r"])
            a, b = ([bm.verts.new((u * K, w * K, v * K)) for u, v in pts] for w in y)
            bm.faces.new(a)
            bm.faces.new(b[::-1])
            for i in range(len(a)):
                k = (i + 1) % len(a)
                bm.faces.new((a[i], b[i], b[k], a[k]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new("beam cuts")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(L["alloy"])
        cut = bpy.data.objects.new("beam cuts", me)
        g.objects.link(cut)
        cut.hide_render = cut.hide_viewport = True
        m = ob.modifiers.new("Pockets", "BOOLEAN")
        m.object, m.operation, m.solver, m.material_mode = cut, "DIFFERENCE", "EXACT", "TRANSFER"
    cyl("pivot cap", "y", (0, f + s * 2, 215), 20, 5, "sill", g, 64, soft=1.5)
    cyl("pivot ring", "y", (0, f + s * 4.4, 215), 14, 0.8, "amber", g, 64, soft=0.2)
    cyl("pivot bolt", "y", (0, f + s * 5, 215), 9, 3, "steel", g, 6)
    cyl("bar pin cap", "y", (120, f + s * 1, 215), 11, 4, "rubber", g)
    for e in (-170, 170):
        for dx in (-8, 8):
            cyl("bracket bolt", "y", (e + dx, f + s * 1, 205), 3.6, 2, "steel", g, 24, soft=0.4)


def rover(parts, g, skin=True, hide=()):
    for p in parts:
        n = p["name"]
        if p["look"] == "shell" or any(h in n for h in hide):
            continue
        if n.startswith("wheel"):
            wheel(p, g)
            continue
        if n.startswith("rocker beam"):
            rocker(p, 1 if p["y"][0] > 0 else -1, g)
            continue
        if n in ("front bay end wall", "rear bay end wall", "scan bar"):
            p = {**p, "look": "sill"}
        if p["look"] == "fins":
            fins(p, g)
            continue
        if n == "lidar":
            cyl("lidar base", "z", (284, 0, 287), 21, 14, "paint", g)
            cyl("lidar window", "z", (284, 0, 303), 20, 18, "glass", g, 64)
            cyl("lidar cap", "z", (284, 0, 318), 21, 12, "paint", g)
            continue
        if n == "e-stop button":
            x, y, z = p["c"][0], p["c"][1], p["c"][2] + p["len"] / 2
            cyl("e-stop collar", "z", (x, y, z - 21), 25, 6, "yellow", g, 64, 23)
            cyl("e-stop stem", "z", (x, y, z - 16), 12, 10, "steel", g)
            cyl("e-stop button", "z", (x, y, z - 6), 20, 12, "red", g, 64, 18.5, 3)
            continue
        if p["kind"] == "box":
            box(
                n,
                p["x"],
                p["y"],
                p["z"],
                p["look"],
                g,
                11
                if n in ("scan bar", "bumper")
                else 5
                if n in ("compute box", "motor drive box")
                else 1.6,
            )
        else:
            cyl(n, p["axis"], p["c"], p["r"], p["len"], p["look"], g)
        if n.startswith("camera"):
            y = sum(p["y"]) / 2
            cyl("lens ring", "z", (295, y, 137.4), 8, 3, "alloy", g)
            cyl("lens", "z", (295, y, 136.6), 6, 3, "glass", g)
    for s in (1, -1):
        if ("right" if s < 0 else "left") in hide:
            continue
        yy = (97, 99.5) if s > 0 else (-99.5, -97)
        box("bar boot", (103, 137), yy, (171, 259), "rubber", g, 1)
        for x in (-262, -205, -140, -75, 75, 150, 205, 262):
            for z in (160, 262):
                cyl("plate screw", "y", (x, s * 98.6, z), 3, 2, "steel", g, 20, soft=0.3)
    if skin:
        cover(g)
    if not hide:
        cyl("charge port", "x", (-276, 60, 253), 11, 4, "dark", g)
        cyl("charge pin ring", "x", (-277.5, 60, 253), 7, 2, "amber", g)


def col(name):
    c = bpy.data.collections.new(name)
    scene.collection.children.link(c)
    return c


def soil_mat():
    m = bpy.data.materials.new("Soil")
    m.use_nodes = True
    n, links = m.node_tree.nodes, m.node_tree.links
    b = n["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.95
    c = n.new("ShaderNodeTexCoord")
    t = n.new("ShaderNodeTexNoise")
    t.inputs["Scale"].default_value = 9
    t.inputs["Detail"].default_value = 12
    r = n.new("ShaderNodeValToRGB")
    r.color_ramp.elements[0].position = 0.32
    r.color_ramp.elements[0].color = (0.035, 0.016, 0.008, 1)
    r.color_ramp.elements[1].position = 0.7
    r.color_ramp.elements[1].color = (0.19, 0.095, 0.048, 1)
    f = n.new("ShaderNodeTexNoise")
    f.inputs["Scale"].default_value = 160
    f.inputs["Detail"].default_value = 8
    u = n.new("ShaderNodeBump")
    u.inputs["Strength"].default_value = 0.7
    u.inputs["Distance"].default_value = 0.004
    links.new(c.outputs["Object"], t.inputs["Vector"])
    links.new(c.outputs["Object"], f.inputs["Vector"])
    links.new(t.outputs["Fac"], r.inputs["Fac"])
    links.new(r.outputs["Color"], b.inputs["Base Color"])
    links.new(f.outputs["Fac"], u.inputs["Height"])
    links.new(u.outputs["Normal"], b.inputs["Normal"])
    return m


SOIL = soil_mat()
rng = random.Random(7)


def ground(g):
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=260, y_segments=260, size=2.4)
    for v in bm.verts:
        x, y = v.co.x, v.co.y
        q = Vector((x * 5, y * 5, 0))
        h = 0.010 * noise.fractal(q * 0.8, 0.9, 2.1, 4) + 0.011 * noise.fractal(q * 4, 0.6, 2.1, 5)
        track = min(1, max(0, (abs(abs(y) - 0.168) - 0.035) / 0.07))
        near = min(1, max(0, (max(abs(x) - 0.33, abs(y) - 0.24)) / 0.5))
        v.co.z = h * (0.10 + 0.9 * track) * (0.45 + 0.9 * near) - (0.004 if track == 0 else 0)
    me = bpy.data.meshes.new("soil")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(SOIL)
    o = bpy.data.objects.new("soil", me)
    g.objects.link(o)
    for p in me.polygons:
        p.use_smooth = True
    clods = []
    for k in range(5):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1)
        for v in bm.verts:
            v.co *= (
                1
                + 0.45 * noise.noise(v.co * 1.3 + Vector((k * 7, 0, 0)))
                + 0.15 * noise.noise(v.co * 4)
            )
        m = bpy.data.meshes.new("clod")
        bm.to_mesh(m)
        bm.free()
        m.materials.append(SOIL)
        clods.append(m)
    for _ in range(1800):
        x, y = rng.uniform(-2.2, 2.2), rng.uniform(-2.2, 2.2)
        if abs(abs(y) - 0.168) < 0.06:
            continue
        r = 0.0025 + 0.014 * rng.random() ** 5
        o = bpy.data.objects.new("clod", rng.choice(clods))
        g.objects.link(o)
        o.scale = (r, r * rng.uniform(0.7, 1), r * 0.7)
        o.rotation_euler = [rng.uniform(0, 6) for _ in range(3)]
        o.location = (x, y, r * 0.2)


def area(name, loc, size, power, rgb=(1, 1, 1), at=(0, 0, 0.2)):
    d = bpy.data.lights.new(name, "AREA")
    d.size = size
    d.energy = power
    d.color = rgb
    o = bpy.data.objects.new(name, d)
    scene.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(at) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


park, field, probing, cut = col("Rover"), col("Field"), col("Probing view"), col("Soil section")
say("start")
rover(DATA["park"], park, True)
say("rover")
rover(DATA["probe"], probing, False, ("right", "wiper cartridge", "bar boot"))
ground(field)
say("ground")
b = box("soil block", (-520, 520), (3, 420), (-190, 0), "dark", cut, 0)
b.data.materials.clear()
b.data.materials.append(SOIL)
w = bpy.data.worlds.new("Sky")
scene.world = w
w.use_nodes = True
n, links = w.node_tree.nodes, w.node_tree.links
c = n.new("ShaderNodeTexCoord")
x = n.new("ShaderNodeSeparateXYZ")
r = n.new("ShaderNodeValToRGB")
e = r.color_ramp.elements
e[0].position = 0.0
e[0].color = (0.80, 0.80, 0.78, 1)
e[1].position = 0.55
e[1].color = (0.24, 0.42, 0.72, 1)
k = e.new(0.06)
k.color = (0.86, 0.80, 0.70, 1)
links.new(c.outputs["Generated"], x.inputs["Vector"])
links.new(x.outputs["Z"], r.inputs["Fac"])
links.new(r.outputs["Color"], n["Background"].inputs["Color"])
n["Background"].inputs["Strength"].default_value = 0.55
d = bpy.data.lights.new("Sun", "SUN")
d.energy = 2.7
d.angle = 0.02
d.color = (1, 0.93, 0.82)
sun = bpy.data.objects.new("Sun", d)
scene.collection.objects.link(sun)
sun.rotation_euler = (math.radians(47), 0, math.radians(38))
soft = area("Soft box", (0.4, -2.0, 1.9), 1.6, 20)
area("Rim", (-1.8, 1.4, 1.3), 0.8, 22)

Q = float(sys.argv[sys.argv.index("--") + 3]) if len(sys.argv) > sys.argv.index("--") + 3 else 1.0
dev = "CPU"
scene.render.engine = "CYCLES"
scene.cycles.device = dev
scene.cycles.use_auto_tile, scene.cycles.tile_size = True, 512
scene.cycles.samples = int(40 * Q) + 8
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.04
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 4
scene.cycles.caustics_reflective = scene.cycles.caustics_refractive = False
scene.render.resolution_percentage = int(100 * Q)
scene.view_settings.view_transform = "AgX"
scene.view_settings.exposure = -0.12
scene.view_settings.look = "AgX - Medium High Contrast"
scene.render.image_settings.file_format = "PNG"
cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
scene.collection.objects.link(cam)
scene.camera = cam


def shoot(
    name, loc, at, lens=60, res=(1350, 900), show=(park, field), ortho=None, fstop=None, up="Y"
):
    for g in (park, field, probing, cut):
        g.hide_render = g not in show
    cam.location = loc
    cam.rotation_euler = (Vector(at) - Vector(loc)).to_track_quat("-Z", up).to_euler()
    cam.data.lens = lens
    cam.data.type = "ORTHO" if ortho else "PERSP"
    cam.data.ortho_scale = ortho or 1
    cam.data.dof.use_dof = bool(fstop)
    cam.data.dof.focus_distance = (Vector(at) - Vector(loc)).length - 0.12
    cam.data.dof.aperture_fstop = fstop or 8
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.filepath = str(HERE.parent / "pictures" / f"{name}.png")
    bpy.ops.render.render(write_still=True)


S = dict(
    front=lambda: shoot("front", (1.18, -1.02, 0.60), (0.0, 0.0, 0.205), 62, fstop=9),
    side=lambda: shoot("side", (0.35, -2.6, 0.36), (0.0, 0, 0.215), 105, fstop=9),
    rear=lambda: shoot("rear", (-1.12, -1.02, 0.72), (0, 0, 0.2), 62, fstop=9),
    top=lambda: shoot("top", (0, 0, 3), (0, 0, 0), res=(1350, 900), ortho=0.80),
    probing=lambda: shoot(
        "probing", (0.0, -3, 0.17), (0, 0, 0.17), res=(1350, 900), ortho=0.98, show=(probing, cut)
    ),
)

T0 = time.time()
print("DEVICE", dev, flush=True)
for s in SHOTS:
    if s in S:
        S[s]()
        print("DONE", s, round(time.time() - T0), flush=True)
if "save" in SHOTS:
    cam.data.type = "PERSP"
    park.hide_render = field.hide_render = False
    probing.hide_render = cut.hide_render = True
    probing.hide_viewport = cut.hide_viewport = True
    bpy.context.preferences.filepaths.save_version = 0  # no .blend1 backup
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE / "agrirover_v5.blend"))
    bpy.ops.object.select_all(action="DESELECT")
    for o in park.objects:
        if not o.hide_viewport:
            o.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str(HERE / "agrirover_v5.glb"), use_selection=True, export_apply=True
    )

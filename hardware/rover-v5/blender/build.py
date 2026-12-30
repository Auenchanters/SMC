"""Build the detailed V5 rover in Blender from parts.json. The README gives the command."""

import json
import math
import random
import sys
import time
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

STARTED = time.time()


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


AMBER, GRAPH = (0.80, 0.30, 0.012), (0.022, 0.026, 0.031)
L = dict(
    paint=mat("Frame graphite", GRAPH, 0.3, 0.42, 0.2, 0.15, 900),
    shell=mat("Cover amber", AMBER, 0, 0.34, 0.6, 0.05, 700),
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
    obs.append(
        lathe(
            "rim",
            [
                (61, s * -hw * 0.8),
                (61, f - s * 3),
                (58, f - s * 1),
                (55, f - s * 3),
                (53, f - s * 11),
                (24, f - s * 7),
                (22, f - s * 2),
                (0.01, f - s * 2),
            ],
            "alloy",
            g,
        )
    )
    obs.append(
        lathe(
            "rim back",
            [(61, -s * hw * 0.8), (55, -s * (hw - 8)), (0.01, -s * (hw - 8))],
            "paint",
            g,
        )
    )
    obs.append(
        lathe(
            "ring",
            [(56.6, f - s * 0.9), (56.6, f + s * 0.3), (59.4, f + s * 0.3), (59.4, f - s * 0.9)],
            "amber",
            g,
        )
    )
    obs.append(cyl("hub cap", "y", (0, f - s * 2.6, 0), 17, 5, "paint", g))
    for k in range(6):
        a = k * math.pi / 3 + 0.3
        obs.append(
            cyl(
                "wheel bolt",
                "y",
                (39 * math.cos(a), f - s * 7.5, 39 * math.sin(a)),
                4,
                5,
                "steel",
                g,
                6,
                soft=0.4,
            )
        )
        a += math.pi / 6
        obs.append(
            cyl(
                "hub pocket",
                "y",
                (39 * math.cos(a), f - s * 9.2, 39 * math.sin(a)),
                8,
                2,
                "paint",
                g,
                28,
                soft=0.3,
            )
        )
    for o in obs:
        o.location = Vector(o.location) + Vector([v * K for v in c])


def cutter(name, x, y, z, g):
    o = box(name, x, y, z, "dark", g, 0)
    o.hide_render = True
    o.hide_viewport = True
    o.display_type = "WIRE"
    return o


def cover(g):
    """One-piece moulded cover: the checked outline, softened, with real cut lines."""
    prof = [
        (H["x0"], 275),
        (H["x0"], H["top"]),
        (H["bend"], H["top"]),
        (H["x1"], H["nose"]),
        (H["x1"], H["chin"]),
        (H["front"] + 3, H["chin"]),
        (H["front"] + 3, 275),
    ]
    bm = bmesh.new()
    A = [bm.verts.new((x * K, -H["y1"] * K, z * K)) for x, z in prof]
    B = [bm.verts.new((x * K, H["y1"] * K, z * K)) for x, z in prof]
    n = len(prof)
    bm.faces.new(A)
    bm.faces.new(B[::-1])
    for i in range(n):
        bm.faces.new((A[i], A[(i + 1) % n], B[(i + 1) % n], B[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    lay = bm.edges.layers.float.new("bevel_weight_edge")
    for e in bm.edges:
        zs = [v.co.z / K for v in e.verts]
        e[lay] = 0.0 if max(zs) < 276 else (0.35 if max(zs) <= H["chin"] + 1 else 1.0)
    me = bpy.data.meshes.new("cover")
    bm.to_mesh(me)
    bm.free()
    ob = put(bpy.data.objects.new("Moulded cover", me), "shell", g)
    b = ob.modifiers.new("Soft edges", "BEVEL")
    b.width = 15 * K
    b.segments = 8
    b.limit_method = "WEIGHT"
    for p in me.polygons:
        p.use_smooth = True
    cuts = []
    T = H["top"]
    h = (-100, 62, -64, 64)
    w = 2.2
    d = 3
    for x, y in (
        ((h[0], h[1]), (h[2], h[2] + w)),
        ((h[0], h[1]), (h[3] - w, h[3])),
        ((h[0], h[0] + w), (h[2], h[3])),
        ((h[1] - w, h[1]), (h[2], h[3])),
    ):
        cuts.append((x, y, (T - d, T + 5)))
    Y = H["y1"]
    for s in (1, -1):
        side = (Y - 5, Y + 5) if s > 0 else (-Y - 5, -Y + 5)
        for i in range(6):
            cuts.append(((-252, -168), side, (308 + i * 13, 314 + i * 13)))
        for i in range(4):
            cuts.append(((172, 236), side, (294 + i * 13, 300 + i * 13)))
    cuts.append(((H["x1"] - 4, H["x1"] + 5), (-72, 72), (340, 358)))
    bm = bmesh.new()
    for x, y, z in cuts:
        v = bmesh.ops.create_cube(bm, size=1)["verts"]
        c = [(q[0] + q[1]) / 2 * K for q in (x, y, z)]
        bmesh.ops.transform(
            bm,
            matrix=Matrix.Translation(c)
            @ Matrix.Diagonal([(q[1] - q[0]) * K for q in (x, y, z)] + [1]),
            verts=v,
        )
    me = bpy.data.meshes.new("cuts")
    bm.to_mesh(me)
    bm.free()
    co = bpy.data.objects.new("cover cuts", me)
    g.objects.link(co)
    co.hide_render = True
    co.hide_viewport = True
    me.materials.append(L["rubber"])
    m = ob.modifiers.new("Cuts", "BOOLEAN")
    m.object = co
    m.operation = "DIFFERENCE"
    m.solver = "EXACT"
    m.use_self = True
    m.material_mode = "TRANSFER"
    e = ob.modifiers.new("Split", "EDGE_SPLIT")
    e.split_angle = math.radians(50)
    box(
        "cover seal",
        (H["x0"] + 2, H["front"] + 1),
        (-Y + 0.8, Y - 0.8),
        (272, 275.4),
        "rubber",
        g,
        0.6,
    )
    for y in (-40, 40):
        box("hatch latch", (52, 74), (y - 8, y + 8), (T - 1, T + 4), "paint", g, 2)
        cyl("latch screw", "z", (57, y, T + 4), 3, 1.4, "steel", g, 20, soft=0.3)
        box("hatch hinge", (-108, -92), (y - 11, y + 11), (T - 1, T + 3), "paint", g, 1.5)
    box("status light", (H["x1"] - 3.6, H["x1"] - 1.6), (-70, 70), (342, 356), "glass", g, 0.5)
    box(
        "status light strip",
        (H["x1"] - 1.8, H["x1"] - 0.8),
        (-62, 62),
        (347.5, 350.5),
        "light",
        g,
        0.4,
    )
    for s in (1, -1):
        for x in (-215, -60, 95, 225):  # over-centre clamps
            box("clamp", (x - 8, x + 8), side_span(s, Y, -0.5, 3.5), (262, 292), "alloy", g, 1.5)
            cyl("clamp pin", "x", (x, s * (Y + 3.5), 277), 2, 18, "steel", g, 16, soft=0.4)
        cu = bpy.data.curves.new("name", "FONT")
        cu.body = "AGRIROVER"
        cu.size = 0.040
        cu.extrude = 0.0003
        cu.align_x = "CENTER"
        cu.align_y = "CENTER"
        cu.space_character = 1.12
        t = bpy.data.objects.new("name plate", cu)
        g.objects.link(t)
        cu.materials.append(L["paint"])
        t.location = (-12 * K, s * (Y + 0.2) * K, 352 * K)
        t.rotation_euler = (math.pi / 2, 0, math.pi if s > 0 else 0)


def rover(parts, g, skin=True, hide=()):
    for p in parts:
        n = p["name"]
        if p["look"] == "shell" or any(h in n for h in hide):
            continue
        if n.startswith("wheel"):
            wheel(p, g)
            continue
        if n == "lidar":
            cyl("lidar base", "z", (284, 0, 287), 21, 14, "paint", g)
            cyl("lidar window", "z", (284, 0, 303), 20, 18, "glass", g, 64)
            cyl("lidar cap", "z", (284, 0, 318), 21, 12, "paint", g)
            continue
        if n == "e-stop button":
            cyl("e-stop stem", "z", (p["c"][0], p["c"][1], 429), 12, 10, "steel", g)
            cyl("e-stop collar", "z", (p["c"][0], p["c"][1], 425), 24, 3, "yellow", g)
            cyl("e-stop button", "z", (p["c"][0], p["c"][1], 439), 20, 14, "red", g, 64, 18.5, 3)
            continue
        if p["kind"] == "box":
            box(
                n,
                p["x"],
                p["y"],
                p["z"],
                p["look"],
                g,
                5 if n in ("scan bar", "bumper", "compute box", "motor drive box") else 1.6,
            )
        else:
            cyl(n, p["axis"], p["c"], p["r"], p["len"], p["look"], g)
        if n.startswith("camera"):
            y = sum(p["y"]) / 2
            cyl("lens ring", "z", (295, y, 137.4), 8, 3, "alloy", g)
            cyl("lens", "z", (295, y, 136.6), 6, 3, "glass", g)
        if n.startswith("rocker beam"):
            s = 1 if p["y"][0] > 0 else -1
            f = s * 124
            for x in ((-150, -34), (34, 98)):
                box("beam pocket", x, side_span(s, 124, -0.6, 0.3), (199, 231), "paint", g, 0.2)
            cyl("pivot cap", "y", (0, f + s * 2, 215), 20, 5, "paint", g)
            cyl("pivot bolt", "y", (0, f + s * 5, 215), 8, 4, "steel", g, 6)
            cyl("bar pin cap", "y", (120, f + s * 1, 215), 11, 4, "rubber", g)
            for e in (-170, 170):
                for dx in (-8, 8):
                    cyl(
                        "bracket bolt",
                        "y",
                        (e + dx, f + s * 1.5, 205),
                        3.6,
                        3,
                        "steel",
                        g,
                        6,
                        soft=0.3,
                    )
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
        cyl("charge port", "x", (-288, 60, 292), 11, 4, "dark", g)
        cyl("charge pin ring", "x", (-289, 60, 292), 7, 2, "steel", g)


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
scene.cycles.samples = int(40 * Q) + 8
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.04
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 4
scene.cycles.caustics_reflective = scene.cycles.caustics_refractive = False
scene.render.resolution_percentage = int(100 * Q)
scene.view_settings.view_transform = "AgX"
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

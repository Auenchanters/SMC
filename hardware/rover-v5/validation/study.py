"""Repeatable engineering screens. All loads and acceptance assumptions are in the report."""

import csv
import json
import math
import subprocess
from pathlib import Path

import numpy as np
import plate
import ride

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[2] / "output/engineering"


def write(name, rows):
    with (OUT / f"{name}.csv").open("w", newline="", encoding="utf8") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def bending(raw):
    d = raw["D"]
    p = d["plate"]
    t0 = p["y1"] - p["y0"]
    wheel_n = raw["full"]["kg"] * 9.81 / 4
    arm = d["wheel"]["y"] - (p["y0"] + p["y1"]) / 2
    lateral = raw["TRACTION"]["muLoam"] * 2 * wheel_n
    skid = lateral * d["pivot"]["z"]
    # Vary how much of the overturning couple reaches this one sheet.
    level = arm * 2 * wheel_n
    severe = arm * 4 * wheel_n + skid
    cases = {
        "Side force only": (lateral, 0),
        "Level reaction": (0, level),
        "Half moment": (lateral, severe / 2),
        "Full moment": (lateral, severe),
        "Reverse moment": (lateral, -severe),
    }
    rows, contours = [], {}
    for braced in (False, True):
        for h in (8, 4, 2):
            mesh = plate.plate(d, h, braced)
            for case, (force, moment) in cases.items():
                for t in [t0, 5]:
                    disp, vm = plate.evaluate(mesh, t0, t, force, moment)
                    peak = abs(disp).max()
                    row = dict(
                        boundary="Braced" if braced else "Window",
                        h=h,
                        t=t,
                        load=case,
                        N=force,
                        Nmm=moment,
                        elements=len(vm),
                        w_mm=peak,
                        w_over_t=peak / t,
                        p95_MPa=np.percentile(vm, 95),
                        max_MPa=max(vm),
                        yield_ratio=240 / max(vm),
                        reaction_error=mesh["error"],
                    )
                    rows.append(row)
                    if h == 2 and t == t0 and not braced:
                        contours[case] = dict(w=disp.round(5).tolist(), vm=vm.round(2).tolist())
            if h == 2 and not braced:
                contours["nodes"] = np.column_stack((mesh["x"], mesh["z"])).round(3).tolist()
                contours["cells"] = mesh["cells"].tolist()
    write("plate", rows)
    return rows, contours


def stability(raw):
    d = raw["D"]
    cg = raw["full"]
    w = d["wheel"]
    dry = raw["LIFT"]["dryN"]
    cap = raw["LIFT"]["pushN"]
    states = []
    # Emptying the water tank changes both the normal force and centre of gravity.
    for drain in (0, 1):
        tank = next(row for row in raw["MASSES"] if "water tank" in row[0])
        mass = cg["kg"] - drain
        x, y, z = [(cg[key] * cg["kg"] - tank[i] * drain) / mass for i, key in enumerate("xyz", 2)]
        weight = mass * 9.81
        for mu in (0.2, 0.3, raw["TRACTION"]["muLoam"]):
            for slope in np.arange(0, 20.01, 0.25):
                a = math.radians(slope)
                normal = weight * math.cos(a)
                downhill = weight * math.sin(a)
                roll = normal * raw["TRACTION"]["crrLoam"]
                torque = (downhill + roll) * w["r"] / 4000
                for push in (0, 107.5, dry, cap):
                    # Probe is perpendicular to ground, reaction at x=y=0, zero lateral support.
                    remaining = normal - push
                    shear = mu * remaining - downhill
                    side = (remaining * w["y"] - normal * abs(y) - downhill * z) / 1000
                    fore = (remaining * w["x"] - normal * abs(x) - downhill * z) / 1000
                    states.append(
                        dict(
                            water_L=1 - drain,
                            mu=mu,
                            slope_deg=slope,
                            push_N=push,
                            normal_N=remaining,
                            hold_N=shear,
                            side_Nm=side,
                            fore_Nm=fore,
                            parked=bool(min(remaining, shear, side, fore) >= 0),
                            drive_reserve_N=mu * normal - roll - downhill,
                            drive_Nm_per_wheel=torque,
                        )
                    )
    write("traction", states)
    return states


def components(raw):
    d = raw["D"]
    b = d["beam"]
    t = b["wall"]
    h = b["h"]
    width = b["y1"] - b["y0"]
    mid = (b["y0"] + b["y1"]) / 2
    load = raw["full"]["kg"] * 9.81 / 4
    w = d["wheel"]
    torque = load * (3 * (w["y"] - mid) + raw["TRACTION"]["muLoam"] * d["pivot"]["z"])
    # Thin-wall estimates for the longest continuous rear hollow section only.
    length = max(
        right[0] - left[1] for left, right in zip(b["solid"], b["solid"][1:], strict=False)
    )
    j_closed = 4 * ((width - t) * (h - t)) ** 2 * t / (2 * (width + h - 2 * t))
    j_open = (h - t + 2 * (width - t)) * t**3 / 3
    twist = math.degrees(torque * length / (plate.E / (2 * (1 + plate.NU))))
    p = d["probe"]
    lift = raw["LIFT"]
    buckling = math.pi**2 * 196000 * (math.pi * p["needleR"] ** 4 / 4) / (2 * p["needle"]) ** 2
    clean = raw["CLEANING"]
    air_delta = clean["airP_startBarAbs"] - clean["airP_endBarAbs"]
    pulse = clean["airTankL"] * air_delta
    power = raw["ELECTRICAL"]
    peak = power["worstCaseCurrentA"]
    tank = raw["water"]
    sizes = [tank[i][1] - tank[i][0] for i in "xyz"]
    cells = raw["cells"]
    gaps = [
        min(np.diff(sorted({row["c"][axis] for row in cells})))
        - (cells[0]["len"] if axis == 0 else 2 * cells[0]["r"])
        for axis in range(3)
    ]
    return dict(
        water_tank_external_L=math.prod(sizes) / 1e6,
        water_tank_2mm_wall_L=math.prod(s - 4 for s in sizes) / 1e6,
        cell_gaps_mm=gaps,
        twist_closed_deg=twist / j_closed,
        twist_open_deg=twist / j_open,
        span_mm=length,
        needle_N=buckling,
        one_snag_ratio=buckling / (1.5 * lift["pushN"]),
        balanced_shock_ratio=3 * buckling / (1.5 * lift["pushN"]),
        load_margin_N=lift["pushN"] - lift["dryN"],
        geometric_tank_L=raw["air"],
        usable_L_at_1bar=raw["air"] * air_delta,
        one_pulse_L_at_1bar=pulse,
        two_pulse_recovery_s=2 * pulse / 8 * 60,
        peak_A=peak,
        peak_with_85pct_conversion_A=peak / 0.85,
        holdup_s_at_20W_85pct=power["holdupSupercapJ"] * 0.85 / 20,
        minimum_motor_ratio=min(m["haveNm"] / m["needNm"] for m in raw["lift"]["moves"]),
        min_pin_overlap_mm=min(c["pinInBeamMm"] for c in raw["articulation"]),
    )


def rainfall(d):
    """Incident water on projected areas only. No inference about ingress or seals."""
    s = d["shell"]
    vents = s["vents"]
    areas = {
        "plan rectangle": (s["x1"] - s["x0"]) * 2 * s["y1"],
        "one side gills": sum(v["n"] * v["h"] * v["w"] for v in (vents["fan"], vents["front"])),
        "tail slots": len(vents["tail"]["z"]) * 2 * vents["tail"]["half"] * vents["tail"]["h"],
    }
    rows = []
    for name, area in areas.items():
        for rate in (10, 50, 100):
            for angle in (0, 30, 60):
                flux = rate if name == "plan rectangle" else rate * math.tan(math.radians(angle))
                rows.append(
                    dict(
                        surface=name,
                        area_mm2=area,
                        vertical_mm_h=rate,
                        from_vertical_deg=angle,
                        incident_ml_30min=flux * area * 0.5 / 1000,
                    )
                )
    write("rain", rows)
    return rows


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    raw = json.loads(subprocess.check_output(["node", str(HERE / "export.mjs")]))
    reference = plate.verify()
    rainfall(raw["D"])
    thermal = raw.pop("thermal")
    if max(r["balanceErrorPct"] for r in thermal) > 0.001:
        raise ArithmeticError("Thermal energy balance did not close")
    write("thermal", thermal)
    write("articulation", raw["articulation"])
    traction = stability(raw)
    rows, contours = bending(raw)
    motion = ride.sweep(raw)
    write("ride", motion)
    if max(r["step_change"] for r in motion) > 0.03:
        raise ArithmeticError("Refine time step before interpreting ride peaks")
    for edge in ("Window", "Braced"):
        fine = [
            r
            for r in rows
            if r["boundary"] == edge
            and r["load"] == "Full moment"
            and r["h"] in (4, 2)
            and r["t"] == raw["D"]["plate"]["y1"] - raw["D"]["plate"]["y0"]
        ]
        for key in ("w_mm", "p95_MPa"):
            np.testing.assert_allclose(fine[0][key], fine[1][key], rtol=0.03)
    results = dict(
        cantilever=reference,
        ride_count=len(motion),
        ride_3x=sum(bool(r["peak_ratio"] > 3) for r in motion),
        ride_unloaded=sum(bool(r["unloaded_ms"] > 0) for r in motion),
        ride_peak=max(r["peak_ratio"] for r in motion),
        ride_step_delta=max(r["step_change"] for r in motion),
        components=components(raw),
        plate=rows,
        inputs=raw,
        hot_cases=sum(r["margin"] < 0 for r in thermal),
        thermal_count=len(thermal),
        thermal_error_pct=max(r["balanceErrorPct"] for r in thermal),
        traction_count=len(traction),
    )
    (OUT / "study.json").write_text(json.dumps(results, indent=2, allow_nan=False), encoding="utf8")
    print(json.dumps(results["components"], indent=1))
    data = dict(contours=contours, thermal=thermal, traction=traction, ride=motion, rows=rows)
    template = (HERE / "lab.html").read_text(encoding="utf8")
    (OUT / "V5-lab.html").write_text(
        template.replace(
            "/*RESULTS*/null", json.dumps(data, allow_nan=False, separators=(",", ":"))
        ),
        encoding="utf8",
    )


if __name__ == "__main__":
    main()

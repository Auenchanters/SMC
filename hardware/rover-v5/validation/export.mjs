// Snapshot the actual V5 geometry and sweep the same energy balance used by the hardware checks.
import { D, LIFT, MASSES, airLitres, balance, lift, parts, strength, suspension } from "../model/model.mjs";
import { heat, RECOMMENDED, ASSUME } from "../model/heat.mjs";
import { CLEANING, ELECTRICAL, TRACTION } from "../../rover-v3/model.mjs";

const thermal = [];
for (const ambient of [25, 35, 40, 45, 50])
  for (const sun of [0, 600, 1000])
    for (const angle of [30, 60, 85])
      for (const alpha of [0.25, 0.45, 0.7])
        for (const flow of [0, 12.5, 25])
          for (const cooling of [1, 0.7])
            for (const power of [1, 1.3]) {
              const result = heat({
                ...RECOMMENDED, ambientC: ambient, alpha, fanM3h: flow, sunElevDeg: angle,
                dniWm2: sun, diffuseWm2: sun / 10, boxHScale: cooling,
                computeW: power * ASSUME.computeW, drivesW: power * ASSUME.drivesW,
              });
              const { boxes, energy, worstMargin, tIn } = result;
              thermal.push({ ambient, sun, angle, alpha, flow, cooling, power, tIn,
                compute: boxes.compute.tC, drives: boxes.drives.tC, margin: worstMargin,
                balanceErrorPct: energy.errPct });
            }

console.log(JSON.stringify({ D, LIFT, MASSES, CLEANING, ELECTRICAL, TRACTION, thermal,
  cells: parts().filter(p=>p.name.startsWith("cell ")),
  water: parts().find(p=>p.name.startsWith("water tank")),
  full: balance(), air: airLitres(), lift: lift(), strength: strength(),
  articulation: Array.from({ length: 61 }, (_, i) => {
    const degrees = (i - 30) / 2;
    return { degrees, ...suspension(degrees) };
  }),
}));

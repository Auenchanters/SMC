// Breaks V4 on purpose, one fault at a time, and makes sure the check notices each one.
import { D, LIFT, MASSES } from "./model.mjs";
import { check } from "./check.mjs";

const faults = [
  ["balance bar above the pivots, as in V3", () => { D.bar.z = 325; }, /balance-bar slider/],
  ["5:1 gearbox at V3's speeds", () => { LIFT.ratio = 5; LIFT.lowerMmS = 67; }, /lift "lower"/],
  ["air tank wide enough to hit the water tank", () => { D.air.r = 36; }, /air tank .* overlap/],
  ["compute box grown into the roof", () => { D.compute.z1 = 402; }, /compute box and roof rear overlap/],
  ["e-stop back under the roof, as in V3", () => { D.roofRear.z0 = 460; D.roofRear.z1 = 466; }, /roof rear blocks the e-stop/],
  ["scan bar across the front tyres, as in V3", () => { D.scan.y = 180; }, /overlap|tyre and the body/],
  ["wheels moved in against the body", () => { D.wheel.y = 135; }, /tyre and the body|overlap/],
  ["side-plate window too small for the bar", () => { D.window.z0 = 200; }, /balance bar.* overlap|side plate .* overlap/],
  ["thin balance bar", () => { D.bar.r = 5; }, /strength margin/],
  ["tall heavy load on top", () => { MASSES[0][4] = 500; }, /tips at/],
];
if (check().problems.length) throw new Error("the design must pass before it can be broken");
let missed = 0;
for (const [name, breakIt, expected] of faults) {
  const saved = structuredClone({ D, LIFT, MASSES });
  breakIt();
  const hit = check().problems.find((p) => expected.test(p));
  Object.assign(D, saved.D);
  Object.assign(LIFT, saved.LIFT);
  MASSES.splice(0, MASSES.length, ...saved.MASSES);
  console.log(hit ? `caught  ${name}: ${hit}` : `MISSED  ${name}`);
  if (!hit) missed++;
}
if (missed || check().problems.length) process.exit(1);
console.log(`all ${faults.length} faults caught`);

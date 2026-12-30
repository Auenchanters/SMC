// Breaks V5 on purpose, one fault at a time, and makes sure the check notices each one.
import { D, LIFT, MASSES } from "./model.mjs";
import { check } from "./check.mjs";

const faults = [
  ["balance bar above the pivots, as in V3", () => { D.bar.z = 325; }, /balance-bar slider/],
  ["5:1 gearbox at V3's speeds", () => { LIFT.ratio = 5; LIFT.lowerMmS = 67; }, /lift "lower"/],
  ["air tank wide enough to hit the water tank", () => { D.air.r = 36; }, /air tank .* overlap/],
  ["compute box grown into the cover", () => { D.compute.z1 = 422; }, /compute box .*overlap|overlap.*compute box/],
  ["lift stage too short to stay held", () => { D.tele.len = 180; }, /stage held by only/],
  ["lift stage reaching the soil", () => { D.tele.foot = 185; }, /above the soil/],
  ["V4's 4 mm screw pitch with the doubling belt", () => { LIFT.lead = 4; }, /lift "insert"/],
  ["a kilogram of extra metal", () => { MASSES[2][1] += 1; }, /weighs/],
  ["V5's first push limit, more than the rover can hold down", () => { LIFT.pushN = 280; }, /lift the wheels/],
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

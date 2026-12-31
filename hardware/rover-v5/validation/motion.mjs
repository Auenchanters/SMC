// A parked or closing wiper may never intersect a moving probe in the V5 replay.
import assert from "node:assert/strict";
import { probePosition, timing } from "../../../src/agrisim/viewer3d/js/v5-cycle.js";
import { D, lift } from "../model/model.mjs";

const stages = new Set();
let samples = 0;
const end = lift().cycleS;
assert.equal(timing.t6, end);
assert.equal(probePosition(end).phase, "parked");
assert.equal(probePosition(timing.t3).travel, D.probe.tip + D.probe.depth);
for (let ms = -1; ms <= Math.ceil(end * 1000); ms++) {
  const { travel, phase, cartridgeOpen } = probePosition(ms / 1000);
  assert(travel >= 0 && travel <= D.probe.tip + D.probe.depth);
  assert(cartridgeOpen >= 0 && cartridgeOpen <= 1);
  if (travel > 0) assert.equal(cartridgeOpen, 1);
  if (phase === "reading") assert.equal(travel - D.probe.tip, D.probe.depth);
  if (phase.startsWith("air")) assert.equal(cartridgeOpen, 0);
  stages.add(phase);
  samples++;
}
assert.deepEqual([...stages], [
  "parked", "opening", "lowering", "inserting", "reading", "retracting",
  "closing", "air blast", "air check",
]);
console.log(`V5 replay: ${samples} samples, ${stages.size} states, interlocks satisfied.`);

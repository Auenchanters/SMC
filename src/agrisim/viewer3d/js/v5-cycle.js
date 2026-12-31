// Use the actual four lift moves. Finish moving the wiper before lowering the probe.
import { D, lift } from "../rover-v5.mjs";

const { moves, cycleS } = lift();
const [down, insert, pull, up] = moves.map(m => m.seconds);
const open = 1.5;
const lowerEnd = open + down;
const insertEnd = lowerEnd + insert;
const readEnd = insertEnd + 2;
const pullEnd = readEnd + pull;
const park = pullEnd + up;
const tip = D.probe.tip;
const depth = D.probe.depth;
export const timing = { t3: readEnd, t6: cycleS };

export function probePosition(t) {
  const at = (travel, phase, cartridgeOpen = 1) => ({ travel, phase, cartridgeOpen });
  if (t <= 0 || t >= cycleS) return at(0, "parked", 0);
  if (t < open) return at(0, "opening", t / open);
  if (t < lowerEnd) return at(tip * (t - open) / down, "lowering");
  if (t < insertEnd) return at(tip + depth * (t - lowerEnd) / insert, "inserting");
  if (t < readEnd) return at(tip + depth, "reading");
  if (t < pullEnd) return at(tip + depth * (pullEnd - t) / pull, "retracting");
  if (t < park) return at(tip * (park - t) / up, "retracting");
  if (t < park + 1.5) return at(0, "closing", 1 - (t - park) / 1.5);
  return at(0, t < cycleS - 2 ? "air blast" : "air check", 0);
}

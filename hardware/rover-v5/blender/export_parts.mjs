// Writes parts.json, the shapes Blender reads, from ../model/model.mjs. With --check it only compares.
import { readFileSync, writeFileSync } from "node:fs";
import * as M from "../model/model.mjs";

const pose = (p) => M.parts(p).map(({ name, kind, x, y, z, axis, c, r, len, look, fixed }) => ({ name, kind, x, y, z, axis, c, r, len, look, fixed }));
const { tip, depth } = M.D.probe;
const rows = (list) => `[\n${list.map((p) => `    ${JSON.stringify(p)}`).join(",\n")}\n  ]`;
const text = `{\n  "park": ${rows(pose({}))},\n  "probe": ${rows(pose({ travel: tip + depth, wiper: 1 }))},\n  "shell": ${JSON.stringify({ ...M.D.shell, line: M.roofline() })},\n  "fins": ${JSON.stringify(M.D.fins)}\n}\n`;
const file = new URL("./parts.json", import.meta.url);
if (!process.argv.includes("--check")) writeFileSync(file, text);
else if (readFileSync(file, "utf8").replace(/\r\n/g, "\n") !== text) {
  console.error("parts.json does not match model.mjs: run node hardware/rover-v5/blender/export_parts.mjs");
  process.exit(1);
} else console.log("parts.json matches the model");

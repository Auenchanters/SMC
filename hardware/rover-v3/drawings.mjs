// Generates hardware/rover-v3/drawings/rover-v3-views.svg (Side, Front, Top) strictly from model.mjs.
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { OVERALL, parts } from "./model.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const OUT = join(HERE, "drawings");
mkdirSync(OUT, { recursive: true });

const list = parts({ twistDeg: 0, probeTravelMm: 0, railY: 0, cartridgeClosed: true });

function colorFor(name) {
  if (/wheel/.test(name)) return "#272b30";
  if (/canopy/.test(name)) return "#f2f4f5";
  if (/battery/.test(name)) return "#2f5d8c";
  if (/wet tank/.test(name)) return "#2d8aa6";
  if (/dry FOC/.test(name)) return "#515a66";
  if (/compute/.test(name)) return "#404954";
  if (/cartridge/.test(name)) return "#d97724";
  if (/e-stop/.test(name)) return "#cc261c";
  if (/air reservoir/.test(name)) return "#7b8794";
  if (/tower|carriage/.test(name)) return "#2c6cb0";
  if (/beam|plate|sled|rail|bumper/.test(name)) return "#adb6bf";
  return "#6c7680";
}

function rectOf(p, view) {
  let u0, u1, v0, v1;
  if (p.kind === "box") {
    const [x0, y0, z0] = p.a;
    const [x1, y1, z1] = p.b;
    if (view === "side") [u0, u1, v0, v1] = [x0, x1, z0, z1];
    else if (view === "front") [u0, u1, v0, v1] = [-y1, -y0, z0, z1];
    else [u0, u1, v0, v1] = [x0, x1, -y1, -y0];
  } else {
    const [x, y, z] = p.c;
    const h = p.len / 2;
    const rx = p.axis === "x" ? h : p.r;
    const ry = p.axis === "y" ? h : p.r;
    const rz = p.axis === "z" ? h : p.r;
    if (view === "side") [u0, u1, v0, v1] = [x - rx, x + rx, z - rz, z + rz];
    else if (view === "front") [u0, u1, v0, v1] = [-y - ry, -y + ry, z - rz, z + rz];
    else [u0, u1, v0, v1] = [x - rx, x + rx, -y - ry, -y + ry];
  }
  return { u0, u1, v0, v1 };
}

function renderPanel(view, ox, oy, scale, title) {
  const mapX = (u) => ox + u * scale;
  const mapY = (v) => (view === "top" ? oy + v * scale : oy - v * scale);
  const shapes = list
    .map((p) => {
      if (view === "side" && p.kind === "cyl" && p.axis === "y" && /wheel/.test(p.name)) {
        return `<circle cx="${mapX(p.c[0]).toFixed(1)}" cy="${mapY(p.c[2]).toFixed(1)}" r="${(p.r * scale).toFixed(1)}" fill="${colorFor(p.name)}" fill-opacity="0.88" stroke="#111" stroke-width="0.9"/>`;
      }
      const r = rectOf(p, view);
      const x = Math.min(mapX(r.u0), mapX(r.u1));
      const y = Math.min(mapY(r.v0), mapY(r.v1));
      const w = Math.abs(r.u1 - r.u0) * scale;
      const h = Math.abs(r.v1 - r.v0) * scale;
      return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}" fill="${colorFor(p.name)}" fill-opacity="0.80" stroke="#182026" stroke-width="0.7"/>`;
    })
    .join("\n    ");
  return `
  <g>
    <text x="${ox}" y="${view === "top" ? oy - 165 : oy - 485}" text-anchor="middle" font-family="Segoe UI, sans-serif" font-size="14" font-weight="600" fill="#182026">${title}</text>
    ${view !== "top" ? `<line x1="${ox - 240}" y1="${oy}" x2="${ox + 240}" y2="${oy}" stroke="#6b7280" stroke-dasharray="4 4" stroke-width="0.9"/>` : ""}
    ${shapes}
  </g>`;
}

const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="860" viewBox="0 0 1280 860">
  <rect width="1280" height="860" fill="#ffffff"/>
  <text x="36" y="42" font-family="Segoe UI, sans-serif" font-size="22" font-weight="700" fill="#101828">AgriRover V3 — Orthographic Views (Generated from model.mjs)</text>
  <text x="36" y="64" font-family="Segoe UI, sans-serif" font-size="12" fill="#475467">Envelope: ${OVERALL.length} × ${OVERALL.width} × ${OVERALL.height} mm · Belly ${OVERALL.belly} mm · Wheelbase ${OVERALL.wheelbase} mm · Track ${OVERALL.track} mm · ISO 2768-m</text>
  ${renderPanel("side", 360, 560, 0.62, "SIDE ELEVATION (X forward →)")}
  ${renderPanel("front", 960, 560, 0.62, "FRONT ELEVATION (looking aft)")}
  ${renderPanel("top", 360, 725, 0.50, "TOP PLAN (X forward →)")}
  <g transform="translate(720,660)" font-family="Segoe UI, sans-serif" font-size="11" fill="#344054">
    <text x="0" y="0" font-weight="700" font-size="12">Color Legend</text>
    <rect x="0" y="12" width="12" height="12" fill="#2f5d8c"/><text x="18" y="22">Rear IP66 LFP battery bay (12S2P 461 Wh)</text>
    <rect x="0" y="30" width="12" height="12" fill="#2d8aa6"/><text x="18" y="40">Isolated front wet tank bay (1.0 L HDPE)</text>
    <rect x="0" y="48" width="12" height="12" fill="#515a66"/><text x="18" y="58">Isolated front dry FOC bay (finned IP66)</text>
    <rect x="0" y="66" width="12" height="12" fill="#404954"/><text x="18" y="76">Top compute box (CM5 + UPS + 12x M12/DT)</text>
    <rect x="0" y="84" width="12" height="12" fill="#2c6cb0"/><text x="18" y="94">Sealed 1204 ballscrew tower + 5:1 NEMA17</text>
    <rect x="0" y="102" width="12" height="12" fill="#d97724"/><text x="18" y="112">Side-sliding rod-only wiper cartridge</text>
    <rect x="0" y="120" width="12" height="12" fill="#7b8794"/><text x="18" y="130">0.6 L Al air reservoir (8 bar / 5 bar op)</text>
    <rect x="0" y="138" width="12" height="12" fill="#f2f4f5" stroke="#333"/><text x="18" y="148">Split white solar shade canopies (+20 mm gap)</text>
  </g>
</svg>
`;

const file = join(OUT, "rover-v3-views.svg");
writeFileSync(file, svg, "utf-8");
console.log(`wrote ${file} (${(svg.length / 1024).toFixed(1)} KB, ${list.length} parts)`);

// Generates hardware/rover-v3/bom.csv strictly from hardware/rover-v3/model.mjs.
import { writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { BOM, BOM_TOTAL_USD, STANDARDS } from "./model.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const META = [
  ["Drivetrain", "buy", "IP65 geared hub + 8.5x2.2in foam tyre + 1000 CPR magnetic encoder"],
  ["Structure", "make (CNC)", `${STANDARDS.sheetAlloy}; ${STANDARDS.beamAlloy}; ${STANDARDS.generalTolerance}`],
  ["Suspension", "make + buy", "4140 slotted forks + GE10ES-2RS + EPDM boots + +-15deg stops"],
  ["Power", "buy + assemble", "12S2P 32700 LFP (460.8 Wh) + 40 A active BMS + 45 A fuse + dual-pole contactor"],
  ["Motor Control", "buy", "2x dual IP67 BLDC FOC + braking regen clamp resistor"],
  ["Compute & Comms", "buy", "Industrial CM5 (-20..+80C) + 130 J supercap UPS + LoRa/4G + GNSS"],
  ["Enclosures & Harness", "buy + make", `${STANDARDS.enclosureRating}; Igus Chainflex continuous-flex`],
  ["Probe Actuator", "buy + make", "Sealed 1204 ballscrew + 5:1 NEMA17 w/ brake + dual bellows + 500 N load cell"],
  ["Soil Sensor", "buy", "Isolated RS485 3-rod Ø3.5 mm 17-4PH H900 FDR probe (110 mm rods)"],
  ["Cleaning System", "make + buy", "Side-sliding wiper cartridge + 0.6 L 8-bar Al tank + 25 W comp + 4-bar water pump"],
  ["Safety & Perception", "buy", "IP65 2D lidar + IP67 ultrasonic/whisker + strobe/buzzer + latching e-stop"],
  ["Hardware & Seals", "buy", STANDARDS.fasteners],
];

const esc = (s) => (/[",\n]/.test(String(s)) ? `"${String(s).replaceAll('"', '""')}"` : String(s));
const rows = [
  ["line", "item", "category", "source", "qty", "unit_usd", "total_usd", "spec_or_standard"],
  ...BOM.map(([name, qty, unit], idx) => {
    const [cat, src, spec] = META[idx] ?? ["General", "buy", STANDARDS.generalTolerance];
    return [String(idx + 1).padStart(2, "0"), name, cat, src, qty, unit, qty * unit, spec];
  }),
  ["TOTAL", "AgriRover V3 Prototype Parts (excl. shipping/labor)", "", "", "", "", BOM_TOTAL_USD, "Pre-S0 estimate"],
];

const csv = rows.map((r) => r.map(esc).join(",")).join("\n") + "\n";
const out = join(HERE, "bom.csv");
writeFileSync(out, csv, "utf-8");
console.log(`wrote ${out} (${BOM.length} lines, total $${BOM_TOTAL_USD})`);

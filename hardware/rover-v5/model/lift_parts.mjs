// Sizing of the two-stage probe lift parts: belt, pulleys, ballscrew, linear blocks, stage.
// Millimetres, newtons, kilograms. Run directly to print the table; exits 1 on any FAIL.
// [A] = assumed, not checked against a datasheet. Sources for catalogue values are in the comments.
import { pathToFileURL } from "node:url";
import { D, LIFT, STROKE, CARRIAGE, TOP } from "./model.mjs";

const G = 9.81;
const SHOCK = 1.5; // shock factor on every design load
const SF_PART = 2; // factor for screws, bearings, stage
const SF_BELT = 1.5; // factor for the belt, applied on top of the shocked tension

const T = D.tele;
const P = D.probe;
const STAGE_Y0 = T.stage[0];
const STAGE_Y1 = T.stage[1];
const STAGE_DEPTH = STAGE_Y1 - STAGE_Y0; // 24 mm
const STAGE_WIDTH = 2 * T.x; // 60 mm
const STAGE_LEN = T.len; // 203 mm
const YC = (STAGE_Y0 + STAGE_Y1) / 2; // stage centre line in y, -54 mm
const SCREW_D = 12; // nominal ballscrew diameter, mm (V5 brief)
const ROOT_D_A = 9.5; // [A] ballscrew root diameter for a 12 x 2 screw, mm: not verified
const CLEAR = 2; // [A] clearance from belt runs to stage walls, mm
const FLANGE = 1.5; // [A] pulley flange each side, mm

// Belts, 3 mm GT tooth, 15 mm wide. allowN is the maker's allowable working tension:
// steel cord 756 N, Gates long-length belting manual (scribd.com/document/1093474204);
// glass cord 433 N, Gates PowerGrip GT2 design manual (docs.rs-online.com/5016/0900766b8002d3b7.pdf).
// [A] belt thickness, pulley outside diameter, and that steel cord may run on 18 teeth: ask the supplier.
const BELTS = [
  { name: "GT 3M 15 mm steel cord", p: 3, w: 15, t: 2.5, nUse: 18, allowN: 756 },
  { name: "GT 3M 15 mm glass cord", p: 3, w: 15, t: 2.5, nUse: 18, allowN: 433 },
];
const CHOSEN = "GT 3M 15 mm steel cord";
const EA_N = 100e3; // [A] belt tensile stiffness (E x A), N. Replace with the datasheet value.
const T0 = 200; // [A] pretension, N. Must be at least SHOCK * push / 2 so the slack run stays taut.

// Rail blocks from HIWIN's product pages, smallest static moment used. Two rails side by side.
// Housing: two short MGN12C blocks per rail (hiwin.de MGN12CZ0CM). Carriage: one long MGN12H per rail (MGN12HZ0HM).
const SHORT = { name: "MGN12C", C0: 3920, M0: 13.7, long: 34.7 }; // N, N·m, mm
const LONG = { name: "MGN12H", C0: 5880, M0: 36.3, long: 45.4 };
// Ball nut for a 12 x 2 mm screw: Rollco SFKR1202, static rating (rollco.eu/products/ball-screws/ballnut-type-sfkr).
const NUT_C0A = 9060; // N

const pitchDia = (n, p) => (n * p) / Math.PI;
const outsideDia = (n, p) => pitchDia(n, p) - 0.5; // [A] approximate OD for a small pulley

/** Pass or fail against a factor, or NO DATA when the rating is unknown. */
function judge(sf, need) {
  if (sf === null) return "NO DATA";
  return sf >= need ? "PASS" : "FAIL";
}

/** Size every part of the lift for a given push force (N at the probe) and sideways load (N at the tip). */
export function sizeLift(push = LIFT.pushN, side = 40) {
  const rows = [];
  const add = (part, load, rating, sf, need, note = "") =>
    rows.push({ part, load, rating, sf, need, status: judge(sf, need), note });

  // Loads, all with the shock factor.
  const Fpush = SHOCK * push;
  const Fside = SHOCK * side;
  const Fpull = SHOCK * (LIFT.clayN + LIFT.movingKg * G);
  const frictionN = (2 * Math.PI * LIFT.dragNm) / (LIFT.lead / 1000); // [A] motor-side drag reflected to the screw
  const Fscrew = SHOCK * (2 * push + frictionN);

  // Geometry of the probe moment and sideways-load moments, mm.
  const zTip = P.tip - STROKE; // probe tip at full reach, -120
  const zCarrBot = CARRIAGE - STROKE; // carriage bottom at full reach, 38
  const zCarrMid = zCarrBot + 20;
  const armSideCarr = zCarrMid - zTip; // 178
  const zRoot = T.bearing[0]; // housing bearing bottom
  const armSideRoot = zRoot - zTip;

  // Belt choice, then the pulley and moment that follow from it.
  const belts = BELTS.map((b) => {
    const od = outsideDia(b.nUse, b.p); // pulley actually used, teeth nUse
    const sep = od + b.t; // distance between the two runs
    const yFront = YC + sep / 2; // run to the carriage, nearer the probe
    const armPush = Math.abs(0 - yFront); // probe to carriage clamp, mm
    const S = STAGE_LEN - od; // pulley centre spacing, mm
    const Tmax = T0 + Fpush / 2;
    const Tslack = T0 - Fpush / 2;
    const Tpull = T0 + Fpull / 2;
    const Treq = SF_BELT * Tmax;
    const TBstatic = T0 + push / 2;
    const stretch = (TBstatic * S) / EA_N;
    const depthFit = sep + 2 * CLEAR <= STAGE_DEPTH;
    const widthFit = b.w + 2 * FLANGE + 2 * CLEAR <= STAGE_WIDTH;
    return { ...b, od, sep, yFront, armPush, S, Tmax, Tslack, Tpull, Treq, stretch, depthFit, widthFit };
  });
  const bc = belts.find((b) => b.name === CHOSEN);
  const armPush = bc.armPush;

  // Belt rows (chosen belt).
  add("belt slack run at shock peak", bc.Tslack, "≥ 0 N", null, null, `T0 ${T0} N, push ${Fpush.toFixed(0)} N`);
  rows[rows.length - 1].status = bc.Tslack >= 0 ? "PASS" : "FAIL";
  add(`belt ${CHOSEN} max run tension`, bc.Tmax, `${bc.allowN} N allowable`, bc.allowN / bc.Tmax, SF_BELT, "maker's allowable already has its own margin");
  add(`pulley ${CHOSEN} depth fit`, bc.sep, `${STAGE_DEPTH} mm stage depth`, bc.depthFit ? 1 : 0, 1);
  add(`pulley ${CHOSEN} width fit`, bc.w, `${STAGE_WIDTH} mm stage width`, bc.widthFit ? 1 : 0, 1);

  // Ballscrew.
  const Lbuckle = TOP - T.bearing[0]; // screw length between housing bearings
  const I = (Math.PI * ROOT_D_A ** 4) / 64; // mm^4
  const Pcr = (Math.PI ** 2 * 207000 * I) / Lbuckle ** 2; // pinned-pinned Euler, E = 207 GPa
  add("ballscrew axial load", Fscrew, `C0a ${NUT_C0A} N`, NUT_C0A / Fscrew, SF_PART);
  add("ballscrew buckling", Fscrew, `P_cr ${Pcr.toFixed(0)} N`, Pcr / Fscrew, SF_PART, `root ${ROOT_D_A} mm [A], L ${Lbuckle} mm, K=1`);

  // Probe moment and linear blocks.
  const Mpush = Fpush * armPush; // N·mm, same couple at both blocks
  const MhousingBlock = Mpush + Fside * armSideRoot; // total at the housing bearing
  const McarrBlock = Mpush + Fside * armSideCarr; // total at the carriage bearing
  const spanHousing = T.bearing[1] - T.bearing[0]; // mm of stage still held at full reach
  const apart = spanHousing - SHORT.long; // centres of the two blocks on one rail
  add("two housing blocks fit on each rail", 2 * SHORT.long, `${spanHousing} mm`, spanHousing >= 2 * SHORT.long ? 1 : 0, 1);
  const rH = MhousingBlock / apart / 2 + Fside / 4; // the pair on each rail takes the moment as a push and a pull
  add(`housing blocks, 4 x ${SHORT.name}`, rH, `C0 ${SHORT.C0} N`, SHORT.C0 / rH, SF_PART, `blocks ${apart.toFixed(0)} mm apart`);
  const [rC, mC] = [Fside / 2, McarrBlock / 2 / 1000]; // one block per rail takes half the moment itself
  const UC = rC / LONG.C0 + mC / LONG.M0;
  add(`carriage blocks, 2 x ${LONG.name}`, mC, `M0 ${LONG.M0} N·m`, 1 / UC, SF_PART, "moment in N·m, with the side load added");

  // Stage bending, aluminium 60 x 24 x 3 rectangular tube, 6082-T6 [A].
  const wall = 3;
  const Ix = (STAGE_WIDTH * STAGE_DEPTH ** 3 - (STAGE_WIDTH - 2 * wall) * (STAGE_DEPTH - 2 * wall) ** 3) / 12; // about x, bending in y
  const Sx = Ix / (STAGE_DEPTH / 2);
  const Mroot = MhousingBlock; // N·mm, shocked, at the housing bearing
  const sigma = Mroot / Sx;
  const yieldMPa = 240; // [A]
  const Eal = 70000; // [A] MPa
  const Lload = zRoot - zCarrMid; // housing bearing down to the carriage
  // Static deflection at the carriage: side force plus the couple it makes with the tip, cantilever from the root.
  const dStatic = (side * Lload ** 3) / (3 * Eal * Ix) + ((side * armSideCarr) * Lload ** 2) / (2 * Eal * Ix);
  add("stage bending at housing root", Mroot / 1000, `σ ${sigma.toFixed(1)} MPa, yield ${yieldMPa}`, yieldMPa / sigma, SF_PART, `I ${Ix.toFixed(0)} mm^4`);

  return {
    rows,
    belts,
    summary: {
      Fpush, Fside, Fpull, Fscrew, frictionN, Mpush, MhousingBlock, McarrBlock,
      deflectionMm: dStatic, Pcr, Ix, Sx, sigmaMPa: sigma,
      stroke: STROKE, screwLen: Lbuckle, carriageArmMm: armSideCarr,
      chosen: bc,
    },
  };
}

function print(result) {
  const w = [34, 12, 30, 8, 9, 8];
  const head = ["part", "load", "rating", "SF", "need", "result"];
  const line = (cells) => cells.map((c, i) => String(c).padEnd(w[i])).join(" ");
  console.log(line(head));
  console.log(w.map((n) => "-".repeat(n)).join(" "));
  for (const r of result.rows) {
    const sf = r.sf === null ? "-" : r.sf.toFixed(2);
    const need = r.need === null ? "-" : String(r.need);
    console.log(line([r.part, typeof r.load === "number" ? r.load.toFixed(1) : r.load, r.rating, sf, need, r.status]));
    if (r.note) console.log("    " + r.note);
  }
  console.log("\nBelt candidates :");
  for (const b of result.belts) {
    console.log(
      `  ${b.name.padEnd(26)} OD ${b.od.toFixed(1)} mm, runs ${b.sep.toFixed(1)} mm, depth ${b.depthFit ? "fits" : "NO"}, width ${b.widthFit ? "fits" : "NO"}, need allowable ≥ ${b.Treq.toFixed(0)} N, stretch at push ${b.stretch.toFixed(2)} mm`,
    );
  }
  const fails = result.rows.filter((r) => r.status === "FAIL");
  console.log(`\n${fails.length} FAIL, ${result.rows.filter((r) => r.status === "NO DATA").length} NO DATA`);
  return fails.length;
}

const isMain = process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href;
if (isMain) {
  const result = sizeLift();
  process.exitCode = print(result) > 0 ? 1 : 0;
}

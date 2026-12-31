"""Grounded debrief advisor service (Production Plan Phase 3).

Supports an offline deterministic `none` backend (always works in the field with zero network
or Ollama) and an OpenAI-compatible/Ollama backend with SHA-256 prompt caching and telemetry
contradiction validation. Verdict and numbers always come from Python (`agrisim.verdict`).
"""

import csv
import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from agrisim.irrigation import IrrigationPlan

from agrisim.store import RunStore
from agrisim.verdict import Facts, Rules, load_rules

BackendName = Literal["none", "ollama", "openai_compatible"]

DURATION_TOLERANCE_MIN = 1.0
CONTACT_CONTRADICTIONS = (
    r"(?:not|never|didn'?t|did not|failed to)\s+"
    r"(?:achiev\w*|maintain\w*|keep\w*|reach\w*|record\w*)[^.\n]{0,40}plant\s+contacts?",
    r"(?<!\bzero )(?<!\b0 )(?<!\bno )plant\s+contacts?\s*(?!\(\s*0\b)[^.\n]{0,40}"
    r"(?:occurred|happened|were recorded|were made|detected)",
    r"(?<!never )(?<!not )(?<!didn't )(?<!did not )"
    r"(?:touched|hit|damaged|collided with|contacted)\s+(?:a|the|some|any)?\s*plants?\b",
)
VERDICT_LINE = r"\bmission status\b[^.\n]{0,60}"
DURATION = re.compile(r"(\d+(?:\.\d+)?)\s*(?:minutes|minute|min)\b", re.IGNORECASE)
UNMEASURED_CHEM = re.compile(
    r"\b(?:nitrogen|phosphorus|potassium|npk|soil\s+ph|electrical\s+conductivity)\s*"
    r"(?:is|was|measured|reads|at|=|:)\s*\d",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DebriefResult:
    backend: BackendName
    model: str
    verdict: str
    prompt_sha256: str
    cached: bool
    issues: tuple[str, ...]
    markdown: str


def _default_rules() -> Rules:
    repo_rules = Path(__file__).resolve().parents[2] / "configs" / "verdict_rules.yaml"
    if repo_rules.is_file():
        return load_rules(repo_rules).rules
    return Rules(
        max_plant_contacts=0,
        max_rmse=0.035,
        min_dry_recall=0.30,
        min_dry_f1=0.60,
        min_probe_success=0.80,
        dry_area_to_judge=0.01,
    )


def _load_hotspots(run_dir: Path, limit: int = 10) -> list[dict[str, str]]:
    probes_path = run_dir / "probes.csv"
    if not probes_path.is_file():
        return []
    with probes_path.open("r", encoding="utf-8", newline="") as fh:
        valid = [r for r in csv.DictReader(fh) if r.get("valid", "").strip().lower() == "true"]
    try:
        return sorted(valid, key=lambda r: float(r["value_vwc"]))[:limit]
    except (ValueError, KeyError):
        return valid[:limit]


def _load_valve_schedule(run_dir: Path) -> dict[str, Any] | None:
    path = run_dir / "valve_schedule.json"
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else None
    except (OSError, ValueError):
        return None


def _history_summary(store: RunStore | None, limit: int = 5) -> str:
    if store is None:
        return "No historical store attached."
    runs = store.runs()[:limit]
    if not runs:
        return "No prior runs indexed in store."
    rmses = [
        float(r["metrics"]["map"]["rmse"])
        for r in runs
        if isinstance(r.get("metrics"), dict)
        and isinstance(r["metrics"].get("map"), dict)
        and r["metrics"]["map"].get("rmse") is not None
    ]
    contacts = sum(
        int(r["metrics"]["run"].get("plant_contacts", 0))
        for r in runs
        if isinstance(r.get("metrics"), dict) and isinstance(r["metrics"].get("run"), dict)
    )
    med = sorted(rmses)[len(rmses) // 2] if rmses else float("nan")
    return (
        f"Recent {len(runs)} store runs: median RMSE {med:.4f} VWC, "
        f"cumulative plant contacts {contacts}."
    )


def validate_narrative(text: str, facts: Facts) -> list[str]:
    """Check narrative prose for contradictions against verified telemetry."""
    problems: list[str] = []
    if facts.plant_contacts == 0:
        for pattern in CONTACT_CONTRADICTIONS:
            m = re.search(pattern, text, re.IGNORECASE)
            if m:
                problems.append(f"claims a plant contact ({m.group(0)!r}) when telemetry reports 0")
                break
    status_claim = re.search(VERDICT_LINE, text, re.IGNORECASE)
    if (
        status_claim
        and facts.verdict != "SUCCESS"
        and re.search(r"\bsucc(?:ess|essful|eeded)\b", status_claim.group(0), re.IGNORECASE)
    ):
        problems.append(f"calls the mission a success, but verdict is {facts.verdict}")
    if (
        status_claim
        and facts.verdict == "FAIL"
        and re.search(r"\b(?:partial|success\w*)\b", status_claim.group(0), re.IGNORECASE)
    ):
        problems.append("does not report the mission as FAIL despite plant contacts")
    for val in DURATION.findall(text):
        if abs(float(val) - facts.minutes) > DURATION_TOLERANCE_MIN:
            problems.append(
                f"states duration {float(val):g} min vs telemetry {facts.minutes:.2f} min"
            )
            break
    chem = UNMEASURED_CHEM.search(text)
    if chem:
        problems.append(f"fabricates unmeasured soil chemistry ({chem.group(0)!r})")
    return problems


def build_prompt(
    facts: Facts,
    hotspots: list[dict[str, str]],
    valves: dict[str, Any] | None,
    history: str,
) -> str:
    """Build deterministic prompt grounded in telemetry, irrigation plan, and store history."""
    hs_lines = [
        f"- Pos({float(p['x_m']):.1f}, {float(p['y_m']):.1f}): {p['value_vwc']} VWC"
        for p in hotspots
    ]
    irr_line = (
        f"{valves.get('zones_to_irrigate', 0)}/{len(valves.get('valves', []))} zones need "
        f"irrigation, total {valves.get('total_litres', 0)} L."
        if valves
        else "No valve schedule file saved."
    )
    return (
        "### VERIFIED TELEMETRY (authoritative; do not contradict)\n"
        f"- Mission verdict: {facts.verdict} ({facts.why})\n"
        f"- Policy: {facts.policy}\n"
        f"- Plant contacts: {facts.plant_contacts}\n"
        f"- Mission time: {facts.minutes:.2f} minutes\n"
        f"- Path length: {facts.path_m:.1f} m\n"
        f"- Valid probes: {facts.valid_probes}/{facts.probes_used} ({facts.probe_success:.0%})\n"
        f"- Map RMSE: {facts.rmse:.4f} VWC | Dry F1: {facts.dry_f1:.2f} | "
        f"Dry recall: {facts.dry_recall:.2f} | 95% calib: {facts.calibration_95:.2f}\n"
        f"- Irrigation plan: {irr_line}\n"
        f"- Field history: {history}\n\n"
        "### DRIEST PROBE READINGS\n"
        + ("\n".join(hs_lines) if hs_lines else "- None (all probes failed)")
        + "\n\nWrite a concise, grounded irrigation debrief. Do not invent NPK, pH, or EC values."
    )


def _offline_narrative(
    facts: Facts,
    hotspots: list[dict[str, str]],
    valves: dict[str, Any] | None,
    history: str,
) -> str:
    """Deterministic zero-network agronomist narrative strictly grounded in telemetry."""
    lines = [
        f"1. **Mission Status**: Mission status is **{facts.verdict}** ({facts.why}). "
        f"The rover completed the `{facts.policy}` survey in {facts.minutes:.2f} minutes "
        f"({facts.path_m:.1f} m driven) with {facts.plant_contacts} plant contacts.",
        f"2. **Map Reliability**: Kriging map RMSE is {facts.rmse:.4f} VWC with "
        f"{facts.valid_probes}/{facts.probes_used} valid probes ({facts.probe_success:.0%}), "
        f"dry recall {facts.dry_recall:.2f}, dry F1 {facts.dry_f1:.2f}, and 95% interval "
        f"calibration {facts.calibration_95:.2f}.",
    ]
    if valves is not None:
        active = [v for v in valves.get("valves", []) if v.get("status") == "IRRIGATE"]
        top_z = ", ".join(
            f"{z['zone_id']} ({z['litres']} L / {float(z['run_minutes']) / 60.0:.1f} h)"
            for z in active[:5]
        )
        lines.append(
            f"3. **Per-Zone Irrigation Plan**: {valves.get('zones_to_irrigate', 0)} of "
            f"{len(valves.get('valves', []))} zones require irrigation totalling "
            f"{valves.get('total_litres', 0)} L"
            + (f" — priority zones: {top_z}." if top_z else " — no zones below trigger.")
        )
    else:
        lines.append("3. **Per-Zone Irrigation Plan**: Not generated for this run folder.")
    if hotspots:
        spots = "; ".join(
            f"Pos({float(p['x_m']):.1f}, {float(p['y_m']):.1f}) = {p['value_vwc']} VWC"
            for p in hotspots[:3]
        )
        lines.append(f"4. **Priority Emitter Checks**: Inspect driest probe spots first: {spots}.")
    else:
        lines.append("4. **Priority Emitter Checks**: No valid readings recorded; inspect probe.")
    lines.append(f"5. **Historical Context**: {history}")
    return "\n\n".join(lines)


def _render_markdown(
    facts: Facts, narrative: str, problems: list[str], backend: str, model: str
) -> str:
    header = (
        "# Executive Agronomist Mission Debrief\n\n"
        f"**Mission status: {facts.verdict}** "
        f"(computed in code; backend `{backend}` / `{model}`)\n\n"
        f"Why: {facts.why}.\n\n"
        "| Field | Value |\n|---|---|\n"
        f"| Plant contacts | {facts.plant_contacts} |\n"
        f"| Mission time | {facts.minutes:.2f} min |\n"
        f"| Path length | {facts.path_m:.1f} m |\n"
        f"| Probes with a value | {facts.valid_probes} / {facts.probes_used} |\n"
        f"| Map error (RMSE) | {facts.rmse:.4f} VWC |\n"
        f"| Dry-zone F1 | {facts.dry_f1:.2f} |\n"
        f"| Calibration (95%) | {facts.calibration_95:.2f} |\n\n"
        "---\n\n"
        f"{narrative.strip()}\n"
    )
    if problems:
        notes = "\n".join(f"> - {p}" for p in problems)
        header += f"\n---\n\n> **Validation notes**:\n{notes}\n"
    return header


def generate_debrief(
    run_dir: Path,
    *,
    backend: BackendName = "none",
    model: str = "qwen3.5:4b",
    base_url: str = "http://localhost:11434/v1",
    api_key: str = "ollama",
    rules: Rules | None = None,
    store: RunStore | None = None,
    cache_path: Path | None = None,
) -> DebriefResult:
    """Produce a grounded debrief for `run_dir` with offline fallback and prompt-hash cache."""
    metrics_path = run_dir / "metrics.json"
    if not metrics_path.is_file():
        raise FileNotFoundError(f"{run_dir} has no metrics.json")
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    if not isinstance(metrics, dict) or "map" not in metrics or "run" not in metrics:
        raise ValueError(f"{metrics_path} is missing required 'map'/'run' sections")
    facts = Facts.from_metrics(rules or _default_rules(), metrics)
    hotspots = _load_hotspots(run_dir)
    valves = _load_valve_schedule(run_dir)
    history = _history_summary(store)
    prompt = build_prompt(facts, hotspots, valves, history)
    prompt_sha = hashlib.sha256(f"{backend}|{model}|{prompt}".encode()).hexdigest()

    cached = False
    narrative = ""
    cache_file = cache_path or (run_dir / ".debrief_cache.json")
    cache_data: dict[str, str] = {}
    if backend != "none" and cache_file.is_file():
        try:
            loaded = json.loads(cache_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cache_data = {str(k): str(v) for k, v in loaded.items()}
        except (OSError, ValueError):
            cache_data = {}

    if backend == "none":
        model_label = "offline-template"
        narrative = _offline_narrative(facts, hotspots, valves, history)
    elif prompt_sha in cache_data:
        model_label = model
        narrative = cache_data[prompt_sha]
        cached = True
    else:
        from openai import OpenAI

        model_label = model
        client = OpenAI(base_url=base_url, api_key=api_key, timeout=120.0)
        messages: list[dict[str, str]] = [
            {"role": "system", "content": "You are a concise, grounded agricultural analyst."},
            {"role": "user", "content": prompt},
        ]
        resp = client.chat.completions.create(  # type: ignore[call-overload]
            model=model, messages=messages, reasoning_effort="none", max_tokens=1200
        )
        narrative = (resp.choices[0].message.content or "").strip()
        if not narrative:
            raise RuntimeError(f"model {model!r} returned empty text")
        first_issues = validate_narrative(narrative, facts)
        if first_issues:
            messages += [
                {"role": "assistant", "content": narrative},
                {
                    "role": "user",
                    "content": "Fix these contradictions against telemetry:\n"
                    + "\n".join(f"- {p}" for p in first_issues),
                },
            ]
            resp2 = client.chat.completions.create(  # type: ignore[call-overload]
                model=model, messages=messages, reasoning_effort="none", max_tokens=1200
            )
            narrative = (resp2.choices[0].message.content or "").strip() or narrative
        cache_data[prompt_sha] = narrative
        tmp = cache_file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(cache_data, indent=2), encoding="utf-8")
        os.replace(tmp, cache_file)

    issues = tuple(validate_narrative(narrative, facts))
    md = _render_markdown(facts, narrative, list(issues), backend, model_label)
    return DebriefResult(
        backend=backend,
        model=model_label,
        verdict=facts.verdict,
        prompt_sha256=prompt_sha,
        cached=cached,
        issues=issues,
        markdown=md,
    )


# Short, offline templates for operator review. No model, network or simulated truth.
INSPECTION_TEXT = {
    "en": (
        "Simulation. Check soil moisture before watering.",
        "Zones to check",
        "Emitters to inspect",
        "Too few successful readings. Repeat the survey.",
    ),
    "kn": (
        "ಇದು ಅನುಕರಣೆ. ನೀರು ಹಾಯಿಸುವ ಮೊದಲು ಮಣ್ಣಿನ ತೇವಾಂಶ ಪರಿಶೀಲಿಸಿ.",
        "ಪರಿಶೀಲಿಸಬೇಕಾದ ವಲಯಗಳು",
        "ಪರಿಶೀಲಿಸಬೇಕಾದ ಡ್ರಿಪ್ಪರ್‌ಗಳು",
        "ಸಾಕಷ್ಟು ಅಳತೆಗಳು ಸಿಕ್ಕಿಲ್ಲ. ಮತ್ತೆ ಸಮೀಕ್ಷೆ ಮಾಡಿ.",
    ),
    "mr": (
        "हे सिम्युलेशन आहे. पाणी देण्यापूर्वी मातीतील ओलावा तपासा.",
        "तपासायचे विभाग",
        "तपासायचे ड्रीपर",
        "पुरेशी मोजमापे मिळाली नाहीत. पुन्हा सर्वेक्षण करा.",
    ),
    "hi": (
        "यह सिमुलेशन है। सिंचाई से पहले मिट्टी की नमी जाँचें।",
        "जाँच के क्षेत्र",
        "जाँच के ड्रिपर",
        "पर्याप्त माप नहीं मिले। फिर से सर्वेक्षण करें।",
    ),
    "te": (
        "ఇది అనుకరణ. నీరు పెట్టే ముందు నేల తేమను తనిఖీ చేయండి.",
        "తనిఖీ చేయాల్సిన ప్రాంతాలు",
        "తనిఖీ చేయాల్సిన డ్రిప్పర్లు",
        "తగినన్ని కొలతలు లేవు. మళ్లీ సర్వే చేయండి.",
    ),
}


def inspection_note(
    language: str,
    plan: "IrrigationPlan",
    probes: Path,
    tickets: list[dict[str, Any]] | None,
    rules: Rules | None = None,
) -> str:
    """Summarise the current plan and matched responses, without issuing valve commands."""
    warning, zones, emitters, repeat = INSPECTION_TEXT[language]
    with probes.open(encoding="utf-8-sig", newline="") as f:
        flags = [row["valid"].strip().lower() in ("true", "1") for row in csv.DictReader(f)]
    if not flags or sum(flags) / len(flags) < (rules or _default_rules()).min_probe_success:
        return warning + "\n" + repeat + "\n"
    ids = [z.zone_id for z in plan.zones if z.status == "IRRIGATE"]
    lines = [warning, f"{zones} ({len(ids)}) " + ", ".join(ids)]
    if tickets is not None:
        labels = []
        for t in tickets:
            if not re.fullmatch(r"[\w.-]{1,40}", t["row_id"]):
                raise ValueError("expected a short row identifier")
            labels.append(f"{t['row_id']}/{t['emitter']}")
        lines.append(f"{emitters} ({len(labels)}) " + ", ".join(labels))
    return "\n".join(line.rstrip() for line in lines) + "\n"

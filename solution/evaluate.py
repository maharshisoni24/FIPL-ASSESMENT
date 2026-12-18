"""Pipeline execution, JSONL batch prediction, and metric evaluation."""

import json
from pathlib import Path
import re
import sys
from typing import Any

from .compose import compose_prediction_parts
from .confidence import compute_confidence
from .config import DEFAULT_INDEX_DIR, DEFAULT_PAST_TICKETS, Settings, get_settings
from .decide import decide_ticket
from .index import load_or_build_index
from .retrieve import retrieve_sources
from .schema import make_fallback_prediction, repair_or_fallback
from .signals import assess_clarity, classify_module, extract_signals
from .telemetry import build_telemetry, start_timer

_BEST_EFFORT_TID_RE = re.compile(r'"ticket_id"\s*:\s*"([^"]+)"')


def predict_one(
    ticket: dict[str, Any],
    index_data: dict[str, Any],
    settings: Settings,
    exclude_ids: set[str] | None = None,
    line_number: int = 0,
) -> dict[str, Any]:
    """Run full ticket pipeline on one untrusted ticket dict, never raising."""
    t0 = start_timer()
    deadline_ts = t0 + settings.ticket_deadline_seconds
    raw_tid = ticket.get("ticket_id")
    tid = str(raw_tid).strip() if isinstance(raw_tid, str) and raw_tid.strip() else f"UNKNOWN-L{line_number}"
    try:
        signals = extract_signals(ticket, max_chars=settings.max_ticket_chars)
        ticket_hits, note_hits = retrieve_sources(
            ticket,
            index_data,
            min_score=settings.retrieval_min_score,
            note_min_score=settings.note_min_score,
            exclude_ids=exclude_ids,
        )
        decision = decide_ticket(
            ticket,
            signals,
            index_data,
            ticket_hits,
            note_hits,
            tech_threshold=settings.tech_route_threshold,
            nonsupport_min_score=settings.nonsupport_min_score,
            exclude_ids=exclude_ids,
        )
        mod_cls = classify_module(
            ticket,
            signals,
            index_data,
            retrieved_tickets=ticket_hits,
            retrieved_notes=note_hits,
            min_score=settings.module_min_score,
            is_non_support=(not decision.solvable_by_ai),
        )
        # Re-query module-note passages with predicted module hint if initial note retrieval was empty
        if not note_hits and mod_cls.module != "other":
            _, note_hits = retrieve_sources(
                ticket,
                index_data,
                predicted_module=mod_cls.module,
                min_score=settings.retrieval_min_score,
                note_min_score=settings.note_min_score,
                exclude_ids=exclude_ids,
            )

        clarity = assess_clarity(signals, mod_cls.module)
        comp = compose_prediction_parts(
            signals,
            clarity,
            decision,
            ticket_hits,
            note_hits,
            index_data,
            settings,
            deadline_ts=deadline_ts,
        )
        conf = compute_confidence(
            signals,
            comp.clarity,
            decision,
            ticket_hits,
            note_hits,
            comp.citations,
        )

        # Explicitly surface uncertainty when below unsure threshold (R7)
        if (
            conf < settings.unsure_confidence_threshold
            and comp.solution is not None
            and "unsure" not in comp.solution["summary"].lower()
            and "low" not in comp.solution["summary"].lower()
            and "escalated" not in comp.solution["summary"].lower()
        ):
            comp.solution["summary"] = (
                f"Low confidence (limited matching evidence): {comp.solution['summary']}"
            )

        telemetry = build_telemetry(
            t0,
            comp.input_tokens,
            comp.output_tokens,
            comp.model_used,
            settings,
        )

        pred: dict[str, Any] = {
            "ticket_id": tid,
            "solvable_by_ai": {
                "value": decision.solvable_by_ai,
                "confidence": decision.solvable_confidence,
                "reason": comp.solvable_reason,
            },
            "clarity": {
                "is_clear": comp.clarity.is_clear,
                "missing_information": comp.clarity.missing_information,
                "suggested_rewrite": comp.clarity.suggested_rewrite,
            },
            "classification": {"module": mod_cls.module},
            "requires_technical_team": decision.requires_technical_team,
            "visibility": decision.visibility,
            "solution": comp.solution,
            "technical_solution": comp.technical_solution,
            "citations": comp.citations,
            "similar_ticket_ids": comp.similar_ticket_ids,
            "confidence": conf,
            "telemetry": telemetry,
            "debug": {
                "module_score": mod_cls.score,
                "tech_score": decision.tech_score,
                "tech_reasons": list(decision.tech_reasons),
                "injection_flagged": signals.injection_flagged,
                "leak_scrubbed": comp.leak_scrubbed,
                "error_codes": list(signals.error_codes),
            },
        }
        return repair_or_fallback(pred)
    except Exception as exc:  # noqa: BLE001 — hard failure boundary (Section 9)
        print(f"[predict] Ticket {tid} failed: {exc}", file=sys.stderr)
        elapsed_ms = (start_timer() - t0) * 1000.0
        return make_fallback_prediction(tid, latency_ms=elapsed_ms)


def run_predict_file(
    input_path: Path,
    output_path: Path,
    index_dir: Path = DEFAULT_INDEX_DIR,
    tickets_kb_path: Path = DEFAULT_PAST_TICKETS,
) -> int:
    """Stream JSONL input_path and write exactly one prediction line per non-blank input line."""
    settings = get_settings()
    index_data = load_or_build_index(index_dir=index_dir, tickets_path=tickets_kb_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    count = 0

    with (
        input_path.open("r", encoding="utf-8", errors="replace") as fin,
        output_path.open("w", encoding="utf-8") as fout,
    ):
        for line_no, raw_line in enumerate(fin, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                ticket = json.loads(stripped)
                if not isinstance(ticket, dict):
                    raise ValueError("JSON line is not an object")
                pred = predict_one(ticket, index_data, settings, line_number=line_no)
            except Exception as exc:  # noqa: BLE001
                m = _BEST_EFFORT_TID_RE.search(stripped)
                tid = m.group(1) if (m and m.group(1).strip()) else f"UNKNOWN-L{line_no}"
                print(f"[predict] Line {line_no} ({tid}) malformed: {exc}", file=sys.stderr)
                pred = make_fallback_prediction(tid, latency_ms=0.0)
            fout.write(json.dumps(pred, ensure_ascii=False) + "\n")
            count += 1

    return count


def _compute_binary_f1(y_true: list[bool], y_pred: list[bool]) -> float:
    """Compute F1 per VALIDATION.md including empty-positive special cases."""
    tp = sum(1 for t, p in zip(y_true, y_pred) if t and p)
    fp = sum(1 for t, p in zip(y_true, y_pred) if (not t) and p)
    fn = sum(1 for t, p in zip(y_true, y_pred) if t and (not p))

    pred_pos = tp + fp
    gold_pos = tp + fn
    if pred_pos == 0 and gold_pos == 0:
        return 1.0
    if pred_pos == 0 and gold_pos > 0:
        return 0.0
    denom = 2 * tp + fp + fn
    return (2.0 * tp / denom) if denom > 0 else 0.0


def compute_metrics(pairs: list[tuple[dict[str, Any], dict[str, Any]]]) -> dict[str, float]:
    """Compute the 5 required metrics rounded to 4 decimals per VALIDATION.md."""
    n = len(pairs)
    if n == 0:
        raise ValueError("Cannot compute metrics on 0 tickets")

    solv_matches = sum(
        1 for pred, gold in pairs if pred["solvable_by_ai"]["value"] == gold["solvable_by_ai"]
    )
    solvability_accuracy = round(solv_matches / n, 4)

    # clarity_f1: positive = unclear (is_clear == False)
    clarity_true = [not bool(gold["is_clear"]) for _, gold in pairs]
    clarity_pred = [not bool(pred["clarity"]["is_clear"]) for pred, _ in pairs]
    clarity_f1 = round(_compute_binary_f1(clarity_true, clarity_pred), 4)

    # technical_routing_f1: positive = requires_technical_team == True
    tech_true = [bool(gold["requires_technical_team"]) for _, gold in pairs]
    tech_pred = [bool(pred["requires_technical_team"]) for pred, _ in pairs]
    technical_routing_f1 = round(_compute_binary_f1(tech_true, tech_pred), 4)

    # citation_hit_rate: only tickets with non-empty gold relevant_source_ids
    cit_eligible = 0
    cit_hits = 0
    for pred, gold in pairs:
        gold_ids = set(gold.get("relevant_source_ids") or [])
        if not gold_ids:
            continue
        cit_eligible += 1
        pred_ids = {c["id"] for c in (pred.get("citations") or [])}
        if pred_ids & gold_ids:
            cit_hits += 1
    citation_hit_rate = round((cit_hits / cit_eligible) if cit_eligible else 0.0, 4)

    avg_cost = round(
        sum(float(pred["telemetry"]["cost_usd"]) for pred, _ in pairs) / n,
        4,
    )

    return {
        "solvability_accuracy": solvability_accuracy,
        "clarity_f1": clarity_f1,
        "technical_routing_f1": technical_routing_f1,
        "citation_hit_rate": citation_hit_rate,
        "avg_cost_usd_per_ticket": avg_cost,
    }


def run_evaluate(
    gold_path: Path,
    out_path: Path,
    index_dir: Path = DEFAULT_INDEX_DIR,
    tickets_kb_path: Path = DEFAULT_PAST_TICKETS,
) -> int:
    """Evaluate predict_one on a gold dataset and write metrics.json."""
    settings = get_settings()
    if not settings.candidate_name:
        print(
            "Error: CANDIDATE_NAME environment variable is unset. "
            "Set CANDIDATE_NAME in .env or environment before running evaluate.",
            file=sys.stderr,
        )
        return 2

    index_data = load_or_build_index(index_dir=index_dir, tickets_path=tickets_kb_path)
    items = json.loads(gold_path.read_text(encoding="utf-8"))

    pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for item in items:
        pred = predict_one(item["input"], index_data, settings)
        pairs.append((pred, item["gold"]))

    metrics = compute_metrics(pairs)
    report_obj = {
        "schema_version": "1.0",
        "candidate_name": settings.candidate_name,
        "dataset": gold_path.name,
        "n_tickets": len(pairs),
        "metrics": metrics,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report_obj, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report_obj, indent=2))
    return 0

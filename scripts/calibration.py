"""Calibration check script on practice_tickets.json (Phase 11)."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from solution.compose import compose_prediction_parts
from solution.confidence import compute_confidence
from solution.config import DATA_DIR, get_settings
from solution.decide import decide_ticket
from solution.index import load_or_build_index
from solution.retrieve import retrieve_sources
from solution.signals import assess_clarity, classify_module, extract_signals


def main() -> None:
    settings = get_settings()
    idx = load_or_build_index()
    practice = json.loads((DATA_DIR / "tickets" / "practice_tickets.json").read_text(encoding="utf-8"))

    buckets: dict[str, list[tuple[str, float, bool]]] = {
        "0.00-0.30": [],
        "0.30-0.60": [],
        "0.60-0.80": [],
        "0.80-1.00": [],
    }
    for item in practice:
        inp, gold = item["input"], item["gold"]
        sig = extract_signals(inp)
        th, nh = retrieve_sources(
            inp,
            idx,
            min_score=settings.retrieval_min_score,
            note_min_score=settings.note_min_score,
        )
        mc = classify_module(inp, sig, idx, th, min_score=settings.module_min_score)
        cl = assess_clarity(sig, mc.module)
        dec = decide_ticket(sig, idx, th, nh, tech_threshold=settings.tech_route_threshold)
        comp = compose_prediction_parts(sig, cl, dec, th, nh, idx, settings)
        conf = compute_confidence(sig, comp.clarity, dec, th, nh, comp.citations)

        if comp.citations == []:
            assert conf <= 0.30, f"Empty citations had high confidence {conf} on {inp['ticket_id']}"

        gold_ids = set(gold.get("relevant_source_ids") or [])
        pred_ids = {c["id"] for c in comp.citations}
        cit_ok = (len(gold_ids) == 0 and len(pred_ids) == 0) or bool(gold_ids & pred_ids)
        all_ok = (
            dec.solvable_by_ai == gold["solvable_by_ai"]
            and dec.requires_technical_team == gold["requires_technical_team"]
            and cit_ok
        )

        if conf <= 0.30:
            b = "0.00-0.30"
        elif conf <= 0.60:
            b = "0.30-0.60"
        elif conf <= 0.80:
            b = "0.60-0.80"
        else:
            b = "0.80-1.00"
        buckets[b].append((inp["ticket_id"], conf, all_ok))

    print("Confidence calibration (solvable + tech_route + source match):")
    for b, rows in buckets.items():
        n = len(rows)
        ok = sum(1 for _, _, flag in rows if flag)
        rate = f"{ok/n:.2%}" if n else "n/a"
        print(f"  {b}: n={n:2d}, correct={ok:2d}, rate={rate}, ids={[r[0] for r in rows]}")


if __name__ == "__main__":
    main()

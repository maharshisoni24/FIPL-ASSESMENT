"""Calibration check script on practice_tickets.json."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from solution.config import DATA_DIR, get_settings
from solution.evaluate import predict_one
from solution.index import load_or_build_index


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
        pred = predict_one(inp, idx, settings)
        conf = pred["confidence"]

        if not pred["citations"]:
            assert conf <= 0.30, f"Empty citations had high confidence {conf} on {inp['ticket_id']}"

        gold_ids = set(gold.get("relevant_source_ids") or [])
        pred_ids = {c["id"] for c in pred["citations"]}
        cit_ok = (len(gold_ids) == 0 and len(pred_ids) == 0) or bool(gold_ids & pred_ids)
        all_ok = (
            pred["solvable_by_ai"]["value"] == gold["solvable_by_ai"]
            and pred["requires_technical_team"] == gold["requires_technical_team"]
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

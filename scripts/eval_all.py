"""Side-by-side evaluation harness: held-out set, practice set, and KB LOO (A3)."""

import json
from pathlib import Path
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.loo_eval import run_loo
from solution.config import DATA_DIR, ROOT_DIR, get_settings
from solution.evaluate import compute_metrics, predict_one
from solution.index import load_or_build_index


def _eval_dataset(path: Path, idx: dict[str, Any]) -> dict[str, Any]:
    """Run predict_one on a [{input, gold}] dataset and compute metrics + module accuracy."""
    settings = get_settings()
    items = json.loads(path.read_text(encoding="utf-8"))
    pairs = []
    mod_ok = 0
    for item in items:
        pred = predict_one(item["input"], idx, settings)
        pairs.append((pred, item["gold"]))
        if pred["classification"]["module"] == item["gold"]["module"]:
            mod_ok += 1
    metrics = compute_metrics(pairs)
    metrics["module_accuracy"] = round(mod_ok / len(items), 4)
    metrics["n_tickets"] = len(items)
    return metrics


def main() -> None:
    idx = load_or_build_index()
    held_path = ROOT_DIR / "tests" / "heldout_tickets.json"
    prac_path = DATA_DIR / "tickets" / "practice_tickets.json"

    held = _eval_dataset(held_path, idx)
    prac = _eval_dataset(prac_path, idx)
    loo = run_loo(verbose=True)

    print("\n=== SIDE-BY-SIDE METRICS ===")
    header = f"{'Metric':<25} {'Held-out (n=' + str(held['n_tickets']) + ')':>18} {'Practice (n=' + str(prac['n_tickets']) + ')':>18}"
    print(header)
    print("-" * len(header))
    for key in (
        "solvability_accuracy",
        "clarity_f1",
        "technical_routing_f1",
        "citation_hit_rate",
        "module_accuracy",
        "avg_cost_usd_per_ticket",
    ):
        print(f"{key:<25} {held[key]:>18.4f} {prac[key]:>18.4f}")
    print(
        f"{'LOO (n=60)':<25} solv={loo['solvability_accuracy']:.4f}  "
        f"clr_f1={loo['clarity_f1']:.4f}  tech_f1={loo['technical_routing_f1']:.4f}"
    )


if __name__ == "__main__":
    main()

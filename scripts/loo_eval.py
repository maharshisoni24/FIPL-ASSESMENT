"""Leave-one-out evaluation on past_tickets.json (A3)."""

from collections import Counter
import json
from pathlib import Path
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from solution.config import DATA_DIR, get_settings
from solution.decide import _is_kb_non_support
from solution.evaluate import _compute_binary_f1, predict_one
from solution.index import load_or_build_index


def run_loo(verbose: bool = True) -> dict[str, Any]:
    """Run pipeline on each KB ticket with itself excluded from retrieval."""
    settings = get_settings()
    idx = load_or_build_index()
    past = json.loads((DATA_DIR / "tickets" / "past_tickets.json").read_text(encoding="utf-8"))

    # Derive non-support & unclear labels directly from KB text (not hardcoded IDs)
    tdocs_by_id = {t["id"]: t for t in idx["tickets"]}
    derived_nonsupport_ids: list[str] = []
    derived_unclear_ids: list[str] = []
    derived_dev_ids: list[str] = []

    solv_true, solv_pred = [], []
    tech_true, tech_pred = [], []
    clr_true, clr_pred = [], []
    solv_conf: Counter[tuple[bool, bool]] = Counter()
    tech_conf: Counter[tuple[bool, bool]] = Counter()
    clr_conf: Counter[tuple[bool, bool]] = Counter()

    for raw in past:
        tid = raw["ticket_id"]
        tdoc = tdocs_by_id[tid]
        is_nonsupport = _is_kb_non_support(tdoc)
        is_dev = tdoc["resolved_by_role"] == "developer"
        is_unclear = tdoc["public_part"].lower().startswith("after asking")

        if is_nonsupport:
            derived_nonsupport_ids.append(tid)
        if is_dev:
            derived_dev_ids.append(tid)
        if is_unclear:
            derived_unclear_ids.append(tid)

        inp = {
            "ticket_id": tid,
            "created_at": raw["created_at"],
            "client_id": raw["client_id"],
            "priority": raw.get("priority", "P3"),
            "module": raw.get("module"),
            "subject": raw["subject"],
            "description": raw["description"],
            "attachments_text": raw.get("attachments_text"),
        }
        pred = predict_one(inp, idx, settings, exclude_ids={tid})

        g_solv = not is_nonsupport
        p_solv = bool(pred["solvable_by_ai"]["value"])
        solv_true.append(g_solv)
        solv_pred.append(p_solv)
        solv_conf[(g_solv, p_solv)] += 1

        p_tech = bool(pred["requires_technical_team"])
        tech_true.append(is_dev)
        tech_pred.append(p_tech)
        tech_conf[(is_dev, p_tech)] += 1

        p_unclear = not bool(pred["clarity"]["is_clear"])
        clr_true.append(is_unclear)
        clr_pred.append(p_unclear)
        clr_conf[(is_unclear, p_unclear)] += 1

    solv_acc = round(sum(1 for t, p in zip(solv_true, solv_pred) if t == p) / len(past), 4)
    tech_f1 = round(_compute_binary_f1(tech_true, tech_pred), 4)
    clr_f1 = round(_compute_binary_f1(clr_true, clr_pred), 4)

    summary = {
        "n_tickets": len(past),
        "derived_nonsupport_ids": sorted(derived_nonsupport_ids),
        "derived_dev_ids": sorted(derived_dev_ids),
        "derived_unclear_ids": sorted(derived_unclear_ids),
        "solvability_accuracy": solv_acc,
        "solvability_confusion": dict(sorted(solv_conf.items())),
        "technical_routing_f1": tech_f1,
        "tech_confusion": dict(sorted(tech_conf.items())),
        "clarity_f1": clr_f1,
        "clarity_confusion": dict(sorted(clr_conf.items())),
    }

    if verbose:
        print("=== LOO ON PAST TICKETS (n=60) ===")
        print(f"Derived non-support IDs ({len(derived_nonsupport_ids)}): {sorted(derived_nonsupport_ids)}")
        print(f"Derived developer IDs ({len(derived_dev_ids)}): {sorted(derived_dev_ids)}")
        print(f"Derived unclear IDs ({len(derived_unclear_ids)}): {sorted(derived_unclear_ids)}")
        print(f"R1 solvability_accuracy: {solv_acc:.4f}  confusion(gold,pred)={summary['solvability_confusion']}")
        print(f"R4 technical_routing_f1: {tech_f1:.4f}  confusion(gold,pred)={summary['tech_confusion']}")
        print(f"R2 clarity_f1:           {clr_f1:.4f}  confusion(gold,pred)={summary['clarity_confusion']}")

    return summary


if __name__ == "__main__":
    run_loo(verbose=True)

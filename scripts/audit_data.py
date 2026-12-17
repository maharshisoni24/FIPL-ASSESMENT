"""Audit script for past_tickets.json and practice_tickets.json (Phase 2)."""

from collections import Counter
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PAST_PATH = ROOT / "data" / "tickets" / "past_tickets.json"
PRACTICE_PATH = ROOT / "data" / "tickets" / "practice_tickets.json"


def main() -> None:
    past = json.loads(PAST_PATH.read_text(encoding="utf-8"))
    practice = json.loads(PRACTICE_PATH.read_text(encoding="utf-8"))

    print(f"=== PAST TICKETS (n={len(past)}) ===")
    role_counts = Counter(t.get("resolved_by_role") for t in past)
    mod_counts = Counter(t.get("module") for t in past)
    dev_marker_tickets = [
        t["ticket_id"]
        for t in past
        if "assigned developer only" in (t.get("solution") or "").lower()
    ]
    empty_err = [t["ticket_id"] for t in past if not t.get("error_codes")]

    err_prefixes: set[str] = set()
    all_err_codes: list[str] = []
    for t in past:
        for code in t.get("error_codes") or []:
            all_err_codes.append(code)
            prefix = code.split("-")[0] if "-" in code else code
            err_prefixes.add(prefix)

    config_keys = sorted(
        {ck for t in past for ck in (t.get("config_keys") or [])}
    )

    print("Counts per resolved_by_role:", dict(sorted(role_counts.items())))
    print("Counts per module (raw):", dict(sorted((str(k), v) for k, v in mod_counts.items())))
    print(f"Tickets with 'Assigned developer only' in solution ({len(dev_marker_tickets)}):", dev_marker_tickets)
    print(f"Tickets with empty error_codes ({len(empty_err)}):", empty_err[:15], "..." if len(empty_err) > 15 else "")
    print("Distinct error-code prefixes:", sorted(err_prefixes))
    print("All error codes:", sorted(set(all_err_codes)))
    print(f"Distinct config_keys ({len(config_keys)}):", config_keys)

    print("\n--- ALL PAST TICKETS (summary) ---")
    for t in past:
        print(
            f"[{t['ticket_id']}] mod={t.get('module')} role={t.get('resolved_by_role')} "
            f"err={t.get('error_codes')} cfg={t.get('config_keys')}"
        )
        print(f"  subj: {t.get('subject')}")
        print(f"  desc: {t.get('description')}")
        if t.get("attachments_text"):
            print(f"  att : {t.get('attachments_text')}")
        print(f"  rc  : {t.get('root_cause')}")
        print(f"  sol : {t.get('solution')}")
        print(f"  steps: {t.get('resolution_steps')}")

    print(f"\n=== PRACTICE TICKETS (n={len(practice)}) ===")
    combo_counts = Counter()
    gold_mod_counts = Counter()
    non_empty_sources = 0
    for item in practice:
        g = item["gold"]
        combo_counts[(g["solvable_by_ai"], g["is_clear"], g["requires_technical_team"])] += 1
        gold_mod_counts[g["module"]] += 1
        if g.get("relevant_source_ids"):
            non_empty_sources += 1

    print("Gold combinations (solvable, is_clear, requires_technical_team):")
    for k, v in sorted(combo_counts.items()):
        print(f"  {k}: {v}")
    print("Gold module counts:", dict(sorted(gold_mod_counts.items())))
    print(f"Practice tickets with non-empty relevant_source_ids: {non_empty_sources}/{len(practice)}")

    print("\n--- ALL PRACTICE INPUTS (style audit) ---")
    for item in practice:
        inp = item["input"]
        print(f"[{inp['ticket_id']}] prio={inp.get('priority')} raw_mod={inp.get('module')}")
        print(f"  subj: {inp.get('subject')}")
        print(f"  desc: {inp.get('description')}")
        if inp.get("attachments_text"):
            print(f"  att : {inp.get('attachments_text')}")


if __name__ == "__main__":
    main()

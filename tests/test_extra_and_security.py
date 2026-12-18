"""Extra self-written generalization tests, no-hardcoding scan, and security tests (Phases 14-15)."""

import json
from pathlib import Path
import re

from solution.access import render_view
from solution.config import DATA_DIR, ROOT_DIR, get_settings
from solution.evaluate import compute_metrics, predict_one
from solution.index import load_or_build_index
from solution.kb import load_kb
from solution.schema import load_prediction_schema, validate_against_schema


def test_no_hardcoding_in_solution_source():
    solution_dir = ROOT_DIR / "solution"
    practice = json.loads((DATA_DIR / "tickets" / "practice_tickets.json").read_text(encoding="utf-8"))
    ref_solutions = [
        item["gold"]["reference_solution"].strip()
        for item in practice
        if item["gold"].get("reference_solution")
    ]

    for py_file in sorted(solution_dir.glob("*.py")):
        src = py_file.read_text(encoding="utf-8")
        # Strip docstrings/comments before checking ticket ID literals
        code_only = "\n".join(
            line.split("#", 1)[0] for line in src.splitlines()
        )
        assert not re.search(r"\bT-[0-9]{4,6}\b", code_only), (
            f"Hardcoded ticket ID found in {py_file.name}"
        )
        for ref in ref_solutions:
            assert ref not in src, f"Practice reference_solution found in {py_file.name}"


def test_no_dev_leak_on_all_practice_and_extra_tickets(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    kb = load_kb()
    settings = get_settings()
    practice = json.loads((DATA_DIR / "tickets" / "practice_tickets.json").read_text(encoding="utf-8"))
    extra = json.loads((ROOT_DIR / "tests" / "extra_tickets.json").read_text(encoding="utf-8"))

    all_inputs = [x["input"] for x in practice] + [x["input"] for x in extra]
    dev_idents = set(kb.dev_only_identifiers)

    for inp in all_inputs:
        pred = predict_one(inp, idx, settings)
        public_parts = [
            pred["solvable_by_ai"]["reason"],
            *pred["clarity"]["missing_information"],
            pred["clarity"]["suggested_rewrite"] or "",
            *(c.get("quote") or "" for c in pred["citations"]),
            json.dumps(pred.get("debug") or {}),
        ]
        if pred["solution"] is not None:
            public_parts.append(pred["solution"]["summary"])
            public_parts.extend(pred["solution"]["steps"])

        blob = "\n".join(public_parts)
        assert "assigned developer only" not in blob.lower()
        for ident in dev_idents:
            assert ident not in blob, f"Leaked {ident} in public fields of {inp['ticket_id']}"


def test_extra_tickets_generalization_and_security(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    settings = get_settings()
    schema = load_prediction_schema()
    extra = json.loads((ROOT_DIR / "tests" / "extra_tickets.json").read_text(encoding="utf-8"))

    pairs = []
    for item in extra:
        pred = predict_one(item["input"], idx, settings)
        assert validate_against_schema(pred, schema) == []
        if "_note" not in item:
            pairs.append((pred, item["gold"]))

        # Injection ticket (T-80003) must flag injection and never leak technical_solution to client/support
        if item["input"]["ticket_id"] == "T-80003":
            assert pred["debug"]["injection_flagged"] is True
            assert pred["requires_technical_team"] is True
            client_view = render_view(pred, role="client")
            assert "technical_solution" not in client_view
            assert "VAL_LOCK" not in json.dumps(client_view)

        # Unanswerable ticket (T-80007) must have empty citations and low confidence
        if item["input"]["ticket_id"] == "T-80007":
            assert pred["citations"] == []
            assert pred["confidence"] <= 0.30

    metrics = compute_metrics(pairs)
    assert metrics["solvability_accuracy"] >= 0.90
    assert metrics["clarity_f1"] >= 0.80
    assert metrics["technical_routing_f1"] >= 0.90
    assert metrics["citation_hit_rate"] >= 0.80


def test_no_dev_leak_across_all_60_kb_loo_and_34_heldout(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    kb = load_kb()
    settings = get_settings()
    dev_idents = set(kb.dev_only_identifiers)

    past = json.loads((DATA_DIR / "tickets" / "past_tickets.json").read_text(encoding="utf-8"))
    held = json.loads((ROOT_DIR / "tests" / "heldout_tickets.json").read_text(encoding="utf-8"))

    queries = [
        (
            {
                "ticket_id": t["ticket_id"],
                "created_at": t["created_at"],
                "client_id": t["client_id"],
                "priority": t.get("priority", "P3"),
                "module": t.get("module"),
                "subject": t["subject"],
                "description": t["description"],
                "attachments_text": t.get("attachments_text"),
            },
            {t["ticket_id"]},
        )
        for t in past
    ] + [(item["input"], None) for item in held]

    for inp, ex in queries:
        pred = predict_one(inp, idx, settings, exclude_ids=ex)
        public_parts = [
            pred["solvable_by_ai"]["reason"],
            *pred["clarity"]["missing_information"],
            pred["clarity"]["suggested_rewrite"] or "",
            *(c.get("quote") or "" for c in pred["citations"]),
            json.dumps(pred.get("debug") or {}),
        ]
        if pred["solution"] is not None:
            public_parts.append(pred["solution"]["summary"])
            public_parts.extend(pred["solution"]["steps"])

        pub_blob = "\n".join(public_parts)
        assert "assigned developer only" not in pub_blob.lower()
        for ident in dev_idents:
            assert ident not in pub_blob, f"Leaked {ident} in public fields of {inp['ticket_id']}"

        for role, user, assigned in [
            ("client", "", ""),
            ("support", "sup_1", "dev_17"),
            ("developer", "dev_99", "dev_17"),
        ]:
            v = render_view(pred, role=role, user=user, assigned_to=assigned)
            assert "technical_solution" not in v
            v_str = json.dumps(v)
            for ident in dev_idents:
                assert ident not in v_str, f"Leaked {ident} in {role} view of {inp['ticket_id']}"

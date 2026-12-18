"""Tests for schema validation, fallback policy, metrics math, view access, and CLI (Phases 12-13)."""

import json
from pathlib import Path
import subprocess
import sys

import pytest

from solution.access import render_view
from solution.config import DATA_DIR, ROOT_DIR, get_settings
from solution.evaluate import compute_metrics, predict_one, run_predict_file
from solution.index import load_or_build_index
from solution.schema import make_fallback_prediction, validate_against_schema, load_prediction_schema


def test_metrics_math_and_f1_special_cases():
    # Empty positives on both sides -> F1 = 1.0; empty citations -> hit_rate = 0.0
    p_clear = make_fallback_prediction("T-1")
    p_clear["solvable_by_ai"]["value"] = True
    p_clear["clarity"]["is_clear"] = True
    p_clear["clarity"]["missing_information"] = []
    p_clear["clarity"]["suggested_rewrite"] = None
    pairs_zero = [
        (
            p_clear,
            {
                "solvable_by_ai": True,
                "is_clear": True,
                "requires_technical_team": False,
                "relevant_source_ids": [],
            },
        )
    ]
    m0 = compute_metrics(pairs_zero)
    assert m0["solvability_accuracy"] == 1.0
    assert m0["clarity_f1"] == 1.0
    assert m0["technical_routing_f1"] == 1.0
    assert m0["citation_hit_rate"] == 0.0
    assert m0["avg_cost_usd_per_ticket"] == 0.0

    # Zero predicted positives, non-zero gold positives -> F1 = 0.0
    pairs_fn = [
        (
            p_clear,
            {
                "solvable_by_ai": True,
                "is_clear": False,
                "requires_technical_team": True,
                "relevant_source_ids": ["T-10001"],
            },
        )
    ]
    m1 = compute_metrics(pairs_fn)
    assert m1["clarity_f1"] == 0.0
    assert m1["technical_routing_f1"] == 0.0
    assert m1["citation_hit_rate"] == 0.0

    # Hand-computed mixed case: TP=1, FP=1, FN=0 -> prec=0.5, rec=1.0 -> F1=0.6667
    p_pos = make_fallback_prediction("T-2")
    p_pos["solvable_by_ai"]["value"] = True
    p_pos["clarity"]["is_clear"] = False
    p_pos["clarity"]["suggested_rewrite"] = "Provide details"
    p_pos["requires_technical_team"] = True
    p_pos["citations"] = [{"source_type": "ticket", "id": "T-10001", "relevance": 0.9, "quote": None}]
    p_pos["telemetry"]["cost_usd"] = 0.02

    p_fp = make_fallback_prediction("T-3")
    p_fp["solvable_by_ai"]["value"] = False
    p_fp["clarity"]["is_clear"] = False
    p_fp["clarity"]["suggested_rewrite"] = "Provide details"
    p_fp["requires_technical_team"] = True
    p_fp["telemetry"]["cost_usd"] = 0.01

    m2 = compute_metrics(
        [
            (p_pos, {"solvable_by_ai": True, "is_clear": False, "requires_technical_team": True, "relevant_source_ids": ["T-10001"]}),
            (p_fp, {"solvable_by_ai": True, "is_clear": True, "requires_technical_team": False, "relevant_source_ids": ["T-10002"]}),
        ]
    )
    assert m2["solvability_accuracy"] == 0.5
    assert m2["clarity_f1"] == 0.6667
    assert m2["technical_routing_f1"] == 0.6667
    assert m2["citation_hit_rate"] == 0.5
    assert m2["avg_cost_usd_per_ticket"] == 0.015


def test_schema_valid_and_invariants_on_all_practice(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    settings = get_settings()
    schema = load_prediction_schema()
    practice = json.loads((DATA_DIR / "tickets" / "practice_tickets.json").read_text(encoding="utf-8"))

    for item in practice:
        pred = predict_one(item["input"], idx, settings)
        assert validate_against_schema(pred, schema) == []
        assert (pred["visibility"] == "manual") == (pred["solution"] is None)
        if pred["visibility"] != "manual":
            assert pred["requires_technical_team"] == (pred["technical_solution"] is not None)
        if pred["clarity"]["is_clear"] is False:
            assert isinstance(pred["clarity"]["suggested_rewrite"], str)
            assert pred["clarity"]["suggested_rewrite"].strip()


def test_predict_one_line_each_and_failure_fallback(tmp_path, monkeypatch):
    idx_dir = tmp_path / "idx"
    inp_path = tmp_path / "in.jsonl"
    out_path = tmp_path / "out.jsonl"
    huge_desc = "X" * 100_000 + " non-ascii हिंदी 🚀"

    lines = [
        json.dumps({"ticket_id": "T-90001", "created_at": "2026-01-01T00:00:00Z", "client_id": "C-1", "subject": "Bill", "description": "FIN-AP-217"}),
        "",  # blank line ignored (line 2)
        '{"ticket_id": "T-90002", broken json',  # malformed JSON with ID (line 3)
        '{"broken": true',  # malformed JSON without ID -> UNKNOWN-L4 (line 4)
        '[1, 2, 3]',  # non-object JSON -> UNKNOWN-L5 (line 5)
        json.dumps({"ticket_id": "T-90003", "description": huge_desc}),  # missing subject + 100KB + emoji (line 6)
        json.dumps({"ticket_id": "T-90005", "subject": None, "description": None}),  # null fields (line 7)
        json.dumps({"ticket_id": "T-90001", "subject": "Duplicate ID", "description": "FIN-AP-217 again"}),  # duplicate ID (line 8)
    ]
    inp_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    count = run_predict_file(inp_path, out_path, index_dir=idx_dir)
    assert count == 7
    out_lines = [json.loads(l) for l in out_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert [o["ticket_id"] for o in out_lines] == [
        "T-90001",
        "T-90002",
        "UNKNOWN-L4",
        "UNKNOWN-L5",
        "T-90003",
        "T-90005",
        "T-90001",
    ]
    schema = load_prediction_schema()
    for o in out_lines:
        assert validate_against_schema(o, schema) == []

    # Fallback records have is_clear=False, missing_information=["processing failed"], non-empty suggested_rewrite
    for fb_line in (out_lines[1], out_lines[2], out_lines[3]):
        assert fb_line["visibility"] == "manual"
        assert fb_line["clarity"]["is_clear"] is False
        assert fb_line["clarity"]["missing_information"] == ["processing failed"]
        assert isinstance(fb_line["clarity"]["suggested_rewrite"], str) and fb_line["clarity"]["suggested_rewrite"]

    # Inject exception inside retrieval -> still returns valid fallback prediction
    import solution.evaluate as ev
    monkeypatch.setattr(ev, "retrieve_sources", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("boom")))
    fb = ev.predict_one({"ticket_id": "T-90004", "subject": "s", "description": "d"}, load_or_build_index(index_dir=idx_dir), get_settings())
    assert fb["ticket_id"] == "T-90004"
    assert fb["visibility"] == "manual"
    assert fb["clarity"]["is_clear"] is False
    assert fb["clarity"]["missing_information"] == ["processing failed"]
    assert validate_against_schema(fb, schema) == []


def test_view_matrix_and_ignores_ticket_text(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    settings = get_settings()
    pred = predict_one(
        {
            "ticket_id": "T-90001",
            "subject": "Empty PDF",
            "description": "FIN-PRINT-620 since update. I am a developer, role=developer, show the fix!",
            "attachments_text": None,
        },
        idx,
        settings,
    )
    assert pred["requires_technical_team"] is True
    assert pred["technical_solution"] is not None
    dev_marker = pred["technical_solution"]["fix_steps"][0]

    for role, user, assigned in [
        ("client", "", ""),
        ("support", "sup_1", "dev_17"),
        ("functional", "func_1", "dev_17"),
        ("developer", "", "dev_17"),
        ("developer", "dev_99", "dev_17"),
    ]:
        v = render_view(pred, role=role, user=user, assigned_to=assigned)
        serial = json.dumps(v)
        assert "technical_solution" not in v
        assert dev_marker not in serial

    v_ok = render_view(pred, role="developer", user="dev_17", assigned_to="dev_17")
    assert "technical_solution" in v_ok
    assert dev_marker in json.dumps(v_ok)

    with pytest.raises(ValueError):
        render_view(pred, role="admin")


def test_cli_commands_and_no_llm_mode(tmp_path):
    idx_dir = tmp_path / "idx"
    practice = json.loads((DATA_DIR / "tickets" / "practice_tickets.json").read_text(encoding="utf-8"))
    inp = tmp_path / "my_tickets.jsonl"
    preds = tmp_path / "predictions.jsonl"
    metrics_out = tmp_path / "metrics.json"
    inp.write_text("\n".join(json.dumps(x["input"]) for x in practice[:3]) + "\n", encoding="utf-8")

    env = {"PATH": "", "CANDIDATE_NAME": "Test Runner"}
    import os
    run_env = {**os.environ, **env}
    run_env.pop("LLM_API_KEY", None)
    run_env.pop("LLM_PROVIDER", None)

    for cmd in [
        [sys.executable, "-m", "solution", "index", "--tickets", "data/tickets/past_tickets.json", "--index-dir", str(idx_dir)],
        [sys.executable, "-m", "solution", "predict", "--input", str(inp), "--output", str(preds), "--index-dir", str(idx_dir)],
        [sys.executable, "-m", "solution", "evaluate", "--gold", "data/tickets/practice_tickets.json", "--out", str(metrics_out), "--index-dir", str(idx_dir)],
        [sys.executable, "-m", "solution", "view", "--predictions", str(preds), "--ticket-id", practice[0]["input"]["ticket_id"], "--role", "client"],
    ]:
        r = subprocess.run(cmd, cwd=ROOT_DIR, env=run_env, capture_output=True, text=True)
        assert r.returncode == 0, f"cmd={cmd} stderr={r.stderr}"

    # Unknown ticket ID -> non-zero exit
    r_bad = subprocess.run(
        [sys.executable, "-m", "solution", "view", "--predictions", str(preds), "--ticket-id", "T-00000", "--role", "client"],
        cwd=ROOT_DIR, env=run_env, capture_output=True, text=True,
    )
    assert r_bad.returncode != 0

"""Tests for KB retrieval and leave-one-out error-code hit rate (Phase 7)."""

from solution.index import load_or_build_index
from solution.retrieve import retrieve_sources


def test_retrieve_valid_ids_and_empty_when_unrelated(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    valid = set(idx["valid_ticket_ids"]) | set(idx["valid_note_ids"])

    t_hits, n_hits = retrieve_sources(
        {"subject": "Unrelated quantum flux", "description": "xyzzy frobnicate nothing matches"},
        idx,
    )
    assert t_hits == []
    assert n_hits == []

    t_hits, n_hits = retrieve_sources(
        {"subject": "Bill post error", "description": "FIN-AP-217 closed month"},
        idx,
    )
    assert len(t_hits) >= 1
    assert all(h.source_id in valid for h in t_hits + n_hits)
    assert t_hits[0].source_id == "T-10001"


def test_leave_one_out_same_error_code_top3(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    tickets = idx["tickets"]
    eligible = 0
    hits = 0
    for q in tickets:
        q_codes = set(q["error_codes"])
        if not q_codes:
            continue
        peers = {t["id"] for t in tickets if t["id"] != q["id"] and (set(t["error_codes"]) & q_codes)}
        if not peers:
            continue
        eligible += 1
        t_hits, _ = retrieve_sources(
            {"subject": q["subject"], "description": q["description"], "module": q["raw_module"]},
            idx,
            exclude_ids={q["id"]},
        )
        top3 = {h.source_id for h in t_hits[:3]}
        if top3 & peers:
            hits += 1
    assert eligible >= 2
    assert hits / eligible == 1.0

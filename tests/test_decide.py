"""Tests for R1 solvability, R4 technical routing, and visibility (Phase 9)."""

from solution.decide import decide_ticket
from solution.index import load_or_build_index
from solution.retrieve import retrieve_sources
from solution.signals import extract_signals


def test_non_support_routes_to_manual(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    for subj, desc in [
        ("Training session", "We want a workshop quote for staff on payroll."),
        ("New report", "Please build a new custom margin dashboard feature."),
        ("Licence cost", "What will next year's licence renewal price be for 20 users?"),
    ]:
        t = {"subject": subj, "description": desc, "attachments_text": None}
        sig = extract_signals(t)
        th, nh = retrieve_sources(t, idx)
        dec = decide_ticket(sig, idx, th, nh)
        assert dec.solvable_by_ai is False
        assert dec.requires_technical_team is False
        assert dec.visibility == "manual"


def test_unmatched_genuine_support_is_still_solvable(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    t = {
        "subject": "Statement missing bill",
        "description": "FIN-STMT-733: customer statement misses one posted bill in this period.",
        "attachments_text": None,
    }
    sig = extract_signals(t)
    th, nh = retrieve_sources(t, idx)
    dec = decide_ticket(sig, idx, th, nh)
    assert dec.solvable_by_ai is True
    assert dec.visibility in ("direct", "technical_restricted")


def test_technical_routing_for_dev_code_and_duplicate_save(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    t1 = {"subject": "Empty PDF", "description": "FIN-PRINT-620 since the update; PDF empty.", "attachments_text": None}
    sig1 = extract_signals(t1)
    th1, nh1 = retrieve_sources(t1, idx)
    dec1 = decide_ticket(sig1, idx, th1, nh1)
    assert dec1.solvable_by_ai is True
    assert dec1.requires_technical_team is True
    assert dec1.visibility == "technical_restricted"

    t2 = {"subject": "Two numbers", "description": "One click gives two order numbers after a slow save on 9.2.6. Browser sent it once.", "attachments_text": None}
    sig2 = extract_signals(t2)
    th2, nh2 = retrieve_sources(t2, idx)
    dec2 = decide_ticket(sig2, idx, th2, nh2)
    assert dec2.solvable_by_ai is True
    assert dec2.requires_technical_team is True
    assert dec2.visibility == "technical_restricted"

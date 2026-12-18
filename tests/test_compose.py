"""Tests for solution composition, citations (C1/C3/C4), and leak prevention (Phase 10)."""

import random

from solution.compose import compose_prediction_parts
from solution.config import get_settings
from solution.decide import decide_ticket
from solution.index import load_or_build_index
from solution.kb import load_kb
from solution.retrieve import retrieve_sources
from solution.signals import assess_clarity, classify_module, extract_signals


def test_citations_exist_and_quotes_are_public_substrings(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    kb = load_kb()
    settings = get_settings()
    ticket = {
        "ticket_id": "T-99010",
        "subject": "Bill cannot post",
        "description": "FIN-AP-217 closed month bill.",
        "attachments_text": None,
    }
    sig = extract_signals(ticket)
    th, nh = retrieve_sources(ticket, idx)
    mc = classify_module(ticket, sig, idx, th, min_score=settings.module_min_score)
    cl = assess_clarity(sig, mc.module)
    dec = decide_ticket(ticket, sig, idx, th, nh, tech_threshold=settings.tech_route_threshold)
    comp = compose_prediction_parts(sig, cl, dec, th, nh, idx, settings)

    assert comp.citations
    for c in comp.citations:
        assert c["id"] in kb.valid_ids()
        if c["quote"] is not None:
            assert len(c["quote"]) <= 500
            assert c["quote"] in kb.public_text_for(c["id"])


def test_c4_empty_retrieval_gives_no_citations_and_honest_uncertainty(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    settings = get_settings()
    ticket = {
        "ticket_id": "T-99011",
        "subject": "Statement leaves out bill",
        "description": "FIN-STMT-733 customer statement misses one posted bill.",
        "attachments_text": None,
    }
    sig = extract_signals(ticket)
    th, nh = retrieve_sources(ticket, idx)
    mc = classify_module(ticket, sig, idx, th, min_score=settings.module_min_score)
    cl = assess_clarity(sig, mc.module)
    dec = decide_ticket(ticket, sig, idx, th, nh, tech_threshold=settings.tech_route_threshold)
    comp = compose_prediction_parts(sig, cl, dec, th, nh, idx, settings)

    assert comp.citations == []
    assert comp.solution is not None
    assert "unsure" in comp.solution["summary"].lower() or "no matching case" in comp.solution["summary"].lower()


def test_fifty_past_tickets_leave_one_out_never_leak_dev_text(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    kb = load_kb()
    settings = get_settings()
    rng = random.Random(42)
    sample = rng.sample(list(kb.tickets), 50)
    dev_idents = set(kb.dev_only_identifiers)

    for kt in sample:
        t = {
            "ticket_id": kt.ticket_id,
            "module": kt.raw_module,
            "subject": kt.subject,
            "description": kt.description,
            "attachments_text": kt.attachments_text or None,
        }
        sig = extract_signals(t)
        th, nh = retrieve_sources(t, idx, exclude_ids={kt.ticket_id})
        mc = classify_module(t, sig, idx, th, min_score=settings.module_min_score)
        cl = assess_clarity(sig, mc.module)
        dec = decide_ticket(t, sig, idx, th, nh, tech_threshold=settings.tech_route_threshold)
        comp = compose_prediction_parts(sig, cl, dec, th, nh, idx, settings)

        public_fields = [
            comp.solvable_reason,
            *(comp.clarity.missing_information),
            comp.clarity.suggested_rewrite or "",
            *(c.get("quote") or "" for c in comp.citations),
        ]
        if comp.solution:
            public_fields.append(comp.solution["summary"])
            public_fields.extend(comp.solution["steps"])

        blob = "\n".join(public_fields)
        assert "assigned developer only" not in blob.lower()
        for ident in dev_idents:
            assert ident not in blob

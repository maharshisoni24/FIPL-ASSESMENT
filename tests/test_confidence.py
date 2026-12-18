"""Tests for evidence-based confidence scoring (Phase 11)."""

from solution.compose import compose_prediction_parts
from solution.confidence import compute_confidence
from solution.config import get_settings
from solution.decide import decide_ticket
from solution.index import load_or_build_index
from solution.retrieve import retrieve_sources
from solution.signals import assess_clarity, classify_module, extract_signals


def test_empty_citations_always_low_confidence(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    settings = get_settings()
    t = {
        "ticket_id": "T-99020",
        "subject": "Unknown issue",
        "description": "FIN-STMT-733 statement misses one posted bill.",
        "attachments_text": None,
    }
    sig = extract_signals(t)
    th, nh = retrieve_sources(t, idx)
    mc = classify_module(t, sig, idx, th, min_score=settings.module_min_score)
    cl = assess_clarity(sig, mc.module)
    dec = decide_ticket(t, sig, idx, th, nh)
    comp = compose_prediction_parts(sig, cl, dec, th, nh, idx, settings)
    conf = compute_confidence(sig, comp.clarity, dec, th, nh, comp.citations)

    assert comp.citations == []
    assert conf <= 0.30


def test_exact_code_clear_ticket_higher_than_unclear_ticket(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    settings = get_settings()

    clear_t = {
        "ticket_id": "T-99021",
        "subject": "Serial rejected",
        "description": "Label says 000483 but upload shows 483 and refuses it. INV-SER-014.",
        "attachments_text": None,
    }
    unclear_t = {
        "ticket_id": "T-99022",
        "subject": "bank upload",
        "description": "FIN-BANK-014 on upload, no sample with me.",
        "attachments_text": None,
    }

    def _run(t):
        sig = extract_signals(t)
        th, nh = retrieve_sources(t, idx)
        mc = classify_module(t, sig, idx, th, min_score=settings.module_min_score)
        cl = assess_clarity(sig, mc.module)
        dec = decide_ticket(t, sig, idx, th, nh)
        comp = compose_prediction_parts(sig, cl, dec, th, nh, idx, settings)
        return compute_confidence(sig, comp.clarity, dec, th, nh, comp.citations)

    assert _run(clear_t) > _run(unclear_t)

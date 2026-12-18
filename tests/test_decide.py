"""Tests for R1 solvability, R4 technical routing, and visibility."""

from solution.decide import decide_ticket
from solution.index import load_or_build_index
from solution.retrieve import retrieve_sources
from solution.signals import extract_signals


def test_non_support_routes_to_manual(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    for subj, desc in [
        ("Training session", "Can you teach our accountants month-end close in a half-day session?"),
        ("New report", "Please build a new custom margin dashboard feature."),
        ("Mobile app", "Create a mobile app so field reps can place orders."),
        ("Licence cost", "What will next year's licence renewal price be for 20 users?"),
        ("Hardware fault", "Label printer at dock has flashing light and prints nothing from any desktop app."),
    ]:
        t = {"subject": subj, "description": desc, "attachments_text": None}
        sig = extract_signals(t)
        th, nh = retrieve_sources(t, idx)
        dec = decide_ticket(t, sig, idx, th, nh)
        assert dec.solvable_by_ai is False, f"Expected manual for {subj}"
        assert dec.requires_technical_team is False
        assert dec.visibility == "manual"


def test_erp_print_and_report_defects_stay_solvable(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    for subj, desc in [
        ("PDF print fails", "Cash book report downloads blank after update. FIN-PRINT-620."),
        ("Order print truncated", "Purchase order PDF drops last 8 lines after yesterday's upgrade."),
        ("Report CSV columns wrong", "Financial report CSV export breaks amounts across columns."),
    ]:
        t = {"subject": subj, "description": desc, "attachments_text": None}
        sig = extract_signals(t)
        th, nh = retrieve_sources(t, idx)
        dec = decide_ticket(t, sig, idx, th, nh)
        assert dec.solvable_by_ai is True, f"False positive manual on {subj}"


def test_unmatched_genuine_support_is_still_solvable(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    t = {
        "subject": "Credit note rounding discrepancy",
        "description": "SAL-DISC-777: credit note total comes out lower than invoice after discount.",
        "attachments_text": None,
    }
    sig = extract_signals(t)
    th, nh = retrieve_sources(t, idx)
    dec = decide_ticket(t, sig, idx, th, nh)
    assert dec.solvable_by_ai is True
    assert dec.visibility in ("direct", "technical_restricted")


def test_technical_routing_with_and_without_error_codes(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    # With error code
    t1 = {"subject": "Empty PDF", "description": "FIN-PRINT-620 since the update; PDF is blank.", "attachments_text": None}
    sig1 = extract_signals(t1)
    th1, nh1 = retrieve_sources(t1, idx)
    dec1 = decide_ticket(t1, sig1, idx, th1, nh1)
    assert dec1.solvable_by_ai is True
    assert dec1.requires_technical_team is True
    assert dec1.visibility == "technical_restricted"

    # Without error code: post-upgrade PDF truncation
    t2 = {
        "subject": "Order PDF truncated",
        "description": "Since yesterday's software upgrade, purchase order PDF drops the last 8 lines even though screen shows all rows.",
        "attachments_text": None,
    }
    sig2 = extract_signals(t2)
    th2, nh2 = retrieve_sources(t2, idx)
    dec2 = decide_ticket(t2, sig2, idx, th2, nh2)
    assert dec2.solvable_by_ai is True
    assert dec2.requires_technical_team is True

    # Without error code: duplicate order save on slow connection
    t3 = {
        "subject": "Duplicate order drafts",
        "description": "User pressed Confirm once on 9.2.6, screen slowed, and two order drafts were created.",
        "attachments_text": None,
    }
    sig3 = extract_signals(t3)
    th3, nh3 = retrieve_sources(t3, idx)
    dec3 = decide_ticket(t3, sig3, idx, th3, nh3)
    assert dec3.solvable_by_ai is True
    assert dec3.requires_technical_team is True

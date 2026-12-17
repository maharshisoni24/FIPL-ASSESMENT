"""Evidence-based confidence scoring (R7)."""

from .decide import DecisionResult
from .retrieve import RetrievedSource
from .signals import ClarityResult, TicketSignals


def compute_confidence(
    signals: TicketSignals,
    clarity: ClarityResult,
    decision: DecisionResult,
    ticket_hits: list[RetrievedSource],
    note_hits: list[RetrievedSource],
    citations: list[dict],
) -> float:
    """Compute overall solution confidence in [0, 1] strictly from retrieval/signal evidence."""
    if not citations or (not ticket_hits and not note_hits):
        # Empty citations must always yield low confidence (<= 0.30)
        base = 0.25 if decision.solvable_by_ai else 0.30
        if not clarity.is_clear:
            base -= 0.08
        if signals.injection_flagged:
            base -= 0.08
        return round(max(0.05, min(0.30, base)), 4)

    all_hits = sorted(ticket_hits + note_hits, key=lambda h: (-h.score, h.source_id))
    top_score = all_hits[0].score
    second_score = all_hits[1].score if len(all_hits) > 1 else 0.0
    margin = max(0.0, top_score - second_score)

    exact_code_bonus = 0.16 if any(h.matched_codes for h in ticket_hits[:2]) else 0.0
    note_support_bonus = 0.08 if (ticket_hits and note_hits) else 0.0

    # Agreement among top-k ticket hits on resolved_by_role (dev vs non-dev)
    agreement_bonus = 0.0
    if len(ticket_hits) >= 2:
        r0 = ticket_hits[0].resolved_by_role == "developer"
        r1 = ticket_hits[1].resolved_by_role == "developer"
        if r0 == r1:
            agreement_bonus = 0.06

    clarity_penalty = -0.15 if not clarity.is_clear else 0.0
    injection_penalty = -0.10 if signals.injection_flagged else 0.0

    raw = (
        0.70 * top_score
        + 0.08
        + exact_code_bonus
        + note_support_bonus
        + agreement_bonus
        + 0.12 * min(0.25, margin)
        + clarity_penalty
        + injection_penalty
    )
    return round(max(0.05, min(0.98, raw)), 4)

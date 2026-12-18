"""Decision logic for solvability (R1), technical routing (R4), and visibility."""

from dataclasses import dataclass
import re
from typing import Any

from .retrieve import RetrievedSource
from .signals import TicketSignals

# Generic request-type patterns motivated by KB non-support tickets (T-10008, T-10023..T-10028)
_NON_SUPPORT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\btraining\b", re.I),  # T-10025: payroll training request
     "Training request routed to account management."),
    (re.compile(r"\b(?:licence|license)\s+(?:renewal|cost|price|quote)\b", re.I),  # T-10028: licence renewal price
     "Commercial pricing or licence quotation routed to account management."),
    (re.compile(r"\b(?:build|create|develop)\s+(?:us\s+)?(?:a\s+)?new\s+(?:screen|dashboard|report|feature|connection)\b", re.I),  # T-10008, T-10027
     "New feature or custom build request routed to the project team."),
    (re.compile(r"\b(?:bring|move)\s+.*\bold\s+(?:system|data|records)\b", re.I),  # T-10026: old data migration
     "Data migration project request routed to the project team."),
    (re.compile(r"\b(?:office\s+vpn|vpn\s+will\s+not\s+connect|keyboard\s+layout)\b", re.I),  # T-10023, T-10024
     "Client network or hardware issue outside ERP support routed to client IT."),
)

# Generic defect cues motivated by developer-resolved KB tickets (T-10002, T-10004, T-10015, T-10032, T-10043, T-10049, T-10053, T-10058)
_TECH_DEFECT_PATTERNS: tuple[tuple[re.Pattern[str], float, str], ...] = (
    (re.compile(r"\b(?:token\s+service|worker|spooler|renderer)\b.*\b(?:stopped|down)\b|\bservice\s+shows?\s+stopped\b", re.I),  # T-10004
     0.65, "Stopped backend service cue"),
    (re.compile(r"\b(?:deadlock|lock\s+wait|database\s+lock|blocked\s+by\s+another)\b", re.I),  # T-10002, T-10015
     0.65, "Database lock or blocking job cue"),
    (re.compile(r"\b(?:one\s+press\s+makes?\s+two|timed-out.*twice|processed\s+twice)\b", re.I),  # T-10043
     0.60, "Duplicate record creation on single save"),
    (re.compile(r"\b(?:counted\s+twice|days\s+doubled)\b", re.I),  # T-10053
     0.48, "Duplicated batch/summary calculation"),
    (re.compile(r"\b(?:since|after)\s+(?:the\s+)?update\b.*\b(?:blank|stops?\s+at|preparing)\b", re.I),  # T-10032, T-10049, T-10058
     0.60, "Post-update rendering or job regression"),
    (re.compile(r"\b(?:hotfix|patch|stack\s+trace|sql\s+error)\b", re.I),  # T-10034, T-10043, T-10049, T-10053
     0.50, "Explicit software defect or hotfix cue"),
)

_KB_NON_SUPPORT_MARKERS = (
    "account manager",
    "project team",
    "client's it team",
    "client it",
    "outside erp",
    "no broken screen",
    "commercial quotation",
)


@dataclass(frozen=True)
class DecisionResult:
    """Output of R1 (solvable), R4 (technical), and visibility stages."""

    solvable_by_ai: bool
    solvable_confidence: float
    solvable_reason: str
    requires_technical_team: bool
    visibility: str
    tech_score: float
    tech_reasons: tuple[str, ...]


def _is_kb_non_support(tdoc: dict[str, Any]) -> bool:
    """Identify KB tickets that were routed out as non-support based on their public resolution."""
    blob = f"{tdoc.get('public_part', '')} {tdoc.get('root_cause', '')}".lower()
    return any(marker in blob for marker in _KB_NON_SUPPORT_MARKERS)


def _derive_dev_error_codes(index_data: dict[str, Any]) -> set[str]:
    """Extract error codes that historically required a developer in the KB."""
    dev_codes: set[str] = set()
    support_codes: set[str] = set()
    for tdoc in index_data.get("tickets", []):
        role = tdoc.get("resolved_by_role")
        for code in tdoc.get("error_codes") or []:
            if role == "developer":
                dev_codes.add(code)
            else:
                support_codes.add(code)
    # Only treat codes whose KB history is exclusively or predominantly developer-resolved
    return dev_codes - support_codes


def decide_ticket(
    signals: TicketSignals,
    index_data: dict[str, Any],
    ticket_hits: list[RetrievedSource],
    note_hits: list[RetrievedSource],
    tech_threshold: float = 0.45,
) -> DecisionResult:
    """Make R1 (solvable_by_ai), R4 (requires_technical_team), and visibility decisions."""
    combined = f"{signals.clean_subject}. {signals.clean_description} {signals.clean_attachments}".strip()

    # --- R1: Solvability ---
    for pat, reason in _NON_SUPPORT_PATTERNS:
        if pat.search(combined):
            return DecisionResult(
                solvable_by_ai=False,
                solvable_confidence=0.88,
                solvable_reason=reason[:400],
                requires_technical_team=False,
                visibility="manual",
                tech_score=0.0,
                tech_reasons=(),
            )

    if ticket_hits and not signals.error_codes:
        top = ticket_hits[0]
        if top.score >= 0.45 and _is_kb_non_support(top.doc):
            return DecisionResult(
                solvable_by_ai=False,
                solvable_confidence=round(min(0.90, 0.55 + top.score * 0.4), 4),
                solvable_reason="Matches historical non-support request routed to a human team."[:400],
                requires_technical_team=False,
                visibility="manual",
                tech_score=0.0,
                tech_reasons=(),
            )

    if ticket_hits and ticket_hits[0].matched_codes:
        solv_conf = 0.92
        solv_reason = f"Genuine ERP support issue matching documented code {', '.join(ticket_hits[0].matched_codes)}."
    elif ticket_hits or note_hits:
        best_s = max([h.score for h in ticket_hits + note_hits])
        solv_conf = round(min(0.90, 0.68 + best_s * 0.25), 4)
        solv_reason = "Genuine ERP support problem aligned with historical support knowledge."
    else:
        solv_conf = 0.72
        solv_reason = "Genuine ERP support problem; no exact KB match found, so guidance must remain cautious."

    # --- R4: Technical routing ---
    dev_codes = _derive_dev_error_codes(index_data)
    tech_score = 0.0
    tech_reasons: list[str] = []

    # 1. Retrieved developer-resolved neighbours weighted by similarity
    dev_weight = 0.0
    non_dev_weight = 0.0
    for hit in ticket_hits[:3]:
        if hit.resolved_by_role == "developer":
            dev_weight += hit.score
        else:
            non_dev_weight += hit.score * 0.6

    if dev_weight > non_dev_weight and dev_weight >= 0.35:
        contrib = min(0.70, dev_weight * 0.75)
        tech_score += contrib
        tech_reasons.append("Similar KB ticket(s) required developer intervention")

    # 2. Historical developer-only error codes
    matched_dev_codes = sorted(set(signals.error_codes) & dev_codes)
    if matched_dev_codes:
        tech_score += 0.55
        tech_reasons.append(f"Error code {', '.join(matched_dev_codes)} historically required developer fix")

    # 3. Technical defect wording signals
    for pat, weight, label in _TECH_DEFECT_PATTERNS:
        if pat.search(combined):
            tech_score += weight
            tech_reasons.append(label)

    # Version number paired with duplicate/regression symptom reinforces technical routing
    if signals.versions and tech_score > 0:
        tech_score += 0.12
        tech_reasons.append(f"Specific product version {', '.join(signals.versions)} referenced")

    # 4. Counter-evidence: strong non-developer module note bullet or non-dev exact error code
    if ticket_hits and ticket_hits[0].matched_codes and ticket_hits[0].resolved_by_role != "developer":
        tech_score -= 0.45
    if note_hits and note_hits[0].score >= 0.55 and not matched_dev_codes:
        tech_score -= 0.15

    tech_score = max(0.0, min(1.0, round(tech_score, 4)))
    requires_tech = tech_score >= tech_threshold
    visibility = "technical_restricted" if requires_tech else "direct"

    return DecisionResult(
        solvable_by_ai=True,
        solvable_confidence=round(solv_conf, 4),
        solvable_reason=solv_reason[:400],
        requires_technical_team=requires_tech,
        visibility=visibility,
        tech_score=tech_score,
        tech_reasons=tuple(dict.fromkeys(tech_reasons)),
    )

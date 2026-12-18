"""Decision logic for solvability (R1), technical routing (R4), and visibility."""

from dataclasses import dataclass
import re
from typing import Any

from .retrieve import RetrievedSource, retrieve_nonsupport_score
from .signals import TicketSignals

# KB non-support outcome phrases (T-10008, T-10023..T-10028) used to auto-identify non-support KB subset
_KB_NON_SUPPORT_MARKERS = (
    "account manager",
    "project team",
    "client's it team",
    "client it",
    "outside erp",
    "no broken screen",
    "commercial quotation",
)

# Guard against false-positive manual routing on real ERP defects (T-10032, T-10033, T-10049)
_ERP_DEFECT_GUARD_RE = re.compile(
    r"\b(?:fails?|failing|error|blocked|refuses?|stuck|blank|missing|wrong|doubled|stopped|truncated?|drops?|disabled|not\s+going|not\s+working|cannot\s+(?:post|save|open|export|print))\b",
    re.I,
)

# Secondary generic request-type lexicon, every cue motivated by KB non-support tickets (Rule F4)
_NON_SUPPORT_PATTERNS: tuple[tuple[re.Pattern[str], float, str], ...] = (
    # T-10025: staff training / onboarding session request
    (
        re.compile(
            r"\b(?:training|teach|onboard|onboarding|workshop)\b.{0,45}\b(?:staff|team|accountants?|buyers?|users?|session)\b|\b(?:half-day|training)\s+session\b",
            re.I,
        ),
        0.86,
        "Training or onboarding session request routed to account management.",
    ),
    # T-10028: commercial licence / support contract pricing inquiry
    (
        re.compile(
            r"\b(?:licen[cs]e|renewal|support\s+contract)\b.{0,45}\b(?:cost|price|pricing|quote|fee|next\s+year)\b|\b(?:how\s+much\s+will|commercial\s+quot)\b",
            re.I,
        ),
        0.88,
        "Commercial pricing or support-contract inquiry routed to account management.",
    ),
    # T-10008, T-10027: new custom build, dashboard, report, or mobile app request
    (
        re.compile(
            r"\b(?:build|create|develop)\b.{0,35}\b(?:new\s+(?:\w+\s+){0,3}(?:feature|screen|dashboard|report|app|connection|connector)|mobile\s+app)\b",
            re.I,
        ),
        0.88,
        "New feature, app, or custom report build routed to the project team.",
    ),
    # T-10027: new external integration / connector request when none exists yet
    (
        re.compile(
            r"\b(?:integrate|connect|sync)\b.{0,50}\b(?:no\s+(?:connection|connector)\s+(?:yet|exists)|automatically)\b|\b(?:integrate|connect)\s+[a-z0-9]+\s+orders\b",
            re.I,
        ),
        0.84,
        "New external integration request routed to the project team.",
    ),
    # T-10026: historical data migration project request
    (
        re.compile(
            r"\b(?:bring|move|migrat\w*)\b.{0,35}\b(?:old\s+(?:system|data|records)|years\s+of\s+records)\b",
            re.I,
        ),
        0.86,
        "Data migration project request routed to the project team.",
    ),
    # T-10023, T-10024: client hardware, network, VPN, or peripheral fault outside ERP
    (
        re.compile(
            r"\b(?:office\s+vpn|corporate\s+vpn|vpn\b.{0,25}\bnot\s+connect)\b"
            r"|\b(?:scanner|keyboard\s+layout|router|laptop)\b.{0,45}\b(?:outside\s+erp|text\s+editor|random\s+symbols|not\s+connect)\b"
            r"|\bprinter\b.{0,45}\b(?:light\s+flashing|flashing|desktop\s+app|hardware|cable)\b",
            re.I,
        ),
        0.86,
        "Client hardware or network issue outside ERP support routed to client IT.",
    ),
)

# Generic defect cues for R4, each motivated by developer-resolved KB tickets (Rule F4)
_TECH_DEFECT_PATTERNS: tuple[tuple[re.Pattern[str], float, str], ...] = (
    # T-10004, T-10058: background/token service or worker stopped
    (
        re.compile(
            r"\b(?:token\s+service|worker|spooler|renderer|export\s+job)\b.{0,30}\b(?:stopped|down|not\s+running)\b"
            r"|\bservice\s+shows?\s+stopped\b",
            re.I,
        ),
        0.65,
        "Stopped backend service or worker cue",
    ),
    # T-10002, T-10015: database lock / valuation job stuck for hours
    (
        re.compile(
            r"\b(?:deadlock|lock\s+wait|database\s+lock|blocked\s+by\s+another)\b"
            r"|\b(?:value|valuation)\s+(?:run|job)\b.{0,35}\b(?:hours|stuck|frozen)\b",
            re.I,
        ),
        0.65,
        "Database lock or stuck batch job cue",
    ),
    # T-10032, T-10049, T-10058: regression after software update/upgrade
    (
        re.compile(
            r"\b(?:since|after)\s+(?:the\s+|yesterday'?s\s+|last\s+night'?s\s+)?(?:software\s+)?(?:update|upgrade|upgrading)\b"
            r".{0,140}\b(?:blank|empty|missing|drops?|loses?|lost|truncated?|cuts?|stops?\s+at|preparing|stuck)\b",
            re.I,
        ),
        0.60,
        "Post-update/upgrade output or rendering regression",
    ),
    # T-10043: single save/click creating duplicate order/bill records
    (
        re.compile(
            r"\b(?:one|single)\s+(?:press|click|save)\b.{0,45}\b(?:two|duplicate|twice)\b"
            r"|\bclicking\s+save\s+once\b.{0,45}\b(?:two|duplicate)\b"
            r"|\b(?:pressed\s+\w+\s+once)\b.{0,45}\b(?:two|duplicate)\b"
            r"|\b(?:processed|saved)\s+twice\b",
            re.I,
        ),
        0.60,
        "Duplicate records created from single save action",
    ),
    # T-10053: attendance/batch summary doubled after retry
    (
        re.compile(
            r"\b(?:counted\s+twice|days\s+doubled|double\s+days\s+after|doubled\s+on\s+retry|doubled\s+after\s+retry)\b",
            re.I,
        ),
        0.52,
        "Duplicated batch/summary calculation after retry",
    ),
    # T-10058: scheduled background exports stuck in Preparing
    (
        re.compile(
            r"\b(?:timed|scheduled)\s+(?:background\s+)?exports?\b.{0,40}\b(?:preparing|forever|stuck)\b",
            re.I,
        ),
        0.60,
        "Scheduled background export queue stuck",
    ),
    # T-10034, T-10043, T-10049, T-10053: explicit hotfix/patch/SQL/stack trace
    (
        re.compile(r"\b(?:hotfix|patch|stack\s+trace|sql\s+error)\b", re.I),
        0.50,
        "Explicit software patch or stack trace cue",
    ),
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


def is_kb_non_support(tdoc: dict[str, Any]) -> bool:
    """Identify KB tickets routed out as non-support based on public resolution text."""
    blob = f"{tdoc.get('public_part', '')} {tdoc.get('root_cause', '')}".lower()
    return any(marker in blob for marker in _KB_NON_SUPPORT_MARKERS)


# Backward-compatible alias used by LOO evaluation script
_is_kb_non_support = is_kb_non_support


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
    return dev_codes - support_codes


def decide_ticket(
    ticket: dict[str, Any],
    signals: TicketSignals,
    index_data: dict[str, Any],
    ticket_hits: list[RetrievedSource],
    note_hits: list[RetrievedSource],
    tech_threshold: float = 0.45,
    nonsupport_min_score: float = 0.38,
    exclude_ids: set[str] | None = None,
) -> DecisionResult:
    """Make R1 (solvable_by_ai), R4 (requires_technical_team), and visibility decisions."""
    combined = f"{signals.clean_subject}. {signals.clean_description} {signals.clean_attachments}".strip()

    # --- R1: Solvability (primary: similarity to non-support KB subset; secondary: KB lexicon) ---
    ns_score, ns_id = retrieve_nonsupport_score(
        ticket, index_data, is_kb_non_support, exclude_ids=exclude_ids
    )
    has_erp_code = bool(signals.error_codes)
    has_erp_defect = bool(_ERP_DEFECT_GUARD_RE.search(combined))

    lex_conf = 0.0
    lex_reason = ""
    for pat, conf_val, reason in _NON_SUPPORT_PATTERNS:
        if pat.search(combined):
            lex_conf = conf_val
            lex_reason = reason
            break

    # Primary signal: strong similarity to KB non-support subset without ERP error code
    eff_ns_min = nonsupport_min_score + (0.10 if has_erp_defect else 0.0)
    if not has_erp_code and ns_score >= eff_ns_min:
        conf = round(min(0.95, max(lex_conf, 0.50 + ns_score * 0.55)), 4)
        return DecisionResult(
            solvable_by_ai=False,
            solvable_confidence=conf,
            solvable_reason=(
                lex_reason or f"Matches historical non-support request pattern ({ns_id})."
            )[:400],
            requires_technical_team=False,
            visibility="manual",
            tech_score=0.0,
            tech_reasons=(),
        )

    # Secondary signal: explicit non-support request lexicon, guarded against ERP defects with error codes
    if lex_reason and not has_erp_code:
        # Extra guard: if "printer"/"report" word matched weakly alongside ERP defect without hardware/new-build cue
        conf = round(min(0.92, lex_conf + 0.15 * ns_score), 4)
        return DecisionResult(
            solvable_by_ai=False,
            solvable_confidence=conf,
            solvable_reason=lex_reason[:400],
            requires_technical_team=False,
            visibility="manual",
            tech_score=0.0,
            tech_reasons=(),
        )

    # Also check top retrieved ticket if it's non-support and no ERP code
    if not has_erp_code and ticket_hits and ticket_hits[0].score >= 0.42 and is_kb_non_support(ticket_hits[0].doc):
        top_s = ticket_hits[0].score
        return DecisionResult(
            solvable_by_ai=False,
            solvable_confidence=round(min(0.92, 0.52 + top_s * 0.45), 4),
            solvable_reason="Matches historical non-support request routed to a human team."[:400],
            requires_technical_team=False,
            visibility="manual",
            tech_score=0.0,
            tech_reasons=(),
        )

    # Evidence-based solvability confidence for genuine support tickets
    if ticket_hits and ticket_hits[0].matched_codes:
        solv_conf = round(min(0.96, 0.78 + 0.18 * ticket_hits[0].score), 4)
        solv_reason = f"Genuine ERP support issue matching documented code {', '.join(ticket_hits[0].matched_codes)}."
    elif ticket_hits or note_hits:
        best_s = max(h.score for h in ticket_hits + note_hits)
        solv_conf = round(min(0.93, 0.62 + 0.30 * best_s - 0.15 * ns_score), 4)
        solv_reason = "Genuine ERP support problem aligned with historical support knowledge."
    elif has_erp_defect or has_erp_code:
        solv_conf = round(max(0.55, 0.78 - 0.25 * ns_score), 4)
        solv_reason = "Genuine ERP support problem; no exact KB match found, so guidance remains cautious."
    else:
        solv_conf = round(max(0.50, 0.68 - 0.25 * ns_score), 4)
        solv_reason = "Treated as ERP support problem with low retrieval evidence."

    # --- R4: Technical routing (A6) ---
    dev_codes = _derive_dev_error_codes(index_data)
    tech_score = 0.0
    tech_reasons: list[str] = []

    # 1. Similarity-weighted neighbour vote over top-3 retrieved tickets
    dev_weight = 0.0
    non_dev_weight = 0.0
    for hit in ticket_hits[:3]:
        if hit.resolved_by_role == "developer":
            dev_weight += hit.score
        else:
            non_dev_weight += hit.score * 0.55

    if dev_weight > non_dev_weight and dev_weight >= 0.32:
        tech_score += min(0.70, dev_weight * 0.75)
        tech_reasons.append("Similar KB ticket(s) required developer intervention")

    # 2. Historical developer-only error codes
    matched_dev_codes = sorted(set(signals.error_codes) & dev_codes)
    if matched_dev_codes:
        tech_score += 0.55
        tech_reasons.append(f"Error code {', '.join(matched_dev_codes)} historically required developer fix")

    # 3. KB-motivated generic defect cues (work even without error codes)
    cue_hits = 0
    for pat, weight, label in _TECH_DEFECT_PATTERNS:
        if pat.search(combined):
            tech_score += weight
            tech_reasons.append(label)
            cue_hits += 1

    # Version string paired with any defect/neighbour signal reinforces technical routing (T-10034, T-10043)
    if signals.versions and (tech_score > 0 or cue_hits > 0):
        tech_score += 0.12
        tech_reasons.append(f"Specific version {', '.join(signals.versions)} referenced alongside defect")

    # 4. Counter-evidence: strong non-dev KB code match (when no explicit defect cue) or strong user-side module bullet
    if (
        ticket_hits
        and ticket_hits[0].matched_codes
        and ticket_hits[0].resolved_by_role != "developer"
        and cue_hits == 0
    ):
        tech_score -= 0.45
        tech_reasons.append("Matched KB ticket with same error code was resolved without developer")
    if note_hits and note_hits[0].score >= 0.48 and not matched_dev_codes and cue_hits == 0:
        tech_score -= 0.15
        tech_reasons.append("Module-note guidance provides support/user steps")

    tech_score = max(0.0, min(1.0, round(tech_score, 4)))
    requires_tech = tech_score >= tech_threshold
    if not requires_tech and tech_score >= 0.20:
        tech_reasons.append("Evidence split or below threshold; defaulting conservatively to non-technical")

    visibility = "technical_restricted" if requires_tech else "direct"
    return DecisionResult(
        solvable_by_ai=True,
        solvable_confidence=solv_conf,
        solvable_reason=solv_reason[:400],
        requires_technical_team=requires_tech,
        visibility=visibility,
        tech_score=tech_score,
        tech_reasons=tuple(dict.fromkeys(tech_reasons)),
    )

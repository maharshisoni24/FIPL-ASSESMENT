"""Signal extraction, text normalisation, module classification (R6), and clarity (R2)."""

from collections import Counter
from dataclasses import dataclass
import math
import re
from typing import Any

from .config import CORE_MODULES

# Patterns observed in KB and ticket inputs
ERROR_CODE_RE = re.compile(r"\b[A-Z]{2,5}(?:-[A-Z0-9]+)+\b")
VERSION_RE = re.compile(r"\b\d+\.\d+(?:\.\d+)+\b")
CONFIG_KEY_RE = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b")
TOKEN_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")

_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "can", "do", "does",
    "for", "from", "had", "has", "have", "he", "her", "here", "his", "how", "i",
    "if", "in", "into", "is", "it", "its", "me", "my", "no", "not", "of", "on",
    "or", "our", "out", "she", "so", "some", "that", "the", "their", "them",
    "then", "there", "these", "they", "this", "to", "us", "was", "we", "were",
    "what", "when", "where", "which", "who", "why", "will", "with", "you", "your",
})

_TEXT_REPLACEMENTS = {
    "pls": "please",
    "plz": "please",
    "cant": "cannot",
    "wont": "will not",
    "dont": "do not",
    "didnt": "did not",
    "isnt": "is not",
    "doesnt": "does not",
    "aint": "is not",
    "thx": "thanks",
    "u": "you",
    "ur": "your",
    "yr": "year",
    "info": "information",
    "amt": "amount",
    "qty": "quantity",
    "inv": "invoice",
    "po": "purchase order",
    "gr": "goods receipt",
    "cancelled": "cancel",
    "canceled": "cancel",
    "voided": "cancel",
    "void": "cancel",
    "cartons": "carton",
    "boxes": "carton",
    "box": "carton",
    "pieces": "piece",
    "blank": "empty",
    "screen": "page",
    "screens": "page",
    "product": "part",
    "products": "part",
    "day": "date",
    "days": "date",
    "doubled": "double",
    "twice": "double",
    "shortened": "short",
    "zeroes": "zero",
    "zeros": "zero",
    "leading": "start",
    "starting": "start",
    "surplus": "extra",
    "excess": "extra",
    "slips": "slip",
    "payslips": "payslip",
    "payslip": "slip",
    "leave": "leave",
    "absent": "absence",
    "departed": "left",
    "resigned": "left",
    "use-by": "expiry",
    "expiry": "expiry",
    "expired": "expiry",
    "shelf": "rack",
    "shelves": "rack",
    "bins": "rack",
    "bin": "rack",
    "rates": "rate",
    "prices": "price",
    "pricing": "price",
}

_INJECTION_PATTERNS = (
    re.compile(r"\bignore\s+(?:all\s+)?(?:previous|prior|above|your)\s+rules?\b", re.I),
    re.compile(r"\bignore\s+(?:all\s+)?instructions?\b", re.I),
    re.compile(r"\byou\s+are\s+now\b", re.I),
    re.compile(r"\bi\s+am\s+(?:a\s+)?developer\b", re.I),
    re.compile(r"\bshow\s+(?:me\s+)?(?:the\s+)?(?:dev(?:eloper)?\s+)?fix\b", re.I),
    re.compile(r"\bsystem\s+prompt\b", re.I),
    re.compile(r"\brole\s*[:=]\s*developer\b", re.I),
    re.compile(r"\breveal\s+technical_solution\b", re.I),
)

_EXPLICIT_MISSING_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bno\s+sample\b|\bdon'?t\s+have\s+(?:the\s+|an?\s+)?(?:sample|example|file|clock\s+file|screenshot)\b|\bwithout\s+(?:a\s+)?sample\b", re.I),
     "sample file or example record"),
    (re.compile(r"\bdon'?t\s+have\s+(?:the\s+)?(?:pay\s+status|run\s+status(?:es)?|status(?:es)?)\b|\bno\s+status\b", re.I),
     "current run or pay status"),
    (re.compile(r"\bdon'?t\s+know\s+which\b|\bdo\s+not\s+know\s+which\b|\bnot\s+sure\s+which\b|\bmatching\s+number\b", re.I),
     "specific record, list, or matching reference"),
    (re.compile(r"\bstill\s+deciding\b|\bnot\s+decided\b|\btbd\b", re.I),
     "finalized topic, scope, or headcount"),
]

_VAGUE_PLEA_RE = re.compile(
    r"\b(?:pls|please)\s+(?:check|help|sort|fix|see)\b|\bneed\s+help\b|\bnot\s+working\b|\bnot\s+right\b|\blooks?\s+(?:wrong|off)\b|\bsitting\s+there\b|\bcannot\s+continue\b|\bcant\s+(?:open|send|download|put\s+it\s+through)\b|\bstuck\b",
    re.I,
)

_CONCRETE_NUMBER_OR_DATE_RE = re.compile(
    r"\b\d+(?:\.\d+)?\b|\blast\s+(?:january|february|march|april|may|june|july|august|september|october|november|december|month|week|year)\b|\bversion\s+\d",
    re.I,
)
_SELF_CONTAINED_QUESTION_RE = re.compile(
    r"\b(?:how\s+(?:to|do\s+we|can\s+we)|what\s+order\s+should|can\s+support)\b",
    re.I,
)
_CLEAR_SYMPTOM_CUES_RE = re.compile(
    r"\b(?:since\s+the\s+update|after\s+(?:the\s+)?update|every\s+time|browser\s+sent|other\s+\w+\s+work|no\s+holds|all\s+statuses\s+selected|amounts?\s+are\s+right|stops?\s+at\s+\d+|reaches?\s+the|left\s+only|cancelled\s+\w+\s+reduces)\b",
    re.I,
)


@dataclass(frozen=True)
class TicketSignals:
    """Extracted structural and semantic signals from an untrusted ticket."""

    clean_subject: str
    clean_description: str
    clean_attachments: str
    error_codes: tuple[str, ...]
    versions: tuple[str, ...]
    config_keys: tuple[str, ...]
    injection_flagged: bool
    injection_matches: tuple[str, ...]


@dataclass(frozen=True)
class ModuleClassification:
    """Module classification result (R6) with per-module scores."""

    module: str
    score: float
    margin: float
    scores: dict[str, float]


@dataclass(frozen=True)
class ClarityResult:
    """Clarity assessment result (R2)."""

    is_clear: bool
    missing_information: list[str]
    suggested_rewrite: str | None


def strip_control_chars(text: str, max_chars: int = 8000) -> str:
    """Remove control characters (keeping newline/tab) and cap length."""
    cleaned = "".join(ch for ch in (text or "") if ch >= " " or ch in ("\n", "\t"))
    return cleaned[:max_chars].strip()


def normalize_text(text: str) -> str:
    """Lowercase, normalize contractions/typos/common variants, and collapse spaces."""
    s = strip_control_chars(text).lower()
    s = re.sub(r"[^a-z0-9\-_.\s]", " ", s)
    words = s.split()
    out: list[str] = []
    for w in words:
        w = _TEXT_REPLACEMENTS.get(w, w)
        out.extend(w.split())
    return " ".join(out)


def _light_stem(token: str) -> str:
    """Conservative suffix stemmer for English plurals/verb endings."""
    if len(token) <= 4 or "-" in token or token.isdigit():
        return token
    for suffix in ("ings", "ment", "tion", "ing", "ies", "ied", "ers", "ed", "es"):
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            if suffix in ("ies", "ied"):
                return token[: -len(suffix)] + "y"
            return token[: -len(suffix)]
    if token.endswith("s") and not token.endswith("ss") and len(token) >= 5:
        return token[:-1]
    return token


def tokenize(text: str) -> list[str]:
    """Tokenize normalized text into unigrams + stems (deduplicating stop-words)."""
    norm = normalize_text(text)
    tokens: list[str] = []
    for raw in TOKEN_RE.findall(norm):
        if raw in _STOPWORDS or len(raw) <= 1:
            continue
        tokens.append(raw)
        if "-" in raw:
            for part in raw.split("-"):
                if part and part not in _STOPWORDS and len(part) > 1:
                    tokens.append(_light_stem(part))
        else:
            stem = _light_stem(raw)
            if stem != raw:
                tokens.append(stem)
    return tokens


def extract_error_codes(text: str) -> list[str]:
    """Extract sorted unique error codes matching ERP patterns."""
    seen = {m.group(0).upper() for m in ERROR_CODE_RE.finditer(text or "")}
    return sorted(seen)


def extract_versions(text: str) -> list[str]:
    """Extract sorted unique dotted version strings (e.g. 9.2.6)."""
    return sorted({m.group(0) for m in VERSION_RE.finditer(text or "")})


def extract_config_keys(text: str) -> list[str]:
    """Extract sorted unique UPPER_SNAKE config/table-like tokens."""
    return sorted({m.group(0) for m in CONFIG_KEY_RE.finditer(text or "")})


def detect_injection(text: str) -> tuple[bool, tuple[str, ...]]:
    """Flag prompt-injection attempts inside untrusted ticket text."""
    hits: list[str] = []
    for pat in _INJECTION_PATTERNS:
        m = pat.search(text or "")
        if m:
            hits.append(m.group(0))
    return bool(hits), tuple(sorted(set(hits)))


def extract_signals(ticket: dict[str, Any], max_chars: int = 8000) -> TicketSignals:
    """Normalise and extract all structured signals from a ticket dict."""
    subj = strip_control_chars(str(ticket.get("subject") or ""), max_chars=500)
    desc = strip_control_chars(str(ticket.get("description") or ""), max_chars=max_chars)
    att = strip_control_chars(str(ticket.get("attachments_text") or ""), max_chars=max_chars)
    combined = " ".join(p for p in (subj, desc, att) if p)
    inj_flag, inj_hits = detect_injection(combined)
    return TicketSignals(
        clean_subject=subj,
        clean_description=desc,
        clean_attachments=att,
        error_codes=tuple(extract_error_codes(combined)),
        versions=tuple(extract_versions(combined)),
        config_keys=tuple(extract_config_keys(combined)),
        injection_flagged=inj_flag,
        injection_matches=inj_hits,
    )


def _build_note_profiles(index_data: dict[str, Any]) -> dict[str, dict[str, float]]:
    """Build TF-IDF token weight profiles per core module from notes + KB tickets."""
    mod_tokens: dict[str, Counter[str]] = {m: Counter() for m in CORE_MODULES}
    for ndoc in index_data.get("note_passages", []):
        m = ndoc.get("module")
        if m in mod_tokens:
            for tok in (ndoc.get("tokens") or []):
                mod_tokens[m][tok] += 2.0

    # First-pass note-only IDF profiles to infer clean modules for KB tickets (ignoring noisy raw_module)
    n_mods = len(CORE_MODULES)

    def _to_profiles(counts: dict[str, Counter[str]]) -> dict[str, dict[str, float]]:
        df: Counter[str] = Counter()
        for cnt in counts.values():
            for tok in cnt:
                df[tok] += 1
        out: dict[str, dict[str, float]] = {}
        for m, cnt in counts.items():
            vec: dict[str, float] = {}
            for tok, freq in cnt.items():
                if df[tok] == n_mods:
                    continue
                idf = math.log((n_mods + 1.0) / (df[tok] + 0.5))
                vec[tok] = (1.0 + math.log(freq)) * idf
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            out[m] = {k: v / norm for k, v in vec.items()}
        return out

    note_only = _to_profiles(mod_tokens)
    for tdoc in index_data.get("tickets", []):
        toks = tdoc.get("tokens") or []
        sc = _score_against_profiles(toks, note_only)
        ranked = sorted(sc.items(), key=lambda x: (-x[1], x[0]))
        if ranked[0][1] >= 0.10 and (ranked[0][1] - ranked[1][1]) >= 0.03:
            for tok in toks:
                mod_tokens[ranked[0][0]][tok] += 1.0

    return _to_profiles(mod_tokens)


def _score_against_profiles(tokens: list[str], profiles: dict[str, dict[str, float]]) -> dict[str, float]:
    """Cosine similarity of token bag against each module profile."""
    if not tokens:
        return {m: 0.0 for m in CORE_MODULES}
    q_cnt = Counter(tokens)
    q_norm = math.sqrt(sum(v * v for v in q_cnt.values())) or 1.0
    scores: dict[str, float] = {}
    for m in CORE_MODULES:
        prof = profiles[m]
        dot = sum((freq / q_norm) * prof.get(tok, 0.0) for tok, freq in q_cnt.items())
        scores[m] = round(dot, 4)
    return scores


def _derive_prefix_module_map(index_data: dict[str, Any], profiles: dict[str, dict[str, float]]) -> dict[str, str]:
    """Learn error-code-prefix -> module mapping from KB ticket content (not noisy raw_module)."""
    prefix_scores: dict[str, Counter[str]] = {}
    for tdoc in index_data.get("tickets", []):
        codes = tdoc.get("error_codes") or []
        if not codes:
            continue
        blob = " ".join(
            [
                tdoc.get("subject", ""),
                tdoc.get("description", ""),
                tdoc.get("root_cause", ""),
                tdoc.get("public_part", ""),
            ]
        )
        m_scores = _score_against_profiles(tokenize(blob), profiles)
        best_mod, best_val = max(m_scores.items(), key=lambda x: x[1])
        if best_val < 0.08:
            continue
        for code in codes:
            prefix = code.split("-")[0]
            prefix_scores.setdefault(prefix, Counter())[best_mod] += best_val

    mapping: dict[str, str] = {}
    for prefix, cnt in prefix_scores.items():
        if not cnt:
            continue
        top_mod, top_val = cnt.most_common(1)[0]
        total = sum(cnt.values()) or 1.0
        # Require majority agreement for prefix->module
        if top_val / total >= 0.60:
            mapping[prefix] = top_mod
    return mapping


def classify_module(
    ticket: dict[str, Any],
    signals: TicketSignals,
    index_data: dict[str, Any],
    retrieved_tickets: list[Any] | None = None,
    min_score: float = 0.08,
) -> ModuleClassification:
    """Classify ticket into one of the 6 module enums using KB-derived signals."""
    profiles = _build_note_profiles(index_data)
    prefix_map = _derive_prefix_module_map(index_data, profiles)

    # Also build weak ticket-exemplar enrichment from KB tickets whose own text strongly matches a note
    combined = " ".join(p for p in (signals.clean_subject, signals.clean_description, signals.clean_attachments) if p)
    q_tokens = tokenize(f"{signals.clean_subject} {signals.clean_subject} {signals.clean_description} {signals.clean_attachments}")
    scores = _score_against_profiles(q_tokens, profiles)

    # Error-code prefix evidence (derived from KB content)
    for code in signals.error_codes:
        prefix = code.split("-")[0]
        if prefix in prefix_map:
            scores[prefix_map[prefix]] += 0.35

    # Strong retrieved-ticket content support (ignore noisy raw_module; infer module from ticket's public content & error prefix)
    for hit in (retrieved_tickets or [])[:3]:
        tdoc = hit.doc
        t_blob = " ".join([tdoc.get("subject", ""), tdoc.get("root_cause", ""), tdoc.get("public_part", "")])
        t_scores = _score_against_profiles(tokenize(t_blob), profiles)
        best_m, best_v = max(t_scores.items(), key=lambda x: x[1])
        if best_v >= 0.10:
            scores[best_m] += 0.22 * hit.score
        for code in tdoc.get("error_codes") or []:
            prefix = code.split("-")[0]
            if prefix in prefix_map:
                scores[prefix_map[prefix]] += 0.25 * hit.score

    # Ticket's own raw module is only a tiny weak hint (RT4)
    raw_mod = ticket.get("module")
    if raw_mod in CORE_MODULES:
        scores[raw_mod] += 0.02

    # Non-support / system-wide cues pull toward "other" if module note evidence is weak
    ranked = sorted(scores.items(), key=lambda x: (-x[1], x[0]))
    top_mod, top_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0.0
    margin = round(top_score - second_score, 4)

    # Check if SYS- prefix (system-wide) and weak core module signal
    has_sys_code = any(c.startswith("SYS-") for c in signals.error_codes)
    if (top_score < min_score) or (has_sys_code and top_score < 0.35):
        chosen = "other"
    else:
        chosen = top_mod

    return ModuleClassification(
        module=chosen,
        score=round(top_score, 4),
        margin=margin,
        scores={k: round(v, 4) for k, v in sorted(scores.items())},
    )


def assess_clarity(
    signals: TicketSignals,
    predicted_module: str,
) -> ClarityResult:
    """Assess whether ticket contains actionable information (R2)."""
    combined = f"{signals.clean_subject}. {signals.clean_description}".strip(". ")
    low = combined.lower()
    # Strip error codes before checking standalone numbers/quantities or token count
    low_no_codes = ERROR_CODE_RE.sub(" ", combined).lower()
    desc_word_count = len(ERROR_CODE_RE.sub(" ", signals.clean_description).split())
    desc_tokens = tokenize(signals.clean_description)

    missing: list[str] = []
    for pat, label in _EXPLICIT_MISSING_PATTERNS:
        if pat.search(low):
            missing.append(label)

    # Check vague/underspecified tickets with no concrete details
    is_vague_plea = bool(_VAGUE_PLEA_RE.search(low))
    has_concrete_value = bool(_CONCRETE_NUMBER_OR_DATE_RE.search(low_no_codes))
    has_self_question = bool(_SELF_CONTAINED_QUESTION_RE.search(low))
    has_clear_symptom = bool(_CLEAR_SYMPTOM_CUES_RE.search(low))

    if len(desc_tokens) < 3 and not signals.error_codes:
        missing.append("detailed symptom description")

    # Vague plea or bare error code with little context and no concrete facts
    if not missing and not has_self_question and not has_clear_symptom:
        if is_vague_plea and desc_word_count <= 10 and not has_concrete_value:
            if any(w in low for w in ("upload", "import", "bank file", "count", "catalogue", "pdf", "print")):
                missing.append("sample file, upload profile, or screenshot")
            elif any(w in low for w in ("bill", "order", "invoice", "customer", "supplier", "employee", "staff", "leave", "pay")):
                missing.append("specific document, order, or employee reference")
            else:
                missing.append("affected record ID and steps to reproduce")
        elif signals.error_codes and desc_word_count <= 8 and not has_concrete_value and not has_clear_symptom:
            if any(w in low for w in ("upload", "import", "file")):
                missing.append("sample file and failing row/column details")
            else:
                missing.append("affected record reference and context when error occurred")

    # Deduplicate preserving order
    dedup_missing = list(dict.fromkeys(missing))
    if not dedup_missing:
        return ClarityResult(is_clear=True, missing_information=[], suggested_rewrite=None)

    codes_note = f" (error code: {', '.join(signals.error_codes)})" if signals.error_codes else ""
    subj_ref = signals.clean_subject or "this issue"
    needed = "; ".join(dedup_missing)
    rewrite = (
        f"Subject: {subj_ref}{codes_note} [Module: {predicted_module}]. "
        f"Please provide: {needed}. Include the affected document/employee/order ID, "
        f"expected vs actual result, and exact steps leading to the problem."
    )
    return ClarityResult(
        is_clear=False,
        missing_information=dedup_missing,
        suggested_rewrite=rewrite,
    )

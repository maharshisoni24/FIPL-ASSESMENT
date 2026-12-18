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

# True typo/abbreviation normalisation only (no content synonyms — A4)
_TEXT_REPLACEMENTS = {
    "pls": "please",
    "plz": "please",
    "cant": "cannot",
    "wont": "will not",
    "dont": "do not",
    "didnt": "did not",
    "isnt": "is not",
    "doesnt": "does not",
    "thx": "thanks",
    "u": "you",
    "ur": "your",
    "amt": "amount",
    "qty": "quantity",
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

# Module object-noun patterns motivated by data/modules/*.txt (A7, Rule F4)
_MODULE_OBJECT_PATTERNS: dict[str, re.Pattern[str]] = {
    "hr_payroll": re.compile(  # MOD-HR_PAYROLL: payslip, payroll, attendance, leave, employee, badge
        r"\b(?:payslips?|payroll|salary|wages?|attendance|leave|employees?|joining|badge|overtime|biometric|clock\s+punch)\b",
        re.I,
    ),
    "procurement": re.compile(  # MOD-PROCUREMENT: purchase order, goods receipt, requisition, supplier, buyer
        r"\b(?:purchase\s+orders?|\bpo\b|goods\s+receipt|gr-\d+|requisitions?|suppliers?|buyers?|catalogue)\b",
        re.I,
    ),
    "inventory": re.compile(  # MOD-INVENTORY: stock, warehouse, store, batch, serial, crate, tool loan, valuation
        r"\b(?:stock|warehouses?|stores?|bins?|batch(?:es)?|serials?|crates?|tool\s+loans?|valuation|picking|use-by)\b",
        re.I,
    ),
    "finance": re.compile(  # MOD-FINANCE: supplier bill, cash book, petty cash, trial balance, bank, month close, voucher, expense
        r"\b(?:supplier\s+(?:bill|invoice)|vendor\s+bill|cash\s+book|petty\s+cash|trial\s+balance|bank|month[\s-]*(?:close|end)|ledger|vouchers?|expense\s+claims?|financial\s+report)\b",
        re.I,
    ),
    "sales": re.compile(  # MOD-SALES: sales order, customer, delivery note, credit limit/note, price list, quote, e-invoice
        r"\b(?:sales\s+orders?|customers?|delivery\s+notes?|credit\s+(?:limit|note)|price\s+lists?|quotes?|e-invoice|government\s+invoice|packing)\b",
        re.I,
    ),
}

# Generic missing-info admissions motivated by KB/support practice (A8, Rule F4)
_EXPLICIT_MISSING_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # T-10029, MOD-FINANCE: explicitly lacks sample file or screenshot
    (
        re.compile(
            r"\bno\s+(?:sample|screenshot|attachment|example)\b"
            r"|\bdon'?t\s+have\s+(?:the\s+|an?\s+)?(?:sample|example|file|screenshot|status|statuses)\b"
            r"|\bdo\s+not\s+have\s+(?:the\s+|an?\s+)?(?:sample|example|file|screenshot|status|statuses)\b",
            re.I,
        ),
        "sample file, screenshot, or current status",
    ),
    # T-10045, T-10059: explicitly unsure which object/list/reference
    (
        re.compile(
            r"\b(?:don'?t|do\s+not)\s+know\s+which\b|\bnot\s+sure\s+which\b|\bunsure\s+which\b",
            re.I,
        ),
        "specific record, list, or identifier",
    ),
    # Generic uncertainty about scope/count/topic before action
    (
        re.compile(r"\bstill\s+deciding\b|\bnot\s+(?:yet\s+)?decided\b", re.I),
        "finalized scope or counts",
    ),
)

# Generic vague complaint cues motivated by unclear KB tickets (T-10003, T-10005, T-10007, T-10012, T-10022, T-10045)
_VAGUE_COMPLAINT_RE = re.compile(
    r"\b(?:pls|please)\s+(?:check|help|sort|fix|see)\b"
    r"|\bneed\s+help\b|\bnot\s+working\b|\bnot\s+right\b"
    r"|\blooks?\s+(?:wrong|off)\b|\bstuck\b|\bwrong\s+again\b|\bsomething\s+wrong\b",
    re.I,
)

# History-only reference without concrete detail (T-10003, T-10022, T-10045)
_HISTORY_ONLY_RE = re.compile(r"\b(?:again|same\s+as\s+before)\b", re.I)

# Object/record identifier presence (T-10006, T-10034, T-10038, T-10043, T-10049)
_OBJECT_ID_OR_VALUE_RE = re.compile(
    r"\b\d+(?:\.\d+)?\b"
    r"|\b(?:january|february|march|april|may|june|july|august|september|october|november|december)\b"
    r"|\b(?:so|po|gr|inv|bill|order|emp|id)[-_]?\d+\b",
    re.I,
)

# Self-contained procedural/policy question cues (T-10013, MOD-*)
_SELF_QUESTION_RE = re.compile(
    r"\b(?:how\s+(?:to|do\s+we|can\s+we)|what\s+order\s+should|can\s+support)\b",
    re.I,
)

# Concrete symptom/mechanism cues motivated by clear KB tickets (T-10004, T-10019, T-10030, T-10032, T-10033, T-10041, T-10042, T-10051, T-10053, T-10055..T-10060)
_CONCRETE_MECHANISM_RE = re.compile(
    r"\b(?:since|after)\s+(?:the\s+|yesterday'?s\s+|last\s+night'?s\s+)?(?:update|upgrade|upgrading|role\s+change)\b"
    r"|\b(?:every\s+time|even\s+though|while\s+the\s+screen|still\s+(?:has|shows?|chooses?|prints?|uses?)\s+(?:the\s+)?old)\b"
    r"|\b(?:value\s+date|booking\s+date|saved\s+login|token\s+service|semicolon|comma|wrong\s+(?:language|department)|status\s+(?:says|is)\s+saved)\b"
    r"|\b(?:cancelled\s+\w+\s+still|abandoned\s+draft|physical\s+label|new\s+address\s+is\s+active|all\s+statuses)\b",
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
    """Lowercase, normalize contractions/typos, and collapse spaces."""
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
        if best_val < 0.16:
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
        if top_val / total >= 0.60:
            mapping[prefix] = top_mod
    return mapping


def classify_module(
    ticket: dict[str, Any],
    signals: TicketSignals,
    index_data: dict[str, Any],
    retrieved_tickets: list[Any] | None = None,
    retrieved_notes: list[Any] | None = None,
    min_score: float = 0.08,
    is_non_support: bool = False,
) -> ModuleClassification:
    """Classify ticket into one of the 6 module enums using KB-derived signals (A7)."""
    profiles = _build_note_profiles(index_data)
    prefix_map = _derive_prefix_module_map(index_data, profiles)

    combined = " ".join(p for p in (signals.clean_subject, signals.clean_description, signals.clean_attachments) if p)
    q_tokens = tokenize(f"{signals.clean_subject} {signals.clean_subject} {signals.clean_description} {signals.clean_attachments}")
    scores = _score_against_profiles(q_tokens, profiles)

    # Error-code prefix evidence (derived from KB content)
    for code in signals.error_codes:
        prefix = code.split("-")[0]
        if prefix in prefix_map:
            scores[prefix_map[prefix]] += 0.35

    # Module object-noun cues derived from module notes (A7)
    for mod, pat in _MODULE_OBJECT_PATTERNS.items():
        hits = len(pat.findall(combined))
        if hits:
            scores[mod] += min(0.24, 0.10 * hits)

    # Retrieved KB ticket content & error-code prefix support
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

    # Retrieved module-note passage support
    for nhit in (retrieved_notes or [])[:2]:
        n_mod = nhit.module
        if n_mod in scores:
            scores[n_mod] += 0.20 * nhit.score

    # Ticket's own raw module is only a tiny weak hint (RT4)
    raw_mod = ticket.get("module")
    if raw_mod in CORE_MODULES:
        scores[raw_mod] += 0.02

    ranked = sorted(scores.items(), key=lambda x: (-x[1], x[0]))
    top_mod, top_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0.0
    margin = round(top_score - second_score, 4)

    has_sys_code = any(c.startswith("SYS-") for c in signals.error_codes)
    has_obj_noun = any(pat.search(combined) for pat in _MODULE_OBJECT_PATTERNS.values())
    # A7: SYS-codes without module nouns and 1-token queries without codes map to "other"
    if has_sys_code and not has_obj_noun:
        chosen = "other"
    elif len(q_tokens) <= 1 and not signals.error_codes and not has_obj_noun:
        chosen = "other"
    elif is_non_support and top_score < min_score:
        chosen = "other"
    elif top_score < 0.04 and margin < 0.015:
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
    """Assess whether ticket contains actionable information using generic signals (A8)."""
    combined = f"{signals.clean_subject}. {signals.clean_description}".strip(". ")
    low = combined.lower()
    low_no_codes = ERROR_CODE_RE.sub(" ", combined).lower()
    desc_words = ERROR_CODE_RE.sub(" ", signals.clean_description).split()
    desc_tokens = tokenize(signals.clean_description)
    all_tokens = tokenize(combined)

    missing: list[str] = []

    # 1. Explicit missing attachments/identifiers/scope
    for pat, label in _EXPLICIT_MISSING_PATTERNS:
        if pat.search(low):
            missing.append(label)

    # 2. Extremely short or empty description
    if len(desc_tokens) < 3 and not signals.error_codes:
        missing.append("detailed symptom description")

    has_object_val = bool(_OBJECT_ID_OR_VALUE_RE.search(low_no_codes))
    has_vague = bool(_VAGUE_COMPLAINT_RE.search(low))
    has_history = bool(_HISTORY_ONLY_RE.search(low))
    has_question = bool(_SELF_QUESTION_RE.search(low))
    has_mechanism = bool(_CONCRETE_MECHANISM_RE.search(low))

    # 3. History reference without concrete content ("again", "same as before")
    if has_history and len(desc_words) <= 9 and not has_object_val and not has_mechanism:
        missing.append("specific affected record and steps since last occurrence")

    # 4. Vague complaint with no concrete symptom mechanism or object identifier
    if not missing and not has_question and not has_mechanism:
        if has_vague and len(desc_words) <= 10 and not has_object_val:
            if any(w in low for w in ("upload", "import", "file", "print", "layout", "pdf")):
                missing.append("sample file, upload profile, or layout details")
            else:
                missing.append("affected record reference and concrete symptom details")
        elif signals.error_codes and len(desc_words) <= 6 and not has_object_val:
            # Bare error code + tiny plea (e.g. "FIN-DATE-012 pls sort")
            missing.append("affected document, user, or date context")
        elif not signals.error_codes and not has_object_val and len(desc_words) <= 8 and len(all_tokens) <= 9:
            # Short underspecified description lacking both code and concrete details (e.g. "stock moved yesterday not showing here")
            missing.append("affected document or transfer reference and module context")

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

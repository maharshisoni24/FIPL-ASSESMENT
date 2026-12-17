"""Signal extraction, text normalisation, module classification (R6), and clarity (R2)."""

import re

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
    "boxes": "box",
    "pieces": "piece",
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

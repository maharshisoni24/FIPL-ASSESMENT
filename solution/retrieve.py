"""Hybrid KB retrieval over past tickets and module-note passages."""

from dataclasses import dataclass
import math
from typing import Any

from .signals import extract_config_keys, extract_error_codes, extract_versions, tokenize


@dataclass(frozen=True)
class RetrievedSource:
    """One retrieved KB source (ticket or module note) with score and evidence."""

    source_id: str
    source_type: str  # "ticket" or "module_note"
    score: float
    matched_terms: tuple[str, ...]
    matched_codes: tuple[str, ...]
    quote: str
    module: str | None
    resolved_by_role: str | None
    doc: dict[str, Any]


def _idf(term: str, df: dict[str, int], n_docs: int) -> float:
    """Smooth BM25 IDF."""
    freq = df.get(term, 0)
    return math.log(1.0 + (n_docs - freq + 0.5) / (freq + 0.5))


def _bm25_normalized(
    query_tokens: list[str],
    doc_tf: dict[str, int],
    doc_len: int,
    corpus_stats: dict[str, Any],
    k1: float = 1.5,
    b: float = 0.75,
) -> tuple[float, list[str]]:
    """Compute query-normalized BM25 score in [0, 1] plus matched terms."""
    if not query_tokens or doc_len == 0:
        return 0.0, []
    n_docs = corpus_stats["n_docs"]
    avgdl = corpus_stats["avgdl"] or 1.0
    df = corpus_stats["df"]

    unique_q = list(dict.fromkeys(query_tokens))
    raw_score = 0.0
    ideal_score = 0.0
    matched: list[str] = []

    for term in unique_q:
        idf = _idf(term, df, n_docs)
        # Ideal single-hit term contribution at avgdl
        ideal_score += idf * ((k1 + 1.0) / (1.0 + k1))
        tf = doc_tf.get(term, 0)
        if tf > 0:
            matched.append(term)
            denom = tf + k1 * (1.0 - b + b * (doc_len / avgdl))
            raw_score += idf * (tf * (k1 + 1.0) / denom)

    if ideal_score <= 0.0:
        return 0.0, []
    norm_bm25 = min(1.0, raw_score / ideal_score)
    return norm_bm25, matched


def retrieve_sources(
    ticket: dict[str, Any],
    index_data: dict[str, Any],
    predicted_module: str | None = None,
    min_score: float = 0.32,
    note_min_score: float | None = None,
    top_k_tickets: int = 5,
    top_k_notes: int = 3,
    exclude_ids: set[str] | None = None,
) -> tuple[list[RetrievedSource], list[RetrievedSource]]:
    """Retrieve relevant past tickets and module-note passages above min_score."""
    excluded = exclude_ids or set()
    valid_ticket_ids = set(index_data["valid_ticket_ids"])
    valid_note_ids = set(index_data["valid_note_ids"])

    subject = str(ticket.get("subject") or "")
    description = str(ticket.get("description") or "")
    attachments = str(ticket.get("attachments_text") or "")
    raw_module = ticket.get("module")
    combined_text = " ".join(p for p in (subject, description, attachments) if p)

    q_codes = set(extract_error_codes(combined_text))
    q_cfgs = set(extract_config_keys(combined_text))
    q_versions = set(extract_versions(combined_text))
    # Weight subject tokens slightly by repeating subject once in query tokens
    q_tokens = tokenize(f"{subject} {subject} {description} {attachments}")

    ticket_hits: list[RetrievedSource] = []
    t_corpus = index_data["ticket_bm25"]

    for tdoc in index_data["tickets"]:
        tid = tdoc["id"]
        if tid in excluded or tid not in valid_ticket_ids:
            continue
        doc_codes = set(tdoc.get("error_codes") or [])
        doc_cfgs = set(tdoc.get("config_keys") or [])
        code_overlap = sorted(q_codes & doc_codes)
        cfg_overlap = sorted(q_cfgs & doc_cfgs)

        bm25_score, matched_terms = _bm25_normalized(
            q_tokens, tdoc["tf"], tdoc["doc_len"], t_corpus
        )
        version_bonus = 0.05 if (q_versions and any(v in tdoc.get("description", "") for v in q_versions)) else 0.0
        code_bonus = 0.60 if code_overlap else 0.0
        cfg_bonus = 0.25 if cfg_overlap else 0.0

        mod_hint = predicted_module or (raw_module if raw_module in ("finance", "inventory", "sales", "procurement", "hr_payroll") else None)
        mod_bonus = 0.04 if (mod_hint and tdoc.get("raw_module") == mod_hint) else 0.0
        # Penalize if both query and candidate specify error codes with zero overlap
        code_conflict_penalty = -0.25 if (q_codes and doc_codes and not code_overlap) else 0.0

        score = min(1.0, max(0.0, bm25_score * 0.72 + code_bonus + cfg_bonus + version_bonus + mod_bonus + code_conflict_penalty))
        # Require >=2 matched terms when there is no exact code/config overlap (prevents 1-word matches)
        if not code_overlap and not cfg_overlap and (len(matched_terms) < 2 or bm25_score < 0.24):
            continue
        if score < min_score:
            continue

        quote = (tdoc.get("public_part") or "")[:500]

        ticket_hits.append(
            RetrievedSource(
                source_id=tid,
                source_type="ticket",
                score=round(score, 4),
                matched_terms=tuple(matched_terms[:10]),
                matched_codes=tuple(code_overlap),
                quote=quote,
                module=tdoc.get("raw_module"),
                resolved_by_role=tdoc.get("resolved_by_role"),
                doc=tdoc,
            )
        )

    ticket_hits.sort(key=lambda x: (-x.score, x.source_id))
    ticket_hits = ticket_hits[:top_k_tickets]

    # Retrieve module-note passages and aggregate best passage per parent MOD-* note
    best_by_note: dict[str, RetrievedSource] = {}
    n_corpus = index_data["note_bm25"]
    note_q_tokens = tokenize(f"{subject} {description} {attachments}")

    for ndoc in index_data["note_passages"]:
        parent_id = ndoc["parent_id"]
        if parent_id in excluded or parent_id not in valid_note_ids:
            continue
        bm25_score, matched_terms = _bm25_normalized(
            note_q_tokens, ndoc["tf"], ndoc["doc_len"], n_corpus
        )
        # Require >=2 distinct matched terms for module-note passages
        if len(matched_terms) < 2:
            continue
        # Short bullet passages should not be over-penalized by long query wording
        doc_unique = set(ndoc.get("tokens") or [])
        doc_idf_total = sum(_idf(t, n_corpus["df"], n_corpus["n_docs"]) for t in doc_unique) or 1.0
        matched_idf = sum(_idf(t, n_corpus["df"], n_corpus["n_docs"]) for t in matched_terms)
        passage_cov = min(1.0, matched_idf / doc_idf_total) if len(matched_terms) >= 2 else 0.0

        bullet_bonus = 0.08 if ndoc.get("is_bullet") else 0.0
        mod_bonus = 0.06 if (predicted_module and ndoc.get("module") == predicted_module) else 0.0
        blended = 0.60 * bm25_score + 0.40 * passage_cov
        score = min(1.0, blended * 0.88 + bullet_bonus + mod_bonus)
        eff_note_min = min_score if note_min_score is None else note_min_score
        if score < eff_note_min:
            continue

        quote = ndoc["text"][:500]

        cand = RetrievedSource(
            source_id=parent_id,
            source_type="module_note",
            score=round(score, 4),
            matched_terms=tuple(matched_terms[:10]),
            matched_codes=(),
            quote=quote,
            module=ndoc.get("module"),
            resolved_by_role=None,
            doc=ndoc,
        )
        prev = best_by_note.get(parent_id)
        if prev is None or cand.score > prev.score:
            best_by_note[parent_id] = cand

    note_hits = sorted(best_by_note.values(), key=lambda x: (-x.score, x.source_id))[:top_k_notes]
    return ticket_hits, note_hits


def retrieve_nonsupport_score(
    ticket: dict[str, Any],
    index_data: dict[str, Any],
    is_nonsupport_fn: Any,
    exclude_ids: set[str] | None = None,
) -> tuple[float, str | None]:
    """Compute best BM25 similarity strictly against non-support KB tickets (A5)."""
    excluded = exclude_ids or set()
    subject = str(ticket.get("subject") or "")
    description = str(ticket.get("description") or "")
    attachments = str(ticket.get("attachments_text") or "")
    q_tokens = tokenize(f"{subject} {subject} {description} {attachments}")
    t_corpus = index_data["ticket_bm25"]

    best_score = 0.0
    best_id: str | None = None
    for tdoc in index_data.get("tickets", []):
        tid = tdoc["id"]
        if tid in excluded or not is_nonsupport_fn(tdoc):
            continue
        bm25_score, matched = _bm25_normalized(q_tokens, tdoc["tf"], tdoc["doc_len"], t_corpus)
        if len(matched) < 2:
            continue
        if bm25_score > best_score:
            best_score = bm25_score
            best_id = tid
    return round(best_score, 4), best_id

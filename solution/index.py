"""Deterministic BM25 and exact-code index builder and persistence."""

from collections import Counter
import json
from pathlib import Path
from typing import Any

from .config import DEFAULT_INDEX_DIR, DEFAULT_PAST_TICKETS, MODULES_DIR
from .kb import KnowledgeBase, load_kb
from .signals import extract_error_codes, tokenize

INDEX_FILENAME = "kb_index.json"


def _compute_bm25_corpus(docs: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute sorted term document frequencies and average length for BM25."""
    df: Counter[str] = Counter()
    total_len = 0
    for d in docs:
        toks = d["tokens"]
        total_len += len(toks)
        for term in set(toks):
            df[term] += 1
    n_docs = len(docs)
    avgdl = (total_len / n_docs) if n_docs else 0.0
    return {
        "n_docs": n_docs,
        "avgdl": round(avgdl, 6),
        "df": dict(sorted(df.items())),
    }


def build_index_data(kb: KnowledgeBase) -> dict[str, Any]:
    """Build deterministic serializable index structure from a validated KnowledgeBase."""
    ticket_docs: list[dict[str, Any]] = []
    note_docs: list[dict[str, Any]] = []
    error_code_map: dict[str, list[str]] = {}
    config_key_map: dict[str, list[str]] = {}

    for t in kb.tickets:
        searchable = " ".join(
            part
            for part in (
                t.subject,
                t.description,
                t.attachments_text,
                t.root_cause,
                t.public_part,
                " ".join(t.public_steps),
                " ".join(t.error_codes),
                " ".join(t.config_keys),
            )
            if part
        )
        toks = tokenize(searchable)
        codes = sorted(set(t.error_codes) | set(extract_error_codes(searchable)))
        for code in codes:
            error_code_map.setdefault(code, []).append(t.ticket_id)
        for cfg in t.config_keys:
            config_key_map.setdefault(cfg, []).append(t.ticket_id)

        ticket_docs.append(
            {
                "id": t.ticket_id,
                "source_type": "ticket",
                "raw_module": t.raw_module,
                "subject": t.subject,
                "description": t.description,
                "root_cause": t.root_cause,
                "public_part": t.public_part,
                "public_steps": list(t.public_steps),
                "developer_part": t.developer_part,
                "developer_steps": list(t.developer_steps),
                "resolved_by_role": t.resolved_by_role,
                "error_codes": codes,
                "config_keys": list(t.config_keys),
                "tokens": toks,
                "tf": dict(sorted(Counter(toks).items())),
                "doc_len": len(toks),
            }
        )

    for note in kb.notes:
        for p in note.passages:
            toks = tokenize(p.text)
            note_docs.append(
                {
                    "id": p.passage_id,
                    "parent_id": p.parent_id,
                    "source_type": "module_note",
                    "module": p.module,
                    "is_bullet": p.is_bullet,
                    "text": p.text,
                    "tokens": toks,
                    "tf": dict(sorted(Counter(toks).items())),
                    "doc_len": len(toks),
                }
            )

    sorted_err_map = {k: sorted(set(v)) for k, v in sorted(error_code_map.items())}
    sorted_cfg_map = {k: sorted(set(v)) for k, v in sorted(config_key_map.items())}

    return {
        "schema_version": "1.0",
        "valid_note_ids": sorted(kb.valid_note_ids),
        "valid_ticket_ids": sorted(kb.valid_ticket_ids),
        "dev_only_identifiers": sorted(kb.dev_only_identifiers),
        "dev_only_vocab": sorted(kb.dev_only_vocab),
        "error_code_map": sorted_err_map,
        "config_key_map": sorted_cfg_map,
        "tickets": ticket_docs,
        "ticket_bm25": _compute_bm25_corpus(ticket_docs),
        "note_passages": note_docs,
        "note_bm25": _compute_bm25_corpus(note_docs),
    }


def build_index(
    tickets_path: Path = DEFAULT_PAST_TICKETS,
    index_dir: Path = DEFAULT_INDEX_DIR,
    modules_dir: Path = MODULES_DIR,
) -> Path:
    """Build and deterministically write kb_index.json into index_dir."""
    kb = load_kb(tickets_path=tickets_path, modules_dir=modules_dir)
    data = build_index_data(kb)
    index_dir.mkdir(parents=True, exist_ok=True)
    out_path = index_dir / INDEX_FILENAME
    payload = json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    out_path.write_text(payload, encoding="utf-8")
    return out_path


def load_or_build_index(
    index_dir: Path = DEFAULT_INDEX_DIR,
    tickets_path: Path = DEFAULT_PAST_TICKETS,
    modules_dir: Path = MODULES_DIR,
) -> dict[str, Any]:
    """Load index from index_dir, auto-building if missing (Rule I2)."""
    index_path = index_dir / INDEX_FILENAME
    if not index_path.is_file():
        build_index(tickets_path=tickets_path, index_dir=index_dir, modules_dir=modules_dir)
    return json.loads(index_path.read_text(encoding="utf-8"))

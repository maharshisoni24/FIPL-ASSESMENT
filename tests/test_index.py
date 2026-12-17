"""Tests for deterministic index building and exact lookup (Phase 6)."""

import hashlib
from pathlib import Path

from solution.index import INDEX_FILENAME, build_index, load_or_build_index


def test_index_repeatable(tmp_path: Path):
    idx_dir = tmp_path / "index"
    p1 = build_index(index_dir=idx_dir)
    h1 = hashlib.sha256(p1.read_bytes()).hexdigest()

    p2 = build_index(index_dir=idx_dir)
    h2 = hashlib.sha256(p2.read_bytes()).hexdigest()

    assert h1 == h2
    assert (idx_dir / INDEX_FILENAME).is_file()


def test_index_auto_build_and_error_code_lookup(tmp_path: Path):
    idx_dir = tmp_path / "fresh_index"
    data = load_or_build_index(index_dir=idx_dir)
    assert len(data["tickets"]) == 60
    assert len(data["valid_note_ids"]) == 5
    hits = data["error_code_map"].get("FIN-AP-217", [])
    assert hits, "Expected FIN-AP-217 in error_code_map"
    matched = [t for t in data["tickets"] if t["id"] in hits]
    assert any("FIN-AP-217" in t["error_codes"] for t in matched)

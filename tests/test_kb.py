"""Tests for KB loading, public/developer splitting, and isolation (Phase 5)."""

import json
from pathlib import Path
import pytest

from solution.config import DATA_DIR
from solution.kb import load_kb, split_public_developer


def test_kb_ids():
    kb = load_kb()
    assert kb.valid_note_ids == {
        "MOD-FINANCE",
        "MOD-INVENTORY",
        "MOD-SALES",
        "MOD-PROCUREMENT",
        "MOD-HR_PAYROLL",
    }
    assert len(kb.valid_ticket_ids) == 60
    assert len(kb.valid_ids()) == 65

    practice_path = DATA_DIR / "tickets" / "practice_tickets.json"
    practice_items = json.loads(practice_path.read_text(encoding="utf-8"))
    practice_ids = {item["input"]["ticket_id"] for item in practice_items}
    assert kb.valid_ids().isdisjoint(practice_ids)

    with pytest.raises(ValueError):
        load_kb(tickets_path=practice_path)


def test_kb_refuses_unwrapped_practice_inputs(tmp_path: Path):
    practice_path = DATA_DIR / "tickets" / "practice_tickets.json"
    practice_items = json.loads(practice_path.read_text(encoding="utf-8"))
    only_inputs = tmp_path / "inputs.json"
    only_inputs.write_text(json.dumps([x["input"] for x in practice_items]), encoding="utf-8")
    with pytest.raises(ValueError):
        load_kb(tickets_path=only_inputs)


def test_split_public_dev():
    pub, dev = split_public_developer(
        "Public: Safe summary. Assigned developer only: restart worker-a and clear LOCK_X."
    )
    assert pub == "Safe summary."
    assert dev.startswith("Assigned developer only:")

    kb = load_kb()
    dev_tickets = [t for t in kb.tickets if t.resolved_by_role == "developer"]
    assert len(dev_tickets) == 10
    for t in dev_tickets:
        assert "assigned developer only" not in t.public_part.lower()
        assert "assigned developer only" in t.developer_part.lower()
        assert t.public_steps == ()
        assert len(t.developer_steps) > 0
        for ident in kb.dev_only_identifiers:
            assert ident not in t.public_part

    for t in kb.tickets:
        assert "assigned developer only" not in kb.public_text_for(t.ticket_id).lower()

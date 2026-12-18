"""Guard against practice-tuned phrases, reference solutions, or ticket IDs in solution/ (A4)."""

import ast
import json
import re

from solution.config import DATA_DIR, MODULES_DIR, ROOT_DIR


def _word_trigrams(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {" ".join(words[i : i + 3]) for i in range(max(0, len(words) - 2))}


def _extract_string_literals(py_source: str) -> list[str]:
    tree = ast.parse(py_source)
    out: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            out.append(node.value)
    return out


def test_no_practice_only_trigrams_or_ids_in_solution():
    past = json.loads((DATA_DIR / "tickets" / "past_tickets.json").read_text(encoding="utf-8"))
    practice = json.loads((DATA_DIR / "tickets" / "practice_tickets.json").read_text(encoding="utf-8"))

    kb_trigrams: set[str] = set()
    for t in past:
        for field in ("subject", "description", "attachments_text", "root_cause", "solution"):
            kb_trigrams |= _word_trigrams(str(t.get(field) or ""))
        for step in t.get("resolution_steps") or []:
            kb_trigrams |= _word_trigrams(str(step))
    for path in MODULES_DIR.glob("*.txt"):
        kb_trigrams |= _word_trigrams(path.read_text(encoding="utf-8"))

    practice_only_trigrams: set[str] = set()
    ref_solutions: list[str] = []
    for item in practice:
        inp = item["input"]
        txt = " ".join(str(inp.get(f) or "") for f in ("subject", "description", "attachments_text"))
        practice_only_trigrams |= (_word_trigrams(txt) - kb_trigrams)
        ref = (item["gold"].get("reference_solution") or "").strip()
        if ref:
            ref_solutions.append(ref)

    for py_file in sorted((ROOT_DIR / "solution").glob("*.py")):
        src = py_file.read_text(encoding="utf-8")
        for ref in ref_solutions:
            assert ref not in src, f"Practice reference_solution found in {py_file.name}"

        code_only = "\n".join(line.split("#", 1)[0] for line in src.splitlines())
        assert not re.search(r"\bT-[0-9]{4,6}\b", code_only), f"Ticket ID literal in {py_file.name}"

        for lit in _extract_string_literals(src):
            lit_norm = " ".join(re.findall(r"[a-z0-9]+", lit.lower()))
            for tri in practice_only_trigrams:
                assert tri not in lit_norm, (
                    f"Practice-only 3-gram {tri!r} found in string literal of {py_file.name}: {lit!r}"
                )

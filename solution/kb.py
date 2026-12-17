"""Knowledge-base loader, public/developer splitter, and isolation checks."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any

from .config import CORE_MODULES, DEFAULT_PAST_TICKETS, MODULES_DIR

_DEV_MARKER_RE = re.compile(r"assigned\s+developer\s+only\s*:", re.IGNORECASE)
_PUBLIC_PREFIX_RE = re.compile(r"^\s*public\s*:\s*", re.IGNORECASE)
_HOTFIX_RE = re.compile(r"\bHF-[0-9]+(?:\.[0-9]+)*(?:-[0-9]+)?\b", re.IGNORECASE)
_SERVICE_TOKEN_RE = re.compile(r"\b[a-z][a-z0-9]*(?:-[a-z0-9]+)+\b")
_UPPER_SNAKE_RE = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b")
_WORD_RE = re.compile(r"[a-zA-Z0-9]+(?:[._-][a-zA-Z0-9]+)*")

_REQUIRED_PAST_FIELDS = {"ticket_id", "subject", "description", "root_cause", "solution", "resolved_by_role"}


@dataclass(frozen=True)
class ModulePassage:
    """One paragraph or bullet passage from a module note."""

    parent_id: str
    module: str
    passage_id: str
    text: str
    is_bullet: bool


@dataclass(frozen=True)
class ModuleNote:
    """Full module note and its constituent passages."""

    id: str
    module: str
    text: str
    passages: tuple[ModulePassage, ...]


@dataclass(frozen=True)
class KBTicket:
    """Sanitised past ticket with strict separation of public vs developer text."""

    ticket_id: str
    raw_module: str | None
    subject: str
    description: str
    attachments_text: str
    root_cause: str
    public_part: str
    developer_part: str
    public_steps: tuple[str, ...]
    developer_steps: tuple[str, ...]
    error_codes: tuple[str, ...]
    config_keys: tuple[str, ...]
    resolved_by_role: str


@dataclass(frozen=True)
class KnowledgeBase:
    """In-memory validated KB containing only the 5 module notes and past tickets."""

    notes: tuple[ModuleNote, ...]
    tickets: tuple[KBTicket, ...]
    valid_note_ids: frozenset[str]
    valid_ticket_ids: frozenset[str]
    dev_only_vocab: frozenset[str]
    dev_only_identifiers: frozenset[str]

    def valid_ids(self) -> frozenset[str]:
        """Return exact set of citable KB IDs."""
        return self.valid_note_ids | self.valid_ticket_ids

    def get_ticket(self, ticket_id: str) -> KBTicket | None:
        """Look up a past ticket by ID."""
        for t in self.tickets:
            if t.ticket_id == ticket_id:
                return t
        return None

    def get_note(self, note_id: str) -> ModuleNote | None:
        """Look up a module note by ID."""
        for n in self.notes:
            if n.id == note_id:
                return n
        return None

    def public_text_for(self, source_id: str) -> str:
        """Return strictly public text for a ticket or module note."""
        note = self.get_note(source_id)
        if note is not None:
            return note.text
        ticket = self.get_ticket(source_id)
        if ticket is not None:
            parts = [ticket.public_part]
            if ticket.public_steps:
                parts.append(" ".join(ticket.public_steps))
            return " ".join(p for p in parts if p).strip()
        return ""


def split_public_developer(solution_text: str) -> tuple[str, str]:
    """Split a KB solution string into (public_part, developer_part)."""
    text = (solution_text or "").strip()
    if not text:
        return "", ""
    m = _DEV_MARKER_RE.search(text)
    if not m:
        pub = _PUBLIC_PREFIX_RE.sub("", text).strip()
        return pub, ""
    pub = _PUBLIC_PREFIX_RE.sub("", text[: m.start()]).strip()
    dev = text[m.start() :].strip()
    return pub, dev


def _validate_past_ticket_items(raw_items: Any, path: Path) -> None:
    """Refuse non-past-ticket datasets (such as practice/gold evaluation files)."""
    if not isinstance(raw_items, list):
        raise ValueError(f"KB tickets file must contain a JSON list: {path}")
    for idx, item in enumerate(raw_items):
        if not isinstance(item, dict):
            raise ValueError(f"KB item #{idx} is not an object in {path}")
        if "gold" in item or ("input" in item and "gold" in item) or "reference_solution" in item:
            raise ValueError(f"Refusing to load evaluation/gold data into KB: {path}")
        missing = _REQUIRED_PAST_FIELDS - set(item.keys())
        if missing:
            raise ValueError(
                f"KB ticket #{idx} in {path} missing required KB fields {sorted(missing)}; "
                "refusing non-KB input."
            )


def _split_note_passages(note_id: str, module: str, text: str) -> tuple[ModulePassage, ...]:
    """Break a module note into clean paragraph and bullet passages."""
    passages: list[ModulePassage] = []
    idx = 0
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        is_bullet = line.startswith("- ")
        clean = line[2:].strip() if is_bullet else line
        # Skip pure title lines such as "finance notes, support desk"
        if idx == 0 and not is_bullet and len(clean.split()) <= 6 and "notes" in clean.lower():
            continue
        idx += 1
        passages.append(
            ModulePassage(
                parent_id=note_id,
                module=module,
                passage_id=f"{note_id}#p{idx}",
                text=clean,
                is_bullet=is_bullet,
            )
        )
    return tuple(passages)


def load_module_notes(modules_dir: Path = MODULES_DIR) -> tuple[ModuleNote, ...]:
    """Load all module note files from data/modules/*.txt with MOD-<STEM> IDs."""
    notes: list[ModuleNote] = []
    for path in sorted(modules_dir.glob("*.txt")):
        stem = path.stem.lower()
        if stem not in CORE_MODULES:
            continue
        note_id = f"MOD-{path.stem.upper()}"
        text = path.read_text(encoding="utf-8").strip()
        passages = _split_note_passages(note_id=note_id, module=stem, text=text)
        notes.append(ModuleNote(id=note_id, module=stem, text=text, passages=passages))
    if not notes:
        raise ValueError(f"No module notes found in {modules_dir}")
    return tuple(notes)


def _extract_dev_identifiers(text: str) -> set[str]:
    """Extract technical identifiers (hotfixes, workers/services, lock/table names)."""
    found: set[str] = set()
    for pat in (_HOTFIX_RE, _SERVICE_TOKEN_RE, _UPPER_SNAKE_RE):
        for m in pat.finditer(text):
            tok = m.group(0)
            # Exclude ordinary hyphenated English words unless service-like or uppercase/hotfix
            if pat is _SERVICE_TOKEN_RE and not any(
                suffix in tok for suffix in ("-worker", "-renderer", "-handler", "-spooler", "-refresher", "-service")
            ):
                continue
            found.add(tok)
    return found


def load_kb(
    tickets_path: Path = DEFAULT_PAST_TICKETS,
    modules_dir: Path = MODULES_DIR,
) -> KnowledgeBase:
    """Load and sanitise module notes and past tickets, enforcing isolation (K1-K3)."""
    notes = load_module_notes(modules_dir)
    raw_items = json.loads(Path(tickets_path).read_text(encoding="utf-8"))
    _validate_past_ticket_items(raw_items, Path(tickets_path))

    tickets: list[KBTicket] = []
    public_tokens: set[str] = set()
    dev_tokens: set[str] = set()
    public_idents: set[str] = set()
    dev_idents: set[str] = set()

    for note in notes:
        public_tokens.update(w.lower() for w in _WORD_RE.findall(note.text))
        public_idents.update(_extract_dev_identifiers(note.text))

    for item in sorted(raw_items, key=lambda x: x["ticket_id"]):
        role = str(item.get("resolved_by_role") or "").strip().lower()
        pub_sol, dev_sol = split_public_developer(str(item.get("solution") or ""))
        raw_steps = tuple(str(s).strip() for s in (item.get("resolution_steps") or []) if str(s).strip())
        if role == "developer":
            pub_steps: tuple[str, ...] = ()
            dev_steps = raw_steps
        else:
            pub_steps = raw_steps
            dev_steps = ()

        t = KBTicket(
            ticket_id=str(item["ticket_id"]),
            raw_module=item.get("module"),
            subject=str(item.get("subject") or ""),
            description=str(item.get("description") or ""),
            attachments_text=str(item.get("attachments_text") or ""),
            root_cause=str(item.get("root_cause") or ""),
            public_part=pub_sol,
            developer_part=dev_sol,
            public_steps=pub_steps,
            developer_steps=dev_steps,
            error_codes=tuple(str(c).strip() for c in (item.get("error_codes") or []) if str(c).strip()),
            config_keys=tuple(str(k).strip() for k in (item.get("config_keys") or []) if str(k).strip()),
            resolved_by_role=role,
        )
        tickets.append(t)

        pub_blob = " ".join([t.public_part, *t.public_steps])
        dev_blob = " ".join([t.developer_part, *t.developer_steps])
        public_tokens.update(w.lower() for w in _WORD_RE.findall(pub_blob))
        dev_tokens.update(w.lower() for w in _WORD_RE.findall(dev_blob))
        public_idents.update(_extract_dev_identifiers(pub_blob))
        dev_idents.update(_extract_dev_identifiers(dev_blob))

    dev_only_vocab = frozenset(
        tok for tok in (dev_tokens - public_tokens) if len(tok) >= 4
    )
    dev_only_identifiers = frozenset(dev_idents - public_idents)

    return KnowledgeBase(
        notes=notes,
        tickets=tuple(tickets),
        valid_note_ids=frozenset(n.id for n in notes),
        valid_ticket_ids=frozenset(t.ticket_id for t in tickets),
        dev_only_vocab=dev_only_vocab,
        dev_only_identifiers=dev_only_identifiers,
    )

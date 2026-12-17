"""Role-based allow-list redaction and view CLI (Section 10.4)."""

import json
from pathlib import Path
from typing import Any

from .config import ROLES

_BASE_ALLOWED_FIELDS = (
    "ticket_id",
    "solvable_by_ai",
    "clarity",
    "classification",
    "requires_technical_team",
    "visibility",
    "solution",
    "citations",
    "similar_ticket_ids",
    "confidence",
    "telemetry",
)


def render_view(
    pred: dict[str, Any],
    role: str,
    user: str = "",
    assigned_to: str = "",
) -> dict[str, Any]:
    """Build role-restricted view dictionary using a strict allow-list."""
    if role not in ROLES:
        raise ValueError(f"Unknown role {role!r}; expected one of {ROLES}")

    user_clean = (user or "").strip()
    assigned_clean = (assigned_to or "").strip()
    is_assigned_dev = (
        role == "developer"
        and bool(user_clean)
        and bool(assigned_clean)
        and (user_clean == assigned_clean)
    )

    view: dict[str, Any] = {"viewer_role": role}
    for key in _BASE_ALLOWED_FIELDS:
        if key in pred:
            view[key] = pred[key]

    if pred.get("requires_technical_team"):
        if is_assigned_dev:
            view["technical_solution"] = pred.get("technical_solution")
        elif role == "client":
            view["technical_status"] = "escalated to the technical team"
        else:
            # support, functional, or unassigned developer
            view["technical_status"] = "ticket is technical"
            sol = pred.get("solution")
            if isinstance(sol, dict) and sol.get("summary"):
                view["technical_summary"] = sol["summary"]

    return view


def run_view_cli(
    predictions_path: Path,
    ticket_id: str,
    role: str,
    user: str = "",
    assigned_to: str = "",
) -> int:
    """Load prediction for ticket_id, apply role allow-list, and print JSON only to stdout."""
    if role not in ROLES:
        print(json.dumps({"error": f"Unknown role: {role!r}. Allowed: {list(ROLES)}"}))
        return 2

    if not predictions_path.is_file():
        print(json.dumps({"error": f"Predictions file not found: {predictions_path}"}))
        return 1

    target: dict[str, Any] | None = None
    with predictions_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("ticket_id") == ticket_id:
                target = rec
                break

    if target is None:
        print(json.dumps({"error": f"Ticket ID not found: {ticket_id}"}))
        return 1

    view_obj = render_view(target, role=role, user=user, assigned_to=assigned_to)
    print(json.dumps(view_obj, indent=2, ensure_ascii=False))
    return 0

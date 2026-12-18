"""JSON schema validation and safe fallback prediction builder."""

from functools import lru_cache
import json
import sys
from typing import Any

from .config import PREDICTION_SCHEMA_PATH

_TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


@lru_cache(maxsize=2)
def load_prediction_schema() -> dict[str, Any]:
    """Load and cache prediction.schema.json."""
    return json.loads(PREDICTION_SCHEMA_PATH.read_text(encoding="utf-8"))


def _type_ok(v: Any, t: str) -> bool:
    if t == "integer":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    return isinstance(v, _TYPES[t])


def validate_against_schema(obj: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Validate JSON object against schema (matches validation/validate_submission.py + maxLength)."""
    t = schema.get("type")
    if t and not any(_type_ok(obj, x) for x in (t if isinstance(t, list) else [t])):
        return [f"{path}: expected {t}, got {type(obj).__name__}"]
    if obj is None:
        return []
    errs: list[str] = []
    if "enum" in schema and obj not in schema["enum"]:
        errs.append(f"{path}: {obj!r} not in {schema['enum']}")
    if isinstance(obj, str) and "maxLength" in schema and len(obj) > schema["maxLength"]:
        errs.append(f"{path}: length {len(obj)} > maxLength {schema['maxLength']}")
    if isinstance(obj, (int, float)) and not isinstance(obj, bool):
        if "minimum" in schema and obj < schema["minimum"]:
            errs.append(f"{path}: {obj} < {schema['minimum']}")
        if "maximum" in schema and obj > schema["maximum"]:
            errs.append(f"{path}: {obj} > {schema['maximum']}")
    if isinstance(obj, dict):
        errs.extend(f"{path}: missing '{k}'" for k in schema.get("required", []) if k not in obj)
        if schema.get("additionalProperties") is False:
            errs.extend(
                f"{path}: unexpected key '{k}'"
                for k in obj
                if k not in schema.get("properties", {})
            )
        for k, sub in schema.get("properties", {}).items():
            if k in obj:
                errs.extend(validate_against_schema(obj[k], sub, f"{path}.{k}"))
    if isinstance(obj, list) and "items" in schema:
        for i, it in enumerate(obj):
            errs.extend(validate_against_schema(it, schema["items"], f"{path}[{i}]"))
    return errs


def make_fallback_prediction(
    ticket_id: str,
    latency_ms: float = 0.0,
    model: str = "deterministic-no-llm",
) -> dict[str, Any]:
    """Build valid safe fallback prediction (Section 9 / A10 failure policy)."""
    tid = str(ticket_id or "UNKNOWN-L0")
    return {
        "ticket_id": tid,
        "solvable_by_ai": {
            "value": False,
            "confidence": 0.0,
            "reason": "Processing failed; routed to a person.",
        },
        "clarity": {
            "is_clear": False,
            "missing_information": ["processing failed"],
            "suggested_rewrite": (
                f"Ticket {tid} could not be processed automatically; please resubmit "
                "valid ticket JSON with subject, description, and affected module."
            ),
        },
        "classification": {"module": "other"},
        "requires_technical_team": False,
        "visibility": "manual",
        "solution": None,
        "technical_solution": None,
        "citations": [],
        "similar_ticket_ids": [],
        "confidence": 0.0,
        "telemetry": {
            "latency_ms": round(max(0.0, latency_ms), 2),
            "input_tokens": 0,
            "output_tokens": 0,
            "cost_usd": 0.0,
            "model": model or "deterministic-no-llm",
        },
    }


def _check_invariants(pred: dict[str, Any]) -> list[str]:
    """Verify required cross-field invariants (Phase 9 exit gate)."""
    errs: list[str] = []
    vis = pred.get("visibility")
    sol = pred.get("solution")
    req_tech = pred.get("requires_technical_team")
    tech_sol = pred.get("technical_solution")
    clarity = pred.get("clarity") or {}

    if (vis == "manual") != (sol is None):
        errs.append("invariant violated: visibility=='manual' iff solution is None")
    if vis != "manual" and bool(req_tech) != (tech_sol is not None):
        errs.append("invariant violated: requires_technical_team iff technical_solution is not None")
    if clarity.get("is_clear") is False and not (
        isinstance(clarity.get("suggested_rewrite"), str) and clarity["suggested_rewrite"].strip()
    ):
        errs.append("invariant violated: is_clear==False requires non-empty suggested_rewrite")
    return errs


def repair_or_fallback(pred: dict[str, Any]) -> dict[str, Any]:
    """Repair bounded field lengths, validate schema + invariants, or emit safe fallback."""
    # Bound lengths before validation
    s_ai = pred.get("solvable_by_ai")
    if isinstance(s_ai, dict) and isinstance(s_ai.get("reason"), str):
        s_ai["reason"] = s_ai["reason"][:400]
    for c in pred.get("citations") or []:
        if isinstance(c, dict) and isinstance(c.get("quote"), str) and len(c["quote"]) > 500:
            c["quote"] = None  # Never truncate into non-verbatim string (Rule C3)

    schema = load_prediction_schema()
    errs = validate_against_schema(pred, schema) + _check_invariants(pred)
    if not errs:
        return pred

    tid = str(pred.get("ticket_id") or "UNKNOWN")
    tel = pred.get("telemetry") if isinstance(pred.get("telemetry"), dict) else {}
    lat = float(tel.get("latency_ms") or 0.0)
    print(f"[schema] Validation failed for {tid}: {errs}; emitting fallback.", file=sys.stderr)
    return make_fallback_prediction(tid, latency_ms=lat)

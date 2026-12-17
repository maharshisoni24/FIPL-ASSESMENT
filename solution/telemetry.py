"""Latency and token/cost telemetry helpers (R8)."""

import time
from typing import Any

from .config import Settings


def start_timer() -> float:
    """Return monotonic start timestamp in seconds."""
    return time.perf_counter()


def build_telemetry(
    start_ts: float,
    input_tokens: int,
    output_tokens: int,
    model: str,
    settings: Settings,
) -> dict[str, Any]:
    """Assemble telemetry dict matching prediction.schema.json."""
    elapsed_ms = round((time.perf_counter() - start_ts) * 1000.0, 2)
    if model == "deterministic-no-llm" or settings.llm_provider.lower() == "ollama":
        cost_usd = 0.0
    else:
        cost_usd = round(
            (input_tokens * settings.input_cost_per_1m + output_tokens * settings.output_cost_per_1m)
            / 1_000_000.0,
            6,
        )
    return {
        "latency_ms": max(0.0, elapsed_ms),
        "input_tokens": int(max(0, input_tokens)),
        "output_tokens": int(max(0, output_tokens)),
        "cost_usd": max(0.0, cost_usd),
        "model": model or "deterministic-no-llm",
    }

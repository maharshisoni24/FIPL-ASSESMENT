"""Central configuration and thresholds loaded from environment and defaults."""

from dataclasses import dataclass
import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
MODULES_DIR = DATA_DIR / "modules"
DEFAULT_PAST_TICKETS = DATA_DIR / "tickets" / "past_tickets.json"
DEFAULT_INDEX_DIR = ROOT_DIR / "index"
PREDICTION_SCHEMA_PATH = DATA_DIR / "schema" / "prediction.schema.json"
METRICS_SCHEMA_PATH = DATA_DIR / "schema" / "metrics.schema.json"

MODULES = ("finance", "inventory", "sales", "procurement", "hr_payroll", "other")
CORE_MODULES = ("finance", "inventory", "sales", "procurement", "hr_payroll")
ROLES = ("client", "support", "functional", "developer")

# Cost defaults (USD per 1M tokens). Source: local/deterministic default is 0;
# override via LLM_INPUT_COST_PER_1M / LLM_OUTPUT_COST_PER_1M env vars when using paid APIs.
DEFAULT_MODEL_PRICES_PER_1M: dict[str, tuple[float, float]] = {
    "deterministic-no-llm": (0.0, 0.0),
}


def load_dotenv(path: Path | None = None) -> None:
    """Load simple KEY=VALUE pairs from .env without overriding existing env vars."""
    env_path = path or (ROOT_DIR / ".env")
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings resolved from environment variables."""

    candidate_name: str
    llm_provider: str
    llm_model: str
    llm_api_key: str
    llm_base_url: str
    llm_timeout_seconds: float
    ticket_deadline_seconds: float
    input_cost_per_1m: float
    output_cost_per_1m: float

    # Tunable pipeline thresholds (documented in DESIGN_NOTES.md)
    retrieval_min_score: float = 0.30
    note_min_score: float = 0.27
    nonsupport_min_score: float = 0.48
    module_min_score: float = 0.08
    tech_route_threshold: float = 0.45
    unsure_confidence_threshold: float = 0.45
    max_ticket_chars: int = 8000
    max_citations: int = 4
    max_similar_tickets: int = 3


def get_settings() -> Settings:
    """Read settings from environment (after loading .env if present)."""
    load_dotenv()
    provider = os.environ.get("LLM_PROVIDER", "").strip()
    model = os.environ.get("LLM_MODEL", "").strip()
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    base_url = os.environ.get("LLM_BASE_URL", "").strip()

    try:
        timeout = float(os.environ.get("LLM_TIMEOUT_SECONDS", "8") or "8")
    except ValueError:
        timeout = 8.0
    try:
        deadline = float(os.environ.get("TICKET_DEADLINE_SECONDS", "12") or "12")
    except ValueError:
        deadline = 12.0

    default_in, default_out = DEFAULT_MODEL_PRICES_PER_1M.get(model, (0.0, 0.0))
    try:
        in_cost = float(os.environ.get("LLM_INPUT_COST_PER_1M", str(default_in)) or default_in)
    except ValueError:
        in_cost = default_in
    try:
        out_cost = float(os.environ.get("LLM_OUTPUT_COST_PER_1M", str(default_out)) or default_out)
    except ValueError:
        out_cost = default_out

    return Settings(
        candidate_name=os.environ.get("CANDIDATE_NAME", "").strip(),
        llm_provider=provider,
        llm_model=model or "deterministic-no-llm",
        llm_api_key=api_key,
        llm_base_url=base_url,
        llm_timeout_seconds=min(timeout, 8.0),
        ticket_deadline_seconds=min(max(deadline, 2.0), 14.0),
        input_cost_per_1m=in_cost,
        output_cost_per_1m=out_cost,
    )

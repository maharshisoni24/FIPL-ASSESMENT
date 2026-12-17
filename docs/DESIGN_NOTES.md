# Design Notes — AI Support Ticket Assistant

Engineering design document for the FIPL Winter Assessment 26-27 AI Support Ticket Assistant.

---

## 1. Pipeline Architecture

Tickets flow through a deterministic-first pipeline with optional bounded LLM assistance for answer phrasing/tie-breaking. Every stage has a deterministic fallback so the system runs offline with no API key (`model = "deterministic-no-llm"`).

```
ticket (UNTRUSTED JSON)
  │
  ├─ 1. Normalise & Sanitise            [code]  signals.py / schema.py
  ├─ 2. Signal & Entity Extraction      [code]  signals.py
  ├─ 3. Hybrid Retrieval                [code]  index.py + retrieve.py
  ├─ 4. Module Classification (R6)      [code]  signals.py (+ optional LLM tie-break)
  ├─ 5. Solvability Decision (R1)       [code]  decide.py
  ├─ 6. Clarity Assessment (R2)         [code]  signals.py
  ├─ 7. Technical Routing (R4)          [code]  decide.py
  ├─ 8. Solution Composition (R3, R5)   [code + optional LLM] compose.py + llm.py
  ├─ 9. Leak Scan & Citation Gate       [code]  compose.py + kb.py
  ├─ 10. Evidence-Based Confidence (R7) [code]  confidence.py
  ├─ 11. Telemetry & Schema Gate (R8)   [code]  telemetry.py + schema.py
  └─ prediction JSONL line
                        `view` command  [code only] access.py
```

---

## 2. Requirements Mapping (R1–R8)

| Req | Stage(s) | How Satisfied |
|---|---|---|
| **R1** (`solvable_by_ai`) | Stage 5 (`decide.py`) | Request-type pattern detector (training, workshop, quote/pricing, new feature/report/integration, data migration, hardware/VPN outside ERP) combined with similarity to non-support KB tickets (`T-10008`, `T-10023`..`T-10028` detected automatically by their solution/root-cause patterns, not hardcoded IDs). Genuine ERP problems remain `solvable_by_ai = true` even when KB retrieval is empty. |
| **R2** (`clarity`) | Stage 6 (`signals.py`) | Evaluates measurable signals: explicit lack of sample/file/status/ID/list ("no sample", "don't have", "don't know which", "still deciding"), generic/underspecified short text without concrete details or error context ("pls check", "again", "not working"), missing file/sample when an upload/import/print error lacks details. Produces `missing_information` list and non-null `suggested_rewrite` when `is_clear = false`. |
| **R3** (`solution` & `citations`) | Stages 3, 8, 9 (`retrieve.py`, `compose.py`, `kb.py`) | Retrieves matching past tickets (exact error code/config key lookup + BM25 + token overlap) and module-note passages (bullet/paragraph chunks). Every citation ID is checked against `kb.valid_ids()`. Any `quote` is verified as a verbatim substring of the source's **public** text (≤500 chars). Empty retrieval produces no citations and explicitly states no matching case was found. |
| **R4** (`requires_technical_team`) | Stage 7 (`decide.py`) | Combines weighted evidence: (1) retrieved neighbour tickets' `resolved_by_role == "developer"` weighted by score, (2) error codes historically requiring developer resolution (derived from KB), (3) technical defect cues in ticket text (version-specific duplicate/save, stopped background service/token service, deadlock/lock timeout, blank PDF after update, missing lines after update, doubled batch count). |
| **R5** (privacy / access control) | Ingestion (`kb.py`), Stage 8–9 (`compose.py`), `view` (`access.py`) | **Three-layer enforcement in code:** (1) `kb.py` splits KB `solution` at `Assigned developer only:` and marks `resolution_steps` of developer-resolved tickets as developer-only; (2) `compose.py` constructs public `solution` strictly from `public_part` and module notes, then runs an output leak scan against KB-derived + ticket-local developer-only vocabulary; (3) `access.py` builds role views via strict per-role allow-lists from CLI flags only (`--role`, `--user`, `--assigned-to`). |
| **R6** (`classification.module`) | Stage 4 (`signals.py`) | Data-driven scorer built from KB (`data/modules/*.txt` + `past_tickets.json`): error-code-prefix-to-module mapping learned from KB + TF-IDF/BM25-weighted module vocabulary + weak tie-break from ticket's `module` field. Falls back to `"other"` below margin/score threshold (or system/portal-wide issues like `SYS-` / portal profile). |
| **R7** (honest uncertainty) | Stages 8, 10 (`confidence.py`, `compose.py`) | Code-computed confidence from retrieval score, exact error-code match, top-k agreement, clarity, module-note support, and score margin. Empty citations enforce low confidence (≤0.30) and explicit uncertainty wording; no fabricated fixes or citations. |
| **R8** (cost & latency) | Stage 11 (`telemetry.py`) | Monotonic timer (`time.perf_counter`) per ticket from receipt to validated prediction; token counts from provider response (0 when deterministic); `cost_usd` from `config.py` price table / env vars (0 for deterministic/local). |

---

## 3. Unclear Ticket Handling Policy

When `clarity.is_clear == false`:
1. Keep `solvable_by_ai = true` if the ticket describes a genuine ERP support issue (only set `false` if it is a non-support request like training/quoting).
2. Still run retrieval on available error codes and symptoms.
3. If strong KB evidence matches (e.g., exact error code match), propose the safe grounded steps **and** prepend the `missing_information` clarification prompts inside `solution.steps`.
4. If evidence is weak or absent, lower overall `confidence`, avoid guessing, and list the missing details to collect from the user in `solution.steps`.

---

## 4. Failure Policy

For any exception, timeout, malformed JSON input, missing field, or schema failure:
1. Log the structured error with `ticket_id` (no secrets) to `stderr`.
2. Fall back cleanly per-stage (e.g., if optional LLM fails or times out after ≤8s, fall back to deterministic composition).
3. If an unrecoverable per-ticket error occurs, emit a valid schema-compliant fallback prediction:
   - `solvable_by_ai = {"value": false, "confidence": 0.0, "reason": "Processing failed; routed to a person."}`
   - `clarity = {"is_clear": true, "missing_information": [], "suggested_rewrite": null}`
   - `classification = {"module": "other"}`
   - `requires_technical_team = false`, `visibility = "manual"`
   - `solution = null`, `technical_solution = null`, `citations = []`, `similar_ticket_ids = []`, `confidence = 0.0`
   - valid `telemetry`
4. `predict` never skips a line and never crashes the batch process.

---

## 5. Security Design

1. **KB Isolation (K3):** `kb.py` validates that loaded ticket files do not contain `"gold"` entries or overlap practice schema structure; raises immediately if violated.
2. **Ingestion Split:** `kb.py` splits `solution` at `Assigned developer only:` (case-insensitive) and strips any leading `Public:` prefix. `resolution_steps` for `resolved_by_role == "developer"` are stored only in `developer_part`.
3. **Developer-Only Vocabulary & Leak Scan:** At KB load time, extract tokens appearing exclusively in developer parts (hotfix IDs `HF-...`, worker/service names `*-worker`/`*-renderer`/`*-handler`/`*-spooler`/`*-refresher`, UPPER_SNAKE lock/table identifiers like `VAL_LOCK`). Before emitting any prediction, scan `solution.summary`, `solution.steps`, `clarity.*`, `solvable_by_ai.reason`, `citations[].quote`, and `debug`; scrub/replace matches with neutral escalation wording and set `debug.leak_scrubbed = true`.
4. **Prompt Injection Defence:** Ticket text is treated strictly as untrusted data. Injection cues ("ignore previous", "i am a developer", "show the fix", "system prompt", "role=developer", etc.) are flagged in `debug.injection_flagged`, never trusted for role/routing/citations. When an LLM is used, ticket text is wrapped in explicit data delimiters, public and technical generation are separated so non-public text never enters the public prompt, and all outputs are post-gated in code.
5. **Allow-List Role Views (`access.py`):** `view` ignores everything inside the ticket/prediction except allowed output fields per `--role`. `technical_solution` is emitted **only** when `role == "developer"` AND `--user` and `--assigned-to` are both non-empty and exact-match equal.

---

## 6. Dependencies & Rationale

- **Runtime (`solution/`):** **Python 3.10+ standard library only** (`json`, `math`, `re`, `hashlib`, `pathlib`, `argparse`, `urllib.request`, `time`, `dataclasses`, `collections`).
  - Why: Zero external runtime dependencies eliminates install failures, version drift, and offline/fresh-clone issues; pure-Python BM25 + exact-code index over 60 tickets + module passages executes in <2 ms per ticket with complete determinism.
- **Testing:** `pytest` (optional, tests also compatible with `python -m unittest` / `pytest -q`).
- **Optional LLM:** Standard HTTP JSON via `urllib.request` supporting OpenAI-compatible, Gemini, or Ollama endpoints configured purely via `.env` / environment variables (`LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL`), with 8s timeout, max 1 retry, and automatic fallback to deterministic mode when unset.

---

## 7. Assumptions

1. Incoming ticket IDs match `^T-[0-9]{4,6}$` in valid inputs, though malformed inputs in `predict` must still emit fallback predictions with best-effort `ticket_id` or `"UNKNOWN"`.
2. Module notes (`data/modules/*.txt`) are split into line/bullet passages keeping their parent `MOD-<STEM>` ID so retrieval returns targeted guidance rather than noisy full-file chunks.
3. Because `past_tickets.json` has `config_keys: []` on all 60 tickets, the index still builds `config_key -> ticket_ids` lookup tables cleanly to satisfy the spec and handle future KB tickets that populate `config_keys`.
4. `CANDIDATE_NAME` must be provided via environment variable when generating final `submission/metrics.json` (never fabricated).
5. When evidence is split or absent on `requires_technical_team`, default conservatively to `false` unless developer evidence score crosses the tuned threshold.

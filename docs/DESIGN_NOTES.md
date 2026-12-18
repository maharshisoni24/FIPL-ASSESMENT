# Design Notes — AI Support Ticket Assistant

Engineering design document for the FIPL Winter Assessment 26-27 AI Support Ticket Assistant.

---

## 1. Pipeline Architecture

Tickets flow through a deterministic-first pipeline with optional bounded LLM assistance for phrasing public summaries. Every stage has a deterministic fallback and runs under a per-ticket monotonic deadline (`TICKET_DEADLINE_SECONDS=12`) so no ticket exceeds the 15 s target (`model = "deterministic-no-llm"` when offline).

```
ticket (UNTRUSTED JSON)
  │
  ├─ 1. Normalise & Sanitise            [code]  signals.py / schema.py
  ├─ 2. Signal & Entity Extraction      [code]  signals.py
  ├─ 3. Hybrid Retrieval                [code]  index.py + retrieve.py
  ├─ 4. Solvability Decision (R1)       [code]  decide.py
  ├─ 5. Technical Routing (R4)          [code]  decide.py
  ├─ 6. Module Classification (R6)      [code]  signals.py
  ├─ 7. Clarity Assessment (R2)         [code]  signals.py
  ├─ 8. Compose + Grounding Check (R3)  [code + optional LLM] compose.py + llm.py
  ├─ 9. Leak Scan & Citation Gate (R5)  [code]  compose.py + kb.py
  ├─ 10. Evidence-Based Confidence (R7) [code]  confidence.py
  ├─ 11. Telemetry & Schema Gate (R8)   [code]  telemetry.py + schema.py
  └─ prediction JSONL line
                        `view` command  [code only] access.py
```

---

## 2. Requirements Mapping (R1–R8)

| Req | Stage(s) | How Satisfied |
|---|---|---|
| **R1** (`solvable_by_ai`) | Stage 4 (`decide.py`) | Primary signal: BM25 similarity against non-support KB subset (auto-identified via KB outcome markers, threshold `nonsupport_min_score=0.48`, raised to `0.58` if ERP defect cues appear). Secondary signal: KB-justified request-type lexicon (training/sessions, commercial pricing/contracts, new feature/app/integration builds, historical data migration, client VPN/hardware outside ERP), guarded against false positives on ERP defects with error codes. R1 confidence is computed from combined evidence. |
| **R2** (`clarity`) | Stage 7 (`signals.py`) | Generic text-only signals: explicit missing attachment/file/identifier admissions, empty/very short text (`<3` content tokens without code), history-only references (`"again"`, `"same as before"`) lacking concrete details, vague complaints lacking object IDs or symptom mechanisms, and bare error codes with tiny pleas. Produces `missing_information` and non-null `suggested_rewrite` when `is_clear = false`, independent of `solvable_by_ai`. |
| **R3** (`solution` & `citations`) | Stages 3, 8, 9 (`retrieve.py`, `compose.py`, `kb.py`) | Hybrid retrieval over KB past tickets (`retrieval_min_score=0.30`, conflicting-code penalty `-0.25`, `>=2` matched terms required without exact code) and module-note passages (`note_min_score=0.27`, `>=2` matched terms). Every citation ID is checked against `kb.valid_ids()`, and every `quote` is verified as a verbatim substring of the source's **public** text (≤500 chars). Empty retrieval produces `citations = []` and explicit uncertainty text. |
| **R4** (`requires_technical_team`) | Stage 5 (`decide.py`) | Combines: (1) similarity-weighted neighbour vote over top-3 retrieved KB tickets' `resolved_by_role == "developer"`, (2) error codes historically resolved exclusively by developers in KB, (3) KB-motivated defect cues working even without error codes (post-update/upgrade output missing/blank/truncated, duplicate records on single save, stopped background/token service, stuck valuation/export job, doubled batch counts, hotfix/patch/stack-trace), and (4) counter-evidence from non-dev exact-code matches or user-side module bullets. Threshold `tech_route_threshold=0.45`; split borderline scores (`0.20..0.45`) surface in `debug.tech_reasons`. |
| **R5** (privacy / access control) | Ingestion (`kb.py`), Stage 8–9 (`compose.py`), `view` (`access.py`) | **Three-layer enforcement in code:** (1) `kb.py` splits KB `solution` at `Assigned developer only:` and treats `resolution_steps` of developer-resolved tickets as developer-only; (2) `compose.py` constructs `solution` strictly from public snippets and scrubs KB-global + ticket-local developer identifiers (`_scrub_text`); (3) `access.py` constructs role views via strict per-role allow-lists from CLI flags only (`--role`, `--user`, `--assigned-to`). |
| **R6** (`classification.module`) | Stage 6 (`signals.py`) | TF-IDF token profiles from the 5 clean `MOD-*` notes enriched via 1-step label propagation onto KB ticket content (ignoring noisy `raw_module`), KB-derived error-code-prefix map, module-note object-noun cues, retrieved ticket/note support, and weak portal `module` hint (`+0.02`). `"other"` is used for `SYS-` codes without core nouns, 1-token queries without codes, non-support tickets below `module_min_score=0.08`, or near-zero evidence (`top < 0.04` and `margin < 0.015`). |
| **R7** (honest uncertainty) | Stages 8, 10 (`confidence.py`, `compose.py`) | Code-computed confidence from retrieval score, exact code match, top-k role agreement, clarity, module-note support, and margin. Empty citations enforce `confidence <= 0.30`; values below `unsure_confidence_threshold=0.45` prepend explicit low-confidence wording. |
| **R8** (cost & latency) | Stage 11 (`telemetry.py`) | Monotonic `time.perf_counter` latency per ticket; provider token counts (0 when offline); `cost_usd` computed from `LLM_INPUT_COST_PER_1M` / `LLM_OUTPUT_COST_PER_1M`. |

---

## 3. Tuned Thresholds (from LOO + `tests/heldout_tickets.json`, never tuned on practice)

- `retrieval_min_score = 0.30` — separates multi-term KB ticket matches from weak lexical overlap while preventing 1-word matches.
- `note_min_score = 0.27` — tuned on module-note passage coverage so short bullet tips pass when `>= 2` terms match.
- `nonsupport_min_score = 0.48` (`+0.10` when ERP defect cues appear) — chosen on KB LOO so `T-10025`-like phrasing does not capture vague ERP defects (`T-10014`, `T-10020`, `T-10054`).
- `module_min_score = 0.08`, `tech_route_threshold = 0.45`, `unsure_confidence_threshold = 0.45` — conservative routing defaults verified on LOO + held-out.
- `ticket_deadline_seconds = 12.0` (`TICKET_DEADLINE_SECONDS`) — guarantees per-ticket completion `< 15 s` even if an HTTP LLM stalls.

---

## 4. Failure Policy & LLM Safety

- **Per-ticket deadline:** Before each LLM attempt, `remaining = deadline_ts - time.perf_counter()`. If `remaining < 2.0`, the LLM call is skipped; HTTP timeout is `min(configured, remaining - 1.0)`; retry is skipped if `remaining < 3.0`.
- **LLM grounding check:** Every sentence/step returned by the LLM must share `>= 25%` content tokens (or `>= 2` tokens) with the supplied public KB snippets and contain zero ungrounded hotfix/dev identifiers; otherwise deterministic KB text is emitted.
- **Malformed/unhandled lines:** Lines lacking a usable `ticket_id` receive stable `UNKNOWN-L{line_number}`. Unrecoverable failures emit a schema-valid manual fallback with `is_clear = false`, `missing_information = ["processing failed"]`, non-empty `suggested_rewrite`, `confidence = 0.0`.
- **Prompt isolation:** `developer_part` and `technical_solution` are never passed to the public-summary LLM call; untrusted ticket text is delimited (`<<<UNTRUSTED_TICKET_DATA>>>`).

---

## 5. Dependencies & Assumptions

- **Runtime (`solution/`):** Python 3.10+ standard library only (zero external runtime packages).
- **Testing:** `pytest==9.1.1` (`requirements.txt`).
- **Assumptions:** `config_keys` is empty across all 60 KB tickets so `config_key` indexing is implemented for future KB entries; split R4 evidence defaults conservatively to `false`; `CANDIDATE_NAME` comes from `.env` / environment.

# AGENT_STATE
## Current phase:          Phase 3 — Design (completed) -> entering Phase 4 — Scaffold
## Last completed step:    Created docs/DESIGN_NOTES.md with pipeline stages, R1–R8 mapping, unclear policy, failure policy, security design, dependencies, and assumptions
## Next step:              Phase 4 — Scaffold solution/, tests/, requirements.txt, .env.example, update .gitignore and README.md, and verify `python -m solution --help`
## Phase checklist:
- [x] Phase 0 — Orient
- [x] Phase 1 — Read the specs
- [x] Phase 2 — Audit the data
- [x] Phase 3 — Design
- [ ] Phase 4 — Scaffold
- [ ] Phase 5 — Knowledge-base loader and sanitiser
- [ ] Phase 6 — Index
- [ ] Phase 7 — Retrieval
- [ ] Phase 8 — Signals, classification (R6) and clarity (R2)
- [ ] Phase 9 — Decision logic: R1, R4, visibility
- [ ] Phase 10 — Solution composition
- [ ] Phase 11 — Confidence (R7)
- [ ] Phase 12 — Telemetry (R8) and output assembly
- [ ] Phase 13 — predict, evaluate, view commands
- [ ] Phase 14 — Test, measure, improve
- [ ] Phase 15 — Security hardening and tests
- [ ] Phase 16 — Repository hygiene and clean-clone test
- [ ] Phase 17 — Hand-off

## Decisions made (with reason, one line each)
- Initialized git repository in `FIPL-Winter-Assessment26-27-main` to track per-phase commits as required by `instruction.md`.
- Global `python` binary is absent; `python3` is Python 3.12.3 (a `.venv` will provide `python` as well).
- Runtime `solution/` uses Python stdlib only (no external runtime deps) so clean-clone setup and deterministic offline fallback never fail; `pytest` is used for tests.
- Optional LLM support via stdlib HTTP (`urllib.request`) with 8s timeout, max 1 retry, and automatic fallback to `deterministic-no-llm`.

## Spec facts I verified (file + line/section where I saw it)
- `README.md` (§2.1, §2.2, §2.3, §6): R1–R8 defined. R1=solvable_by_ai (non-support like training/new report -> manual); R2=clarity (missing_information + suggested_rewrite); R3=propose solution grounded in KB (past tickets + module notes, no invented sources); R4=requires_technical_team (dev vs client/support); R5=developer fixes private (access table §2.2: client sees solution + "escalated to technical team" only; support/functional/unassigned dev see solution + "ticket is technical" + short non-technical summary; assigned dev sees solution + technical_solution); R6=classify module (`finance`, `inventory`, `sales`, `procurement`, `hr_payroll`, `other`); R7=honest confidence + say unsure if no data; R8=record cost & latency. Performance target >=95% of tickets in <=15s. Submission must contain ONLY `submission/report.md` and `submission/metrics.json`.
- `data/README.md` (§1–§3): KB = 5 module notes (`MOD-FINANCE`, `MOD-INVENTORY`, `MOD-SALES`, `MOD-PROCUREMENT`, `MOD-HR_PAYROLL`) + `data/tickets/past_tickets.json`. Ticket `module` field in both past and incoming tickets can be wrong or null. `past_tickets.json` has `root_cause`, `solution`, `resolution_steps`, `error_codes`, `config_keys`, `resolved_by_role` (`functional`, `support`, `developer`), `time_to_resolve_hours`. `practice_tickets.json` is `[{"input": ..., "gold": ...}]`, never to enter KB; `gold.solvable_by_ai` is true for genuine support problems even if no KB answer exists.
- `docs/BUILD.md` (§1, §3, §4): 4 required CLI commands verbatim from repo root: (1) `python -m solution index --tickets data/tickets/past_tickets.json` (repeatable), (2) `python -m solution predict --input my_tickets.jsonl --output predictions.jsonl` (1 output line per input line, same ticket_id, never skip), (3) `python -m solution evaluate --gold data/tickets/practice_tickets.json --out submission/metrics.json`, (4) `python -m solution view --predictions predictions.jsonl --ticket-id T-90001 --role client` and `--role developer --user dev_17 --assigned-to dev_17`. Python >=3.10; `.env.example` required; README must have setup steps from fresh clone.
- `validation/VALIDATION.md` (§1, §2) & `validation/validate_submission.py`: 5 metrics rounded to 4 decimals: `solvability_accuracy`, `clarity_f1` (positive = `is_clear == false`), `technical_routing_f1` (positive = `requires_technical_team == true`), `citation_hit_rate` (over tickets with non-empty `gold.relevant_source_ids`: >=1 predicted citation id in gold list; 0 if none), `avg_cost_usd_per_ticket`. F1 special cases: 0 pred pos & 0 gold pos -> 1.0; 0 pred pos & >0 gold pos -> 0.0. `validate_submission.py --submission submission/ [--predictions preds.jsonl]` checks schemas, 4-decimal rounding, report structure/word limits, and exact match between report section 6 and `metrics.json`.
- `data/schema/*.json` & `examples/prediction.example.json`: `ticket_input.schema.json` requires `ticket_id` (`^T-[0-9]{4,6}$`), `created_at`, `client_id`, `subject`, `description`, optional `priority` (`P1`–`P4`), `module`, `attachments_text`, `additionalProperties: false`. `prediction.schema.json` requires 11 fields (`ticket_id`, `solvable_by_ai`, `clarity`, `classification`, `requires_technical_team`, `visibility`, `solution`, `technical_solution`, `citations`, `confidence`, `telemetry`), optional `similar_ticket_ids`, `debug`; `solvable_by_ai.reason` maxLength 400; `citations[].quote` maxLength 500; `solution.audience` enum `["client", "functional", "support", "developer"]`; `visibility` enum `["direct", "technical_restricted", "manual"]`. `metrics.schema.json` requires `schema_version="1.0"`, `candidate_name`, `dataset`, `n_tickets` (>=1), `metrics` (exact 5 keys), `additionalProperties: false`.
- `data/modules/*.txt`: 5 informal support-desk note files (~22-23 lines each). Each describes main flows, middle paragraphs with branch/operational context or edge-case notes (often with "not sure", "ask functional"), and a bulleted list of 6–7 common small fixes/problems.
- `docs/REPORT.md`: Human writes `submission/report.md` from `submission_templates/report.md` (<=1200 words, exact 7 `##` headings, 1 Mermaid diagram, no HTML/images/comments, numbers match `metrics.json`). Agent must NOT write/edit `report.md`; agent prepares `docs/REPORT_FACTS.md` instead.

## Commands that work (exact, copy-pasteable)
- `python3 --version` -> `Python 3.12.3`
- `python3 scripts/audit_data.py` -> audited 60 past tickets & 20 practice tickets:
  - Past roles: `{'developer': 10, 'functional': 20, 'support': 30}`
  - Past `Assigned developer only` count: 10 (`T-10002, T-10004, T-10015, T-10032, T-10034, T-10039, T-10043, T-10049, T-10053, T-10058`)
  - Past raw `module`: `{'None': 15, 'finance': 9, 'hr_payroll': 5, 'inventory': 5, 'other': 4, 'procurement': 6, 'sales': 16}` (contains deliberate mislabels)
  - Past empty `error_codes`: 36/60; prefixes: `['FIN', 'HR', 'INV', 'PRC', 'SAL', 'SEC', 'SYS']` (22 distinct codes); `config_keys`: 0
  - Practice gold aggregate combos `(solvable, is_clear, requires_technical_team)`: `(False, False, False): 1, (False, True, False): 1, (True, False, False): 4, (True, False, True): 1, (True, True, False): 10, (True, True, True): 3`; non-empty `relevant_source_ids`: 15/20; modules: `finance=4, hr_payroll=4, inventory=4, other=1, procurement=3, sales=4`

## Known bugs / TODO
- `CANDIDATE_NAME` and `LLM_*` env vars are currently unset; will need user input or explicit handling before final `submission/metrics.json`.

## Latest metrics (copied FROM the command output, with date/time and command used)
- Not run yet.

## Things I was unsure about and how I resolved them
- None yet.

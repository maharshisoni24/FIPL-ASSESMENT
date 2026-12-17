# AGENT_STATE
## Current phase:          Phase 10 — Solution composition (completed) -> entering Phase 11 — Confidence (R7)
## Last completed step:    Implemented solution/llm.py and solution/compose.py (grounded public solutions, technical_solution, C1-C5 citation checks, 10.3 leak scan) and tests/test_compose.py (16 passed incl. 50-ticket leave-one-out leak test)
## Next step:              Phase 11 — Implement solution/confidence.py (evidence-based R7 confidence + uncertainty assertion) and check calibration table
## Phase checklist:
- [x] Phase 0 — Orient
- [x] Phase 1 — Read the specs
- [x] Phase 2 — Audit the data
- [x] Phase 3 — Design
- [x] Phase 4 — Scaffold
- [x] Phase 5 — Knowledge-base loader and sanitiser
- [x] Phase 6 — Index
- [x] Phase 7 — Retrieval
- [x] Phase 8 — Signals, classification (R6) and clarity (R2)
- [x] Phase 9 — Decision logic: R1, R4, visibility
- [x] Phase 10 — Solution composition
- [ ] Phase 11 — Confidence (R7)
- [ ] Phase 12 — Telemetry (R8) and output assembly
- [ ] Phase 13 — predict, evaluate, view commands
- [ ] Phase 14 — Test, measure, improve
- [ ] Phase 15 — Security hardening and tests
- [ ] Phase 16 — Repository hygiene and clean-clone test
- [ ] Phase 17 — Hand-off

## Decisions made (with reason, one line each)
- Initialized git repository in `FIPL-Winter-Assessment26-27-main` to track per-phase commits as required by `instruction.md`.
- Global `python` binary is absent; `python3` is Python 3.12.3 (a `.venv` provides `python` and `pytest`).
- Runtime `solution/` uses Python stdlib only; `pytest==9.1.1` is pinned in `requirements.txt`.
- Optional LLM support via stdlib HTTP (`urllib.request`) with 8s timeout, max 1 retry, and automatic fallback to `deterministic-no-llm`.
- `kb.py` treats everything from `Assigned developer only:` onward as developer-only, and `resolution_steps` as developer-only when `resolved_by_role == "developer"`.
- Index stores sorted JSON in `index/kb_index.json` with zero timestamps so consecutive builds are byte-identical.
- `retrieve.py` uses query-normalized BM25 + exact error-code/config-key boosts + module passage aggregation, keeping verbatim `[:500]` substrings for C3 compliance.
- `signals.py` builds TF-IDF module profiles from clean `MOD-*` notes enriched via 1-step label propagation onto KB tickets; `module_min_score=0.08`.
- `decide.py` defaults `requires_technical_team` conservatively to `false` unless weighted developer evidence >= `0.45`.
- `compose.py` enforces C1/C3 citation verification and scrubs all KB-global + ticket-local developer identifiers across all public fields, clarity, reason, and quotes.

## Spec facts I verified (file + line/section where I saw it)
- `README.md` (§2.1, §2.2, §2.3, §6): R1–R8 defined; access table §2.2; submission only `report.md` and `metrics.json`.
- `data/README.md` (§1–§3): KB = 5 module notes (`MOD-*`) + `past_tickets.json`; `practice_tickets.json` never enters KB.
- `docs/BUILD.md` (§1, §3, §4): 4 required CLI commands verbatim from repo root.
- `validation/VALIDATION.md` (§1, §2) & `validation/validate_submission.py`: 5 metrics rounded to 4 decimals + F1 special cases + validation rules.
- `data/schema/*.json` & `examples/prediction.example.json`: input, prediction, metrics schemas.
- `data/modules/*.txt` & `docs/REPORT.md`: module note structure & human-written report rules.

## Commands that work (exact, copy-pasteable)
- `.venv/bin/pytest -q` -> `16 passed in 0.48s`

## Known bugs / TODO
- `CANDIDATE_NAME` and `LLM_*` env vars are currently unset; will prompt human when generating final `submission/metrics.json`.

## Latest metrics (copied FROM the command output, with date/time and command used)
- Not run yet.

## Things I was unsure about and how I resolved them
- None yet.

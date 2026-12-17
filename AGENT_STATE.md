# AGENT_STATE
## Current phase:          Phase 11 — Confidence (R7) (completed) -> entering Phase 12 — Telemetry (R8) and output assembly
## Last completed step:    Implemented solution/confidence.py, tests/test_confidence.py, and scripts/calibration.py (18 passed; calibration table recorded)
## Next step:              Phase 12 — Implement solution/telemetry.py and solution/schema.py (validation + safe fallback builder)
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
- [x] Phase 11 — Confidence (R7)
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
- `retrieve.py` uses query-normalized BM25 + exact error-code/config-key boosts + passage-coverage blend for module notes, with conflicting-code penalty (-0.25) and verbatim `[:500]` quotes.
- `signals.py` builds TF-IDF module profiles from clean `MOD-*` notes enriched via 1-step label propagation onto KB tickets; `module_min_score=0.08`.
- `decide.py` defaults `requires_technical_team` conservatively to `false` unless weighted developer evidence >= `0.45`.
- `compose.py` enforces C1/C3 citation verification and scrubs all KB-global + ticket-local developer identifiers across all public fields, clarity, reason, and quotes.
- `confidence.py` enforces `<= 0.30` whenever citations are empty and penalizes unclear/injection-flagged tickets.

## Spec facts I verified (file + line/section where I saw it)
- `README.md` (§2.1, §2.2, §2.3, §6): R1–R8 defined; access table §2.2; submission only `report.md` and `metrics.json`.
- `data/README.md` (§1–§3): KB = 5 module notes (`MOD-*`) + `past_tickets.json`; `practice_tickets.json` never enters KB.
- `docs/BUILD.md` (§1, §3, §4): 4 required CLI commands verbatim from repo root.
- `validation/VALIDATION.md` (§1, §2) & `validation/validate_submission.py`: 5 metrics rounded to 4 decimals + F1 special cases + validation rules.
- `data/schema/*.json` & `examples/prediction.example.json`: input, prediction, metrics schemas.
- `data/modules/*.txt` & `docs/REPORT.md`: module note structure & human-written report rules.

## Commands that work (exact, copy-pasteable)
- `.venv/bin/pytest -q` -> `18 passed in 0.52s`
- `.venv/bin/python scripts/calibration.py` -> `0.00-0.30: n=10, 60.00%; 0.30-0.60: n=4, 100.00%; 0.80-1.00: n=6, 83.33%`

## Known bugs / TODO
- `CANDIDATE_NAME` and `LLM_*` env vars are currently unset; will prompt human when generating final `submission/metrics.json`.

## Latest metrics (copied FROM the command output, with date/time and command used)
- Not run yet.

## Things I was unsure about and how I resolved them
- `FIN-STMT-733` falsely matched `T-10031` (`FIN-AP-409`) at 0.2892; fixed generally by raising `retrieval_min_score=0.32` and adding `-0.25` penalty when query and candidate specify disjoint error codes.

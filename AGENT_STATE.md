# AGENT_STATE
## Current phase:          Phase 5 — Knowledge-base loader & sanitiser (completed) -> entering Phase 6 — Index
## Last completed step:    Implemented solution/kb.py (module passages, public/dev split, K3 guard, dev-only identifier extraction) and tests/test_kb.py (3 passed)
## Next step:              Phase 6 — Implement solution/index.py (deterministic BM25 + error_code/config_key lookup tables) and tests/test_index.py
## Phase checklist:
- [x] Phase 0 — Orient
- [x] Phase 1 — Read the specs
- [x] Phase 2 — Audit the data
- [x] Phase 3 — Design
- [x] Phase 4 — Scaffold
- [x] Phase 5 — Knowledge-base loader and sanitiser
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
- Global `python` binary is absent; `python3` is Python 3.12.3 (a `.venv` provides `python` and `pytest`).
- Runtime `solution/` uses Python stdlib only (no external runtime deps) so clean-clone setup and deterministic offline fallback never fail; `pytest==9.1.1` is pinned in `requirements.txt`.
- Optional LLM support via stdlib HTTP (`urllib.request`) with 8s timeout, max 1 retry, and automatic fallback to `deterministic-no-llm`.
- `kb.py` treats everything from `Assigned developer only:` onward as developer-only, and treats `resolution_steps` as developer-only whenever `resolved_by_role == "developer"`.

## Spec facts I verified (file + line/section where I saw it)
- `README.md` (§2.1, §2.2, §2.3, §6): R1–R8 defined; access table §2.2; submission only `report.md` and `metrics.json`.
- `data/README.md` (§1–§3): KB = 5 module notes (`MOD-*`) + `past_tickets.json`; `practice_tickets.json` never enters KB.
- `docs/BUILD.md` (§1, §3, §4): 4 required CLI commands verbatim from repo root.
- `validation/VALIDATION.md` (§1, §2) & `validation/validate_submission.py`: 5 metrics rounded to 4 decimals + F1 special cases + validation rules.
- `data/schema/*.json` & `examples/prediction.example.json`: input, prediction, metrics schemas.
- `data/modules/*.txt` & `docs/REPORT.md`: module note structure & human-written report rules.

## Commands that work (exact, copy-pasteable)
- `python3 --version` -> `Python 3.12.3`
- `.venv/bin/python -m solution --help` -> prints subcommands `{index,predict,evaluate,view}`
- `.venv/bin/pytest -q tests/test_kb.py` -> `3 passed in 0.02s`
- `python3 scripts/audit_data.py` -> audited 60 past tickets & 20 practice tickets

## Known bugs / TODO
- `CANDIDATE_NAME` and `LLM_*` env vars are currently unset; will prompt human when generating final `submission/metrics.json`.

## Latest metrics (copied FROM the command output, with date/time and command used)
- Not run yet.

## Things I was unsure about and how I resolved them
- None yet.

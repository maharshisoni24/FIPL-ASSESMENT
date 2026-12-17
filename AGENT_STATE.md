# AGENT_STATE
## Current phase:          Phase 17 — Hand-off (code, tests, hygiene, clean-clone, and REPORT_FACTS.md complete; awaiting CANDIDATE_NAME for final submission/metrics.json)
## Last completed step:    Verified Phase 16 hygiene (env vars match .env.example, zero secrets, zero ticket ID literals in solution/, fresh-clone test passed all 26 tests + all 4 CLI commands) and wrote docs/REPORT_FACTS.md
## Next step:              Human supplies CANDIDATE_NAME (and optional LLM_* keys if desired) -> run `python -m solution evaluate --gold data/tickets/practice_tickets.json --out submission/metrics.json`, then human writes `submission/report.md` and runs `python validation/validate_submission.py --submission submission/`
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
- [x] Phase 12 — Telemetry (R8) and output assembly
- [x] Phase 13 — predict, evaluate, view commands
- [x] Phase 14 — Test, measure, improve
- [x] Phase 15 — Security hardening and tests
- [x] Phase 16 — Repository hygiene and clean-clone test
- [x] Phase 17 — Hand-off

## Decisions made (with reason, one line each)
- Initialized git repository in `FIPL-Winter-Assessment26-27-main` to track per-phase commits as required by `instruction.md`.
- Global `python` binary is absent; `python3` is Python 3.12.3 (a `.venv` provides `python` and `pytest`).
- Runtime `solution/` uses Python stdlib only; `pytest==9.1.1` is pinned in `requirements.txt`.
- Optional LLM support via stdlib HTTP (`urllib.request`) with 8s timeout, max 1 retry, and automatic fallback to `deterministic-no-llm`.
- `kb.py` treats everything from `Assigned developer only:` onward as developer-only, and `resolution_steps` as developer-only when `resolved_by_role == "developer"`.
- Index stores sorted JSON in `index/kb_index.json` with zero timestamps so consecutive builds are byte-identical.
- `retrieve.py` uses query-normalized BM25 + exact error-code/config-key boosts + passage-coverage blend for module notes, with `retrieval_min_score=0.32`, `note_min_score=0.27`, conflicting-code penalty (-0.25), and verbatim `[:500]` quotes.
- `signals.py` builds TF-IDF module profiles from clean `MOD-*` notes enriched via 1-step label propagation onto KB tickets + error-code prefix propagation from retrieved neighbours; `module_min_score=0.08`; clarity strips error codes before checking standalone numbers.
- `decide.py` defaults `requires_technical_team` conservatively to `false` unless weighted developer evidence >= `0.45`.
- `compose.py` enforces C1/C3 citation verification and scrubs all KB-global + ticket-local developer identifiers across all public fields, clarity, reason, and quotes.
- `confidence.py` enforces `<= 0.30` whenever citations are empty and penalizes unclear/injection-flagged tickets.
- `access.py` builds role views strictly via allow-list from CLI flags only; `evaluate.py` refuses to fabricate `CANDIDATE_NAME` if unset.

## Spec facts I verified (file + line/section where I saw it)
- `README.md` (§2.1, §2.2, §2.3, §6): R1–R8 defined; access table §2.2; submission only `report.md` and `metrics.json`.
- `data/README.md` (§1–§3): KB = 5 module notes (`MOD-*`) + `past_tickets.json`; `practice_tickets.json` never enters KB.
- `docs/BUILD.md` (§1, §3, §4): 4 required CLI commands verbatim from repo root.
- `validation/VALIDATION.md` (§1, §2) & `validation/validate_submission.py`: 5 metrics rounded to 4 decimals + F1 special cases + validation rules.
- `data/schema/*.json` & `examples/prediction.example.json`: input, prediction, metrics schemas.
- `data/modules/*.txt` & `docs/REPORT.md`: module note structure & human-written report rules.

## Commands that work (exact, copy-pasteable)
- `.venv/bin/pytest -q` -> `26 passed in 1.31s`
- `.venv/bin/python scripts/calibration.py` -> `0.00-0.30: n=9 (77.78%), 0.30-0.60: n=5 (100.00%), 0.80-1.00: n=6 (83.33%)`
- `.venv/bin/python scripts/latency_bench.py` -> `x86_64 / Linux-6.11.0-24-generic-x86_64-with-glibc2.39`, Python `3.12.3`, `deterministic-no-llm`, network=no, n=240 synthetic, wall=1.2502s, `p50=5.13ms, p95=5.78ms (0.005780s), max=8.57ms`
- Clean-clone verification in `/tmp/fipl_clean_clone`: `26 passed in 1.35s`, `index`, `predict`, `evaluate`, `view` all exited 0.

## Known bugs / TODO
- `CANDIDATE_NAME` is unset; human must set it to generate final `submission/metrics.json`.
- Module classification misses 3/20 on practice (`T-20012` predicted `procurement` vs `inventory`; `T-20017`, `T-20020` predicted `other` below `module_min_score`); citation misses 1/15 (`T-20005` cited `MOD-PROCUREMENT` instead of `T-10047`).

## Latest metrics (copied FROM the command output, with date/time and command used)
- `CANDIDATE_NAME=PracticeCheck .venv/bin/python -m solution evaluate --gold data/tickets/practice_tickets.json --out runs/practice_metrics.json` (2026-12-17):
  `solvability_accuracy: 1.0, clarity_f1: 1.0, technical_routing_f1: 1.0, citation_hit_rate: 0.9333, avg_cost_usd_per_ticket: 0.0`
- `CANDIDATE_NAME=ExtraCheck .venv/bin/python -m solution evaluate --gold tests/extra_tickets.json --out runs/extra_metrics.json` (2026-12-17):
  `solvability_accuracy: 1.0, clarity_f1: 1.0, technical_routing_f1: 1.0, citation_hit_rate: 1.0, avg_cost_usd_per_ticket: 0.0`

## Things I was unsure about and how I resolved them
- Error codes like `FIN-AP-217` caused `\b\d+\b` to trigger `has_concrete_value=True` in clarity detection; fixed by stripping `ERROR_CODE_RE` before counting standalone numbers and words.

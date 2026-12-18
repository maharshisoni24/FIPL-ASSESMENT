# AGENT_STATE
## Current phase:          Fix Round A12 (completed) -> Ready for human report writing (`submission/report.md`)
## Last completed step:    Ran final A12 regeneration and verification: 32 passed, identical index SHA-256 (`2ad3e2f4...`), `submission/metrics.json` regenerated (`Maharshi Soni`), `eval_all.py`, `latency_bench.py`, `validate_submission.py` (only expected `submission/report.md not found`), clean-clone test, and `docs/REPORT_FACTS.md` updated
## Next step:              Human writes `submission/report.md` from `submission_templates/report.md` + `docs/REPORT_FACTS.md`, runs `python validation/validate_submission.py --submission submission/` -> `OK`, and commits/pushes to public GitHub repo
## Phase checklist:
- [x] A0 — Verify review findings
- [x] A2 — Frozen held-out set (`tests/heldout_tickets.json`, n=34)
- [x] A3 — Evaluation harness (`scripts/eval_all.py`, `scripts/loo_eval.py`) + baseline
- [x] A4 — Remove practice-tuned rules + `tests/test_no_practice_phrases.py`
- [x] A5 — Redesign R1 (solvable) from KB
- [x] A6 — Improve R4 (technical routing) without error codes
- [x] A7 — Improve module classification (R6) and `other`
- [x] A8 — Replace brittle clarity rules with generic signals (R2)
- [x] A9 — Time budget, LLM grounding check & tests
- [x] A10 — Malformed-input & fallback fixes
- [x] A11 — Repository & documentation hygiene
- [x] A12 — Final regeneration, validation & clean-clone check

## Progression Table (2026-12-18, `python scripts/eval_all.py`, `deterministic-no-llm`)
| Dataset / Metric | Pre-fix baseline | Post-A4 (stripped) | Final (A12) |
|---|---|---|---|
| Held-out (n=34) solvability_accuracy | 0.8235 | 0.8529 | 1.0000 |
| Held-out (n=34) clarity_f1 | 1.0000 | 1.0000 | 1.0000 |
| Held-out (n=34) technical_routing_f1 | 0.8750 | 0.8750 | 1.0000 |
| Held-out (n=34) citation_hit_rate | 0.7500 | 0.7917 | 0.8333 |
| Held-out (n=34) module_accuracy | 0.7941 | 0.7647 | 0.8824 |
| Practice (n=20) solvability_accuracy | 1.0000 | 0.9000 | 1.0000 |
| Practice (n=20) clarity_f1 | 1.0000 | 0.6667 | 0.8000 |
| Practice (n=20) technical_routing_f1 | 1.0000 | 1.0000 | 1.0000 |
| Practice (n=20) citation_hit_rate | 0.9333 | 0.8000 | 0.8000 |
| Practice (n=20) module_accuracy | 0.8500 | 0.8000 | 0.8500 |
| LOO (n=60) solvability_accuracy | 0.9500 | 0.9333 | 0.9833 |
| LOO (n=60) technical_routing_f1 | 0.9000 | 0.9000 | 0.9524 |
| LOO (n=60) clarity_f1 | 0.9130 | 0.8889 | 0.9787 |

## Commands that work (exact, copy-pasteable)
- `.venv/bin/pytest -q` -> `32 passed in 6.34s`
- `.venv/bin/python -m solution index --tickets data/tickets/past_tickets.json` -> SHA-256 `2ad3e2f405272c80baeb4e3e35e84f792416779bc7f43bfaa93144fbf6c698db` (repeatable)
- `.venv/bin/python -m solution evaluate --gold data/tickets/practice_tickets.json --out submission/metrics.json` -> `solvability_accuracy=1.0, clarity_f1=0.8, technical_routing_f1=1.0, citation_hit_rate=0.8, avg_cost_usd_per_ticket=0.0`
- `.venv/bin/python scripts/latency_bench.py` -> `x86_64 / Linux-6.11.0-24-generic-x86_64-with-glibc2.39`, Python `3.12.3`, `deterministic-no-llm`, network=`no`, `n=240` synthetic, wall=`2.7684s`, `p50=11.32ms`, `p95=12.60ms (0.012600s)`, `max=18.71ms`
- `.venv/bin/python scripts/calibration.py` -> `0.00-0.30: n=8 (75.00%), 0.30-0.60: n=6 (100.00%), 0.80-1.00: n=6 (83.33%)`

## Decisions made (with reason, one line each)
- `.env.example` restored to blank `CANDIDATE_NAME=` and added `TICKET_DEADLINE_SECONDS=12`; real name lives only in untracked `.env` and `submission/metrics.json`.
- `tests/extra_tickets.json` regression copies (`T-80006`, `T-80009`) tagged with `_note` and excluded from generalization assertion; `tests/heldout_tickets.json` (`n=34`) is the frozen held-out set.

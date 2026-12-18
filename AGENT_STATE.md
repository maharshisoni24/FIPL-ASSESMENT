# AGENT_STATE
## Current phase:          Fix Round A3 (completed) -> entering A4 — Remove practice-tuned rules
## Last completed step:    Verified A0 findings, froze 34-ticket held-out set (`tests/heldout_tickets.json`, 0 5-word overlap with practice), added `scripts/loo_eval.py` and `scripts/eval_all.py`, recorded pre-fix baseline
## Next step:              A4 — Strip practice-tuned synonyms/regexes from `solution/signals.py` and `solution/decide.py`, add `tests/test_no_practice_phrases.py`, and measure honest drop
## Phase checklist:
- [x] A0 — Verify review findings
- [x] A2 — Frozen held-out set (`tests/heldout_tickets.json`, n=34)
- [x] A3 — Evaluation harness (`scripts/eval_all.py`, `scripts/loo_eval.py`) + baseline
- [ ] A4 — Remove practice-tuned rules + `tests/test_no_practice_phrases.py`
- [ ] A5 — Redesign R1 (solvable) from KB
- [ ] A6 — Improve R4 (technical routing) without error codes
- [ ] A7 — Improve module classification (R6) and `other`
- [ ] A8 — Replace brittle clarity rules with generic signals (R2)
- [ ] A9 — Time budget, LLM grounding check & tests
- [ ] A10 — Malformed-input & fallback fixes
- [ ] A11 — Repository & documentation hygiene
- [ ] A12 — Final regeneration, validation & clean-clone check

## Verified A0 findings
- `solution/signals.py` & `solution/decide.py`: verified practice-only phrases (`never had ... here`, `coupon`, `offers`, `still deciding`, `workshop`, `give a price`, `no holds`, `all statuses selected`, `cancelled ... reduces`, `amounts are right`, `pdf empty`, `shelves->rack`, `day->date`, `screen->page`, `product->part`, `box->carton`, `payslip->slip`, `zeroes->zero`).
- `.env.example` had uncommitted `CANDIDATE_NAME=Maharshi` while `submission/metrics.json` had `"Maharshi Soni"`.
- `submission/` is untracked and contains only `metrics.json`.

## Baseline (pre-fix, 2026-12-18, `python scripts/eval_all.py`, `deterministic-no-llm`)
- **Held-out (n=34):** `solvability_accuracy=0.8235`, `clarity_f1=1.0000`, `technical_routing_f1=0.8750`, `citation_hit_rate=0.7500`, `module_accuracy=0.7941`, `avg_cost_usd_per_ticket=0.0000`
- **Practice (n=20):** `solvability_accuracy=1.0000`, `clarity_f1=1.0000`, `technical_routing_f1=1.0000`, `citation_hit_rate=0.9333`, `module_accuracy=0.8500`, `avg_cost_usd_per_ticket=0.0000`
- **LOO on past tickets (n=60):**
  - Derived non-support IDs (7): `['T-10008', 'T-10023', 'T-10024', 'T-10025', 'T-10026', 'T-10027', 'T-10028']`
  - Derived dev IDs (10): `['T-10002', 'T-10004', 'T-10015', 'T-10032', 'T-10034', 'T-10039', 'T-10043', 'T-10049', 'T-10053', 'T-10058']`
  - Derived unclear IDs (24): `['T-10003', 'T-10005', 'T-10007', 'T-10010', 'T-10011', 'T-10012', 'T-10014', 'T-10016', 'T-10017', 'T-10018', 'T-10020', 'T-10021', 'T-10022', 'T-10025', 'T-10029', 'T-10031', 'T-10035', 'T-10036', 'T-10040', 'T-10045', 'T-10047', 'T-10050', 'T-10054', 'T-10059']`
  - `solvability_accuracy=0.9500` `{(False, False): 4, (False, True): 3, (True, True): 53}`
  - `technical_routing_f1=0.9000` `{(False, False): 49, (False, True): 1, (True, False): 1, (True, True): 9}`
  - `clarity_f1=0.9130` `{(False, False): 35, (False, True): 1, (True, False): 3, (True, True): 21}`

## Decisions made (with reason, one line each)
- Added `exclude_ids` param to `solution.evaluate.predict_one` so LOO evaluation uses the exact production pipeline.

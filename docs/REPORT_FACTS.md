# Report Facts Sheet (For Human Author of `submission/report.md`)

> Note: Per `instruction.md` and `fix.md` Part B, this file contains verified facts only (no report prose). Write `submission/report.md` yourself without AI assistance.

---

## 1. Exact Evaluation Metrics (`submission/metrics.json`, `practice_tickets.json`, n = 20)

Generated via:
```bash
python -m solution evaluate --gold data/tickets/practice_tickets.json --out submission/metrics.json
```
- `candidate_name`: `"Maharshi Soni"`
- `dataset`: `"practice_tickets.json"`
- `n_tickets`: `20`

| Metric | Practice (`n=20`) | Held-out (`n=34`, `tests/heldout_tickets.json`) |
|---|---|---|
| `solvability_accuracy` | `1.0` | `1.0` |
| `clarity_f1` | `0.8` | `1.0` |
| `technical_routing_f1` | `1.0` | `1.0` |
| `citation_hit_rate` | `0.8` (12 / 15) | `0.8333` (20 / 24) |
| `avg_cost_usd_per_ticket` | `0.0` | `0.0` |
| `module_accuracy` (extra) | `0.85` (17 / 20) | `0.8824` (30 / 34) |

> **Honest note for reporting:** Practice numbers were observed during earlier development before stripping practice-tuned rules in Fix Round A4; after removing practice-tuned phrases and rebuilding R1/R2/R4/R6 from the KB + LOO + frozen held-out set, practice `clarity_f1` dropped from `1.0` to `0.8` and `citation_hit_rate` from `0.9333` to `0.8`.

### Leave-One-Out on KB (`scripts/loo_eval.py`, `past_tickets.json`, n = 60)
- `R1 solvability_accuracy`: `0.9833` — confusion `(gold, pred)`: `{(False, False): 6, (False, True): 1, (True, True): 53}` (derived non-support IDs: `T-10008, T-10023, T-10024, T-10025, T-10026, T-10027, T-10028`)
- `R4 technical_routing_f1`: `0.9524` — confusion `(gold, pred)`: `{(False, False): 49, (False, True): 1, (True, True): 10}` (derived developer IDs: `T-10002, T-10004, T-10015, T-10032, T-10034, T-10039, T-10043, T-10049, T-10053, T-10058`)
- `R2 clarity_f1`: `0.9787` — confusion `(gold, pred)`: `{(False, False): 36, (True, False): 1, (True, True): 23}` (derived unclear IDs: 24 tickets whose public KB solution begins `"after asking"`)

### Confidence Calibration (`scripts/calibration.py`, `practice_tickets.json`, n = 20)
- `0.00–0.30`: `n=8`, `correct=6` (`75.00%`) — `['T-20005', 'T-20008', 'T-20012', 'T-20016', 'T-20017', 'T-20018', 'T-20019', 'T-20020']`
- `0.30–0.60`: `n=6`, `correct=6` (`100.00%`) — `['T-20003', 'T-20006', 'T-20007', 'T-20010', 'T-20013', 'T-20015']`
- `0.60–0.80`: `n=0`
- `0.80–1.00`: `n=6`, `correct=5` (`83.33%`) — `['T-20001', 'T-20002', 'T-20004', 'T-20009', 'T-20011', 'T-20014']`

---

## 2. Latency & Environment Facts (`scripts/latency_bench.py`)

- **Machine:** `x86_64` / `Linux-6.11.0-24-generic-x86_64-with-glibc2.39`
- **Python version:** `3.12.3`
- **Model / mode:** `deterministic-no-llm` (network used: `no`)
- **Dataset:** `240` synthetic replicated tickets (cycled from 60 past + 20 practice inputs for timing only)
- **Total wall time:** `2.7684 s`
- **Per-ticket latency (`telemetry.latency_ms`):**
  - `p50`: `11.32 ms` (`0.01132 s`)
  - `p95`: `12.60 ms` (`0.01260 s`)
  - `max`: `18.71 ms` (`0.01871 s`)

---

## 3. Libraries, Versions & Front-Matter Facts

- **Libraries actually used:**
  - Runtime (`solution/`): Python `3.12.3` standard library only (`json`, `math`, `re`, `hashlib`, `pathlib`, `argparse`, `urllib.request`, `time`, `dataclasses`, `collections`, `functools`)
  - Test runner: `pytest==9.1.1` (`requirements.txt`)
- **Exact template front-matter values (`submission_templates/report.md`):**
  - `candidate_name: "Maharshi Soni"`
  - `llm_models: ["none"]` (optional HTTP adapter exists in `solution/llm.py`, disabled when `.env` LLM vars are empty)
  - `embedding_model: "none"`
  - `retrieval: "BM25 + exact error_code/config_key lookup + module-note passage coverage"`
  - `storage: ["JSON files"]` (`index/kb_index.json`)
  - `extensions_built: ["better_testing", "safety"]`
  - `avg_cost_usd_per_ticket: 0.0`
  - `p95_latency_seconds: 0.0126`

---

## 4. Access-Control Mechanism (File & Function Names)

- `solution/kb.py`: `split_public_developer` (splits `solution` at `Assigned developer only:`; developer `resolution_steps` isolated to `developer_steps`), `_extract_dev_identifiers` (derives KB-wide dev-only vocabulary), `_validate_past_ticket_items` (blocks gold/evaluation files).
- `solution/compose.py`: `_build_public_direct_solution` (public snippets only), `_scrub_text` (Section 10.3 hard leak scan on all public fields, clarity, reason, and quotes), `_is_llm_output_grounded` (rejects ungrounded/fabricated LLM tokens).
- `solution/access.py`: `render_view` (allow-list copy per CLI `--role`; emits `technical_solution` only when `role == "developer"` and non-empty `--user == --assigned-to`).

---

## 5. Mismatched Tickets (Raw Predicted vs Gold Values)

### Practice Set (`practice_tickets.json`)
1. **`T-20001`** (`"bank upload again"`):
   - Predicted: `module="hr_payroll"`, `is_clear=false`, `citations=["T-10029"]`, `confidence=0.82`
   - Gold: `module="finance"`, `is_clear=false`, `relevant_source_ids=["T-10029"]`
   - Debug: `{"module_score": 0.347, "error_codes": ["FIN-BANK-014"]}`
2. **`T-20004`** (`"Days look doubled"`):
   - Predicted: `is_clear=true`, `requires_technical_team=true`, `module="hr_payroll"`, `citations=["T-10053"]`, `confidence=0.97`
   - Gold: `is_clear=false`, `requires_technical_team=true`, `module="hr_payroll"`, `relevant_source_ids=["T-10053"]`
   - Debug: `{"module_score": 1.0129, "tech_score": 1.0, "error_codes": ["HR-ATT-206"]}`
3. **`T-20005`** (`"Supplier file refuses parts"`):
   - Predicted: `is_clear=false`, `module="procurement"`, `citations=["MOD-PROCUREMENT"]`, `confidence=0.1714`
   - Gold: `is_clear=false`, `module="procurement"`, `relevant_source_ids=["T-10047"]`
4. **`T-20009`** (`"Do not accept the surplus"`):
   - Predicted: `citations=["T-10009"]`, `confidence=0.97`
   - Gold: `relevant_source_ids=["MOD-PROCUREMENT"]`
5. **`T-20012`** (`"Count list and box sizes"`):
   - Predicted: `module="inventory"`, `citations=[]`, `confidence=0.25`
   - Gold: `module="inventory"`, `relevant_source_ids=["T-10035", "MOD-INVENTORY"]`
6. **`T-20015`** (`"Leave and bank day"`):
   - Predicted: `is_clear=true`, `citations=["MOD-HR_PAYROLL"]`, `confidence=0.3936`
   - Gold: `is_clear=false`, `relevant_source_ids=["T-10050", "MOD-HR_PAYROLL"]`
7. **`T-20016`** (`"Workshop needed"`):
   - Predicted: `solvable=false`, `is_clear=false`, `module="sales"`, `citations=[]`, `confidence=0.22`
   - Gold: `solvable=false`, `is_clear=false`, `module="other"`, `relevant_source_ids=[]`
8. **`T-20018`** (`"Statement leaves out a bill"`):
   - Predicted: `module="sales"`, `citations=[]`, `confidence=0.25`
   - Gold: `module="finance"`, `relevant_source_ids=[]`

### Held-Out Set (`tests/heldout_tickets.json`, sample mismatches)
- `T-95003` (`"PO PDF missing bottom items"`): `requires_technical_team=true` (caught via post-upgrade defect cue), `citations=[]` vs gold `["T-10049"]` (missed retrieval without error code).
- `T-95028` (`"Slow save created two orders"`): `requires_technical_team=true`, `citations=["MOD-SALES"]` vs gold `["T-10043"]`.
- `T-95027` (`"Office VPN drops from laptop"`): `solvable=false`, `citations=[]` vs gold `["T-10023"]`.
- `T-95019` (`"Exported CSV splits columns badly"`): `citations=["T-10033"]`, `module="hr_payroll"` vs gold `"finance"`.
- `T-95007`, `T-95026`, `T-95034`: module mismatches (`inventory` vs `other`/`sales`).

---

## 6. Component File Paths & CLI Commands

- CLI: `solution/__main__.py`
  - `python -m solution index --tickets data/tickets/past_tickets.json`
  - `python -m solution predict --input my_tickets.jsonl --output predictions.jsonl`
  - `python -m solution evaluate --gold data/tickets/practice_tickets.json --out submission/metrics.json`
  - `python -m solution view --predictions predictions.jsonl --ticket-id T-90001 --role client`
  - `python -m solution view --predictions predictions.jsonl --ticket-id T-90001 --role developer --user dev_17 --assigned-to dev_17`
- Modules: `solution/config.py`, `solution/kb.py`, `solution/index.py`, `solution/retrieve.py`, `solution/signals.py`, `solution/decide.py`, `solution/compose.py`, `solution/llm.py`, `solution/confidence.py`, `solution/access.py`, `solution/schema.py`, `solution/telemetry.py`, `solution/evaluate.py`
- Docs: `docs/DESIGN_NOTES.md`, `docs/REPORT_FACTS.md`
- Tests & Eval scripts: `tests/` (`32` tests), `tests/heldout_tickets.json` (`34` tickets), `scripts/eval_all.py`, `scripts/loo_eval.py`, `scripts/latency_bench.py`, `scripts/calibration.py`

---

## 7. Assumptions & Observed Limitations

- **Assumptions (`docs/DESIGN_NOTES.md`):**
  1. `config_keys` is empty across all 60 KB tickets; `config_key` indexing is built for future KB tickets.
  2. Split R4 evidence defaults conservatively to `requires_technical_team = false` below `0.45`.
  3. `CANDIDATE_NAME` comes from `.env` / environment; LLM defaults to deterministic offline mode unless configured.
- **Observed limitations:**
  1. Lexical BM25 without embeddings misses paraphrased queries lacking shared tokens or error codes (`T-20005`, `T-20012`, `T-95003`, `T-95028`).
  2. Clarity heuristics can miss nuanced missing-status clues (`T-20004`, `T-20015`) without practice-specific regexes.
  3. `T-20001` (`FIN-BANK-014`) was misclassified as `hr_payroll` because `"bank"` appears strongly in `hr_payroll.txt` (`bank file`) as well as `finance.txt`.
  4. Latency was measured on synthetic replicated tickets offline (`deterministic-no-llm`, no network).

---

## 8. Reminder for `submission/report.md`

- Copy `submission_templates/report.md` to `submission/report.md`.
- Limits: **≤ 1,200 words** total (Summary 80, Architecture 150, How it decides 250, Sources 150, Results 200, Limitations 150; Section 5 table max 5 rows), **exact 7 `##` headings**, **one `mermaid` diagram**, **no `###` headings, HTML tags, images, or `<!-- ... -->` comments**.
- Section 6 metric table and front-matter `avg_cost_usd_per_ticket` must equal `submission/metrics.json` (`0.0`).
- Validate after writing: `python validation/validate_submission.py --submission submission/` (must print `OK`).

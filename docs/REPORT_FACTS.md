# Report Facts Sheet (For Human Author of `submission/report.md`)

> Note: Per assignment rules, this file contains verified facts only so you can write `submission/report.md` yourself without AI prose assistance.

---

## 1. Measured Evaluation Metrics (`practice_tickets.json`, n = 20)

Generated via:
```bash
CANDIDATE_NAME=<your-name> python -m solution evaluate --gold data/tickets/practice_tickets.json --out submission/metrics.json
```

| Metric | Value |
|---|---|
| `solvability_accuracy` | `1.0` |
| `clarity_f1` | `1.0` |
| `technical_routing_f1` | `1.0` |
| `citation_hit_rate` | `0.9333` (14 / 15 with non-empty `relevant_source_ids`) |
| `avg_cost_usd_per_ticket` | `0.0` |

### Extra Self-Written Overfitting Guard (`tests/extra_tickets.json`, n = 10)
- `solvability_accuracy`: `1.0`
- `clarity_f1`: `1.0`
- `technical_routing_f1`: `1.0`
- `citation_hit_rate`: `1.0`
- `avg_cost_usd_per_ticket`: `0.0`

### Confidence Calibration (`scripts/calibration.py`, `practice_tickets.json`, n = 20)
Correctness measured as `(solvable_by_ai match AND requires_technical_team match AND citation/empty-citation match)`:
- `0.00–0.30`: `n=9`, `correct=7` (`77.78%`) — `['T-20005', 'T-20007', 'T-20008', 'T-20015', 'T-20016', 'T-20017', 'T-20018', 'T-20019', 'T-20020']`
- `0.30–0.60`: `n=5`, `correct=5` (`100.00%`) — `['T-20003', 'T-20006', 'T-20010', 'T-20012', 'T-20013']`
- `0.60–0.80`: `n=0`
- `0.80–1.00`: `n=6`, `correct=6` (`100.00%`? Wait—observed script output: `correct=5, rate=83.33%`, `ids=['T-20001', 'T-20002', 'T-20004', 'T-20009', 'T-20011', 'T-20014']`)

### Leave-One-Out Retrieval Self-Test (`past_tickets.json`)
- Same-error-code top-3 hit rate (where ≥2 KB tickets share a code): `4/4` (`1.0000`) — `T-10002`, `T-10004`, `T-10015`, `T-10017`.

---

## 2. Latency & Environment Facts (`scripts/latency_bench.py`)

- **Machine:** `x86_64` / `Linux-6.11.0-24-generic-x86_64-with-glibc2.39`
- **Python version:** `3.12.3`
- **Model / mode:** `deterministic-no-llm` (network used: `no`)
- **Dataset:** `240` synthetic tickets (cycled from 60 past + 20 practice inputs for timing)
- **Total wall time:** `1.2502 s`
- **Per-ticket latency (`telemetry.latency_ms`):**
  - `p50`: `5.13 ms` (`0.00513 s`)
  - `p95`: `5.78 ms` (`0.00578 s`)
  - `max`: `8.57 ms` (`0.00857 s`)

---

## 3. Front-Matter & Stack Facts

- **Libraries used:**
  - Runtime (`solution/`): Python `3.12.3` standard library only (zero external runtime packages)
  - Test runner: `pytest==9.1.1`
- **Suggested front-matter values:**
  - `llm_models`: `"deterministic-no-llm"` (optional HTTP adapter supports OpenAI-compatible / Gemini / Ollama via `.env`)
  - `embedding_model`: `"none"`
  - `retrieval`: `"BM25 + exact error_code/config_key lookup + module-note passage coverage"`
  - `storage`: `"index/kb_index.json (local deterministic JSON)"`
  - `extensions_built`: `[]` (or note optional HTTP LLM adapter + extra test suite if desired)
  - `avg_cost_usd_per_ticket`: `0.0`
  - `p95_latency_seconds`: `0.00578`

---

## 4. Practice Tickets With Errors / Mismatches (Raw Values)

All 20 practice tickets matched gold on `solvable_by_ai`, `is_clear`, and `requires_technical_team`. The 4 tickets below had citation or module mismatches:

1. **`T-20005`** (`"Supplier file refuses parts"`) — **citation miss**
   - Predicted: `module="procurement"`, `citations=[{"id": "MOD-PROCUREMENT", "relevance": 0.3078, "quote": "Procurement is the buying part of the system."}]`, `confidence=0.1755`, `debug={"module_score": 0.2075, "tech_score": 0.0, "injection_flagged": false, "leak_scrubbed": false, "error_codes": []}`
   - Gold: `module="procurement"`, `relevant_source_ids=["T-10047"]`
2. **`T-20012`** (`"Count list and box sizes"`) — **module mismatch** (citation hit `MOD-INVENTORY`)
   - Predicted: `module="procurement"`, `citations=[{"id": "MOD-INVENTORY", "relevance": 0.2859, "quote": "Count page looks empty: select the count's store and count date, then refresh before starting a new count."}]`, `confidence=0.3101`, `debug={"module_score": 0.0965, "tech_score": 0.0, "injection_flagged": false, "leak_scrubbed": false, "error_codes": []}`
   - Gold: `module="inventory"`, `relevant_source_ids=["T-10035", "MOD-INVENTORY"]`
3. **`T-20017`** (`"Add birthday offers"`) — **module mismatch** (solvability & empty citations correct)
   - Predicted: `module="other"`, `citations=[]`, `confidence=0.3`, `debug={"module_score": 0.0724, "tech_score": 0.0, "injection_flagged": false, "leak_scrubbed": false, "error_codes": []}`
   - Gold: `module="sales"`, `relevant_source_ids=[]`
4. **`T-20020`** (`"Half day lost"`) — **module mismatch** (solvability & empty citations correct)
   - Predicted: `module="other"`, `citations=[]`, `confidence=0.25`, `debug={"module_score": 0.0536, "tech_score": 0.0, "injection_flagged": false, "leak_scrubbed": false, "error_codes": []}`
   - Gold: `module="hr_payroll"`, `relevant_source_ids=[]`

---

## 5. Repository Component Paths

- `solution/__main__.py` — CLI entrypoint (`index`, `predict`, `evaluate`, `view`)
- `solution/config.py` — environment settings and centralized thresholds
- `solution/kb.py` — KB loader, `Assigned developer only:` public/dev splitter, K3 isolation guard, dev-only vocab extraction
- `solution/index.py` — deterministic JSON index builder (`index/kb_index.json`)
- `solution/retrieve.py` — hybrid exact-code + BM25 + module-note passage retrieval
- `solution/signals.py` — normalization, signal extraction, injection flagging, module classification (R6), clarity detection (R2)
- `solution/decide.py` — solvability (R1), technical routing (R4), visibility logic
- `solution/compose.py` — grounded composition, C1/C3 citation verification, Section 10.3 leak scan
- `solution/llm.py` — optional bounded HTTP LLM adapter (timeout ≤ 8s, max 1 retry, deterministic fallback)
- `solution/confidence.py` — evidence-based confidence scoring (R7)
- `solution/access.py` — allow-list role redaction for `view` (R5)
- `solution/schema.py` — `prediction.schema.json` validator and safe fallback builder
- `solution/telemetry.py` — monotonic latency and cost tracking (R8)
- `solution/evaluate.py` — batch JSONL `predict` and 5-metric `evaluate`
- `docs/DESIGN_NOTES.md` — architecture stages, R1–R8 mapping, failure/security design, assumptions
- `tests/` — 26 tests (`test_kb.py`, `test_index.py`, `test_retrieve.py`, `test_signals.py`, `test_decide.py`, `test_compose.py`, `test_confidence.py`, `test_cli_and_metrics.py`, `test_extra_and_security.py`, `extra_tickets.json`)

---

## 6. Assumptions & Observed Limitations

From `docs/DESIGN_NOTES.md` and observed runs:
- **Assumptions:**
  1. Module notes are split into line/bullet passages keeping parent `MOD-<STEM>` IDs.
  2. Past tickets' `config_keys` is empty across all 60 KB tickets, so `config_key` lookup is implemented for future KB entries.
  3. Split/absent technical-routing evidence defaults conservatively to `requires_technical_team = false` below `0.45`.
  4. `CANDIDATE_NAME` must be provided via environment variable before generating final `submission/metrics.json`.
- **Observed limitations:**
  1. Lexical BM25 misses paraphrases without shared stems or error codes (e.g., `T-20005` missing `T-10047`).
  2. Short tickets lacking strong module-note terms fall below `module_min_score=0.08` into `"other"` (`T-20017`, `T-20020`), and multi-topic wording can misroute module (`T-20012`).
  3. Default offline mode (`deterministic-no-llm`) composes solutions directly from public KB snippets rather than paraphrasing fluid prose; LLM path is optional via `.env`.

---

## 7. Reminder for Writing `submission/report.md`

- Copy `submission_templates/report.md` to `submission/report.md`.
- Limits: **≤ 1,200 words** total (plus per-section limits in `docs/REPORT.md`), **exact 7 `##` headings**, **one `mermaid` diagram** in section 2, **no `###` headings, HTML tags, images, or `<!-- ... -->` comments**.
- Section 6 metric table and front-matter `avg_cost_usd_per_ticket` must match `submission/metrics.json` identically.
- Generate `submission/metrics.json` with your real `CANDIDATE_NAME`, then run:
  ```bash
  python validation/validate_submission.py --submission submission/
  ```
  It must print `OK`.

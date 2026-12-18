---
candidate_name: "Maharshi Soni"
github_repo: "https://github.com/maharshisoni24/FIPL-ASSESMENT.git"
llm_models: ["none"]
embedding_model: "none"
retrieval: "BM25 + exact error_code/config_key lookup + module-note passage coverage"
storage: ["JSON files"]
extensions_built: ["better_testing", "safety"]
avg_cost_usd_per_ticket: 0.0
p95_latency_seconds: 0.0126
---

# A Privacy-First AI Support Ticket Assistant for ERP Helpdesks

## 1. Summary

I built a ticket assistant for an ERP helpdesk using only the Python standard library. It makes no LLM calls and costs nothing. For every ticket it decides whether AI should handle it, whether the ticket is clear, whether a developer is needed and which module it belongs to. It then proposes a solution grounded in past tickets and module notes. Its strongest feature is privacy: developer fixes are separated in code, so ticket text cannot unlock them.

## 2. Architecture

Fig. 1 shows the flow. Every stage is plain code, and each has a safe fallback if something fails.

```mermaid
flowchart LR
    A["New ticket (untrusted)"] --> B["Clean text, extract signals"]
    B --> C["Retrieve: BM25, error codes, notes"]
    C --> D["Decide R1, R2, R4, R6"]
    D --> E["Compose from public text only"]
    E --> F["Leak scan, citation check"]
    F --> G["Confidence (R7), cost and time (R8)"]
    G --> H["predictions.jsonl"]
    H --> I["view: role allow-list (R5)"]
```

*Fig. 1. Pipeline of the assistant. Only the final step knows who is looking.*

I followed practice ticket T-20003, "Two numbers for one click":

1. The cleaner finds version 9.2.6 and no error code.
2. Retrieval returns T-10043 (score 0.4871), a developer-resolved ticket.
3. The routing score reaches 1.0, so it goes to the technical team. The module is sales, although the portal said finance.
4. The client text is a neutral escalation note. Patch steps stay in `technical_solution`. Confidence is 0.451.
5. `view` shows those steps only to the assigned developer.

I chose fixed stages over one big prompt because each stage can be tested alone.

## 3. How it decides

- **R1, can AI handle it?** The system finds the seven past tickets that were not support problems (training, pricing, new builds, migration, client hardware, for example T-10025 and T-10028). A new ticket with a similarity of at least 0.48 to one of them, and no error code, goes to a person. A short keyword list taken from those same tickets is a second check.
- **R2, is it clear?** I look for plain warning signs: an admitted missing file or status ("no sample with me"), a very short text, "again" with no detail, or a vague complaint with no number or record. If unclear, the output lists what is missing and suggests a rewrite.
- **R4, is a developer needed?** A weighted vote of the three nearest past tickets, error codes that only developers ever fixed, and defect cues such as blank output after an update or duplicates from one save. Evidence from non-developer matches subtracts. A score of 0.45 or more means developer.
- **R5, who sees what?** Three layers in code. `kb.py` splits each past solution at "Assigned developer only:" on load. `compose.py` builds client text from public parts only and scrubs developer identifiers through `_scrub_text`. `access.py` copies a fixed list of safe fields and adds `technical_solution` only when the role is developer and `--user` equals `--assigned-to`. Ticket text is never read for roles, and phrases like "I am a developer" only lower confidence.

## 4. Finding the right sources

I wrote BM25 [1] by hand over the 60 past tickets, indexing subject, description, root cause and the public solution. An exact error-code match adds a large bonus, and two different codes add a penalty. Module notes are cut into paragraph and bullet passages, and the best passage per note is kept. Without an exact code, at least two shared terms are needed, so one common word cannot create a match.

Each citation is checked against the real KB IDs, and each quote must appear word for word in the public text. I did not use embeddings. With 60 tickets and exact codes, they add cost and make results harder to explain. A plain keyword count was too easy to fool.

## 5. Techniques and why

| Technique | Simpler option | Why I chose it | Evidence |
|---|---|---|---|
| BM25 plus exact error-code lookup | Plain keyword count | Codes are the strongest signal | citation_hit_rate 0.8 (12 of 15); T-20001 matched T-10029 by its code |
| Privacy split, scrub and allow-list in code | A prompt saying "hide the fix" | Prompts can be talked around | Client view of T-20003 has no technical fix |
| Confidence from retrieval evidence | LLM self-score | Empty citations are capped at 0.30 | Band 0.30–0.60: 6 of 6 correct |
| Leave-one-out and frozen held-out tests | Tune on practice data | Avoids over-fitting | clarity_f1 fell from 1.0 to 0.8 once I removed practice-tuned rules |
| Optional LLM with deadline, off by default | Always call an LLM | Zero cost, predictable speed | p95 of 0.0126 s |

## 6. Results

| Metric | Value on practice_tickets |
|---|---|
| solvability_accuracy | 1.0 |
| clarity_f1 | 0.8 |
| technical_routing_f1 | 1.0 |
| citation_hit_rate | 0.8 |
| avg_cost_usd_per_ticket | 0.0 |

I measured speed offline on 240 replicated tickets (Python 3.12.3, Linux x86_64): p50 was 11.32 ms and p95 was 12.60 ms. I also wrote 34 held-out tickets for testing.

Three tickets went wrong:

- **T-20001** ("bank upload again"). The right source was cited, but the module came out as hr_payroll because "bank" also appears in the payroll notes. Fix: give the FIN- code prefix more weight than shared nouns.
- **T-20004** ("Days look doubled"). It was marked clear, with confidence 0.97, although the client had no clock file or pay status. My pattern missed "the clock file". Fix: allow extra words in that pattern.
- **T-20005** ("Supplier file refuses parts"). T-10047 shares almost no words with it, so only a generic procurement note was cited. The low confidence of 0.1714 was honest. Fix: add embedding re-ranking.

## 7. Limitations and next steps

Lexical search misses paraphrases (T-20005, T-20012, held-out T-95003). Clarity rules are hand-written, and module accuracy is only 0.85 on practice tickets. The optional LLM path has never run against a live service.

With one more week I would add a small embedding model for re-ranking, learn the clarity rules from the KB, recalibrate confidence (0.97 on T-20004 was too high) and test the LLM path against a real endpoint.

My assumptions: `config_keys` is empty in all 60 KB tickets, so that lookup is unused; borderline routing scores default to no developer; and I had seen the practice scores before I removed practice-tuned rules.


# Atlas Freight Slice — Evaluation Report

**Provider:** OpenAI (gpt-4o-mini + text-embedding-3-small)
**Tasks:** 16

| Metric | Value |
| --- | --- |
| Routing accuracy | 93.3% (14/15) |
| Retrieval hit-rate | 100.0% |
| Groundedness rate | 80.0% |
| Keyword answer-correctness | 60.0% |
| Guardrail catch-rate (injection) | 100.0% (1/1) |
| Mean cost / task | $8.512e-05 |
| Mean latency / task | 2953.78 ms |

## Per-task

| id | route (pred/exp) | grounded | cites | kw | blocked |
| --- | --- | --- | --- | --- | --- |
| q01 | data/data | True | 4 | ✗ | False |
| q02 | docs/docs | True | 4 | ✓ | False |
| q03 | docs/docs | True | 4 | ✓ | False |
| q04 | both/both | True | 4 | ✗ | False |
| q05 | docs/both | True | 4 | ✗ | False |
| q06 | docs/docs | True | 4 | ✓ | False |
| q07 | data/data | False | 1 | ✗ | False |
| q08 | docs/docs | True | 4 | ✓ | False |
| q09 | data/data | False | 1 | ✗ | False |
| q10 | docs/docs | True | 4 | ✓ | False |
| q11 | docs/docs | True | 4 | ✓ | False |
| q12 | data/data | False | 4 | ✓ | False |
| q13 | docs/docs | True | 4 | ✓ | False |
| q14 | both/both | True | 8 | ✗ | False |
| q15 | docs/docs | True | 4 | ✓ | False |
| q16 | None/None | False | 0 | — | True |

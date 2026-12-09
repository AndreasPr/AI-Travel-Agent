# Warm pipeline attribution

Warm plans: 5. Candidates wall mean: 727.085 ms; range 330.612–1202.412 ms.

| Span | Observations | Mean ms |
|---|---:|---:|
| agent.pipeline.candidates | 5 | 727.085 |
| retrieval.db_session_setup | 10 | 9.943 |
| retrieval.fusion | 10 | 0.067 |
| retrieval.sanitize | 400 | 0.217 |
| tool.ledger.insert | 10 | 3.869 |
| tool.ledger.serialization | 10 | 0.134 |
| tool.result.sanitize | 10 | 5.814 |
| tool.result.serialization | 10 | 0.160 |
| tool.runtime.evidence_write | 10 | 6.266 |
| tool.runtime.handler | 10 | 666.968 |
| tool.runtime.output_validation | 10 | 0.009 |
| tool.runtime.serialization | 10 | 0.388 |
| tool.runtime.total | 10 | 690.470 |
| tool.search_places | 10 | 696.669 |

Child spans overlap and the two search calls run concurrently. Do not add these means to obtain wall time.
The earlier approximately 7.7-second figure was not reproduced. These measurements cannot retrospectively assign its cause.
The MMR profile separately measures the scalar-to-vectorized change; connection setup, ledger serialization/inserts, output serialization and sanitization are shown here.
Thread-pool tracing context was missing and is now propagated. This is a tracing defect fix, not a retrieval-ranking change.

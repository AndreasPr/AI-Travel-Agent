# Design

## Requirements

Functional requirements are cited planning, tool-backed costs, explicit unknowns and no-data outcomes, conversational day edits, undo, confirmed preferences, streaming progress and owner-scoped persistence. Optional deep planning splits explicit trip dates into independent day workers before merging and validating globally.

Non-functional requirements are bounded model/tool work, cancellable requests, offline deterministic regression tests, free-service operation, privacy-conscious logs and measurable quality. Configuration defines operational limits; these are constraints, not achieved throughput claims. Public demo availability and sustained capacity remain [pending: run make eval].

## Architecture and data flow

The [architecture diagram](../README.md#architecture) describes deployed code paths; [architecture.md](architecture.md) details the lifecycle. FastAPI authenticates the caller and reserves user quota before model work. The agent loads owner-scoped state, classifies intent through the extract role, and builds context from a stable prefix, preferences, itinerary, recent history and an older-turn summary. Configured routing chooses a provider. Tool observations return to the same bounded loop used by both ordinary and streaming chat.

Only validated itinerary or patch output is accepted. Versioned state is saved with optimistic revision checks. Streaming emits progress and a terminal event; transport success alone does not mean a valid itinerary. Parallel deep-plan workers use isolated temporary state and merge evidence for global validation before saving. Failed days are retried within configured bounds and reported instead of silently disappearing.

## Data model

This diagram is the active chat/auth subset in `backend/db/models.py`, not a claim that legacy tables have all been removed.

```mermaid
erDiagram
    auth_users ||--o{ auth_sessions : owns
    auth_sessions ||--o{ auth_refresh_tokens : rotates
    auth_users ||--o{ auth_usage_daily : consumes
    auth_users o|--o{ agent_conversations : owns
    agent_conversations ||--o{ agent_messages : contains
    agent_conversations ||--o| agent_trips : stores
    agent_trips ||--o{ agent_itinerary_versions : versions
    documents ||--o{ document_chunks : contains
    auth_users {
        string id PK
        string email
        string password_hash
    }
    agent_conversations {
        string id PK
        string owner_id FK
        int revision
        json preferences
        json state
    }
    agent_trips {
        string id PK,FK
        json itinerary
    }
    agent_itinerary_versions {
        string trip_id PK,FK
        int number PK
        int parent_number
        json itinerary
        string budget
    }
    document_chunks {
        string chunk_id
        vector embedding
        text text
    }
```

`tool_results` stores the evidence envelope referenced by itinerary costs and coordinates; those references are validated in application code rather than foreign keys inside JSON. `tool_http_cache` stores expiring external responses. Synthetic inventory lives in flights/hotels. `llm_usage_daily` accounts for provider/model quota across restarts; auth and security usage tables enforce caller limits. The nullable conversation owner supports legacy storage, not permission to access unowned trips through authenticated endpoints.

## RAG design

Ingestion retains source URL, license and attribution with document chunks. Local embeddings support vector retrieval; Postgres full-text ranking and cached BM25 provide lexical candidates. Reciprocal-rank fusion combines lists; optional cross-encoder reranking follows candidate retrieval. Automatic filters and query expansion are distinct modes. BM25 is a process snapshot and requires refresh after ingestion.

The measured vector MRR is 0.88 versus naive hybrid 0.53; nDCG@10 is 0.78 versus 0.59 on 29 labeled queries ([saved retrieval report](../eval/results/retrieval.md)). Hybrid is retained as a configurable experiment, not a demonstrated winner. Pooling and single-reviewer labels limit generalization. The hosted lightweight profile uses full-text search without local embedding/reranker memory costs; the local hybrid report does not measure that deployed profile's end-to-end quality.

## Agent and tool contracts

`backend/tools/registry.py` exposes Pydantic-derived schemas. `ToolRuntime` enforces validation, deadlines, retries and output limits, producing status, provenance, timestamp, cache flag and evidence ID. Prices and availability enter through ToolResult data. Model-generated costs must match the stored quote, and coordinates must refer to geocoding evidence. Missing prices remain unknown.

The plan/act step cap and repair budget live in `config/models.yaml`; independent calls use asynchronous batching. Schema/semantic errors can receive repair feedback. HTTP request rejection, quota failure and provider outages do not become schema-repair attempts. The provider layer owns bounded transport retries and configured fallback. Day patches are applied to the selected day, preserve other days, and revalidate the whole trip. Budget-only failure can return the best otherwise-valid attempted plan explicitly over budget; this is not an optimization guarantee.

## Failure modes and mitigations

| Failure | Behavior and operational action |
|---|---|
| Model timeout | Cancel the owned request, emit a safe terminal error; inspect provider latency and configured deadlines. |
| Tool error or no data | Structured observation, explicit missing-data response; inspect tool status and dependencies before retrying. |
| Quota exhausted | Persistent daily guard blocks dispatch; configured fallback may run. Do not raise limits to bypass provider restrictions. |
| Invalid output | Bounded schema/semantic repairs; keep previous itinerary on failure. HTTP request rejection requires configuration diagnosis. |
| Injection | Untrusted delimiters, sanitizer, intent/step allowlists, argument provenance, URL checks and evidence validation; heuristic gaps remain. |
| Concurrent edit | Optimistic revision conflict instead of silent overwrite; reload the saved version. |
| Missing coordinates | Skip travel check with warning and omit map markers; never fabricate coordinates. |

## Capacity and cost

Use [results.json](../eval/results/results.json) for input/output tokens and latency distributions by model. These are unequal historical samples, not a matched hosted load test. The saved evaluation table labels cost as $0 on free tiers; local electricity and hardware are not priced. Shadow-cost telemetry multiplies token counts by `shadow_pricing_usd_per_1m_tokens` and is labeled an estimate, never a charge. Saved shadow cost per trip: [pending: run make eval].

Parallel tool calls and deep-plan days can reduce wall time but raise concurrent provider demand. Daily quota is shared in Postgres; minute buckets are process-local, so adding workers requires a shared admission strategy. Context summarization reduces history size but is lossy and itself consumes quota. The local synthetic performance files in `perf/results/` are ignored and environment-specific. Hosted capacity and memory evidence: [pending: run make eval].

## Trade-offs and what I would change at 10x

A shared Postgres simplifies joins, state and operations but couples retrieval with transactional load. SSE fits browser progress but needs proxy timeout care. JSON itineraries make evolution practical while pushing evidence relationships into application validation. Replay fixtures make CI reproducible but cannot prove current provider behavior.

At tenfold demand (a planning scenario, not a measured capacity claim), first measure queue time, database contention and provider quota. Then share minute admission across workers, add bounded work queues, profile retrieval indexes and caches, and separate ingestion from serving. Keep ownership and evidence validation at every boundary. Introduce schema/data migrations for changing JSON contracts, retention controls for conversations and more representative human-reviewed evaluations before scaling claims. A separate vector service is justified only by measured Postgres limits; paid capacity is outside this project's current constraints.

# AI Travel Agent

[![CI](https://github.com/AndreasPr/AI-Travel-Agent/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/AndreasPr/AI-Travel-Agent/actions/workflows/ci.yml)

A cited, budget-aware travel planner with conversational edits, saved itinerary versions, and streaming progress. It combines retrieved travel guidance with tool-backed quotes and deterministic validation. Unknown activity costs stay unknown; synthetic inventory never establishes booking availability. The project includes reproducible evaluation rather than a promise that every request succeeds.

**Demo video:** [pending: run make eval] — recording and a reviewed video link are still needed; evaluation does not record a video.

## Architecture

```mermaid
flowchart TD
    UI[Next.js chat, cards, citations and map] --> API[FastAPI authentication and chat endpoints]
    API --> SSE[SSE events and cancellation]
    SSE --> Agent[Intent, context, plan/act, repairs and validation]
    API --> Deep[Optional parallel day planning]
    Deep --> Agent
    Agent --> Router[Configured Gemini / Ollama / Replay routing]
    Agent --> Tools[Typed tool runtime and evidence ledger]
    Tools --> RAG[Vector / full-text / BM25 retrieval and reranking]
    Tools --> External[Weather, currency and geocoding APIs]
    Tools --> Inventory[Synthetic flights and hotels]
    Agent --> Store[Owner-scoped trips, messages and versions]
    RAG --> DB[(PostgreSQL + pgvector)]
    Inventory --> DB
    Store --> DB
    Tools --> DB
    API --> Obs[OpenTelemetry, Prometheus and Grafana]
```

The public lightweight demo uses full-text retrieval without local embedding or reranking models. See [design](docs/design.md) and [implementation architecture](docs/architecture.md).

## Quick start

Install Docker with Compose and Python for generating a local secret. From the repository root, the stack entry point is:

```bash
cp .env.example .env && make up
```

**Before executing it:** the example contains placeholders and an older frontend variable name. Copy it first, then set `JWT_SECRET` to a fresh random secret and `NEXT_PUBLIC_API_URL=http://localhost:8100` in the ignored `.env`, then run `make up`. Do not overwrite an existing configured `.env`.

```bash
# Run this instead of the combined command when configuring a fresh checkout:
cp .env.example .env
python -c 'import secrets; print(secrets.token_urlsafe())'
# Paste the generated value into JWT_SECRET in .env, then set NEXT_PUBLIC_API_URL.
make up
```

Open `http://localhost:3100`, register, and log in. `make up` builds services, migrates the database and seeds **synthetic** inventory. It does not ingest Wikivoyage or install a local language model. Follow the [corpus/provider setup](docs/deploy-free-demo.md) before expecting cited planning. That guide's hosted database instructions are separate from local Compose setup.

- **Gemini optional:** set `GEMINI_API_KEY` for the configured free-tier route; omit it when using a configured local provider.
- **Ollama optional:** run it yourself with a model listed in `config/models.yaml`. For a host service reached from Docker Desktop, configure `OLLAMA_BASE_URL=http://host.docker.internal:11434`. A live chat needs a working configured provider; neither is needed for offline replay tests.
- **Required local settings:** generated `JWT_SECRET`, database settings, `NEXT_PUBLIC_API_URL`, and matching `FRONTEND_ORIGINS`. Production requires HTTPS origins and secure cookies.
- **Operator contacts:** `WIKIVOYAGE_USER_AGENT` for ingestion and `NOMINATIM_USER_AGENT` for geocoding. Use actual contact details only in local/deployment environment settings.

Stop without deleting database volumes: `docker compose stop`; resume: `docker compose start`. **`make down` deletes volumes.**

## Features

- Streaming chat with progress, cancellation, retry, day cards, citation details, print and calendar export.
- Tool-backed prices; schema, budget, time, evidence and edit-locality checks before accepting an itinerary.
- Day patches, version history and undo; preference proposals require confirmation.
- Maps use verified itinerary coordinates only; unlocated items remain explicitly unmapped.
- Optional parallel day planning with per-day budgets, bounded retry and global validation.
- Local authentication, owner-scoped state, persistent quotas, offline evaluation and observability.

## Retrieval evidence

Source: [retrieval.json](eval/results/retrieval.json). Regenerate this block with `make rag-readme`; it reads saved results and does not rerun retrieval.

<!-- RETRIEVAL:START -->

Evaluated on 29 labeled queries (about 1.8 relevant chunks per query)

| mode | recall@1 | recall@3 | recall@5 | recall@10 | MRR (95% CI) | nDCG@10 (95% CI) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| vector | 0.53 | 0.70 | 0.73 | 0.86 | 0.88 [0.76, 0.97] | 0.78 [0.68, 0.87] |
| vector+rerank | 0.45 | 0.73 | 0.83 | 0.84 | 0.80 [0.67, 0.91] | 0.76 [0.64, 0.86] |
| fts | 0.06 | 0.14 | 0.28 | 0.34 | 0.21 [0.11, 0.34] | 0.22 [0.13, 0.32] |
| bm25 | 0.21 | 0.40 | 0.43 | 0.47 | 0.42 [0.28, 0.58] | 0.40 [0.26, 0.54] |
| hybrid | 0.25 | 0.43 | 0.65 | 0.86 | 0.53 [0.40, 0.68] | 0.59 [0.48, 0.70] |
| hybrid(bm25) | 0.32 | 0.53 | 0.61 | 0.79 | 0.64 [0.49, 0.78] | 0.61 [0.49, 0.73] |
| hybrid+rerank | 0.45 | 0.76 | 0.84 | 0.87 | 0.80 [0.68, 0.92] | 0.77 [0.66, 0.88] |
| hybrid+rerank+filters | 0.47 | 0.69 | 0.76 | 0.76 | 0.80 [0.66, 0.91] | 0.72 [0.60, 0.83] |

Mode definitions:
- vector: vector similarity search.
- vector+rerank: vector search followed by the configured cross-encoder.
- fts: Postgres full-text search ranked with ts_rank_cd (formerly labeled bm25).
- bm25: rank_bm25 BM25Okapi over chunk texts; hard filters apply after scoring.
- hybrid: vector + fts via reciprocal rank fusion (RRF).
- hybrid(bm25): vector + rank_bm25 via RRF.
- hybrid+rerank: hybrid followed by the configured cross-encoder.
- hybrid+rerank+filters: hybrid + cross-encoder with automatic filters and query expansion enabled; city/country are hard constraints, inferred season/topic are soft preferences.
- All other modes disable automatic filters and query expansion. Reranking uses at most 30 candidates; evaluation scores the top 10.

How to read this:
- Labels were assigned by one person from a pool built from the top results of all modes available when labeling. Newly added modes require candidate regeneration and review; existing labels are preserved.
- Differences under about 0.05 are within noise at this sample size; this is a rule of thumb, not a significance test.
- Confidence intervals use a fixed seed and 1000 bootstrap resamples of labeled queries. Missing measurements are marked not run.
- The bm25 row uses rank_bm25; historical Postgres full-text scores are shown under fts.
- BM25 snapshots are cached per process. Restart search processes after ingestion to rebuild the index.

<!-- RETRIEVAL:END -->

## Evaluation evidence

Source: [RESULTS.md](eval/results/RESULTS.md) and [results.json](eval/results/results.json). These are historical saved runs, not measurements of the current hosted deployment. Different sample sizes and case mixes limit model comparisons. Citation support and successful planning remain weaknesses. See [judge agreement](eval/results/judge_agreement.md).

<!-- EVAL:START -->
## Evaluation results

Missing measurements are "not run". Rates are check-weighted; spread is population standard deviation. No booking or paid-price claims.

| Model | n | Repeats | Check pass % | Citation support % | Judge mean | p50 / p95 ms | Tokens in / out mean | Cost |
|---|---:|---:|---|---|---|---|---|---|
| gemini-3.5-flash-lite | 2 | 1 | 43.75 | 0.0 | 3.3333333333333335 | 26434.008896001615 / 37741.4345399593 | 3893.5 / 762 | $0 (free tier) |
| llama3.2:3b | 2 | 1 | 75.0 | 0.0 | 4 | 51877.19793745782 / 74781.52348160511 | 17082 / 1489 | $0 (free tier) |
| qwen2.5:3b | 52 | 1 | 49.71098265895954 | 20.0 | 3.55 | 41877.64527101535 / 113225.51358139602 | 20797.615384615383 / 1438.3076923076924 | $0 (free tier) |


<!-- EVAL:END -->

`make eval` runs offline fixtures. Synthetic fixtures are scripted tests of the pipeline, not model behavior. To inject the existing report without replacing measurements:

```bash
python -c 'from eval.report import inject_readme; inject_readme()'
```

## Cost and capacity

**$0 on free tiers** is the operating constraint and the recorded report's cost convention, not a billing audit or an unlimited-service guarantee. Local hardware and electricity are not priced here. Tokens per trip are reported in the evaluation table; input includes repeated context and retries where usage was returned. Failed provider calls can consume quota without reporting usage.

**Shadow-cost estimate:** [pending: run make eval]. Runtime telemetry computes an explicitly labeled estimate from configured token prices; no saved per-trip estimate exists in the result files reviewed for this pass. It is not a charge. Export a measured telemetry result before publishing a value.

Hosted sustainable concurrency: [pending: run make eval]. Local ignored performance files describe synthetic scripted pipeline tests on their own hardware; they do not establish hosted capacity. See [performance methodology](perf/results/README.md).

## Security and privacy

Argon2 password hashes, hashed rotating refresh tokens, short-lived access tokens, ownership checks, quotas and API rate limiting protect the application. Retrieved text is untrusted data; sanitization, argument provenance, allowlists, URL restrictions and evidence validation constrain its use. Prompt logging is off by default.

Injection results: 26 synthetic cases passed; 0 failed ([saved offline report](eval/results/security.md)). This is bounded synthetic coverage, not proof of immunity. Free hosted inference sends prompt content to the selected provider; do not enter sensitive personal data. See the [threat model](docs/threat-model.md), [auth](docs/auth.md), [privacy decision](docs/adr/0007-free-tier-privacy.md) and [security exceptions](docs/ci-security-exceptions.md).

## Limitations

Flights and hotels are synthetic. Activity costs can be unknown, making `budget_met` unknown rather than true. Free-tier limits, cold starts and provider request failures can stop a turn. Small local models can produce invalid or poorly grounded plans. Wikivoyage coverage depends on the ingested corpus and can be incomplete or stale. The supported experience is English only. Missing coordinates prevent mapping; estimated travel times are not transit routing. There is no booking integration or verified live availability.

## What I deployed vs what I validated

**Deployed (operator-reported):** Vercel frontend, Render API and Neon PostgreSQL. Login, reload and logout were reported working. Hosted itinerary generation is **not verified complete**: the latest supplied deployment logs show provider request rejection. A healthy endpoint is not evidence of successful planning.

**Validated, not deployed:** AWS Terraform infrastructure and the Step Functions deep-plan definition. Terraform evidence is in [VALIDATION.md](infra/terraform/VALIDATION.md); the state-machine contract is checked in CI. No AWS deployment is claimed.

Current hosted end-to-end result: [pending: run make eval]. Complete the manual hosted checks in [M16](docs/MANUAL_STEPS.md) and save evidence before changing this status.

## Attribution and license

Application code: [MIT](LICENSE). Data retains its own license and attribution:

- [Wikivoyage contributors, CC BY-SA 4.0](https://en.wikivoyage.org/wiki/Wikivoyage:Copyleft): travel excerpts retain source links and attribution.
- [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright): map and geocoding attribution; ODbL data terms apply.
- [Open-Meteo](https://open-meteo.com/): weather data attribution; historical comparisons are labeled typical, not forecasts.
- [Frankfurter](https://frankfurter.dev/): reference currency rates, not payment or executable exchange quotes.

## Further documentation

[Design](docs/design.md) · [ADRs](docs/adr/0001-hybrid-retrieval.md) · [Runbook](docs/runbook.md) · [Free demo deployment](docs/deploy-free-demo.md) · [Tool contracts](docs/AGENT_TOOLS.md) · [LLM routing](docs/LLM_LAYER.md) · [SSE](docs/STREAMING.md) · [UI](docs/CHAT_UI.md) · [Evaluation](eval/README.md) · [Tests](docs/TEST_SUITE.md) · [CI](docs/ci.md) · [Observability](docs/observability.md)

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

Earlier prose gold snapshot, retained separately (not pooled with R2a):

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

R2a exploratory measurements by track and label source:

| Track | Label source | Mode | n | Errors | nDCG@10 [95% CI] | Difference vs vector [95% CI] | p50/p95 ms |
|---|---|---|---:|---:|---|---|---|
| places | silver | bm25 | 300 | 0 | 0.244 [0.213, 0.277] | -0.265 [-0.310, -0.217] (regression) | 23.7/27.0 |
| places | silver | fts | 300 | 0 | 0.000 [0.000, 0.000] | -0.508 [-0.543, -0.467] (regression) | 7.8/8.4 |
| places | silver | hybrid | 300 | 0 | 0.508 [0.468, 0.544] | 0.000 [0.000, 0.000] (inconclusive) | 27.6/30.6 |
| places | silver | hybrid+rerank | 300 | 0 | 0.308 [0.279, 0.338] | -0.200 [-0.235, -0.160] (regression) | 78.3/100.0 |
| places | silver | hybrid+rerank+MMR | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 76.0/92.7 |
| places | silver | hybrid+rerank+MMR+multi-query | 300 | 0 | 0.309 [0.278, 0.339] | -0.199 [-0.236, -0.158] (regression) | 789.2/1126.7 |
| places | silver | model:bge_base | 300 | 0 | 0.327 [0.297, 0.357] | -0.181 [-0.221, -0.139] (regression) | 95.4/115.9 |
| places | silver | model:bge_small | 300 | 0 | 0.348 [0.318, 0.377] | -0.160 [-0.198, -0.118] (regression) | 83.8/100.5 |
| places | silver | model:e5_small | 300 | 0 | 0.345 [0.315, 0.374] | -0.163 [-0.199, -0.122] (regression) | 83.6/101.7 |
| places | silver | model:minilm | 300 | 0 | 0.329 [0.299, 0.358] | -0.179 [-0.216, -0.140] (regression) | 81.4/100.7 |
| places | silver | sweep:candidate_pool_size:160 | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 85.5/99.6 |
| places | silver | sweep:candidate_pool_size:40 | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 74.8/88.6 |
| places | silver | sweep:fts_weight:0.5 | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 77.9/99.2 |
| places | silver | sweep:fts_weight:2.0 | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 79.8/95.9 |
| places | silver | sweep:mmr_lambda:0.5 | 300 | 0 | 0.294 [0.265, 0.323] | -0.214 [-0.250, -0.173] (regression) | 77.3/92.4 |
| places | silver | sweep:mmr_lambda:0.9 | 300 | 0 | 0.306 [0.277, 0.335] | -0.202 [-0.238, -0.163] (regression) | 76.8/90.8 |
| places | silver | sweep:rerank_depth:20 | 300 | 0 | 0.371 [0.340, 0.400] | -0.137 [-0.170, -0.101] (regression) | 61.9/78.1 |
| places | silver | sweep:rerank_depth:80 | 300 | 0 | 0.252 [0.223, 0.283] | -0.256 [-0.297, -0.212] (regression) | 107.6/131.2 |
| places | silver | sweep:rrf_k:30 | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 78.5/94.5 |
| places | silver | sweep:rrf_k:90 | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 77.5/92.7 |
| places | silver | sweep:vector_weight:0.5 | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 78.3/92.8 |
| places | silver | sweep:vector_weight:2.0 | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 79.2/93.7 |
| places | silver | text:v1:bge_instruction | 300 | 0 | 0.307 [0.279, 0.336] | -0.201 [-0.237, -0.161] (regression) | 82.0/117.6 |
| places | silver | text:v1:interest_template | 300 | 0 | 0.258 [0.230, 0.287] | -0.250 [-0.288, -0.208] (regression) | 76.8/97.0 |
| places | silver | text:v1:raw | 300 | 0 | 0.303 [0.274, 0.332] | -0.205 [-0.242, -0.164] (regression) | 77.4/91.8 |
| places | silver | text:v2_no_meta:bge_instruction | 300 | 0 | 0.327 [0.299, 0.357] | -0.181 [-0.217, -0.140] (regression) | 81.5/98.9 |
| places | silver | text:v2_no_meta:interest_template | 300 | 0 | 0.311 [0.282, 0.341] | -0.197 [-0.239, -0.154] (regression) | 81.9/102.5 |
| places | silver | text:v2_no_meta:raw | 300 | 0 | 0.348 [0.318, 0.377] | -0.160 [-0.198, -0.118] (regression) | 81.6/97.5 |
| places | silver | text:v3_tags:bge_instruction | 300 | 0 | 0.347 [0.317, 0.380] | -0.161 [-0.197, -0.120] (regression) | 79.2/97.2 |
| places | silver | text:v3_tags:interest_template | 300 | 0 | 0.337 [0.308, 0.368] | -0.171 [-0.212, -0.127] (regression) | 76.5/96.2 |
| places | silver | text:v3_tags:raw | 300 | 0 | 0.365 [0.335, 0.396] | -0.143 [-0.179, -0.101] (regression) | 82.9/98.7 |
| places | silver | vector | 300 | 0 | 0.508 [0.468, 0.544] | not run / baseline | 26.4/29.4 |
| prose | gold | bm25 | 29 | 0 | 0.403 [0.262, 0.553] | -0.377 [-0.531, -0.203] (regression) | 80.2/81.9 |
| prose | gold | bm25:contextual_header | 29 | 0 | 0.403 [0.262, 0.553] | -0.377 [-0.531, -0.203] (regression) | 77.6/81.5 |
| prose | gold | fts | 29 | 0 | 0.238 [0.144, 0.348] | -0.542 [-0.658, -0.414] (regression) | 27.7/31.4 |
| prose | gold | fts:contextual_header | 29 | 0 | 0.238 [0.144, 0.348] | -0.542 [-0.658, -0.414] (regression) | 24.5/29.6 |
| prose | gold | hybrid | 29 | 0 | 0.584 [0.475, 0.697] | -0.197 [-0.303, -0.081] (regression) | 58.4/104.0 |
| prose | gold | hybrid(bm25) | 29 | 0 | 0.614 [0.493, 0.744] | -0.166 [-0.283, -0.051] (regression) | 110.2/114.7 |
| prose | gold | hybrid(bm25):contextual_header | 29 | 0 | 0.610 [0.486, 0.742] | -0.170 [-0.296, -0.057] (regression) | 112.7/118.4 |
| prose | gold | hybrid+rerank | 29 | 0 | 0.775 [0.663, 0.873] | -0.006 [-0.133, 0.125] (inconclusive) | 177.7/191.9 |
| prose | gold | hybrid+rerank+filters | 29 | 0 | 0.736 [0.631, 0.841] | -0.044 [-0.171, 0.092] (inconclusive) | 282.0/1187.7 |
| prose | gold | hybrid+rerank+filters:contextual_header | 29 | 0 | 0.708 [0.596, 0.821] | -0.073 [-0.217, 0.068] (inconclusive) | 296.0/425.3 |
| prose | gold | hybrid+rerank:contextual_header | 29 | 0 | 0.765 [0.649, 0.868] | -0.015 [-0.144, 0.114] (inconclusive) | 177.8/196.1 |
| prose | gold | hybrid:contextual_header | 29 | 0 | 0.587 [0.478, 0.702] | -0.194 [-0.299, -0.085] (regression) | 58.6/67.3 |
| prose | gold | vector | 29 | 0 | 0.780 [0.676, 0.870] | not run / baseline | 36.7/1033.4 |
| prose | gold | vector+rerank | 29 | 0 | 0.756 [0.641, 0.860] | -0.024 [-0.158, 0.109] (inconclusive) | 177.4/258.7 |
| prose | gold | vector+rerank:contextual_header | 29 | 0 | 0.762 [0.653, 0.860] | -0.018 [-0.152, 0.114] (inconclusive) | 157.4/176.7 |
| prose | gold | vector:contextual_header | 29 | 0 | 0.692 [0.586, 0.790] | -0.088 [-0.156, -0.019] (regression) | 37.5/41.0 |

Exploratory comparisons; intervals are not corrected for multiple comparisons. Silver and gold are never averaged.
Places held-out gold: not run; pending M18 and R2b. No production default is selected from this report.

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

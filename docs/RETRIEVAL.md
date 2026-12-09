# Retrieval experiments (R1)

Defaults remain v1 text, BGE-small, raw queries, equal-weight RRF k=60,
80 candidates, 40 reranked candidates, MMR lambda 0.7 and metadata penalties 0.1.
No R2 quality gain is claimed. Change one option at a time and retain the settings,
corpus revision, returned place IDs, relevance labels and measurements with R2.

## Places variants

All settings below are under `search` in `config/places.yaml`.

| Option | Values | Hypothesis and cost |
|---|---|---|
| embedding_variant | v1, v2_no_meta, v3_tags | v2 removes hours/price noise; v3 adds category and interest vocabulary. Extra stored vectors and one offline embedding pass; no hosted quota. |
| embedding_model | bge_small, bge_base, e5_small, minilm | Compare quality, dimension, disk footprint and measured throughput. Each model has an independent table; no library upgrade. |
| query_variant | raw, bge_instruction, interest_template | Instruction or interest-specific natural language may align queries with training; negligible formatting cost, no guaranteed gain. |
| multi_query.enabled | false by default | At most three local Ollama paraphrases plus the original query; additional SQL/vector work and a local model call on cache miss. No Gemini route. |
| rrf_k | 60 default | Controls rank smoothing. |
| fts_weight / vector_weight | 1.0 / 1.0 default | Adjust lexical versus semantic rank contributions. |
| candidate_pool_size | 40, 80, 160 experiments | More candidates increase SQL, fusion and MMR work. |
| rerank_depth | 20, 40, 80 | Larger cross-encoder batches cost local inference time. |
| mmr_lambda | 0.5, 0.7, 0.9 experiments | Lower values favor diversity; higher values favor relevance. |
| same_neighborhood_penalty / same_category_penalty | 0.1 defaults | Soft metadata diversity penalties; null neighborhoods remain neutral. |
| query_cache / rerank_cache | false defaults | Bounded process-local LRU caches (`cache_size=256`). Warm calls trade RAM for less inference. |

The exact optional BGE query instruction is
`Represent this sentence for searching relevant passages: ` (including its trailing
space), from the [BGE-small model card](https://huggingface.co/BAAI/bge-small-en-v1.5).
It is not added to passages. E5's per-model `query: ` and `passage: ` prefixes are
configured in `models.yaml`, as required by the
[E5-small model card](https://huggingface.co/intfloat/e5-small-v2).
Interest templates cover the configured interest tags and interpolate city and
neighborhood. Prefixes affect model input, not source text displayed to users.

## Storage and comparison commands

Apply migration `20261206_retrieval_variants` before using comparison vectors:

```bash
python -m alembic -c backend/alembic.ini upgrade head
make places-reembed VARIANT=v2_no_meta
make places-reembed VARIANT=v3_tags
make places-reembed VARIANT=v2_no_meta EMBEDDING_MODEL=bge_base
make places-reembed VARIANT=v2_no_meta EMBEDDING_MODEL=e5_small
make places-reembed VARIANT=v2_no_meta EMBEDDING_MODEL=minilm
```

Tables `places_embeddings_bge_small`, `_bge_base`, `_e5_small`, `_minilm` have
nullable `embedding_v1`, `embedding_v2`, `embedding_v3` columns. BGE-base uses
vector(768), the others vector(384). The current `places.embedding` is neither
altered nor overwritten; BGE-small/v1 re-embedding is explicitly rejected.
An enabled comparison with empty vectors cannot establish a quality comparison:
populate that model/variant before running R2. Re-embed alternatives after places
change; ordinary ingestion continues to update only the original v1 embedding.

The command loads cached models only. Its JSONL report records model name,
revision, dimension, downloaded snapshot file bytes, rows, rows/sec and elapsed
encoding seconds normalized to 1000 rows. Encoding and model-loading times are
recorded separately; overall rows/sec also includes upserts. These are local wall
times, not GPU-only timings. Use `--all` to measure every candidate; failed models
remain explicit `not run` rows with a reason and cause a nonzero exit status.
Disk size describes the local snapshot, not parameter count or peak RAM.
Weights stay in the normal Hugging Face cache, outside git and CI.

Multi-query cache files live under `.cache/places-queries` and are keyed by a hash
of query, configured local model and expansion version. Bump the version when the
expansion prompt changes. This cache contains query-derived text: do not commit
it; remove it when retiring sensitive local searches. Repeated expansion uses no
model call, but still performs retrieval. Query/rerank caches are bounded LRUs;
rerank keys include query, ordered candidate IDs, content hashes and model name.

## Prose corpus options

`config/models.yaml: retrieval.prose` defaults both options to false:

- `contextual_header`: embeds `City > Section` before child text; stored/displayed
  text and child IDs remain unchanged. The separate nullable
  `document_chunks.embedding_context` column stores this variant; the existing
  vector column is never overwritten. Recover section headings from stored
  document text when unambiguous, otherwise use the existing topic label and
  report the fallback count. No re-chunking or live fetch is needed.
- `parent_window`: search results add `parent_text` bounded by `parent_neighbors`
  (0–3 adjacent chunks per side) and `parent_max_chars` (at most 10000). The child
  `text`, `chunk_id` and `citation_chunk_id` remain the citation evidence. Parent
  context is not evidence for an unsupported child claim. The existing compact
  destination tool excerpt remains the child text; R2 can evaluate parent context
  from the prose search result. Extra parent lookups and text consume time/context.

Before any prose database change, back up both tables to a local file outside git
with `pg_dump --format=custom --table=public.documents --table=public.document_chunks`.
This task's verified backup is recorded in the local verification report, not git.
Apply the additive `20261206_prose_context` migration, then run:

```bash
make rag-reembed-context
```

The command reads existing document/chunk rows and writes only the nullable
contextual vector column. Enable `retrieval.prose.contextual_header` only for a
measured comparison; the committed default stays false. Parent windows are
restricted to the same document and recovered section/topic label, retaining
child evidence. Do not run `make reset-rag` or live Wikivoyage ingestion for this
variant. The original corpus is preserved. Any future variant needing new source
text or re-chunking requires a separate operator decision (M17).

## Latency profile

```bash
python -m backend.places.profile --city Lisbon --calls 20 --docs
```

This runs 20 cold and 20 warm calls to the read-only places search implementation,
without a planning model. Cold clears Python model/LRU caches before every call;
it does not flush OS disk caches. Warm follows the last cold call. Both phases use
the same museum/food query. Zero in a disabled stage means it did not execute,
not a claim of free inference. Inspect `retrieval_modes` to detect FTS fallback.
The raw samples, configuration and machine description are saved in
`eval/results/places-latency.json`. Model downloads are never part of this script.
These numbers describe this environment only; no SLO or R2 quality gain is claimed.

<!-- PLACES:PROFILE:START -->
| Phase | Stage | n | p50 ms | p95 ms |
|---|---|---:|---:|---:|
| cold | query_embedding | 20 | 147.627 | 574.590 |
| cold | vector_sql | 20 | 9.231 | 12.231 |
| cold | fts_sql | 20 | 10.122 | 18.275 |
| cold | rrf | 20 | 0.057 | 0.067 |
| cold | cross_encoder | 20 | 119.667 | 164.378 |
| cold | mmr | 20 | 649.664 | 761.738 |
| warm | query_embedding | 20 | 9.383 | 10.316 |
| warm | vector_sql | 20 | 9.051 | 13.031 |
| warm | fts_sql | 20 | 9.562 | 12.014 |
| warm | rrf | 20 | 0.058 | 0.064 |
| warm | cross_encoder | 20 | 54.159 | 60.781 |
| warm | mmr | 20 | 636.624 | 714.376 |
<!-- PLACES:PROFILE:END -->

## Offline verification

```bash
python -m pytest -q tests/unit/test_retrieval_upgrades.py
make lint
make typecheck
pytest -q
```

Tests use synthetic rows and model doubles, not measured model quality. They check
separate storage, metadata-free text, configured prefixes, bounded cached local
expansion, unchanged default SQL/order, MMR diversity, bounded parent context,
embedding-only headers and complete stage reports. No model is downloaded in CI.

## Recorded embedding pass

Measured on the existing 260-place corpus; see `eval/results/embedding-comparison.jsonl`
for exact revisions, byte sizes, load times and unrounded measurements. Model-load
time is excluded from encoding time; it can include first-use Python imports.
These timings do not establish retrieval quality or justify changing defaults.

| Model | Variant | Dimensions | Snapshot bytes | Encoding seconds / 1000 rows |
|---|---|---:|---:|---:|
| BAAI/bge-small-en-v1.5 | v2_no_meta | 384 | 134505940 | 3.194 |
| BAAI/bge-base-en-v1.5 | v2_no_meta | 768 | 438994950 | 5.683 |
| intfloat/e5-small-v2 | v2_no_meta | 384 | 134478697 | 2.292 |
| sentence-transformers/all-MiniLM-L6-v2 | v2_no_meta | 384 | 91578572 | 2.495 |
| BAAI/bge-small-en-v1.5 | v3_tags | 384 | 134505940 | 2.916 |

## Stored prose verification

`eval/results/prose-context.json` records 2,335 contextual vectors: 2,321 headers
recovered from stored sections and 14 using the stored-topic fallback. The rebuild
took 31.887 seconds in this environment. Before/after checksums confirmed the
original documents, chunk IDs, text and embeddings were unchanged. A local
`pg_dump` backup was taken before migration; no reset, re-chunking or live fetch
was performed. These are rebuild measurements, not retrieval-quality scores.

## R2a prerequisite: vectorized MMR

Recorded in `eval/results/places-latency-vectorized.json`; original R1 measurements above remain unchanged. This is a separate local run, not a controlled quality comparison.

| Phase | Stage | n | p50 ms | p95 ms |
|---|---|---:|---:|---:|
| cold | query_embedding | 20 | 128.944 | 1936.639 |
| cold | vector_sql | 20 | 8.287 | 10.298 |
| cold | fts_sql | 20 | 9.675 | 15.868 |
| cold | rrf | 20 | 0.056 | 0.071 |
| cold | cross_encoder | 20 | 101.829 | 209.743 |
| cold | mmr | 20 | 0.654 | 0.836 |
| warm | query_embedding | 20 | 8.075 | 9.964 |
| warm | vector_sql | 20 | 8.567 | 12.630 |
| warm | fts_sql | 20 | 7.315 | 13.115 |
| warm | rrf | 20 | 0.056 | 0.068 |
| warm | cross_encoder | 20 | 51.190 | 68.399 |
| warm | mmr | 20 | 0.706 | 1.974 |

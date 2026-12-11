# Retrieval evaluation validity

No production default or weight is selected from silver. The old R2a query set,
run files and tables remain intact. New queries and measurements use
`*-validity*` paths. Silver is generated from category/tag/neighborhood metadata:
its scores are not human satisfaction measurements.

## Read-only diagnosis before changes

The original file contains 548 queries; R2a measured the first 300. The diagnosis
uses those same 300, not a different random sample. See
`eval/results/retrieval-validity-diagnosis.json` for exact generated tsqueries,
all cross-encoder input texts for five queries, corresponding embedding texts,
pre/post-rerank top-five IDs and the rule-relevant IDs.

The evaluation previously sent full natural-language sentences to PostgreSQL's
`simple` websearch parser. It ANDed every word, including prompt boilerplate.
The planner instead ORed interest tags and configured keyword synonyms. Neither
uses a stemming language dictionary. This is a measurement-path discrepancy,
not evidence that full-text search is useless.

The shared builder now accepts both production tag expansion and natural-language
input. `search.fts_query_mode: and` preserves the prior behavior, including the
planner's existing OR expansion. Opt-in `or_terms` lowercases natural language,
removes the fixed general stopword set and ORs remaining tokens. Both use
`ts_rank_cd`. This deliberately does not add silver-derived synonyms or weights.

The reranker previously saw sanitized name plus description (capped at 300
characters). There is no explicit neighborhood/category header, though those
words may occur incidentally in descriptions. V1 embeddings additionally contain
city/neighborhood/category, optional alternate name, hours and price text. The
single `hybrid+rerank(header_text)` mode prepends the requested
`City > Neighborhood > category: name. description` header. It retains existing
sanitization and length bounds, does not add hours or price, and changes no
stored embedding or production reranker. It is **exploratory and silver-biased**:
the silver relevance rule itself uses the added metadata.

## Silver validity rules

`config/retrieval_eval.yaml` is an evaluation-only category/tag compatibility
table. The generator rejects empty slots, double spaces, repeated words (including
activity/activities), incompatible category/tag combinations and exact-name
leaks against all eligible place names. It deduplicates query strings. Labels
include every place matching city, category, the specified tags and the named
neighborhood. Thus every group with two or more rule matches includes them all;
singleton groups remain explicitly counted rather than acquiring invented labels.
Counts, seed and shortfall status are in `silver-places-validity.report.json`.

## Reproduce

Use the existing configured database and already cached local embedding/rerank
models. These commands do not ingest, migrate, re-embed or call Gemini. No new
model download is required. Read-only source diagnostics must run before changing
the original R2a data if reproducing the original investigation.

```bash
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 python -m eval.retrieval.diagnose_validity
python -m eval.retrieval.silver
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 python -m eval.retrieval.run_v2 --validity --limit 300
python -m eval.retrieval.report_v2 --input eval/results/retrieval-validity-runs.jsonl --output eval/results/retrieval-validity.json --prose eval/results/prose-v2-runs.jsonl
python -m eval.retrieval.label_queue --prose
```

The validity suite includes text/query variants on BGE-small only, model variants
on v2_no_meta only, and their rerank-on rows. Rerank-off comparisons run vector
and hybrid with or_terms, without MMR. Existing rerank-on text/model rows retain
MMR and AND construction; compare the whole stated configuration, not just its
name. No one-at-a-time weight sweep is rerun or selected here. Original R2a
numbers and new numbers use different query/label sets and are not paired gains.

Mode health is computed before reranking/MMR: `empty_fts_rate` is the fraction
of lexical lists empty; hybrid differs rate compares the fused top ten order
with that query's vector top ten. Non-applicable or previously unmeasured values
are not represented as zero. The JSON includes denominators. Main tables show
neighborhood/category diversity and mean pairwise cosine similarity. Similarity
is not comparable across different embedding spaces without qualification.

## Human review and downstream interpretation

See [GOLD_LABELING.md](GOLD_LABELING.md). The prose queue is limited to unlabeled
pairs at rank five or better for already positively labeled queries. Prose header
and parent-window results remain **provisional until that queue is labeled**.
Existing prose gold results are shown separately, never averaged with places
silver. No human relevance cell or M18 approval is filled by these scripts.

The downstream adapter's `hybrid+rerank` and `hybrid+rerank+MMR` are different:
only the latter calls MMR. An offline behavior test verifies that toggle. Existing
downstream measurements were not rerun in this validity task.
**n = 10, one seed, no causal claim**. Similar-looking results do not prove the
configurations are equivalent. Generated silver queries and labels cannot justify
a production default; a reviewed gold dev/test workflow is still required.

## Source attribution

Diagnostic place excerpts are from [Wikivoyage](https://en.wikivoyage.org/),
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Their source URLs
and revision IDs are recorded alongside the input texts. Sanitized reranker text
is reproduced exactly as sent; embedding text is reproduced from the ingestion
builder. These are diagnostic excerpts, not new human relevance judgments.

## Measured results from this run

See [the main table](../eval/results/retrieval-validity.md),
[JSON with denominators and intervals](../eval/results/retrieval-validity.json),
and [per-slice tables](../eval/results/retrieval-validity-slices.md).
The matched new run contains 48 configurations, 300 queries each, 14,400
measurements and zero retrieval errors. No weights were selected.

On the original first 300 silver queries, evaluation empty_fts_rate was 1.000
and the planner construction's rate was 0.030. On the new matched 300-query
set, legacy AND remains empty on all queries; or_terms is empty on none.
Hybrid-OR's fused top ten differs from vector on every measured query.
The new set's vector nDCG@10 is 0.521, FTS-OR 0.452, hybrid-OR 0.571,
legacy hybrid+rerank 0.277, and header-text rerank 0.652. These numbers are
silver diagnostics, not a default recommendation or a causal experiment.
Header-text performance is especially vulnerable to the metadata-derived label
bias; deeper relevance evaluation awaits M18.

The generator kept 636 queries. It rejected 84 repeated-word candidates, 552
incompatible candidates and 992 duplicate strings; empty-slot, double-space,
exact-name and no-relevance rejection counters were zero. The final exact-name
leak count was zero. There are 279 retained queries with singleton rule match sets: those have no second rule-relevant listing. The first 300 are used for
all new comparisons, under the same fixed shuffle seed.

The prose queue has 499 blank relevance cells. Existing prose, gold (n=29)
measurements are reproduced separately in the report, not rerun or relabeled.
Prose header and parent-window conclusions remain provisional.

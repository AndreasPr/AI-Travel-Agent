# M18: places gold relevance labeling

Only the reviewer can approve M18. The committed review status remains pending.
Do not select defaults or tune weights using silver results.

1. Delete the three `EXAMPLE DELETE:` rows in
   `eval/retrieval/gold-places-queries.csv`. Write your own queries. The columns
   are `query,type`; types are `vague_intent`, `exact_name`, `misspelling`,
   `neighborhood`, `price`, `hours`, and `mood`.
2. With the existing local places database and cached models available, run:

   ```bash
   HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 python -m eval.retrieval.label_queue
   ```

   For each query this pools the top ten from vector, hybrid with `or_terms`,
   hybrid with `or_terms` and reranking, and BM25. Place IDs are deduplicated
   and shuffled within each query with a fixed seed. Mode names, scores and ranks
   are hidden. The command refuses example rows and refuses to overwrite labels.
   No model downloads or provider calls are needed.
3. Open `eval/retrieval/gold-places-label-queue.csv`. Read each query and listing.
   Fill only `relevant`: `1`, `0`, or `unsure`.

   **Relevant means: a traveler who typed this query would be glad to see this
   place in the results.** Consider explicit location, price, opening-hours and
   intent constraints. Use `unsure` when the available evidence cannot establish
   them; missing price/hours does not establish affordability or availability.
4. Resolve uncertainties and review coverage before creating the gold dev/test
   split. Keep query paraphrases together to prevent leakage. The queue is a
   candidate pool, not a complete relevance census: unpooled places are unjudged.
   Do not treat blanks or `unsure` as negative labels. No script here converts
   them into labels or approves M18. The existing gold gate still requires your
   explicit `approved M18` review and disjoint, nonempty splits.

## Prose queue

```bash
python -m eval.retrieval.label_queue --prose
```

`eval/retrieval/prose-label-queue.csv` contains only unjudged pairs with best rank
at most five, for queries already having a positive judgment. Rows are grouped
by query and relevance stays blank. Use the existing chunk ID to inspect its
text in the corpus before labeling. Existing judgments are preserved. Prose
contextual-header and parent-window results are provisional until this queue
is labeled; the existing prose gold track is separate from places silver.

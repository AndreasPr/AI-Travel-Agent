# Operations runbook

Use request/trace IDs to correlate logs, SSE terminal events and dashboards. Never paste keys, raw prompts or connection strings into incident reports. A successful `/healthz` probe only shows that the process responds; inspect `/readyz` and an authenticated turn for dependencies. Commands below assume local Compose; on a hosted service use its logs and environment controls.

## Model quota exhausted

Distinguish `quota_exhausted`, `rate_limited`, provider HTTP server errors and request rejection. Check configured limits and the provider/model daily usage in Postgres without resetting counters. Daily accounting uses the configured Pacific calendar boundary in the quota implementation. Minute admission is process-local. Wait for the relevant window, reduce demand, or use an already configured free local fallback. Public demo routing does not reach a laptop's Ollama. Do not raise configured limits beyond actual entitlements. HTTP request rejection will not recover by waiting; inspect safe rejection categories and schema diagnostics.

## Slow retrieval

Check retrieval spans for vector/full-text/BM25, fusion and rerank duration. Verify corpus ingestion, model cache availability and database readiness. Restart serving processes after corpus updates when using the cached BM25 snapshot. Compare saved retrieval results before changing ranking; do not silently overwrite baselines. The lightweight demo intentionally avoids local ML loading. Run `make rag-eval` only against the intended database/corpus and preserve the old results for comparison.

## Database down

```bash
docker compose ps
docker compose logs --tail=100 db api
```

Check the configured URL, TLS requirements, DNS and connection limits without printing credentials. Confirm migrations with `alembic -c backend/alembic.ini current` in the correctly configured environment. Restore connectivity before restarting traffic. Use `docker compose stop` for maintenance; never use `make down` as a recovery command because it deletes volumes. Restore from a verified backup when necessary; test restoration separately before claiming recovery readiness.

## High tool error rate

Use the tool-name/error-type metrics and trace spans. Distinguish argument validation failures from timeouts, external API errors and `no_data`. A blank error panel can mean no error series exists; compare total tool calls before concluding anything. Check external service reachability, contact User-Agent settings and cache behavior. Do not retry a failing dependency without bounds or remove provenance validation to accept a plan. Reproduce with offline fixtures where possible; live calls remain an explicit operator action.

## Bad deploy rollback

Record the failing revision, error category and affected route. Stop further promotion. Select the last known-good deployment revision in the hosting dashboard, or rebuild that reviewed revision locally; retain environment values securely. Roll back web and API together if their contracts changed. Do not reverse database migrations blindly: inspect compatibility and take a backup before any destructive database action. Prefer a forward-compatible fix if the old application cannot read the current schema.

After rollback verify health, readiness, login/refresh, an authenticated planning turn, version access and streaming cancellation. Check provider usage and quota accounting. Save actual results; rollback recovery time is [pending: run make eval], requiring a separate timed rollback drill, not just evaluation.

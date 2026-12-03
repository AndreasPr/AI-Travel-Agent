# Row-grounded trip planning

New trips with an approved places city and explicit ISO start/end dates use
`backend/agent/pipeline.py`. `agent.legacy_planning: true` in `config/models.yaml`
selects the previous excerpt/extraction path for A/B comparisons. Unsupported
cities, requests without dates, questions and edits retain the existing loop.

The pipeline derives interest groups from the configured tags and confirmed
preferences. It retrieves `search_places` evidence separately per group, merges
unique place IDs/names, and keeps at most 40 candidates. Sparse results produce
an explicit count instead of repeated visits. The normal runtime supplies tool
start/end events and stores the evidence. Stages have observability spans:
`agent.pipeline.candidates`, `.selected`, `.scheduled`, `.verified`.

One structured selection call receives bounded aliases, compact untrusted data
and explicitly synthetic examples. Unknown aliases, duplicate selections,
missing interest coverage and invalid meal categories receive at most two
repairs. Retrieval-order round-robin selection is the deterministic fallback.
The trace and response diff expose `selection_source` and `anchor`.

Scheduling is pure Python: balanced geographic groups, nearest-neighbour order,
meal windows, conservative travel estimates and assumed visit durations. The
arrival/departure days have fewer activity stops. Extra model choices are
alternatives, not permission to increase pace. Hours are reparsed with ingestion's
`hours()` function; unknown weekdays or unparsed text never establish opening.
Known closed windows are moved or swapped; unresolved conflicts remain visible.

Each day records `anchor='centroid'`. Its cluster centroid is diagnostic; the
first route stop is chosen nearest the overall center among feasible stops.
**Hotel-anchored routing is out of scope.** Hotel inventory and `HotelQuote`
remain unchanged. Synthetic hotels have no invented location or map marker;
the selected full-stay quote appears once as a short check-in. D4 can decide
whether synthetic hotels receive explicitly labeled coordinates later.

Activities copy the exact stored name and place ID, retain the originating
search result ID, and leave cost null. Coordinates are accepted only when they
match the cited row within the validator tolerance. This is estimated travel,
not routed directions. Unknown activity costs mean the full budget is unknown.
No activity price is inferred from source text or a model.

Verification checks identity, duplicates, hours, travel cap, overlap, budget and
evidence. `agent.daily_travel_minutes` controls the daily travel cap. At most two
selection/scheduling repairs follow verification failure; the best remaining
candidate exposes its issues and explicitly says it is not validated.

## Offline verification

```bash
python -m pytest tests/unit/test_plan_pipeline.py tests/unit/test_itinerary_quality.py -q
make lint
make typecheck
pytest -q
```

The fixtures are synthetic scripted tests of the pipeline, not measured model
behavior. The Alfama wikitext fixture is unchanged and retains its existing
provenance. Contract snapshots intentionally add itinerary metadata and optional
validator interests; the D2 `search_places` schema is unchanged.

The additive schemas change request hashes in legacy synthetic replay tests.
Re-keyed copies preserve the response payloads and synthetic provenance. These
fixture changes belong in a separate commit. No real recordings were invented
or replaced. Fresh live recordings require the existing explicit recording flow.

## Manual verification (M17 prerequisites)

Use your own configured database, already-ingested places and provider. No new
model download or live ingestion is required by the offline tests.

```bash
python -m backend.agent.cli 'Plan five days in Lisbon from 2027-04-10 through 2027-04-14 under 1500 USD with museums and food. Use synthetic hotel quotes and leave unknown activity costs unpriced.'
```

Inspect `tool_trace` for distinct `search_places` calls, the selection source and
centroid anchors. Inspect place IDs, evidence IDs, unique activity names, day
counts and unknown activity costs. Hotel coordinates must remain absent. Repeat
with `legacy_planning: true` only for deliberate A/B testing, then restore false.
Live model quality and corpus sufficiency must be measured separately.

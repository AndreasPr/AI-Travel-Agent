# Row-grounded trip planning

New trips with an approved places city and explicit ISO start/end dates use
`backend/agent/pipeline.py`. `agent.legacy_planning: true` in `config/models.yaml`
selects the previous excerpt/extraction path for A/B comparisons. Unsupported
cities, requests without dates, questions and edits retain the existing loop.

The pipeline derives interest groups from the configured tags and confirmed
preferences. It retrieves independent `search_places` evidence concurrently per group, merges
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

After activity selection, hotel choice minimizes median distance to selected
located stops among quotes within the configured hotel budget share. Price then
ID break ties. Days record `anchor='hotel'` when the chosen synthetic hotel has
coordinates, otherwise `anchor='centroid'`. The hotel quote appears once as a
non-overlapping assumed bag drop, never a confirmed check-in time. Synthetic
coordinates are sampled from D1 neighborhood centers, not real addresses.

Activities copy the exact stored name and place ID, retain the originating
search result ID, and price only numeric listed bounds with conversion evidence. Unpriced costs stay null. Coordinates are accepted only when they
match the cited row within the validator tolerance. This is estimated travel,
not routed directions. Unknown activity costs mean the full budget is unknown.
No activity price is invented by a model or inferred from a price tier. Listed prices originate in the parsed place row; see [budget status](HOTELS_AND_BUDGET.md).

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

## Plan-quality constraints

Geographic clustering uses non-eat stops only. Lunch is allocated to every day
before optional dinners, from unused restaurants near the preliminary midday
position. Dinner uses the last sight as its reference on evening days, except
departure. Within 1.5 km, selected restaurants are preferred, then proximity and
retrieval rank. When none is nearby, the nearest available restaurant is marked
`meal_far`; unknown locations retain `approximate_location`. Opening hours and
remaining time still determine whether a meal can actually be scheduled.

`day_without_meal` is an error. Requested interests must occur every day on trips
up to five days; longer trips require coverage on at least half the days. A first
verification repair changes the scheduling seed without another selection call;
the next repair reselects. Unresolved constraints remain errors, never warnings.

Selected non-eat aliases within 150 metres collapse when accent-normalized names
share a token of at least five letters or contain one another. A shared available
Wikidata ID also establishes a complex. D2 does not expose Wikidata IDs, so the
normal tool path uses names and distance. Higher retrieval score wins; trace
`dropped_aliases` records both aliases. Restaurants are exempt. Generic shared
name tokens can still cause false positives; review the trace.

Unknown-hours category and meal windows live in `config/places.yaml`. Missing
weekdays use the same defaults. Non-meal visits cannot end after 18:30 while
dinner remains pending. These defaults are scheduling assumptions, not confirmed
opening hours.

Trace and diff `duration_ms` contain cumulative elapsed milliseconds for
`candidates`, `selection`, `scheduling`, and `verification`, including repairs.
Concurrent retrieval duration is wall-clock elapsed time, not the sum of calls.
The cross-encoder is lazily cached per instance; the places service shares its
instance under its existing model lock. Lightweight hosted mode remains FTS-only
and does not load a cross-encoder. A slow live call cannot be attributed to loading
from tool duration alone; compare traces and profile the deployment separately.

Run the synthetic regressions with:

```bash
python -m pytest -q tests/unit/test_plan_quality.py tests/unit/test_plan_pipeline.py
```

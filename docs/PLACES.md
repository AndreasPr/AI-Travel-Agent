# Structured places (D1)

This ingestion pipeline is separate from the agent's current retrieval and itinerary
acceptance. It does not fix the D3 repeated-place regression or expose a new live tool.
Start with Lisbon; `config/places.yaml` rejects other cities until the operator reviews
Lisbon and explicitly adds a city already present in `config/cities.yaml`.

## Run and review (M17)

Use the project virtual environment and the intended local database. Install the
pinned `mwparserfromhell==0.7.2` from requirements.txt. Set genuine operator-contact
values for `WIKIVOYAGE_USER_AGENT` and `NOMINATIM_USER_AGENT` in the environment.
No credentials or contact values belong in Git.

```bash
source venv/bin/activate
alembic -c backend/alembic.ini upgrade head
make places-ingest CITY=Lisbon
make places-stats
pytest -q -m integration tests/integration/test_places_storage.py
```

The ingestion command performs public network calls, writes to the selected database,
and uses the existing local embedding model (which may need its cache installed).
It is not a unit test. Inspect the database URL locally before running it. The
integration test uses a temporary schema on that database and removes it afterward.

Review names, categories, coordinates, district corrections, hours, prices and source
links before approving another city. Statistics describe the last completed cached
run per city, not a live recount of all database rows. Reports live in ignored
`data/raw/places/reports/`; they include pages fetched/loaded from cache, listings parsed,
places kept, rejection reasons, category counts, coordinate-quality shares and the
shares of parsed prices, fully parsed hours, empty descriptions, corrected districts
and dead links. Empty denominators are null, not a claimed measurement.

## Fetching and provenance

`backend/places/client.py` reuses the raw-cache root and interval constant from the
Wikivoyage ingestion module. It lists city subpages with MediaWiki allpages namespace
zero, follows continuation, and loads main-slot revision wikitext for the city and
subpages. Redirects and missing pages are skipped. Raw revision JSON is retained under
an encoded title/revision path. Query-response caches avoid repeated downloads;
this initial command reuses cached revisions, so it is not an automatic freshness service.

Requests are serialized across ingestion processes sharing the cache with a file lock,
spaced by at least one second, including retries. HTTP 429, server errors and MediaWiki
maxlag responses back off with a bounded retry budget and Retry-After support. Cached
responses do not dispatch a request. Nominatim responses, including misses, are retained
without expiry. Do not run independent bulk geocoders in parallel against the same service.

The city bounding box is taken from a cached Nominatim city/municipality result for the
selected city/country; missing bounds stop ingestion. Review this administrative box:
metro-area attractions can fall outside it. Nominatim is otherwise used only for the
currently selected city's unresolved listings under the fallback rules below.

## Parsing rules

- Accept see, do, eat, drink, buy, sleep and listing templates, including one-line and
  either bullet-spacing form. Ignore go and other templates. Drop nameless listings.
- Preserve name, alt, address, coordinates, hours, price, URL, phone, Wikidata, lastedit
  and content. Wikilinks become text; italics and embedded display templates are stripped.
  Parse EUR price templates before stripping. Directly following Dead link clears URL
  and adds `dead_link`.
- Missing fields remain null. An explicit empty content field remains empty and receives
  `no_description`. The page suffix supplies neighborhood_listed. Budget/Mid-range/Splurge
  subsection headings supply price_tier for eat and sleep. Specific templates retain their category.
- Generic listing templates use a recognized type (see, do, eat, drink, buy, sleep).
  Without a type, use the nearest enclosing heading matching one of these categories,
  including an ancestor above a subsection. An explicit unrecognized type, or no matching
  heading, becomes `other` with `practical_info`. Cope listings such as embassies or
  transport desks are not automatically attractions. D2 search_places must exclude
  `other` by default; that future search behavior is not implemented by this parser change.
- The page's own geo center (mapframe only when no geo exists) is retained separately as district_center. It is
  never substituted for a place coordinate and must not be mapped as a place marker.

## Coordinates

Prefer valid listed coordinates, then an Earth P625 coordinate from Wikidata (batched
in groups of up to 50 IDs). Places without listed coordinates or Wikidata IDs may use
Nominatim. A Wikidata-linked place may also use it after a successful read supplies no
usable P625, including a rejected out-of-box coordinate. Failed/deferred reads never
unlock this fallback. First query name/address/city; if the response is empty, retry
once with name/city (skip an identical query). Nonempty out-of-box results are rejected,
not retried with a broader query. Both queries use the existing miss cache, serial
one-second request interval and bounding-box check. Keep quality listed/wikidata/geocoded/none and
source wikivoyage/wikidata/nominatim/null. Reject zero-zero, nonfinite and outside-box
coordinates; flag out_of_area and leave unresolved coordinates null.

If a valid place is farther than 1.5 km from its page center and nearer another fetched
district center, change neighborhood_effective and flag neighborhood_corrected, retaining
neighborhood_listed. On the main city page only, if neighborhood_listed is absent,
infer neighborhood_effective from the nearest district center within 2 km and add
`neighborhood_inferred`; otherwise leave it null. Never overwrite neighborhood_listed.
This is approximate geography, not an authoritative district boundary.

## Price and hours contracts

Prices retain raw text. Free gives zero with no invented currency. EUR, GBP, USD, CHF, CZK, HUF, PLN, DKK, SEK and NOK templates or explicit
codes identify currency. Unambiguous symbols such as €, £, US$, Kč, Ft and zł are
recognized; bare $, kr and Fr remain ambiguous with null currency. Single values and ranges become decimal amounts. The first quoted price
is retained for multi-price text with multiple_prices flagged. Tier words yield tier_only;
unrecognized text remains unknown. Parenthesized year notes supply price_as_of_year;
stale_price applies when older than the configured threshold (default three years).

Hours return absent, unparsed, partial or parsed with weekly intervals and seasonal month
ranges. Day ranges, day lists, daily, multiple intervals, closed-day clauses and overnight
intervals are recognized. Qualifiers and residual prose produce partial with hours_note.
Unparsed/absent schedules never imply open; the helper also refuses to infer open from
partial or seasonal schedules without additional interpretation. No live opening claim
or holiday awareness is provided. Raw hours remain available for review.

## Tags, storage and embeddings

Controlled tags and multilingual keywords are in `config/place_tags.yaml`. Category plus
name/description matching is lexical, not model classification; confidence is description
or name_only. Matching may miss inflections or ambiguous venues.

Migration `20261201_places` creates places with text primary key (SHA-256 of normalized
city|neighborhood_listed|name), city/country, listed/effective neighborhood, category,
name/alt_name/address, lat/lon, coord_source/quality, hours_text/status/json,
price_kind/currency/min/max/raw/tier/as_of_year, URL, description, interest_tags,
tags_confidence, wikidata_id, last_edit, flags, source_title/URL/revision, license,
retrieved_at, search_text and embedding. Phone and district_center are additional fields
needed to retain the requested source data. Arrays use PostgreSQL text arrays; embedding
uses vector(384). Indexes are GIN search_text, HNSW cosine embedding, and city/category.

Search text includes name, alternate name, listed/effective neighborhoods and description.
Embedding batches use the existing LocalEmbedder with text:
`City > Neighborhood effective > category: name (alt). description. Hours: hours. Price: raw or tier.`
Description is capped at 600 characters. Missing values render empty rather than invented.
Upserts are transactional and idempotent by ID. Duplicate identities within a run keep the
first listing and are counted. Renamed/removed source listings are not deleted automatically;
this is an upsert pipeline, not a full reconciliation policy.

## Fixture evidence and limitations

The unmodified Alfama fixture revision 5409288 has 34 accepted listings: 11 see, 1 do,
11 eat, 3 drink, 1 buy and 7 sleep. No listing is rejected for missing name in this revision.
Portuel Kosher Store is approximately 1.991 km from the preferred geo center. It exceeds the
1.5 km threshold; correction still requires a nearer district center. The test uses
a clearly labeled synthetic nearer district, without changing the source fixture.

Crowd-sourced data may be stale, sparse or incorrect. Prices are not executable quotes;
hours are free text and not guarantees. Cached geocoding misses do not self-refresh.
No live ingestion or map accuracy is established by parser tests. The fixture's provenance
is recorded in `tests/fixtures/wikivoyage/README.md`.

## Attribution

Wikivoyage contributors, [CC BY-SA 4.0](https://en.wikivoyage.org/wiki/Wikivoyage:Copyleft),
with each stored source page URL and revision. Wikidata coordinates:
[CC0](https://www.wikidata.org/wiki/Wikidata:Licensing). Geocoded coordinates:
[OpenStreetMap contributors, ODbL](https://www.openstreetmap.org/copyright).
Coordinate source distinguishes those origins; the listing license remains Wikivoyage's.

### Interrupted public-data requests

If ingestion stops with `retry budget exhausted`, inspect the safe diagnostic fields:
service (`data` means Wikidata), HTTP status, reason (`maxlag`, `throttled` or
`server_error`) and retry delay. Do not remove maxlag or the request interval to force
progress. Lag retries wait at least five seconds and honor longer Retry-After values.
Successful responses stay cached; failed responses are not cached as empty results.
Retry the same ingestion command later, without deleting `data/raw/places/`.
A failure before the final upsert does not produce a new completed stats report;
an older report must not be mistaken for the interrupted run's outcome.

## Separate lag limits and explicit deferred enrichment

`config/places.yaml` now sets `maxlag.wikivoyage: 5` and
`maxlag.wikidata: 30`. The latter is an admission threshold for entity reads, not
an HTTP timeout or a guarantee of recovery. Wikidata can include scaled query-service
lag in this signal although wbgetentities reads do not depend on the query service.
The API's `lag` and raw `queryserviceLag` have different scales; the report preserves
both rather than treating a lag value as a universal wall-clock delay. Requests remain
serial, spaced at least one second apart, with batches of at most fifty IDs, operator
User-Agents, caching and Retry-After handling unchanged.

Strict ingestion remains the default:

```bash
make places-ingest CITY=Lisbon
```

To explicitly permit incomplete Wikidata enrichment after bounded retryable failures:

```bash
python -m backend.places.ingest --city Lisbon --allow-deferred-wikidata
make places-stats
```

The flag is not enabled by Make defaults or workflows. It does not suppress invalid
requests, schema errors or arbitrary exceptions. Valid listed coordinates and successful
Wikidata batches are retained. Only unresolved places affected by the failed/pending
Wikidata batches get null coordinates, quality `none` and `wikidata_deferred`. They are
never sent to Nominatim. The report contains `complete: false`, a reason, deferred count,
`coordinate_coverage_final: false`, maximum observed lag and observations with service,
lag, type, host and raw queryserviceLag. Stats explicitly prints:
`INCOMPLETE: N places awaiting Wikidata enrichment`. Coverage is provisional.

Resume from persisted places without re-fetching all Wikivoyage pages:

```bash
make places-enrich CITY=Lisbon
make places-stats
```

Enrichment requests only IDs attached to deferred places, preserves flags on service
failure, and clears flags on successful entity lookup. A successful lookup with no usable
P625 unlocks the bounded Nominatim fallback described above. Unresolved misses remain null.
Thus `complete` means all deferred lookups finished,
not that every place has coordinates. After Wikidata processing, places still lacking both
coordinates and a Wikidata ID use the usual cached Nominatim fallback. Repeating enrichment
does not duplicate rows or retry already resolved Wikidata IDs. It re-embeds changed rows
so neighborhood corrections remain consistent with search text and embeddings.

Enrichment updates the same per-city report, retaining prior ingestion counts and lag
observations. No database migration is needed for this mode: flags use the existing array.
Reports and observed service host names remain in the ignored raw-cache directory; do not
commit live service diagnostics. The fixture and its provenance remain unchanged.

## Category coverage verification

Reports contain category counts and `category_coordinate_coverage` with places,
with_coordinates and coverage per category. `plannable_coverage` is the fraction
with valid coordinates across see, do, eat, drink and buy only; sleep and other are
excluded. Counts and denominator accompany the fraction; an empty denominator is null.
`places_with_neighborhood` counts nonempty effective neighborhoods. Deferred runs
still mark coverage provisional. Old saved reports acquire these fields after ingestion.

Use your own operator User-Agents. Capture the database baseline before re-ingestion:

```bash
export PYTHONPATH=.
python -m scripts.places_snapshot > /tmp/places-before.json
make places-ingest CITY=Lisbon
make places-stats
python -m scripts.places_snapshot > /tmp/places-after.json
```

The snapshot is read-only and prints aggregates, not contact details or connection strings.
Compare categories, plannable_coverage (and its denominator), coord_quality.geocoded,
and places_with_neighborhood. Counts are measured results, not fixed expectations.
Review newly inferred districts and geocoded places against source pages under M17.
No new migration is required. Re-ingestion updates category, flags, search text and
embeddings; enrichment alone does not reparse old categories.

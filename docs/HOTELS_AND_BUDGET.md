# Synthetic hotels, listed costs and budget status

Hotels and flights are synthetic. Places are real attributed Wikivoyage listings.
A listed price is not a live availability or current-price guarantee.

`backend/agent/pricing.py::choose_hotel` is the single deterministic hotel choice:
filter matching-currency quotes to `hotel_budget_share` of the total budget, then
minimize median distance to selected located stops, price, and ID. The share is
configured in `config/inventory.yaml` (default 0.6). Unlocated legacy hotels fall
back to price/ID selection and centroid routing. Located hotels anchor each day.
The first day includes one full-stay quote as an assumed, non-overlapping bag drop:
“bag drop; check-in time assumed”. Hotel occupancy/room capacity is not modeled.

The generator receives accepted D1 places from the seeder. Its neighborhood
medians and seeded coordinate sampling are described in [datasets](../datasets/README.md).
Do not interpret a synthetic marker as a real hotel address.

Numeric `listed` or `range` prices are copied from the place result only when
currency is known. `tier_only`, ambiguous currency, missing bounds, or failed
conversion leave costs unknown. Free requires an explicitly free listing.
`convert_currency` supplies rate, source, rate date and a ledger ID. Same-currency
conversion is an explicitly labeled identity operation. Exchange rates use the
latest available date, not invented rates for future travel dates. Lower and
upper totals are converted separately and the validator checks both receipts.
The item's note retains rate attribution/date and the UI price badge exposes it.

Activity costs are per traveler; explicit numeric or one-through-ten traveler/
people/adult counts multiply activity amounts. Otherwise the breakdown says
“per traveler, 1 traveler assumed”. These are not child/group-discount assumptions.
Hotel totals are full-stay quotes, not multiplied by travelers. Unknown room
occupancy remains a limitation.

`backend/tools/budget.py` computes status once for API and SSE consumers. The UI
renders that result, with headroom in the existing chip's tooltip:

| Status | Rule | Legacy budget_met |
|---|---|---|
| confirmed_within_budget | All items priced, high-end total within budget | true |
| likely_within_budget | Known high-end total within budget; unpriced activity share at most configured max_unpriced_share (default 0.5) | null |
| over_budget | Known low-end total already exceeds budget | false |
| unknown | Other cases, including missing requested lodging or rejected price evidence | null |

Legacy priced items with absent cost_basis remain compatible with their validated
quote evidence. Unpriced items never establish budget_met=true. The breakdown
contains hotel_total, listed_activity_min/max, unpriced_count, headroom_for_unpriced,
and traveler_assumption. Headroom is budget minus known high-end costs, including
flights; it can be negative. Unknown costs are not counted as zero-priced claims.

## Operator verification

Use your own configured database and environment; never print its credentials.
M17 supplies reviewed D1 places. Run migrations before the updated API queries
hotels; no ingestion or model download is performed by these commands:

```bash
python -m alembic -c backend/alembic.ini upgrade head
python -m backend.scripts.seed_inventory
python -m backend.tools.cli search_hotels --city Lisbon --check_in 2027-04-10 --check_out 2027-04-14
```

Inspect nullable coordinates, provenance, and synthetic labels. With your live
provider (M5), plan the Lisbon scenario and inspect both bound conversions, their
ledger IDs, hotel anchors, budget_status and cost_breakdown. Recheck an edit and
streamed response. No hosted migration, reseed or deployment is implied by offline
test success.

```bash
pytest -q tests/unit/test_hotels_budget.py tests/unit/test_synthetic_inventory.py
make lint
pytest -q
npm test
npm run build
```

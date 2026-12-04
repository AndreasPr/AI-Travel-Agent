"""Synthetic hotel/price scenarios; offline ledger and HTTP tests, not live offers."""
import asyncio
from decimal import Decimal
import importlib
from types import SimpleNamespace

import httpx
from sqlalchemy import create_engine, text, inspect
from alembic.migration import MigrationContext
from alembic.operations import Operations

from backend.agent.pricing import choose_hotel, price_activities
from backend.agent.scheduler import schedule
from backend.scripts.generate_inventory import generate_inventory, canonical_json
from backend.tools.budget import calculate_budget
from backend.tools.models import Itinerary, HotelQuote, ValidateInput
from backend.tools.validator import validate_itinerary
from test_plan_pipeline import synthetic_places, DATES
from test_agent_tools import runtime, no_network  # noqa: F401
from test_agent_streaming import collect, parse_frames, agent_for, offline, AsyncScript, itinerary, calls  # noqa: F401


def synthetic_d1():
    return [dict(city='Lisbon', neighborhood_effective='Synthetic neighborhood', lat=lat, lon=lon,
                 coord_quality='listed', flags=[]) for lat, lon in [(38.70, -9.15), (38.72, -9.13), (38.71, -9.14)]]


def hotel(**kwargs):
    return dict(id=1, name='Synthetic Stay', total_price='200', currency='USD',
                latitude=38.71, longitude=-9.14, _result_id='synthetic-hotel', **kwargs)


def test_hotel_coordinates_fall_inside_city_bounds():
    rows = generate_inventory(located_places=synthetic_d1())['hotels']
    for row in rows:
        if row['city'] == 'Lisbon':
            assert 38.70 <= row['latitude'] <= 38.72
            assert -9.15 <= row['longitude'] <= -9.13
            assert row['neighborhood'] == 'Synthetic neighborhood'
        else:
            assert row['latitude'] is None and row['longitude'] is None


def test_inventory_is_deterministic_for_seed():
    a = generate_inventory(seed=7, located_places=synthetic_d1())
    b = generate_inventory(seed=7, located_places=reversed(synthetic_d1()))
    assert canonical_json(a) == canonical_json(b)
    old = generate_inventory(seed=7)
    assert [(h['name'], h['city']) for h in old['hotels']] == [(h['name'], h['city']) for h in a['hotels']]


def test_old_hotel_rows_without_coordinates_still_work():
    quote = HotelQuote(id=1, name='Synthetic Legacy', city='Lisbon', district=None, tier=None,
                       price_per_night=50, total_price=100, nights=2, rating=None, currency='USD', source='synthetic-v1')
    assert quote.latitude is None and quote.longitude is None
    candidate, _, anchors = schedule(synthetic_places()[1:3], DATES[:1], 'USD', hotel={**quote.model_dump(), '_result_id':'synthetic-hotel'})
    assert anchors[0]['anchor'] == 'centroid'
    assert candidate['days'][0]['items'][0].get('coords') is None


def test_migration_adds_nullable_columns(monkeypatch):
    migration = importlib.import_module('backend.alembic.versions.20261204_hotel_locations')
    engine = create_engine('sqlite://')
    with engine.begin() as connection:
        connection.execute(text('CREATE TABLE hotels (id INTEGER PRIMARY KEY)'))
        connection.execute(text('INSERT INTO hotels (id) VALUES (1)'))
        monkeypatch.setattr(migration, 'op', Operations(MigrationContext.configure(connection)))
        migration.upgrade()
        columns = {c['name']: c for c in inspect(connection).get_columns('hotels')}
        assert all(columns[name]['nullable'] for name in ['latitude', 'longitude', 'neighborhood'])
        assert connection.execute(text('SELECT latitude, longitude, neighborhood FROM hotels')).one() == (None, None, None)


def test_hotel_choice_deterministic_and_near_stops():
    near = hotel()
    far = {**near, 'id': 2, 'latitude': 39, 'total_price':'100'}
    too_much = {**near, 'id':3, 'total_price':'901'}
    cheaper = {**near, 'id':4, 'total_price':'180'}
    rows = [dict(lat=38.71, lon=-9.14, coord_quality='listed')]
    for quotes in ([near, far, too_much, cheaper], [cheaper, too_much, far, near]):
        assert choose_hotel(quotes, rows, 1500)['id'] == 4
    assert choose_hotel([near, {**near, 'id':0}], rows, 1500)['id'] == 0
    candidate, _, anchors = schedule(synthetic_places()[1:3], DATES[:1], 'USD', hotel=near)
    assert anchors[0]['anchor'] == 'hotel'
    assert candidate['days'][0]['items'][0]['duration_assumed'] is True
    assert 'bag drop; check-in time assumed' in candidate['days'][0]['items'][0]['note']


def test_hotel_choice_falls_back_to_centroid():
    old = {**hotel(), 'latitude':None, 'longitude':None}
    selected = choose_hotel([old], synthetic_places()[1:3], 1500)
    _, _, anchors = schedule(synthetic_places()[1:3], DATES[:1], 'USD', hotel=selected)
    assert anchors[0]['anchor'] == 'centroid'


def activity(price):
    row = synthetic_places()[1] | {'price':price}
    candidate, _, _ = schedule([row], DATES[:1], 'USD')
    return row, candidate


async def priced(runtime, price, travelers=1):  # noqa: F811
    row, candidate = activity(price)
    runtime.store.results['synthetic-places'] = {'tool':'search_places', 'status':'ok', 'data':{'places':[row]}}
    async def execute(name, args):
        return runtime.execute(name, args).model_dump(mode='json')
    await price_activities(candidate, [row], execute, travelers)
    return candidate


def test_listed_price_converted_with_tool_result_id(runtime, respx_mock):  # noqa: F811
    respx_mock.get('https://api.frankfurter.dev/v2/rates').mock(return_value=httpx.Response(200, json=[{'date':'2027-02-26','base':'EUR','quote':'USD','rate':1.2}]))
    candidate = asyncio.run(priced(runtime, {'kind':'range','currency':'EUR','min':'10','max':'20','raw_text':'EUR 10–20'}, 2))
    item = candidate['days'][0]['items'][0]
    assert Decimal(item['cost']) == 24 and Decimal(item['cost_max']) == 48
    assert item['cost_basis'] == 'listed' and len(item['tool_result_ids']) == 3
    assert '2027-02-26' in item['note'] and '1.2' in item['note']
    result = validate_itinerary(ValidateInput(itinerary=candidate, budget=1500), SimpleNamespace(runtime=runtime,check=lambda:None))
    assert result.valid, result


def test_tier_is_never_turned_into_a_number(runtime):  # noqa: F811
    candidate = asyncio.run(priced(runtime, {'kind':'tier_only','tier':'€€','min':None,'max':None}))
    item = candidate['days'][0]['items'][0]
    assert item['cost'] is None and item['cost_basis'] == 'unknown'
    assert len(runtime.store.results) == 1


def test_free_only_when_listing_says_free(runtime):  # noqa: F811
    for raw, kind, expected in [('Free', 'free', 'free_listed'), ('unknown', 'free', 'unknown'), ('USD 0','listed','unknown')]:
        candidate = asyncio.run(priced(runtime, {'kind':kind,'currency':None,'min':0,'max':0,'raw_text':raw}))
        assert candidate['days'][0]['items'][0]['cost_basis'] == expected


def budget_plan(costs):
    _, candidate = activity({'kind':'unknown'})
    base = candidate['days'][0]['items'][0]
    candidate['days'][0]['items'] = [{**base,'id':str(i),'cost':lo,'cost_max':hi,'cost_basis':'listed' if lo is not None else 'unknown'} for i,(lo,hi) in enumerate(costs)]
    return Itinerary.model_validate(candidate)


def test_budget_status_four_states():
    for costs, expected in [([(10,20)],'confirmed_within_budget'), ([(10,20),(None,None)],'likely_within_budget'),
                            ([(101,110),(None,None)],'over_budget'), ([(10,120)],'unknown'),
                            ([(None,None),(None,None),(10,20)],'unknown')]:
        assert calculate_budget(budget_plan(costs),100)[0] == expected


def test_never_budget_met_when_unknown_costs():
    status, met, _ = calculate_budget(budget_plan([(10,20),(None,None)]),100)
    assert status == 'likely_within_budget' and met is None


def test_headroom_math():
    _, _, value = calculate_budget(budget_plan([(10,20),(None,None)]),100)
    assert value.headroom_for_unpriced == 80 and value.unpriced_count == 1
    assert value.listed_activity_min == 10 and value.listed_activity_max == 20
    assert value.traveler_assumption == 'per traveler, 1 traveler assumed'


def test_done_event_carries_budget_status():
    events = parse_frames(asyncio.run(collect(agent_for(plan=AsyncScript([calls('search_hotels'), {}, itinerary(100)])))))
    done = events[-1]
    assert done['type'] == 'done' and done['budget_status'] == 'confirmed_within_budget'
    assert done['budget_met'] is True and done['cost_breakdown']['hotel_total'] is not None


def test_validator_rejects_listed_price_without_conversion_id(runtime):  # noqa: F811
    candidate = asyncio.run(priced(runtime, {'kind':'listed','currency':'USD','min':10,'max':10,'raw_text':'USD 10'}))
    item = candidate['days'][0]['items'][0]
    item['tool_result_ids'] = ['synthetic-places']
    result = validate_itinerary(ValidateInput(itinerary=candidate,budget=1500), SimpleNamespace(runtime=runtime,check=lambda:None))
    assert not result.valid
    assert 'price_must_match_tool_result' in [i.name for i in result.issues]


def test_synthetic_hotel_coordinates_validate_against_quote():
    h = hotel()
    rows = synthetic_places()[1:3]
    candidate, _, _ = schedule(rows, DATES[:1], 'USD', hotel=h)
    ledger = {'synthetic-places':{'tool':'search_places','status':'ok','data':{'places':rows}},
              'synthetic-hotel':{'tool':'search_hotels','status':'ok','data':{'hotels':[{**h,'price_per_night':'50'}]}}}
    context = SimpleNamespace(runtime=SimpleNamespace(store=SimpleNamespace(get_result=ledger.get)),check=lambda:None)
    result = validate_itinerary(ValidateInput(itinerary=candidate,budget=1500),context)
    assert result.valid, result
    candidate['days'][0]['items'][0]['coords']['lat'] += 1
    assert not validate_itinerary(ValidateInput(itinerary=candidate,budget=1500),context).valid


def test_synthetic_explicit_travelers_and_failed_conversion_remain_honest(runtime):  # noqa: F811
    from backend.agent.pricing import traveler_count
    assert traveler_count('for two travelers') == (2, False)
    assert traveler_count('museums and food') == (1, True)
    row, candidate = activity({'kind':'listed','min':10,'max':10,'currency':'EUR'})
    async def unavailable(name,args):
        return {'status':'error'}
    asyncio.run(price_activities(candidate,[row],unavailable,2))
    assert candidate['days'][0]['items'][0]['cost'] is None
    assert calculate_budget(Itinerary.model_validate(candidate),1500)[1] is None


def test_synthetic_headroom_includes_full_stay_hotel_and_all_unknown_items():
    plan = budget_plan([(232,232)] + [(None,None)]*12)
    plan.days[0].items[0].category = 'hotel'
    plan.days[0].items[0].cost_basis = 'quoted'
    status, met, value = calculate_budget(plan,1500)
    assert status == 'unknown' and met is None
    assert value.hotel_total == 232 and value.headroom_for_unpriced == 1268 and value.unpriced_count == 12
    assert choose_hotel([{**hotel(), 'total_price':'901'}], synthetic_places(),1500) is None


def test_synthetic_validator_checks_high_bound_and_traveler_receipts(runtime):  # noqa: F811
    candidate = asyncio.run(priced(runtime, {'kind':'range','currency':'USD','min':10,'max':20,'raw_text':'USD 10–20'},2))
    context = SimpleNamespace(runtime=runtime,check=lambda:None)
    assert validate_itinerary(ValidateInput(itinerary=candidate,budget=1500),context).valid
    candidate['days'][0]['items'][0]['cost_max'] = '39'
    assert not validate_itinerary(ValidateInput(itinerary=candidate,budget=1500),context).valid
    candidate['days'][0]['items'][0]['cost_max'] = '40'
    candidate['days'][0]['items'][0]['cost_travelers'] = 1
    assert not validate_itinerary(ValidateInput(itinerary=candidate,budget=1500),context).valid

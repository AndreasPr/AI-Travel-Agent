"""Offline regressions from the saved Wikivoyage pool; variants are synthetic."""
import asyncio
from copy import deepcopy
from datetime import date
import json
from pathlib import Path
from time import perf_counter

import pytest

from backend.agent.feasibility import Feasibility
from backend.agent.pipeline import fallback, fewest_errors
from backend.agent.pricing import price_activities
from backend.agent.scheduler import schedule, cluster, objective, local_search, distance, centroid, located
from backend.places.parsing import hours, is_open

DATES = [date(2027, 4, i) for i in range(10, 15)]


@pytest.fixture
def saved_pool():
    data = json.loads(Path('tests/fixtures/wikivoyage/lisbon_failing_pool.json').read_text())
    # Evidence identifiers are synthetic test metadata, never model recordings.
    rows = [dict(r, coord_quality='listed' if r['lat'] is not None else 'none',
                 _result_id='synthetic-ledger', _groups=r['interest_tags']) for r in data['places']]
    hotel = dict(latitude=data['hotel_coordinates']['lat'], longitude=data['hotel_coordinates']['lon'],
                 name='Synthetic hotel', total_price='756', currency='USD', _result_id='synthetic-hotel')
    return rows, hotel


def plan(saved_pool):
    rows, hotel = saved_pool
    return schedule(fallback(rows, ['museum', 'food'], 18), DATES, 'USD', hotel=hotel,
                    eat_pool=rows, interests=['museum', 'food'])


def test_closed_restaurant_is_never_chosen_for_its_closed_day(saved_pool):
    rows, _ = saved_pool
    closed = next(r for r in rows if r['name'] == 'A Marítima do Restelo')
    table = Feasibility(rows, DATES)
    assert not table.allowed(closed, DATES[2], 'lunch')
    assert not table.allowed(closed, DATES[2], 'dinner')
    candidate, issues, _ = plan(saved_pool)
    assert not issues
    assert closed['place_id'] not in [i.get('place_id') for i in candidate['days'][2]['items']]


def test_meal_falls_back_to_unused_open_alternative(saved_pool):
    rows, _ = saved_pool
    closed = next(r for r in rows if r['name'] == 'A Marítima do Restelo')
    sight = next(r for r in rows if r['name'] == 'Tejo Power Station')
    candidate, issues, _ = schedule([sight, closed], [DATES[2]], 'USD', eat_pool=rows)
    assert not issues
    meals = [i for i in candidate['days'][0]['items'] if i['category'] == 'eat']
    assert len(meals) == 1 and meals[0]['place_id'] != closed['place_id']
    chosen = next(r for r in rows if r['place_id'] == meals[0]['place_id'])
    assert is_open(hours(chosen['hours_text']), DATES[2], meals[0]['start'][11:16]) is not False


def test_every_day_has_a_meal_on_the_saved_failing_pool(saved_pool):
    candidate, issues, _ = plan(saved_pool)
    assert not issues
    assert all(any(i['category'] == 'eat' for i in d['items']) for d in candidate['days'])
    ids = [i['place_id'] for d in candidate['days'] for i in d['items'] if i.get('place_id')]
    assert len(ids) == len(set(ids))


def test_daily_travel_cap_respected_on_saved_pool(saved_pool):
    candidate, issues, _ = plan(saved_pool)
    assert not issues
    for day in candidate['days']:
        points = [i['coords'] for i in day['items'] if i.get('coords') and i['category'] != 'hotel']
        km = [distance(a, b) for a, b in zip(points, points[1:], strict=False)]
        assert sum(d/(4.5 if d <= 1.5 else 18)*60+10 for d in km) <= 90
        assert all('08:00' <= i['start'][11:16] < i['end'][11:16] <= '22:00' for i in day['items'])


def old_greedy(rows, days):
    """Frozen pre-F5 balanced greedy baseline, evaluated on the same real rows."""
    remaining = [r for r in rows if located(r)]
    center = centroid(remaining)
    sizes = [len(rows)//days]*days
    for i in [*range(1, days-1), 0, days-1][:len(rows) % days]:
        sizes[i] += 1
    groups = []
    for size in sizes:
        group = []
        while remaining and len(group) < size:
            chosen = min(remaining, key=lambda r: (distance(centroid(group) or center, r), r['place_id']))
            group.append(chosen)
            remaining.remove(chosen)
        groups.append(group)
    return groups


def route_length(groups):
    total = 0
    for group in groups:
        remaining = list(group)
        previous = centroid(group)
        while remaining:
            row = min(remaining, key=lambda r: (distance(previous, r), r['place_id']))
            total += distance(previous, row)
            remaining.remove(row)
            previous = row
    return total


def test_days_have_no_scattered_leftover_group(saved_pool):
    rows, _ = saved_pool
    sights = [r for r in fallback(rows, ['museum', 'food'], 18) if r['category'] != 'eat' and located(r)]
    table = Feasibility(sights, DATES)
    groups = min((local_search(cluster(sights, 5, seed), DATES, table) for seed in range(3)),
                 key=lambda g: objective(g, DATES, table))
    old = old_greedy(sights, 5)
    def diameter(g):
        return max((distance(a,b) for a in g for b in g), default=0)
    assert max(map(diameter, groups)) < max(map(diameter, old))
    assert route_length(groups) < route_length(old)


def test_local_search_never_increases_objective(saved_pool):
    rows, _ = saved_pool
    sights = [r for r in fallback(rows, ['museum', 'food'], 18) if r['category'] != 'eat']
    table = Feasibility(sights, DATES)
    for seed in range(3):
        before = cluster(sights, 5, seed)
        after = local_search(before, DATES, table)
        assert objective(after, DATES, table) <= objective(before, DATES, table)
        assert max(map(len, after))-min(map(len, after)) <= 1


def test_scheduler_deterministic_for_seed(saved_pool):
    assert plan(saved_pool) == plan(saved_pool)


def test_substitution_recorded_in_trace(saved_pool):
    rows, _ = deepcopy(saved_pool)
    sight = next(r for r in rows if r['category'] == 'see' and 'museum' in r['interest_tags'])
    # Synthetic closure variant of the saved listing forces a genuine replacement.
    sight['hours_text'] = 'Tue 10:00-18:00, closed Mon'
    candidate, issues, anchors = schedule([sight], [DATES[2]], 'USD', eat_pool=rows)
    assert not issues
    changes = anchors[0]['substitutions']
    assert changes and changes[0]['dropped'] == sight['place_id']
    assert changes[0]['replacement'] in {r['place_id'] for r in rows}
    assert changes[0]['replacement'] in {i['place_id'] for i in candidate['days'][0]['items']}


def test_repair_returns_fewest_errors_not_last(saved_pool):
    candidate, _, _ = plan(saved_pool)
    best = None
    attempts = [(3, deepcopy(candidate), ['three'], {}), (1, deepcopy(candidate), ['one'], {}),
                (2, deepcopy(candidate), ['two'], {})]
    for attempt in attempts:
        best = fewest_errors(best, attempt)
    assert best is attempts[1] and best[2] == ['one']


def test_identical_conversion_reused_with_same_result_id(saved_pool):
    rows, _ = deepcopy(saved_pool)
    candidate, _, _ = plan(saved_pool)
    for row in rows:
        row['price'] = dict(kind='listed', min='10', max='10.00', currency='EUR', raw_text='€10')
    calls, cache = [], {}
    async def execute(name, args):
        calls.append((name, args))
        return dict(status='ok', tool_result_id='synthetic-conversion', source='synthetic',
                    data=dict(converted_amount='11', rate='1.1', rate_date='2027-04-10'))
    async def run():
        for _ in range(3):
            await price_activities(candidate, rows, execute, converted=cache)
    asyncio.run(run())
    assert len(calls) == 1
    assert all('synthetic-conversion' in i['tool_result_ids'] for d in candidate['days'] for i in d['items'] if i['category'] != 'hotel')


def test_pure_scheduler_under_2_seconds_for_40_candidates(saved_pool):
    rows, hotel = saved_pool
    pool = fallback(rows, ['museum', 'food'], 40)
    started = perf_counter()
    candidate, issues, _ = schedule(fallback(pool, ['museum', 'food'], 18), DATES, 'USD', eat_pool=pool, hotel=hotel)
    elapsed = perf_counter()-started
    assert candidate['days'] and not issues
    assert elapsed < 2, elapsed


def test_no_open_eating_place_returns_named_error(saved_pool):
    rows, _ = saved_pool
    closed = next(r for r in rows if r['name'] == 'A Marítima do Restelo')
    sight = next(r for r in rows if r['name'] == 'Tejo Power Station')
    candidate, issues, _ = schedule([sight, closed], [DATES[2]], 'USD', eat_pool=[sight, closed])
    assert any(i['severity'] == 'error' and '2027-04-12' in i['message'] and 'lunch' in i['message'] for i in issues)
    assert not any(i['category'] == 'eat' for i in candidate['days'][0]['items'])


def test_saved_hours_diagnosis_has_no_parser_defect(saved_pool):
    rows, _ = saved_pool
    names = {r['name']: r for r in rows}
    assert is_open(hours(names['Café A Brasileira']['hours_text']), DATES[0], '21:00') is True
    assert is_open(hours(names['Café A Brasileira']['hours_text']), DATES[1], '01:00') is True
    assert is_open(hours(names['Pois Café']['hours_text']), DATES[2], '21:00') is True
    for name in ['Feitoria', 'A Marítima do Restelo']:
        assert is_open(hours(names[name]['hours_text']), DATES[2], '13:00') is False


def test_scheduler_only_repair_does_not_call_selection_again(saved_pool, monkeypatch):
    from backend.agent import pipeline
    from test_plan_pipeline import synthetic_agent, run, MESSAGE
    rows, _ = deepcopy(saved_pool)
    for row in rows:
        row.update(neighborhood=None, price={}, source={'title': 'Synthetic test ledger', 'url': None})
    original_schedule, original_select = pipeline.schedule, pipeline.select
    selection_calls, rounds = [], []
    async def selection(*args, **kwargs):
        selection_calls.append(1)
        return await original_select(*args, **kwargs)
    def scheduling(*args, **kwargs):
        candidate, issues, anchors = original_schedule(*args, **kwargs)
        count = [3, 1, 2, 2][len(rounds)]
        rounds.append(count)
        issues.extend(dict(name='hours_conflict', severity='error', message=f'Synthetic round {len(rounds)} issue {i}') for i in range(count))
        return candidate, issues, anchors
    monkeypatch.setattr(pipeline, 'select', selection)
    monkeypatch.setattr(pipeline, 'schedule', scheduling)
    result = run(synthetic_agent(rows), MESSAGE)
    assert selection_calls == [1]
    assert rounds == [3, 1, 2, 2]
    assert len([i for i in result.issues if i['severity'] == 'error']) == 1
    assert 'round 2' in next(i['message'] for i in result.issues if i['severity'] == 'error')
    times = result.diff['stage_duration_ms']
    assert len(times['attempts']) == 4
    assert 'pricing' in times['total']
    for key, value in times['total'].items():
        assert value == pytest.approx(sum(a[key] for a in times['attempts']))


def test_single_traveler_text_is_singular(saved_pool):
    from backend.tools.models import Itinerary
    from backend.tools.budget import calculate_budget
    candidate, _, _ = plan(saved_pool)
    _, _, cost = calculate_budget(Itinerary.model_validate(candidate), 1500, travelers=1, assumed=False)
    assert cost.traveler_assumption == 'per traveler, totals for 1 traveler requested'

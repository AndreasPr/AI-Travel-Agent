"""Synthetic quality regressions; no database, model downloads or network."""
import asyncio
from copy import deepcopy
from datetime import date
from types import SimpleNamespace

from backend.agent import pipeline
from backend.agent.scheduler import collapse_complexes, schedule, schedule_day, distance
from test_plan_pipeline import synthetic_places, synthetic_agent, MESSAGE, DATES, run, offline  # noqa: F401


def synthetic_two_clusters():
    rows = synthetic_places()
    for i, row in enumerate(rows):
        # Separate synthetic sights by more than the complex-collapse radius.
        row['lon'] = -9.14 + (i % 18) * .003
        row['lat'] = 38.70 + (i // 18) * .04
        row['coord_quality'] = 'listed'
        row['hours_text'] = None
        if row['category'] == 'eat':
            row['lat'] = 38.70
    return rows


def test_every_day_has_a_meal_when_eats_cluster_in_one_area():
    rows = synthetic_two_clusters()
    chosen = [r for r in rows if r['category'] != 'eat'][:10] + [r for r in rows if r['category'] == 'eat'][:5]
    candidate, _, _ = schedule(chosen, DATES, 'USD', eat_pool=rows)
    assert all(any(i['category'] == 'eat' for i in day['items']) for day in candidate['days'])
    ids = [i['place_id'] for day in candidate['days'] for i in day['items']]
    assert len(ids) == len(set(ids))


def test_lunch_is_within_1_5_km_or_flagged():
    rows = synthetic_two_clusters()
    sight = next(r for r in rows[18:] if r['category'] == 'see')
    eats = [r for r in rows if r['category'] == 'eat']
    candidate, _, _ = schedule([sight], DATES[:1], 'USD', eat_pool=eats)
    meal = next(i for i in candidate['days'][0]['items'] if i['category'] == 'eat')
    chosen = next(r for r in eats if r['place_id'] == meal['place_id'])
    assert distance(sight, chosen) > 1.5 and 'meal_far' in meal['flags']
    eats[0].update(lat=sight['lat'], lon=sight['lon'])
    candidate, _, _ = schedule([sight], DATES[:1], 'USD', eat_pool=eats)
    meal = next(i for i in candidate['days'][0]['items'] if i['category'] == 'eat')
    assert meal['place_id'] == eats[0]['place_id'] and 'meal_far' not in meal['flags']


def test_near_duplicate_complex_is_collapsed():
    a, b = deepcopy(synthetic_places()[1:3])
    a.update(name='MAAT / Tejo Power Station', lat=38.70, lon=-9.14, score=.9)
    b.update(name='Tejo Power Station', lat=38.7001, lon=-9.14, score=.8)
    kept, dropped = collapse_complexes([b, a])
    assert kept == [a]
    assert dropped == [{'dropped_alias': b['alias'], 'kept_alias': a['alias']}]
    b.update(name='Unrelated name', lat=40, wikidata_id='synthetic-Q1')
    a['wikidata_id'] = 'synthetic-Q1'
    assert len(collapse_complexes([a, b])[0]) == 1


def test_dense_eat_neighbors_are_not_collapsed():
    a, b = deepcopy(synthetic_places()[:2])
    for row in (a, b):
        row.update(category='eat', name='Synthetic Market Cafe', lat=38.70, lon=-9.14, wikidata_id='synthetic-Q1')
    assert collapse_complexes([a, b]) == ([a, b], [])


def test_unknown_hours_never_start_before_window():
    for category, opening in [('see', '09:30'), ('do', '10:00'), ('buy', '10:00')]:
        row = synthetic_places()[1] | {'category': category, 'hours_text': 'ask locally'}
        items, issues = schedule_day([row], date(2027, 4, 10), 'USD', None)
        assert not issues
        assert items[0]['start'][11:16] >= opening
        assert items[0]['hours_status'] == 'unknown'
        row['hours_text'] = 'Mon-Fri 08:00-22:00'
        items, _ = schedule_day([row], date(2027, 4, 10), 'USD', None)
        assert items[0]['start'][11:16] >= opening


def test_activity_does_not_consume_dinner_window():
    rows = synthetic_two_clusters()[:6]
    rows = [r | {'category': 'see', 'interest_tags': ['museum'], 'hours_text': 'daily 08:00-22:00'} for r in rows]
    dinner = synthetic_places()[9] | {'slot': 'dinner', 'hours_text': None}
    items, _ = schedule_day([*rows, dinner], date(2027, 4, 10), 'USD', None)
    assert any(i['category'] == 'eat' and i['start'][11:16] >= '19:00' for i in items)
    assert all(i['end'][11:16] <= '18:30' for i in items if i['category'] != 'eat')


def test_day_without_meal_is_an_error_and_repaired(monkeypatch):
    original = pipeline.schedule
    seeds = []
    def first_missing(*args, **kwargs):
        candidate, issues, anchors = original(*args, **kwargs)
        seeds.append(kwargs['seed'])
        if len(seeds) == 1:
            candidate['days'][0]['items'] = [i for i in candidate['days'][0]['items'] if i['category'] != 'eat']
        return candidate, issues, anchors
    monkeypatch.setattr(pipeline, 'schedule', first_missing)
    result = run(synthetic_agent(synthetic_two_clusters()), MESSAGE)
    traces = [r for r in result.tool_trace if r['tool'] == 'plan_pipeline']
    assert traces[0]['status'] == 'error'
    assert seeds == [0, 1]
    assert all(any(i.category == 'eat' for i in day.items) for day in result.itinerary.days)
    assert not [i for i in result.issues if i['severity'] == 'error']
    empty = {'days': [{'date': DATES[0], 'items': []}]}
    assert {'name': 'day_without_meal', 'severity': 'error', 'message': f'{DATES[0]}: no meal scheduled'} in pipeline.coverage_issues(empty, [], [])


def test_search_places_calls_run_concurrently():
    async def scenario():
        entered = []
        both = asyncio.Event()
        async def execute(name, args):
            entered.append(args['interests'])
            if len(entered) == 2:
                both.set()
            await asyncio.wait_for(both.wait(), timeout=1)
            return {'status': 'no_data'}
        output = SimpleNamespace(issues=[], tool_trace=[])
        await pipeline.plan_trip(SimpleNamespace(), {'preferences': {}}, SimpleNamespace(message=MESSAGE), 1500, output, None, execute)
        assert len(entered) == 2
    asyncio.run(scenario())


def test_synthetic_pipeline_stage_durations_and_strict_daily_interests():
    result = run(synthetic_agent(synthetic_two_clusters()), MESSAGE)
    assert result.itinerary is not None
    assert not [i for i in result.issues if i['severity'] == 'error']
    assert set(result.diff['duration_ms']) == {'candidates', 'selection', 'scheduling', 'verification'}
    assert all(value >= 0 for value in result.diff['duration_ms'].values())
    assert all(any(i.category == 'see' for i in day.items) for day in result.itinerary.days)


def test_synthetic_reranker_loads_only_once(monkeypatch):
    import sys
    from backend.rag.retrieval.rerank import CrossEncoderReranker
    loads = []
    class FakeModel:
        def __init__(self, *args, **kwargs):
            loads.append(kwargs)
        def predict(self, pairs, **kwargs):
            return [.5] * len(pairs)
    monkeypatch.setitem(sys.modules, 'sentence_transformers', SimpleNamespace(CrossEncoder=FakeModel))
    reranker = CrossEncoderReranker(local_files_only=True)
    for _ in range(2):
        assert reranker.rerank([{'text': 'Synthetic test'}], 'Synthetic query')[0]['rerank_score'] == .5
    assert loads == [{'local_files_only': True}]


def test_synthetic_interest_coverage_is_daily_for_short_trips():
    rows = synthetic_two_clusters()
    museum = next(r for r in rows if r['category'] == 'see')
    meal = next(r for r in rows if r['category'] == 'eat')
    candidate = {'days': [{'date': day, 'items': [{'place_id': meal['place_id'], 'category': 'eat'}]} for day in DATES]}
    candidate['days'][0]['items'].append({'place_id': museum['place_id'], 'category': 'see'})
    issues = pipeline.coverage_issues(candidate, rows, ['museum', 'food'])
    assert any(i['name'] == 'interest_not_covered' and i['severity'] == 'error' for i in issues)
    assert not any(i['name'] == 'day_without_meal' for i in issues)


def test_synthetic_selected_nearby_meal_preferred_to_unselected():
    rows = synthetic_two_clusters()
    sight = rows[1]
    selected, alternate = deepcopy(rows[0]), deepcopy(rows[3])
    selected.update(lat=sight['lat'], lon=sight['lon'] + .001)
    alternate.update(lat=sight['lat'], lon=sight['lon'])
    candidate, _, anchors = schedule([sight, selected], DATES[:1], 'USD', eat_pool=[alternate, selected])
    meal = next(i for i in candidate['days'][0]['items'] if i['category'] == 'eat')
    assert meal['place_id'] == selected['place_id']
    assert anchors[0]['center'] == {'lat': sight['lat'], 'lon': sight['lon']}

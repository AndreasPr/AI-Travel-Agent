"""Synthetic single-place regression scenario; no model or network calls."""
from copy import deepcopy

import pytest

from backend.agent.loop import Agent
from backend.agent.store import MemoryTripStore
from backend.tools.models import ToolResult
from backend.tools.storage import utcnow
from test_agent_loop import Runtime, Script, calls, run, offline  # noqa: F401


def synthetic_plan(varied=False):
    days = []
    for day in range(10, 15):
        items = []
        for slot in range(1 if day == 10 else 2):
            index = sum(len(row['items']) for row in days) + slot
            category = ('museum', 'food', 'sightseeing')[index % 3]
            items.append(dict(id=f'synthetic-{index}', start=f'2027-04-{day}T{10 + slot * 3}:00:00',
                end=f'2027-04-{day}T{11 + slot * 3}:00:00', place=f'Synthetic Place {index}' if varied else 'Castelo',
                category=category, cost=None, currency='USD', chunk_ids=['synthetic-chunk'], tool_result_ids=[]))
        days.append(dict(date=f'2027-04-{day}', items=items))
    return dict(trip=dict(start_date='2027-04-10', end_date='2027-04-14', currency='USD'), days=days)


@pytest.fixture
def synthetic_single_place_response():
    class DestinationRuntime(Runtime):
        def execute(self, name, arguments):
            if name == 'search_destinations':
                return ToolResult(tool_result_id='synthetic-destinations', tool=name, status='ok', source='synthetic-test',
                    fetched_at=utcnow(), cache_hit=False, data={'chunks': [dict(chunk_id='synthetic-chunk',
                    excerpt='Castelo is a visitor attraction.', title='Synthetic guide')]})
            return super().execute(name, arguments)
    extract = Script([{'intent': 'new_trip', 'budget': 1500},
                      {'places': [{'name': 'Castelo', 'chunk_id': 'synthetic-chunk'}]}])
    plan = Script([calls('search_destinations'), deepcopy(synthetic_plan())])
    agent = Agent(store=MemoryTripStore(), runtime=DestinationRuntime(), providers=lambda role: extract if role == 'extract' else plan)
    agent.settings = {**agent.settings, 'legacy_planning': True}
    response = run(agent, 'Plan five days in Lisbon from 2027-04-10 through 2027-04-14 under 1500 USD with museums and food. Leave unknown activity costs unpriced.')
    # Setup failures must be errors, not expected failures hiding a broken scenario.
    assert response.itinerary is not None
    assert len(extract.calls) == 2
    assert any(row['tool'] == 'search_destinations' and row['status'] == 'ok' for row in response.tool_trace)
    return response


def activities(response):
    return [item for day in response.itinerary.days for item in day.items if item.category.casefold() != 'hotel']


@pytest.fixture
def synthetic_pipeline_response():
    from test_plan_pipeline import synthetic_agent, MESSAGE
    response = run(synthetic_agent(), MESSAGE)
    assert response.itinerary is not None
    return response


def test_legacy_repeated_castelo_characterization(synthetic_single_place_response):
    names = [i.place for i in activities(synthetic_single_place_response)]
    assert names == ['Castelo'] * 9


def test_five_day_trip_has_no_repeated_place(synthetic_pipeline_response):
    names = [item.place.strip().casefold() for item in activities(synthetic_pipeline_response)]
    assert len(names) == len(set(names))


def test_distinct_interest_categories_are_covered(synthetic_pipeline_response):
    items = activities(synthetic_pipeline_response)
    museums = {item.place.casefold() for item in items if item.category == 'see'}
    food = {item.place.casefold() for item in items if item.category == 'eat'}
    assert any(museum != meal for museum in museums for meal in food)


def test_activity_names_not_all_equal(synthetic_pipeline_response):
    assert len({item.place.strip().casefold() for item in activities(synthetic_pipeline_response)}) > 1

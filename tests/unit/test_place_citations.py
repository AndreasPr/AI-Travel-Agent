"""Synthetic source evidence exercises citation binding and persisted responses."""
from copy import deepcopy

from backend.agent.place_citations import attach_place_citations
from test_plan_pipeline import synthetic_places, synthetic_agent, MESSAGE, run


def test_synthetic_pipeline_returns_place_citations_and_persists_them():
    rows = synthetic_places()
    for row in rows:
        row['source'].update(url='https://en.wikivoyage.org/wiki/Lisbon', license='CC BY-SA 4.0')
    agent = synthetic_agent(rows)
    result = run(agent, MESSAGE)
    assert result.itinerary and result.citations
    from backend.agent.events import Citations
    from uuid import uuid4
    event = Citations(request_id=uuid4(), citations=result.citations)
    assert event.model_dump(mode='json')['citations'] == result.citations
    assert agent.store.load(result.trip_id)["citations"] == result.citations
    sources = {c['chunk_id']: c for c in result.citations}
    for day in result.itinerary.days:
        for item in day.items:
            assert item.chunk_ids
            assert item.place in sources[item.chunk_ids[0]]['excerpt']
            assert sources[item.chunk_ids[0]]['license'] == 'CC BY-SA 4.0'
    assert not any(i['severity'] == 'error' for i in result.issues)


def test_synthetic_citations_deduplicate_preserve_revision_and_skip_unsafe_urls():
    row = synthetic_places()[0]
    row['source'].update(url='https://en.wikivoyage.org/wiki/Lisbon', license='CC BY-SA 4.0')
    candidate = {'days': [{'items': [{'place_id': row['place_id'], 'category': 'eat', 'chunk_ids': []}]}]}
    citations = attach_place_citations(candidate, [row], [])
    assert len(citations) == 1
    assert attach_place_citations(candidate, [row], citations) == citations
    assert len(candidate['days'][0]['items'][0]['chunk_ids']) == 1
    revised = deepcopy(row)
    revised['source']['revision_id'] = 'synthetic-revision-two'
    assert len(attach_place_citations(candidate, [revised], citations)) == 2
    revised['source']['url'] = 'javascript:synthetic'
    assert attach_place_citations(candidate, [revised], citations) == citations


def test_synthetic_place_citations_stream_ends_with_done():
    import asyncio
    from uuid import uuid4
    from backend.agent.models import ChatRequest
    from backend.agent.streaming import stream_events
    from test_agent_streaming import parse_frames

    rows = synthetic_places()
    for row in rows:
        row['source'].update(url='https://en.wikivoyage.org/wiki/Lisbon', license='CC BY-SA 4.0')
    agent = synthetic_agent(rows)
    result = run(agent, MESSAGE)
    from types import SimpleNamespace

    async def chat(request, **kwargs):
        return result

    streaming_agent = SimpleNamespace(settings=agent.settings, chat=chat)

    async def collect():
        return [frame async for frame in stream_events(streaming_agent, ChatRequest(message=MESSAGE), uuid4())]

    events = parse_frames(asyncio.run(collect()))
    assert [e['type'] for e in events][-3:] == ['itinerary_update', 'citations', 'done']
    assert events[-2]['citations']
    assert all('attribution' in c for c in events[-2]['citations'])
    assert not any(e['type'] == 'error' for e in events)

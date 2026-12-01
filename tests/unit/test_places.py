"""Real attributed Alfama fixture and explicitly synthetic edge cases; no network."""
from pathlib import Path
from copy import deepcopy
from collections import Counter
import json
from types import SimpleNamespace

import pytest

from backend.places.parser import parse_page, place_id
from backend.places.parsing import price, hours, is_open
from backend.places.coordinates import resolve
from backend.places.client import Client
from backend.rag.config import read_yaml

FIXTURE = Path('tests/fixtures/wikivoyage/lisbon_alfama.wikitext')


def parse(text=None):
    return parse_page(dict(title='Lisbon/Alfama', text=FIXTURE.read_text() if text is None else text,
        url='https://en.wikivoyage.org/wiki/Lisbon/Alfama', revision_id='5409288',
        retrieved_at='2026-12-01T14:58:40.358314+00:00'), 'Lisbon', 'Portugal', read_yaml('config/place_tags.yaml'), year=2026)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr('requests.Session.get', lambda *a, **k: pytest.fail('Network forbidden'))


def test_alfama_fixture_parses_see_eat_drink_buy_sleep_and_ignores_go():
    rows, stats = parse()
    assert Counter(row['category'] for row in rows) == {'see': 11, 'do': 1, 'eat': 11, 'drink': 3, 'buy': 1, 'sleep': 7}
    assert stats['listings_parsed'] == 34
    assert 'go' not in {row['category'] for row in rows}


def test_no_listing_without_name_survives():
    rows, stats = parse('*{{see|content=Synthetic}}\n* {{eat|name= }}')
    assert rows == [] and stats['rejected'] == {'missing_name': 2}


def test_missing_fields_are_null_not_invented():
    row = parse('*{{see|name=Synthetic}}')[0][0]
    for key in ('alt_name', 'address', 'lat', 'lon', 'url', 'phone', 'hours_text', 'description', 'wikidata_id', 'price_raw'):
        assert row[key] is None


def test_empty_content_sets_no_description_flag():
    row = parse('*{{see|name=Synthetic|content=}}')[0][0]
    assert row['description'] == '' and 'no_description' in row['flags']


def test_dead_link_clears_url_and_flags():
    row = parse('*{{see|name=Synthetic|url=https://example.invalid}} {{Dead link}}')[0][0]
    assert row['url'] is None and 'dead_link' in row['flags']


@pytest.mark.parametrize('raw,kind,minimum,maximum', [
    ('Free', 'free', '0', '0'), ('€4', 'listed', '4', '4'), ('{{EUR|15-35}}', 'range', '15', '35'),
    ('Mains €5-9 (May 2017)', 'range', '5', '9'), ('~ €20/person', 'listed', '20', '20'), ('Mid-range', 'tier_only', None, None)])
def test_price_parsing_known_strings(raw, kind, minimum, maximum):
    row = price(raw, year=2026)
    assert (row['price_kind'], row['price_min'], row['price_max']) == (kind, minimum, maximum)
    castelo = next(r for r in parse()[0] if r['name'] == 'Castelo de São Jorge')
    assert castelo['price_min'] == '15' and 'multiple_prices' in castelo['flags']


def test_price_unparseable_stays_unknown():
    assert price('Ask at counter')['price_kind'] == 'unknown'
    assert price('Free')['price_currency'] is None


def test_stale_price_flag():
    assert 'stale_price' in price('€5 (May 2017)', year=2026)['flags']
    assert 'stale_price' not in price('€5 (May 2017)', year=2020)['flags']


@pytest.mark.parametrize('raw,status', [
    ('Mon–Fri 10:00–12:30 & 13:30–17:30', 'parsed'), ('Tue Sat 06:00–17:00', 'parsed'),
    ('Thu-Sun 23:00-06:00', 'parsed'), ('Mar–Oct: daily 10:00–21:00, Nov–Feb daily 09:00–18:00', 'parsed'),
    ('Tue-Sun 10:00-17:00 (closed Mondays, shorter hours in winter)', 'partial')])
def test_hours_parsing_known_strings(raw, status):
    parsed = hours(raw)
    assert parsed['hours_status'] == status
    if raw.startswith('Tue Sat'):
        assert set(parsed['hours_json']['weekly']) == {'Tue', 'Sat'}
    if raw.startswith('Thu'):
        assert parsed['hours_json']['weekly']['Thu'][0]['overnight'] is True
    if raw.startswith('Mar'):
        assert len(parsed['hours_json']['seasons']) == 2
    if raw.startswith('Mon'):
        assert len(parsed['hours_json']['weekly']['Fri']) == 2


def test_unparsed_hours_never_open():
    for raw in (None, '', 'Ask operator'):
        assert is_open(hours(raw), 'Mon', '12:00') is None


def test_coordinate_fallback_order():
    base = parse('*{{see|name=Synthetic}}')[0][0]
    geo_calls = []
    def geo(query):
        geo_calls.append(query)
        return [{'lat': '38.7', 'lon': '-9.1'}]
    for listed, qid, wd, expected in [((38.7, -9.1), 'Q1', {}, 'listed'),
        ((None, None), 'Q1', {'Q1': (38.7, -9.1)}, 'wikidata'), ((None, None), None, {}, 'geocoded'),
        ((None, None), 'Q1', {}, 'none')]:
        row = dict(deepcopy(base), lat=listed[0], lon=listed[1], wikidata_id=qid)
        resolve(row, (38, 39, -10, -8), wd, geo, {})
        assert row['coord_quality'] == expected
    assert len(geo_calls) == 1


def test_nominatim_misses_are_cached(tmp_path, monkeypatch):
    monkeypatch.setenv('NOMINATIM_USER_AGENT', 'synthetic-test')
    calls = []
    session = SimpleNamespace(get=lambda *a, **k: calls.append(k) or SimpleNamespace(status_code=200, json=lambda: [], raise_for_status=lambda: None))
    first = Client(tmp_path, session, sleep=lambda seconds: None)
    assert first.geocode('Synthetic') == []
    assert Client(tmp_path, session).geocode('Synthetic') == []
    assert len(calls) == 1


def test_coordinates_reject_zero_zero():
    row = parse('*{{see|name=Synthetic|lat=0|long=0}}')[0][0]
    resolve(row, (-90, 90, -180, 180), {}, lambda q: pytest.fail('No geocode for listed coordinates'), {})
    assert row['lat'] is None and row['coord_quality'] == 'none' and 'out_of_area' in row['flags']


def test_neighborhood_corrected_for_far_listing():
    row = next(r for r in parse()[0] if r['name'] == 'Portuel Kosher Store')
    # Synthetic comparison center at the listing; no invented district attribution.
    point = (row['lat'], row['lon'])
    resolve(row, (38, 40, -10, -8), {}, lambda q: [], {'Synthetic nearer district': point})
    assert row['neighborhood_listed'] == 'Alfama'
    assert row['neighborhood_effective'] == 'Alfama'
    assert 'neighborhood_corrected' not in row['flags']
    # Synthetic far-center variation exercises the threshold, without editing the fixture.
    row['district_center'] = [38.6, -9.1]
    resolve(row, (38, 40, -10, -8), {}, lambda q: [], {'Synthetic nearer district': point})
    assert row['neighborhood_effective'] == 'Synthetic nearer district'
    assert 'neighborhood_corrected' in row['flags']


def test_place_id_is_stable():
    assert place_id('Lisbon', 'Alfama', 'Museu') == place_id('Lisbon', 'Alfama', 'Museu')
    assert place_id('Lisbon', 'Alfama', 'Museu') != place_id('Lisbon', 'Other', 'Museu')


def test_interest_tags_from_name_when_description_empty():
    row = parse('*{{see|name=Museu Synthetic|content=}}')[0][0]
    assert 'museum' in row['interest_tags'] and row['tags_confidence'] == 'name_only'


def test_synthetic_client_throttles_and_backs_off(tmp_path, monkeypatch):
    monkeypatch.setenv('NOMINATIM_USER_AGENT', 'synthetic-test')
    now = [100.0]
    starts = []
    statuses = iter([429, 200, 200])
    def sleep(seconds):
        now[0] += seconds
    def get(*a, **k):
        starts.append(now[0])
        return SimpleNamespace(status_code=next(statuses), headers={'Retry-After': '2'}, json=lambda: [], raise_for_status=lambda: None)
    client = Client(tmp_path, SimpleNamespace(get=get), clock=lambda: now[0], sleep=sleep)
    client.geocode('Synthetic one')
    client.geocode('Synthetic two')
    assert starts[1] - starts[0] >= 2 and starts[2] - starts[1] >= 1
    assert all(isinstance(json.loads(path.read_text()), list) for path in tmp_path.glob('*.json'))


def test_synthetic_city_pages_follow_continuation_skip_redirects_and_cache_revision(tmp_path):
    class WikiClient(Client):
        def wiki(self, **params):
            if params.get('list'):
                if 'apcontinue' not in params:
                    return {'query': {'allpages': [{'title': 'Lisbon/Synthetic district'}]}, 'continue': {'apcontinue': 'next'}}
                return {'query': {'allpages': [{'title': 'Lisbon/Synthetic redirect'}]}}
            title = params['titles']
            if title.endswith('redirect'):
                return {'query': {'pages': [{'title': title, 'redirect': True}]}}
            return {'query': {'pages': [{'title': title, 'revisions': [{'revid': 1,
                'slots': {'main': {'content': '{{see|name=Synthetic}}'}}}]}]}}
    pages = WikiClient(tmp_path).pages('Lisbon')
    assert [page['title'] for page in pages] == ['Lisbon', 'Lisbon/Synthetic district']
    assert len(list((tmp_path / 'revisions').glob('*/*.json'))) == 2


def test_synthetic_wikidata_batch_size_and_earth_only(tmp_path):
    class DataClient(Client):
        batches = []
        def get(self, service, params, **kwargs):
            self.batches.append(params['ids'].split('|'))
            return {'entities': {'Q1': {'claims': {'P625': [{'mainsnak': {'datavalue': {'value': {
                'latitude': 38.7, 'longitude': -9.1, 'globe': 'http://www.wikidata.org/entity/Q2'}}}}]}}}}
    client = DataClient(tmp_path)
    assert client.wikidata([f'Q{i}' for i in range(51)]) == {'Q1': (38.7, -9.1)}
    assert list(map(len, client.batches)) == [50, 1]


@pytest.mark.parametrize('status,payload,reason', [
    (503, {'error': {'code': 'maxlag', 'info': 'synthetic-private-detail'}}, 'maxlag'),
    (200, {'error': {'code': 'maxlag'}}, 'maxlag'),
    (429, {}, 'throttled'), (503, {}, 'server_error')])
def test_synthetic_retry_exhaustion_reports_safe_reason(tmp_path, monkeypatch, caplog, status, payload, reason):
    monkeypatch.setattr('backend.places.client.get_wikivoyage_user_agent', lambda: 'synthetic-test')
    sleeps = []
    attempts = []
    def get(*args, **kwargs):
        attempts.append(kwargs)
        return SimpleNamespace(status_code=status, headers={'Retry-After': '7'}, json=lambda: payload)
    client = Client(tmp_path, SimpleNamespace(get=get), clock=lambda: 100, sleep=sleeps.append)
    with pytest.raises(RuntimeError, match=f'reason={reason}'):
        client.get('data', {'synthetic': True})
    assert len(attempts) == 5
    assert len([delay for delay in sleeps if delay >= 7]) == 4
    assert 'synthetic-private-detail' not in caplog.text
    assert not list(tmp_path.glob('*.json'))


def test_synthetic_maxlag_recovers_then_uses_cached_success(tmp_path, monkeypatch):
    monkeypatch.setattr('backend.places.client.get_wikivoyage_user_agent', lambda: 'synthetic-test')
    responses = iter([{'error': {'code': 'maxlag'}}, {'entities': {}}])
    calls, sleeps = [], []
    def get(*args, **kwargs):
        calls.append(kwargs)
        return SimpleNamespace(status_code=200, headers={}, json=lambda: next(responses), raise_for_status=lambda: None)
    client = Client(tmp_path, SimpleNamespace(get=get), clock=lambda: 100, sleep=sleeps.append)
    assert client.get('data', {'synthetic': True}) == {'entities': {}}
    assert client.get('data', {'synthetic': True}) == {'entities': {}}
    assert len(calls) == 2 and 5 in sleeps

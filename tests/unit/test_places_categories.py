"""Synthetic category, fallback and coverage examples; no network or model calls."""
from types import SimpleNamespace

import pytest

from backend.places.coordinates import resolve
from backend.places.ingest import report_for
from test_places import parse


@pytest.mark.parametrize('text,category,practical', [
    ('==Cope==\n{{listing|name=Synthetic Embassy}}', 'other', True),
    ('==Cope==\n{{listing|name=Synthetic Museum|type=see}}', 'see', False),
    ('==See==\n{{listing|name=Synthetic Museum}}', 'see', False),
    ('==See==\n===Museums===\n{{listing|name=Synthetic Museum}}', 'see', False),
    ('==See==\n{{listing|name=Synthetic Desk|type=information}}', 'other', True),
    ('==See==\n==Cope==\n{{listing|name=Synthetic Desk}}', 'other', True),
])
def test_generic_listing_category(text, category, practical):
    row = parse(text)[0][0]
    assert row['category'] == category
    assert ('practical_info' in row['flags']) == practical


def test_geocode_retries_name_city_after_address_miss():
    row = parse('{{see|name=Synthetic Museum|address=Synthetic Street}}')[0][0]
    calls = []
    def geo(query):
        calls.append(query)
        return [] if len(calls) == 1 else [{'lat': '38.71', 'lon': '-9.13'}]
    resolve(row, (38, 39, -10, -8), {}, geo, {})
    assert calls == ['Synthetic Museum, Synthetic Street, Lisbon', 'Synthetic Museum, Lisbon']
    assert row['coord_source'] == 'nominatim' and row['coord_quality'] == 'geocoded'


@pytest.mark.parametrize('coordinates', [{}, {'Q1': (0, 0)}])
def test_successful_wikidata_read_without_usable_point_can_geocode(coordinates):
    row = parse('{{see|name=Synthetic Museum|wikidata=Q1}}')[0][0]
    resolve(row, (38, 39, -10, -8), coordinates,
            lambda q: [{'lat': '38.71', 'lon': '-9.13'}], {}, wikidata_read_ids={'Q1'})
    assert row['coord_source'] == 'nominatim' and row['coord_quality'] == 'geocoded'


def test_unread_wikidata_never_triggers_geocoding():
    row = parse('{{see|name=Synthetic Museum|wikidata=Q1}}')[0][0]
    resolve(row, (38, 39, -10, -8), {}, lambda q: pytest.fail('Unread entity'), {})
    assert row['lat'] is None


def test_geocode_retry_preserves_bbox_and_stops_after_two_misses():
    for final in ([], [{'lat': '40', 'lon': '-9'}]):
        row = parse('{{see|name=Synthetic Museum|address=Synthetic Street}}')[0][0]
        calls = []
        def geo(query, calls=calls, final=final):
            calls.append(query)
            return [] if len(calls) == 1 else final
        resolve(row, (38, 39, -10, -8), {}, geo, {})
        assert len(calls) == 2 and row['lat'] is None and row['coord_source'] is None


@pytest.mark.parametrize('center,inferred', [((38.71, -9.13), True), ((38.9, -9.13), False)])
def test_main_city_neighborhood_inferred_only_within_two_km(center, inferred):
    row = parse('{{see|name=Synthetic Museum|lat=38.71|long=-9.13}}')[0][0]
    row.update(source_title='Lisbon', neighborhood_listed=None, neighborhood_effective=None)
    resolve(row, (38, 39, -10, -8), {}, lambda q: pytest.fail('Listed point'), {'Synthetic District': center})
    assert row['neighborhood_effective'] == ('Synthetic District' if inferred else None)
    assert ('neighborhood_inferred' in row['flags']) == inferred
    assert row['neighborhood_listed'] is None


def test_category_coordinate_and_plannable_coverage():
    rows = parse('{{see|name=Synthetic Museum|lat=38.7|long=-9.1}}\n{{eat|name=Synthetic Cafe}}\n{{sleep|name=Synthetic Hotel}}\n{{listing|name=Synthetic Desk}}')[0]
    report = report_for(rows, SimpleNamespace(lag_observations=[]), 'Lisbon')
    assert report['categories'] == {'see': 1, 'eat': 1, 'sleep': 1, 'other': 1}
    assert report['category_coordinate_coverage']['see'] == dict(places=1, with_coordinates=1, coverage=1)
    assert report['category_coordinate_coverage']['other']['coverage'] == 0
    assert report['plannable_places'] == 2 and report['plannable_with_coordinates'] == 1
    assert report['plannable_coverage'] == 0.5
    assert report_for([], SimpleNamespace(lag_observations=[]), 'Lisbon')['plannable_coverage'] is None


def test_successful_wikidata_read_ignores_malformed_p625(tmp_path):
    from backend.places.client import Client
    class SyntheticClient(Client):
        def get(self, service, params, **kwargs):
            return {'entities': {'Q1': {'claims': {'P625': [
                {'mainsnak': {'datavalue': {'value': {'globe': 'http://www.wikidata.org/entity/Q2'}}}},
                {'mainsnak': {'datavalue': {'value': 'invalid'}}},
            ]}}}}
    assert SyntheticClient(tmp_path).wikidata(['Q1']) == {}


def test_snapshot_reports_aggregates_without_listing_details(monkeypatch, capsys):
    import json
    from contextlib import nullcontext
    from scripts.places_snapshot import main
    rows = parse('{{see|name=Synthetic Private Listing|lat=38.7|long=-9.1}}')[0]
    connection = SimpleNamespace(execute=lambda query: SimpleNamespace(mappings=lambda: rows))
    monkeypatch.setattr('backend.db.connect.engine', SimpleNamespace(connect=lambda: nullcontext(connection)))
    monkeypatch.setattr('sys.argv', ['places_snapshot'])
    main()
    output = capsys.readouterr().out
    assert 'Synthetic Private Listing' not in output
    assert json.loads(output)['plannable_coverage'] == 1

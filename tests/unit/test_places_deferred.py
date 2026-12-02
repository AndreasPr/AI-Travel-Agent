"""Synthetic deferred-service scenarios; no HTTP, database or model calls."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from backend.places.client import Client, ServiceUnavailable
from backend.places.ingest import ingest, enrich_rows, report_for, print_report
from backend.rag.config import read_yaml
from test_places import parse


class SyntheticClient:
    lag_observations = []
    def __init__(self):
        self.geocoded = []
        self.requested = []
        self.fail = True
    def pages(self, city):
        return [dict(title='Lisbon/Alfama', text='{{see|name=Synthetic Museum|wikidata=Q1}}',
                     url='https://example.invalid/synthetic', revision_id='synthetic', retrieved_at='2026-12-01T00:00:00+00:00')]
    def bounds(self, *args):
        return (38, 39, -10, -8)
    def wikidata(self, ids):
        self.requested.append(ids)
        if self.fail:
            error = ServiceUnavailable('Synthetic persistent maxlag')
            error.pending_ids = ids
            raise error
        return {key: (38.7, -9.1) for key in ids}
    def geocode(self, query):
        self.geocoded.append(query)
        return [{'lat': '38.7', 'lon': '-9.1'}]


def ingest_synthetic(monkeypatch, allow=False):
    saved = []
    monkeypatch.setattr('backend.places.ingest.upsert', lambda connection, rows: saved.extend(deepcopy(rows)))
    client = SyntheticClient()
    embedder = SimpleNamespace(encode=lambda texts: [[0.1]*384 for _ in texts])
    report = ingest('Lisbon', client, embedder, None, read_yaml('config/places.yaml'),
                    read_yaml('config/place_tags.yaml'), allow_deferred_wikidata=allow)
    return saved, report, client


def test_default_mode_fails_when_wikidata_lag_persists(monkeypatch):
    with pytest.raises(ServiceUnavailable):
        ingest_synthetic(monkeypatch)


def test_deferred_mode_saves_places_and_flags_them(monkeypatch):
    saved, report, _ = ingest_synthetic(monkeypatch, True)
    assert len(saved) == 1 and saved[0]['coord_quality'] == 'none'
    assert saved[0]['lat'] is None and saved[0]['lon'] is None
    assert 'wikidata_deferred' in saved[0]['flags']
    assert report['deferred_places'] == 1 and report['reason']


def test_deferred_places_are_not_geocoded(monkeypatch):
    _, _, client = ingest_synthetic(monkeypatch, True)
    assert client.geocoded == []


def test_enrich_resolves_flags_and_then_geocodes_remaining(monkeypatch):
    rows, _, client = ingest_synthetic(monkeypatch, True)
    rows.append(parse('{{see|name=Synthetic Food}}')[0][0])
    client.fail = False
    changed, reason = enrich_rows(rows, 'Lisbon', client)
    assert len(changed) == 2 and reason is None
    assert rows[0]['coord_quality'] == 'wikidata' and 'wikidata_deferred' not in rows[0]['flags']
    assert rows[1]['coord_quality'] == 'geocoded'
    assert len(client.geocoded) == 1
    before = deepcopy(rows)
    assert enrich_rows(rows, 'Lisbon', client) == ([], None)
    assert rows == before and client.requested == [['Q1'], ['Q1']]


def test_wikidata_maxlag_is_configured_separately(tmp_path):
    class Capturing(Client):
        def get(self, service, params, **kwargs):
            self.seen.append((service, params))
            return {'entities': {}}
    client = Capturing(tmp_path, settings={'maxlag': {'wikivoyage': 5, 'wikidata': 30}})
    client.seen = []
    client.wiki(action='query')
    client.wikidata(['Q1'])
    assert [params['maxlag'] for _, params in client.seen] == [5, 30]


def test_report_marks_incomplete(monkeypatch, capsys):
    _, report, _ = ingest_synthetic(monkeypatch, True)
    assert report['complete'] is False and report['coordinate_coverage_final'] is False
    print_report(report)
    assert 'INCOMPLETE: 1 places awaiting Wikidata enrichment' in capsys.readouterr().out


def test_maxlag_error_type_is_logged_and_reported(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr('backend.places.client.get_wikivoyage_user_agent', lambda: 'synthetic-test')
    payload = {"error":{"code":"maxlag","type":"wikibase-queryservice","host":"wdqs1013","lag":9.08,"queryserviceLag":545}}
    session = SimpleNamespace(get=lambda *args, **kwargs: SimpleNamespace(status_code=200, headers={}, json=lambda: payload))
    client = Client(tmp_path, session, clock=lambda: 100, sleep=lambda seconds: None)
    with pytest.raises(ServiceUnavailable):
        client.wikidata(['Q1'])
    report = report_for([], client, 'Lisbon')
    assert report['max_observed_lag'] == 9.08
    assert report['lag_observations'][0] == dict(service='data', lag=9.08, type='wikibase-queryservice', host='wdqs1013', queryserviceLag=545)
    assert 'observed_lag=9.08 type=wikibase-queryservice host=wdqs1013' in caplog.text


def test_synthetic_valid_listed_coordinates_survive_deferral(monkeypatch):
    original = SyntheticClient.pages
    def pages(self, city):
        values = original(self, city)
        values[0]['text'] += '\n{{see|name=Synthetic Listed|lat=38.7|long=-9.1|wikidata=Q2}}'
        return values
    monkeypatch.setattr(SyntheticClient, 'pages', pages)
    rows, report, client = ingest_synthetic(monkeypatch, True)
    listed = next(row for row in rows if row['name'] == 'Synthetic Listed')
    assert listed['coord_quality'] == 'listed' and 'wikidata_deferred' not in listed['flags']
    assert client.requested == [['Q1']] and report['deferred_places'] == 1


def test_synthetic_enrichment_outage_preserves_flags(monkeypatch):
    rows, _, client = ingest_synthetic(monkeypatch, True)
    before = deepcopy(rows)
    changed, reason = enrich_rows(rows, 'Lisbon', client)
    assert changed == [] and reason and rows == before
    assert client.geocoded == []


def test_synthetic_success_without_coordinate_is_not_a_deferred_outage(monkeypatch):
    rows, _, client = ingest_synthetic(monkeypatch, True)
    client.wikidata = lambda ids: {}
    changed, reason = enrich_rows(rows, 'Lisbon', client)
    assert len(changed) == 1 and reason is None
    assert rows[0]['coord_quality'] == 'geocoded' and 'wikidata_deferred' not in rows[0]['flags']
    assert client.geocoded == ['Synthetic Museum, Lisbon']
    assert report_for(rows, client, 'Lisbon')['complete'] is True

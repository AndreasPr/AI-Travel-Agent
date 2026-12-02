"""Operator-run Lisbon-first ingestion; statistics never stand in for review."""
import argparse
import json
from collections import Counter
from datetime import datetime, timezone

from backend.rag.config import read_yaml, read_city_country_map, CONFIG_DIR
from backend.places.client import Client, ServiceUnavailable
from backend.places.parser import parse_page, page_center, embedding_text
from backend.places.coordinates import resolve, valid
from backend.places.storage import upsert


def ingest(city, client, embedder, connection, settings, tag_config, *, allow_deferred_wikidata=False):
    countries = read_city_country_map()
    if city not in countries or city not in settings['approved_cities']:
        raise ValueError('City is not approved for ingestion; review Lisbon before adding another city')
    pages = client.pages(city)
    bounds = client.bounds(city, countries[city])
    centers = {page['title'].split('/', 1)[1]: page_center(page['text']) for page in pages
               if '/' in page['title'] and page_center(page['text'])}
    rows, rejected, parsed = [], Counter(), 0
    for page in pages:
        values, stats = parse_page(page, city, countries[city], tag_config, stale_years=settings['stale_price_years'])
        rows.extend(values)
        parsed += stats['listings_parsed']
        rejected.update(stats['rejected'])
    ids = [row['wikidata_id'] for row in rows if row['wikidata_id'] and not valid((row['lat'], row['lon']), bounds)]
    pending, reason = set(), None
    try:
        coordinates = client.wikidata(ids) if ids else {}
    except ServiceUnavailable as exc:
        if not allow_deferred_wikidata:
            raise
        coordinates = exc.coordinates
        pending = set(exc.pending_ids or ids)
        reason = str(exc)
    kept = {}
    for row in rows:
        resolve(row, bounds, coordinates, client.geocode, centers, wikidata_read_ids=set(ids) - pending)
        if row['wikidata_id'] in pending and row['coord_quality'] == 'none':
            row['flags'].append('wikidata_deferred')
        if row['id'] in kept:
            rejected['duplicate_identity'] += 1
            continue
        kept[row['id']] = row
    rows = list(kept.values())
    embed_rows(rows, embedder, settings)
    upsert(connection, rows)
    return report_for(rows, client, city, pages_fetched=len(pages), listings_parsed=parsed, rejected=dict(rejected), reason=reason)


def report_for(rows, client, city, **extra):
    total = len(rows)
    def share(predicate):
        return sum(bool(predicate(row)) for row in rows) / total if total else None
    deferred = sum('wikidata_deferred' in row['flags'] for row in rows)
    observations = getattr(client, 'lag_observations', [])
    maximum = max((row['lag'] for row in observations if row['lag'] is not None), default=None)
    def coverage(items):
        count = sum(valid((row['lat'], row['lon']), (-90, 90, -180, 180)) for row in items)
        return dict(places=len(items), with_coordinates=count, coverage=count / len(items) if items else None)
    per_category = {category: coverage([row for row in rows if row['category'] == category])
                    for category in sorted({row['category'] for row in rows})}
    plannable = coverage([row for row in rows if row['category'] in {'see', 'do', 'eat', 'drink', 'buy'}])
    return dict(city=city, places_kept=total, complete=not deferred, deferred_places=deferred,
        coordinate_coverage_final=not deferred, max_observed_lag=maximum, lag_observations=observations, **extra,
        categories=dict(Counter(row['category'] for row in rows)),
        category_coordinate_coverage=per_category, plannable_coverage=plannable['coverage'],
        plannable_places=plannable['places'], plannable_with_coordinates=plannable['with_coordinates'],
        places_with_neighborhood=sum(bool(row['neighborhood_effective']) for row in rows),
        coord_quality={quality: share(lambda row, quality=quality: row['coord_quality'] == quality) for quality in ('listed', 'wikidata', 'geocoded', 'none')},
        parsed_price=share(lambda row: row['price_kind'] in {'free', 'listed', 'range'}),
        parsed_hours=share(lambda row: row['hours_status'] == 'parsed'),
        **{flag: share(lambda row, flag=flag: flag in row['flags']) for flag in ('no_description', 'neighborhood_corrected', 'dead_link')})


def embed_rows(rows, embedder, settings):
    size = settings['embedding_batch_size']
    for offset in range(0, len(rows), size):
        batch = rows[offset:offset+size]
        vectors = embedder.encode([embedding_text(row) for row in batch])
        if len(vectors) != len(batch) or any(len(vector) != 384 for vector in vectors):
            raise ValueError('Embedding count or dimension mismatch')
        for row, vector in zip(batch, vectors, strict=True):
            row['embedding'] = vector.tolist() if hasattr(vector, 'tolist') else vector


def enrich(city, client, embedder, connection, settings):
    from sqlalchemy import select
    from backend.places.storage import places
    if city not in settings['approved_cities'] or city not in read_city_country_map():
        raise ValueError('City is not approved for enrichment')
    rows = [dict(row) for row in connection.execute(select(places).where(places.c.city == city)).mappings()]
    if not rows:
        raise ValueError('No stored places; ingest the city first')
    changed, reason = enrich_rows(rows, city, client)
    embed_rows(changed, embedder, settings)
    upsert(connection, changed)
    return report_for(rows, client, city, reason=reason, operation='enrich', updated_places=len(changed))


def enrich_rows(rows, city, client):
    targets = [row for row in rows if 'wikidata_deferred' in row['flags']]
    geocoding = [row for row in rows if not row['wikidata_id'] and row['lat'] is None and row['lon'] is None]
    if not targets and not geocoding:
        return [], None
    bounds = client.bounds(city, read_city_country_map()[city])
    centers = {row['neighborhood_listed']: row['district_center'] for row in rows if row['neighborhood_listed'] and row['district_center']}
    ids = sorted({row['wikidata_id'] for row in targets if row['wikidata_id']})
    pending, reason = set(), None
    try:
        coordinates = client.wikidata(ids) if ids else {}
    except ServiceUnavailable as exc:
        coordinates, pending, reason = exc.coordinates, set(exc.pending_ids or ids), str(exc)
    changed = []
    for row in targets:
        if row['wikidata_id'] in pending:
            continue
        resolve(row, bounds, coordinates, client.geocode, centers, wikidata_read_ids=set(ids) - pending)
        # A successful entity read with no usable P625 is resolved absence, not deferral.
        row['flags'] = [flag for flag in row['flags'] if flag != 'wikidata_deferred']
        changed.append(row)
    for row in geocoding:
        resolve(row, bounds, {}, client.geocode, centers)
        if row not in changed:
            changed.append(row)
    return changed, reason


def print_report(report):
    if report.get('complete') is False:
        print(f"INCOMPLETE: {report['deferred_places']} places awaiting Wikidata enrichment")
        print('Coordinate coverage is provisional, not final.')
    print(json.dumps(report, indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--city', default='Lisbon')
    parser.add_argument('--stats', action='store_true')
    parser.add_argument('--enrich', action='store_true')
    parser.add_argument('--allow-deferred-wikidata', action='store_true')
    args = parser.parse_args()
    settings = read_yaml(CONFIG_DIR / 'places.yaml')
    client = Client(settings=settings)
    report_dir = client.cache / 'reports'
    if args.stats:
        for path in sorted(report_dir.glob('*.json')):
            print_report(json.loads(path.read_text()))
        if not list(report_dir.glob('*.json')):
            print('No completed ingestion reports; run make places-ingest CITY=Lisbon')
        return
    from backend.db.connect import engine
    from backend.rag.embeddings import LocalEmbedder
    with engine.begin() as connection:
        if args.enrich:
            report = enrich(args.city, client, LocalEmbedder(), connection, settings)
        else:
            report = ingest(args.city, client, LocalEmbedder(), connection, settings,
                            read_yaml(CONFIG_DIR / 'place_tags.yaml'), allow_deferred_wikidata=args.allow_deferred_wikidata)
    report_path = report_dir / f'{args.city}.json'
    if args.enrich and report_path.exists():
        previous = json.loads(report_path.read_text())
        observations = previous.get('lag_observations', []) + report['lag_observations']
        report = {**previous, **report, 'lag_observations': observations}
        report['max_observed_lag'] = max((row['lag'] for row in observations if row.get('lag') is not None), default=None)
    report['completed_at'] = datetime.now(timezone.utc).isoformat()
    report_dir.mkdir(exist_ok=True)
    (report_dir / f'{args.city}.json').write_text(json.dumps(report, indent=2))
    print_report(report)


if __name__ == '__main__':
    main()

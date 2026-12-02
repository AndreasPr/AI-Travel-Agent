"""Parse attributed listing templates without manufacturing missing fields."""
import hashlib
import re
import unicodedata
from collections import Counter

import mwparserfromhell
from mwparserfromhell.nodes import Heading, Template, Text

from backend.places.parsing import plain, price, hours

ACTIVITY_CATEGORIES = {'see', 'do', 'eat', 'drink', 'buy', 'sleep'}
CATEGORIES = ACTIVITY_CATEGORIES | {'listing'}


def place_id(city, neighborhood, name):
    values = [unicodedata.normalize('NFC', value or '').strip().casefold() for value in (city, neighborhood, name)]
    return hashlib.sha256('|'.join(values).encode()).hexdigest()


def tags(category, name, description, config):
    text = (name + ' ' + (description or '')).casefold()
    found = set(config['categories'].get(category, []))
    for tag, words in config['keywords'].items():
        if any(re.search(r'(?<!\w)' + re.escape(word.casefold()) + r'(?!\w)', text) for word in words):
            found.add(tag)
    return sorted(found), 'description' if description else 'name_only'


def page_center(wikitext):
    templates = mwparserfromhell.parse(wikitext).filter_templates()
    geo = [template for template in templates if str(template.name).strip().casefold() == 'geo']
    selected = geo or [template for template in templates if str(template.name).strip().casefold() == 'mapframe']
    for template in selected:
        if str(template.name).strip().casefold() in {'geo', 'mapframe'}:
            try:
                lat = float(str(template.get('1').value))
                lon = float(str(template.get('2').value))
                if -90 <= lat <= 90 and -180 <= lon <= 180 and (lat, lon) != (0, 0):
                    return [lat, lon]
            except (ValueError, TypeError):
                pass
    return None


def parse_page(page, city, country, tag_config, *, year=None, stale_years=3):
    code = mwparserfromhell.parse(page['text'])
    neighborhood = page['title'].split('/', 1)[1] if '/' in page['title'] else None
    center = page_center(page['text'])
    places, rejected = [], Counter()
    heading, previous = None, None
    parsed = 0
    headings = []
    for node in code.nodes:
        if isinstance(node, Heading):
            heading, previous = plain(str(node.title)), None
            headings = [(level, title) for level, title in headings if level < node.level]
            headings.append((node.level, (heading or "").strip().casefold()))
        elif isinstance(node, Template):
            category = str(node.name).strip().casefold()
            if category == 'dead link' and previous is not None:
                previous['url'] = None
                previous['flags'].append('dead_link')
                continue
            previous = None
            if category not in CATEGORIES:
                continue
            parsed += 1
            fields = {str(p.name).strip().casefold(): str(p.value).strip() for p in node.params}
            if category == 'listing':
                declared = (plain(fields.get('type')) or '').strip().casefold()
                category = (declared if declared in ACTIVITY_CATEGORIES else 'other') if declared else next(
                    (title for _, title in reversed(headings) if title in ACTIVITY_CATEGORIES), 'other')
            name = plain(fields.get('name'))
            if not name:
                rejected['missing_name'] += 1
                continue
            tier = heading if category in {'eat', 'sleep'} and heading and heading.casefold() in {'budget', 'mid-range', 'splurge'} else None
            row = dict(id=place_id(city, neighborhood, name), city=city, country=country,
                       neighborhood_listed=neighborhood, neighborhood_effective=neighborhood,
                       district_center=center, category=category, name=name, coord_source=None, coord_quality='none',
                       source_title=page['title'], source_url=page['url'], source_revision_id=str(page['revision_id']),
                       license='CC BY-SA 4.0', retrieved_at=page['retrieved_at'], flags=['practical_info'] if category == 'other' else [])
            for source, target in [('alt', 'alt_name'), ('address', 'address'), ('url', 'url'), ('phone', 'phone'),
                                   ('wikidata', 'wikidata_id'), ('lastedit', 'last_edit'), ('content', 'description'), ('hours', 'hours_text')]:
                value = plain(fields.get(source))
                row[target] = value if source == 'content' else value or None
            if row['description'] == '':
                row['flags'].append('no_description')
            for source, target in [('lat', 'lat'), ('long', 'lon')]:
                try:
                    row[target] = float(fields[source])
                except (KeyError, ValueError):
                    row[target] = None
            for derived in (price(fields.get('price'), tier, year=year, stale_years=stale_years), hours(fields.get('hours'))):
                row['flags'].extend(derived.pop('flags'))
                row.update(derived)
            row['interest_tags'], row['tags_confidence'] = tags(category, name, row['description'], tag_config)
            places.append(row)
            previous = row
        elif not isinstance(node, Text) or str(node).strip():
            previous = None
    return places, dict(listings_parsed=parsed, rejected=dict(rejected))


def embedding_text(row):
    return (f"{row['city']} > {row['neighborhood_effective'] or ''} > {row['category']}: {row['name']}"
            + (f" ({row['alt_name']})" if row['alt_name'] else '')
            + f". {(row['description'] or '')[:600]}. Hours: {row['hours_text'] or ''}. Price: {row['price_raw'] or row['price_tier'] or ''}.")

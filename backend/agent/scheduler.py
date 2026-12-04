"""Pure deterministic clustering and conservative wall-clock scheduling."""
from datetime import date, datetime, time, timedelta
import math
import re
import unicodedata

from backend.rag.config import CONFIG_DIR, read_yaml
from types import SimpleNamespace

from backend.places.parsing import hours, is_open
from backend.tools.validator import haversine_km

LOCATED = {'listed', 'wikidata', 'geocoded'}
DURATIONS = {'see': 90, 'do': 120, 'eat': 75, 'drink': 60, 'buy': 45}


def located(row):
    return row.get('coord_quality') in LOCATED and row.get('lat') is not None and row.get('lon') is not None


def distance(a, b):
    return haversine_km(SimpleNamespace(lat=a['lat'], lon=a['lon']), SimpleNamespace(lat=b['lat'], lon=b['lon']))


def centroid(rows):
    rows = [row for row in rows if located(row)]
    return {'lat': sum(r['lat'] for r in rows) / len(rows), 'lon': sum(r['lon'] for r in rows) / len(rows)} if rows else None


def travel(a, b):
    if a is None or not located(a) or not located(b):
        return 0, 'walking'
    km = distance(a, b)
    return math.ceil(km / (4.5 if km <= 1.5 else 18) * 60 + 10), 'walking' if km <= 1.5 else 'transit'


def cluster(rows, days):
    """Balanced nearest-neighbour clusters; null locations are allocated last."""
    remaining = [r for r in rows if located(r)]
    unlocated = [r for r in rows if not located(r)]
    center = centroid(remaining)
    sizes = [len(rows) // days] * days
    order = [*range(1, days-1), 0, days-1] if days > 1 else [0]
    for i in order[:len(rows) % days]:
        sizes[i] += 1
    groups = []
    for size in sizes:
        group = []
        while remaining and len(group) < size:
            anchor = centroid(group) or center
            chosen = min(remaining, key=lambda r: (distance(anchor, r), r['place_id']))
            group.append(chosen)
            remaining.remove(chosen)
        while unlocated and len(group) < size:
            group.append(unlocated.pop(0))
        groups.append(group)
    return groups


def duration(row):
    return 120 if 'museum' in row.get('interest_tags', []) else DURATIONS[row['category']]


def slot_for(row):
    if row['category'] == 'eat':
        return 'dinner' if row.get('slot') == 'dinner' else 'lunch'
    if row['category'] == 'drink':
        return 'evening'
    return row.get('slot', 'morning') if row.get('slot') not in {'lunch', 'dinner'} else 'morning'


def default_window(row):
    settings = read_yaml(CONFIG_DIR / 'places.yaml')['scheduling']['windows']
    slot = slot_for(row)
    key = slot if slot in {'lunch', 'dinner', 'evening'} else row['category']
    values = settings[key]
    return tuple(int(value[:2])*60 + int(value[3:]) for value in values)


def window(row):
    if row['category'] in {'eat', 'drink'} or hours(row.get('hours_text'))['hours_status'] != 'parsed':
        return default_window(row)
    return 8*60, 22*60


def collapse_complexes(rows):
    """Collapse only grounded non-meal aliases, retaining retrieval rank."""
    def normalized(name):
        return ' '.join(re.findall(r'\w+', ''.join(c for c in unicodedata.normalize('NFKD', name.casefold()) if not unicodedata.combining(c))))
    kept, dropped = [], []
    for row in sorted(rows, key=lambda r: -float(r.get('score', 0))):
        match = None
        if row['category'] != 'eat':
            for other in kept:
                if other['category'] == 'eat':
                    continue
                left, right = normalized(row['name']), normalized(other['name'])
                shared = {w for w in left.split() if len(w) >= 5 and w.isalpha()} & set(right.split())
                same_id = row.get('wikidata_id') and row.get('wikidata_id') == other.get('wikidata_id')
                if same_id or (located(row) and located(other) and distance(row, other) <= .15
                               and (shared or (left and right and (left in right or right in left)))):
                    match = other
                    break
        if match:
            dropped.append({'dropped_alias': row.get('alias', row['place_id']), 'kept_alias': match.get('alias', match['place_id'])})
        else:
            kept.append(row)
    return kept, dropped


def fits_hours(row, start, end):
    parsed = hours(row.get('hours_text'))
    values = [is_open(parsed, start.date(), (start + timedelta(minutes=i)).time())
              for i in range(int((end-start).total_seconds() // 60))]
    return False if False in values else True if values and all(v is True for v in values) else None


def schedule_day(rows, day, currency, overall_center, *, hotel=None):
    pending = [dict(row) for row in rows]
    meals = 0
    for row in pending:
        if row['category'] == 'eat':
            row['slot'] = row.get('slot') if row.get('slot') in {'lunch', 'dinner'} else ('lunch' if meals == 0 else 'dinner')
            meals += 1
    items, issues = [], []
    cursor = datetime.combine(day, time(8, 15) if hotel else time(8))
    previous = hotel_anchor(hotel)
    anchor = centroid(rows)
    while pending:
        options = []
        for row in pending:
            # Unlocated visits cannot interrupt a route with verified coordinates.
            if not located(row) and any(located(r) for r in pending):
                continue
            minutes, mode = travel(previous, row)
            earliest, latest = window(row)
            if row['category'] != 'eat' and any(r['category'] == 'eat' and r.get('slot') == 'dinner' for r in pending):
                latest = min(latest, 18*60+30)
            start = max(cursor + timedelta(minutes=minutes), datetime.combine(day, time()) + timedelta(minutes=earliest))
            finish = datetime.combine(day, time()) + timedelta(minutes=latest)
            while start + timedelta(minutes=duration(row)) <= finish:
                end = start + timedelta(minutes=duration(row))
                known = fits_hours(row, start, end)
                if known is None:
                    low, high = default_window(row)
                    midnight = datetime.combine(day, time())
                    if start < midnight + timedelta(minutes=low):
                        start = midnight + timedelta(minutes=low)
                        continue
                    if end > midnight + timedelta(minutes=high):
                        break
                if known is not False:
                    origin = previous or overall_center or anchor
                    proximity = distance(origin, row) if origin and located(row) else 0
                    options.append((start, proximity, row['place_id'], row, end, known, minutes, mode))
                    break
                start += timedelta(minutes=5)
        if not options:
            issues.extend(dict(name='hours_conflict', severity='error', item_ids=[r['place_id']],
                               message=f"{r['name']}: no feasible opening/visiting slot on {day}.") for r in pending)
            break
        # Do not consume a meal's last feasible window with a flexible visit.
        meals_due = [o for o in options if o[3]['category'] in {'eat', 'drink'}]
        flexible = [o for o in options if o[3]['category'] not in {'eat', 'drink'}]
        if meals_due and flexible:
            urgent = [meal for meal in meals_due if any(
                other[4] + timedelta(minutes=travel(other[3], meal[3])[0] + duration(meal[3])) >
                datetime.combine(day, time()) + timedelta(minutes=window(meal[3])[1]) for other in flexible)]
            if urgent:
                options = urgent
        # Earliest feasible slots reserve lunch/dinner; proximity breaks ties.
        start, _, _, row, end, known, minutes, mode = min(options, key=lambda value: value[:3])
        pending.remove(row)
        item = dict(id=f"{day}:{row['place_id']}", place_id=row['place_id'], start=start.isoformat(), end=end.isoformat(),
                    place=row['name'], category=row['category'], cost=None, currency=currency,
                    chunk_ids=[], tool_result_ids=[row['_result_id']], duration_assumed=True,
                    hours_status='known' if known is True else 'unknown', travel_minutes=minutes,
                    travel_mode=mode, travel_estimate='estimated, not routed', flags=list(row.get('_schedule_flags', [])))
        if located(row):
            item.update(coords={'lat': row['lat'], 'lon': row['lon']}, coord_tool_result_id=row['_result_id'])
        else:
            item['flags'].append('approximate_location')
        items.append(item)
        cursor, previous = end, row
    return items, issues


def schedule(rows, dates, currency, *, hotel=None, seed=0, eat_pool=None, interests=()):
    """No model calls. Seed selects deterministic cluster order during repair."""
    assert all(r['category'] in DURATIONS for r in rows), 'Only activity categories can be scheduled'
    dates = [date.fromisoformat(d) if isinstance(d, str) else d for d in dates]
    groups = cluster([r for r in rows if r['category'] != 'eat'], len(dates))
    if seed:
        shift = seed % len(groups)
        groups = groups[shift:] + groups[:shift]
    center = centroid([r for r in rows if r['category'] != 'eat'])
    # Spread requested interests without moving meals into geographic clusters.
    if len(dates) <= 5:
        for tag in interests:
            for group in groups:
                if any(tag in r.get('interest_tags', []) for r in group):
                    continue
                donor = next((g for g in groups if sum(tag in r.get('interest_tags', []) for r in g) > 1), None)
                if donor:
                    row = next(r for r in donor if tag in r.get('interest_tags', []))
                    replacement = next((r for r in group if not (set(interests) & set(r.get('interest_tags', [])))), None)
                    donor.remove(row)
                    group.append(row)
                    if replacement:
                        group.remove(replacement)
                        donor.append(replacement)
    # Exchange visits when their assigned day is explicitly closed, preserving balance.
    def usable(row, day):
        low, high = window(row)
        return any(fits_hours(row, datetime.combine(day, time()) + timedelta(minutes=m),
                             datetime.combine(day, time()) + timedelta(minutes=m+duration(row))) is not False
                   for m in range(low, high-duration(row)+1, 15))
    for i, group in enumerate(groups):
        for j, row in enumerate(list(group)):
            if usable(row, dates[i]):
                continue
            swapped = False
            for k, other in enumerate(groups):
                if k == i or not usable(row, dates[k]):
                    continue
                for n, replacement in enumerate(other):
                    if usable(replacement, dates[i]):
                        group[j], other[n] = replacement, row
                        swapped = True
                        break
                if swapped:
                    break
    selected_eats = {r['place_id'] for r in rows if r['category'] == 'eat'}
    eats = {r['place_id']: r for r in (eat_pool or []) if r['category'] == 'eat'}
    eats.update({r['place_id']: r for r in rows if r['category'] == 'eat'})
    references = []
    for day, group in zip(dates, groups, strict=True):
        preliminary, _ = schedule_day(group, day, currency, center)
        by_id = {r['place_id']: r for r in group}
        ordered = [by_id[item['place_id']] for item in preliminary if item['category'] != 'drink']
        midday = next((by_id[item['place_id']] for item in preliminary if item['start'][11:16] >= '12:00' and item['category'] != 'drink'), None)
        references.append((midday or (ordered[len(ordered)//2] if ordered else None), ordered[-1] if ordered else None))

    def meal(index, slot, reference):
        if not eats:
            return
        available = list(eats.values())
        nearby = [r for r in available if reference and located(reference) and located(r) and distance(reference, r) <= 1.5]
        def proximity(r):
            return distance(reference, r) if reference and located(reference) and located(r) else math.inf
        if nearby:
            chosen = min(nearby, key=lambda r: (r['place_id'] not in selected_eats, proximity(r), -float(r.get('score', 0)), r['place_id']))
        else:
            chosen = min(available, key=lambda r: (proximity(r), r['place_id'] not in selected_eats, -float(r.get('score', 0)), r['place_id']))
        flags = ['meal_far'] if math.isfinite(proximity(chosen)) and proximity(chosen) > 1.5 else []
        groups[index].append({**chosen, 'slot': slot, '_schedule_flags': flags})
        del eats[chosen['place_id']]

    # Reserve a lunch for each day before allocating optional dinners.
    for index, reference in enumerate(references):
        meal(index, 'lunch', reference[0])
    for index, reference in enumerate(references):
        if index < len(dates)-1 and (any(slot_for(r) == 'evening' for r in groups[index]) or len(groups[index]) >= 4):
            meal(index, 'dinner', reference[1])
    days, issues, anchors = [], [], []
    for index, (day, group) in enumerate(zip(dates, groups, strict=True)):
        items, errors = schedule_day(group, day, currency, center, hotel=hotel)
        if index == 0 and hotel:
            check_in = dict(id=f'{day}:hotel', start=f'{day}T08:00:00', end=f'{day}T08:15:00',
                                place=hotel['name'], category='hotel', cost=str(hotel['total_price']), currency=hotel['currency'],
                                tool_result_ids=[hotel['_result_id']], chunk_ids=[], cost_basis='quoted', cost_max=str(hotel['total_price']),
                                duration_assumed=True, note='Synthetic hotel; bag drop; check-in time assumed')
            if hotel_anchor(hotel):
                check_in.update(coords={'lat': hotel['latitude'], 'lon': hotel['longitude']}, coord_tool_result_id=hotel['_result_id'])
            items.insert(0, check_in)
        days.append({'date': day.isoformat(), 'items': items})
        issues.extend(errors)
        anchors.append({'date': day.isoformat(), 'anchor': 'hotel' if hotel_anchor(hotel) else 'centroid', 'center': ({'lat': hotel['latitude'], 'lon': hotel['longitude']} if hotel_anchor(hotel) else centroid([r for r in group if r['category'] != 'eat']))})
    return {'trip': {'start_date': dates[0].isoformat(), 'end_date': dates[-1].isoformat(), 'currency': currency}, 'days': days}, issues, anchors


def hotel_anchor(hotel):
    if hotel and hotel.get('latitude') is not None and hotel.get('longitude') is not None:
        return {'lat': hotel['latitude'], 'lon': hotel['longitude'], 'coord_quality': 'listed'}
    return None

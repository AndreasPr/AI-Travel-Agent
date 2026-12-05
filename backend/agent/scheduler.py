"""Pure deterministic clustering and conservative wall-clock scheduling."""
from datetime import date, timedelta
import math
import re
import random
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


def cluster(rows, days, seed=0):
    """Seeded k-means++ and capacity-constrained Lloyd iterations (+/- one)."""
    points = sorted([r for r in rows if located(r)], key=lambda r: r['place_id'])
    others = sorted([r for r in rows if not located(r)], key=lambda r: r['place_id'])
    if not points:
        return [others[i::days] for i in range(days)]
    rng = random.Random(seed)
    centers = [rng.choice(points)]
    while len(centers) < days:
        weights = [min(distance(r, c)**2 for c in centers) for r in points]
        centers.append(rng.choices(points, weights=weights)[0] if sum(weights) else points[len(centers) % len(points)])
    sizes = [len(rows)//days + int(i < len(rows) % days) for i in range(days)]
    previous = None
    for _ in range(20):
        groups = [[] for _ in range(days)]
        assigned = set()
        edges = sorted((distance(r, c), r['place_id'], i, r) for r in points for i, c in enumerate(centers))
        for _, key, i, row in edges:
            if key not in assigned and len(groups[i]) < sizes[i]:
                groups[i].append(row)
                assigned.add(key)
        for row in others:
            i = next(i for i, g in enumerate(groups) if len(g) < sizes[i])
            groups[i].append(row)
        signature = tuple(tuple(sorted(r['place_id'] for r in g)) for g in groups)
        if signature == previous:
            break
        previous = signature
        centers = [centroid(g) or centers[i] for i, g in enumerate(groups)]
    return groups


def objective(groups, dates, table, interests=()):
    """Estimated travel minutes plus 10,000 per hard scheduling violation.

    Missing visits, missing required daily interests and excess daily travel are
    violations. Route search already enforces opening hours and the 08:00–22:00
    boundary. Meals are evaluated separately against the complete daily route.
    """
    from backend.agent.feasibility import route
    return sum(route(group, day, table)[2] + 10000*hard_violations(group, day, dates, table, interests)
               for group, day in zip(groups, dates, strict=True))


def hard_violations(group, day, dates, table, interests):
    from backend.agent.feasibility import route
    count = len(route(group, day, table)[1])
    # Dinner ends no earlier than 20:15; two subsequent hour-long drinks
    # cannot finish by 22:00 even before travel is added.
    if day != dates[-1]:
        count += max(0, sum(r['category'] == 'drink' for r in group)-1)
    if len(dates) <= 5:
        count += sum(tag not in {'food', 'drinks', 'nightlife'} and not any(
            tag in r.get('interest_tags', []) or tag == 'see' and r['category'] == 'see' for r in group) for tag in interests)
    return count


def local_search(groups, dates, table, interests=()):
    """Accept only strictly improving balanced swaps, never worsening a day."""
    groups = [list(g) for g in groups]
    current = objective(groups, dates, table, interests)
    for _ in range(4):
        improved = False
        for i in range(len(groups)):
            for j in range(i+1, len(groups)):
                for a in range(len(groups[i])):
                    for b in range(len(groups[j])):
                        before = [hard_violations(groups[k], dates[k], dates, table, interests) for k in (i, j)]
                        groups[i][a], groups[j][b] = groups[j][b], groups[i][a]
                        after = [hard_violations(groups[k], dates[k], dates, table, interests) for k in (i, j)]
                        value = objective(groups, dates, table, interests)
                        if value < current and all(a <= b for a, b in zip(after, before, strict=True)):
                            current, improved = value, True
                        else:
                            groups[i][a], groups[j][b] = groups[j][b], groups[i][a]
        if not improved:
            break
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
    from backend.agent.feasibility import Feasibility, route, render
    rows = [dict(r) for r in rows]
    meals = 0
    for row in rows:
        if row['category'] == 'eat':
            row['slot'] = row.get('slot') if row.get('slot') in {'lunch', 'dinner'} else ('lunch' if meals == 0 else 'dinner')
            meals += 1
    table = Feasibility(rows, [day])
    visits, missing, _ = route(rows, day, table, hotel, overall_center)
    issues = [dict(name='hours_conflict', severity='error', item_ids=[r['place_id']],
                   message=f"{r['name']}: no feasible opening/visiting slot on {day}.") for r in missing]
    return render(visits, day, currency, table), issues


def schedule(rows, dates, currency, *, hotel=None, seed=0, eat_pool=None, interests=()):
    """Construct feasible routes, substituting retrieved alternatives without a model."""
    from backend.agent.feasibility import Feasibility, route, render
    dates = [date.fromisoformat(d) if isinstance(d, str) else d for d in dates]
    pool = {r['place_id']: r for r in (eat_pool or rows)}
    pool.update({r['place_id']: r for r in rows})
    table = Feasibility(list(pool.values()), dates)
    sights = [r for r in rows if r['category'] != 'eat']
    center = centroid(sights)
    alternatives = [local_search(cluster(sights, len(dates), seed+i), dates, table, interests) for i in range(3)]
    groups = min(alternatives, key=lambda g: objective(g, dates, table, interests))
    selected_eats = {r['place_id'] for r in rows if r['category'] == 'eat'}
    used = {r['place_id'] for g in groups for r in g}
    substitutions = [[] for _ in dates]
    errors = [[] for _ in dates]

    def meal_options(group, day, slot):
        visits, _, _ = route(group, day, table, hotel, center)
        ordered = [v for v in visits if v[0]['category'] not in {'eat', 'drink'}]
        reference = (next((v[0] for v in ordered if v[1] >= 720), ordered[len(ordered)//2][0] if ordered else None)
                     if slot == 'lunch' else ordered[-1][0] if ordered else None)
        reference = reference or hotel_anchor(hotel)
        available = [r for r in pool.values() if r['category'] == 'eat' and r['place_id'] not in used and table.allowed(r, day, slot)]
        def proximity(r):
            return distance(reference, r) if reference and located(reference) and located(r) else (distance(reference, r) if reference and located(r) else math.inf)
        def key(r):
            km = proximity(r)
            return (km > 1.5, r['place_id'] not in selected_eats if km <= 1.5 else km,
                    km if km <= 1.5 else r['place_id'] not in selected_eats, -float(r.get('score', 0)), r['place_id'])
        return [{**r, 'slot': slot, '_schedule_flags': ['meal_far'] if proximity(r) > 1.5 else []} for r in sorted(available, key=key)]

    def replacements(row, day):
        tags = set(row.get('interest_tags', []))
        return sorted((r for r in pool.values() if r['place_id'] not in used and r['category'] == row['category']
                       and (not tags or tags & set(r.get('interest_tags', []))) and table.allowed(r, day, slot_for(r))),
                      key=lambda r: (-float(r.get('score', 0)), r['place_id']))

    def improve(index, slot=None):
        group, day = groups[index], dates[index]
        # Replace one unschedulable sight at a time; only accept fewer omissions.
        for _ in range(len(group)+1):
            visits, missing, _ = route(group, day, table, hotel, center)
            options = meal_options(group, day, slot) if slot else [None]
            for meal in options:
                trial = group + ([meal] if meal else [])
                if not route(trial, day, table, hotel, center)[1]:
                    if meal:
                        group.append(meal)
                        used.add(meal['place_id'])
                    return
            changed = False
            # If the meal cannot fit, any existing stop may be responsible.
            blocked = missing or list(group)
            for old in blocked:
                for replacement in replacements(old, day):
                    new = {**replacement, 'slot': slot_for(old)}
                    trial = [new if r['place_id'] == old['place_id'] else r for r in group]
                    meals = meal_options(trial, day, slot) if slot else [None]
                    for meal in meals:
                        augmented = trial + ([meal] if meal else [])
                        omissions = route(augmented, day, table, hotel, center)[1]
                        if (not omissions if slot else len(omissions) < len(missing)):
                            used.remove(old['place_id'])
                            used.add(new['place_id'])
                            group[:] = augmented
                            if meal:
                                used.add(meal['place_id'])
                            reason = 'closed_or_window' if not table.allowed(old, day, slot_for(old)) else 'hours_or_daily_travel_cap'
                            substitutions[index].append(dict(dropped=old['place_id'], reason=reason, replacement=new['place_id']))
                            changed = True
                            break
                    if changed:
                        break
                if changed:
                    break
            if slot and changed:
                return
            if not changed:
                break
        if slot:
            errors[index].append(dict(name='day_without_meal', severity='error',
                                      message=f'{day}: no open eating place can be placed for {slot} within the daily travel cap.'))

    # Reserve mandatory lunches before optional dinners, avoiding cross-day reuse.
    for index in range(len(dates)):
        improve(index)
        if eat_pool is not None or 'food' in interests or selected_eats:
            improve(index, 'lunch')
    for index, group in enumerate(groups):
        evening = any(r['category'] == 'drink' for r in group)
        extra_selected_meal = any(r['place_id'] in selected_eats for r in meal_options(group, dates[index], 'dinner'))
        if index < len(dates)-1 and (evening or extra_selected_meal):
            before = len(errors[index])
            improve(index, 'dinner')
            if not evening:
                del errors[index][before:]
    days, issues, anchors = [], [], []
    for index, (day, group) in enumerate(zip(dates, groups, strict=True)):
        visits, missing, minutes = route(group, day, table, hotel, center)
        items = render(visits, day, currency, table)
        issues.extend(errors[index])
        for row in missing:
            issues.append(dict(name='hours_conflict', severity='error', item_ids=[row['place_id']],
                               message=f"{row['name']}: no feasible opening/visiting slot on {day} within the daily travel cap; alternatives exhausted."))
        if index == 0 and hotel:
            check_in = dict(id=f'{day}:hotel', start=f'{day}T08:00:00', end=f'{day}T08:15:00',
                                place=hotel['name'], category='hotel', cost=str(hotel['total_price']), currency=hotel['currency'],
                                tool_result_ids=[hotel['_result_id']], chunk_ids=[], cost_basis='quoted', cost_max=str(hotel['total_price']),
                                duration_assumed=True, note='Synthetic hotel; bag drop; check-in time assumed')
            if hotel_anchor(hotel):
                check_in.update(coords={'lat': hotel['latitude'], 'lon': hotel['longitude']}, coord_tool_result_id=hotel['_result_id'])
            items.insert(0, check_in)
        days.append({'date': day.isoformat(), 'items': items})
        anchors.append({'date': day.isoformat(), 'anchor': 'hotel' if hotel_anchor(hotel) else 'centroid',
                        'center': ({'lat': hotel['latitude'], 'lon': hotel['longitude']} if hotel_anchor(hotel) else centroid([r for r in group if r['category'] != 'eat'])),
                        'substitutions': substitutions[index], 'travel_minutes': minutes})
    return {'trip': {'start_date': dates[0].isoformat(), 'end_date': dates[-1].isoformat(), 'currency': currency}, 'days': days}, issues, anchors


def hotel_anchor(hotel):
    if hotel and hotel.get('latitude') is not None and hotel.get('longitude') is not None:
        return {'lat': hotel['latitude'], 'lon': hotel['longitude'], 'coord_quality': 'listed'}
    return None

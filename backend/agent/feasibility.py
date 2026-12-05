"""Request-scoped opening windows and deterministic, bounded route search."""
from bisect import bisect_left
from datetime import datetime, time, timedelta
from functools import lru_cache
import math

from backend.places.parsing import hours, is_open
from backend.rag.config import CONFIG_DIR, read_yaml
from backend.llm.config import load_config


class Feasibility:
    """Parse once and cache minute-level feasible starts for each date and slot.

    Unknown minutes remain feasible only inside the configured default window.
    Explicitly closed minutes can never be used, including partial schedules.
    """
    def __init__(self, rows, dates):
        self.windows = read_yaml(CONFIG_DIR / 'places.yaml')['scheduling']['windows']
        self.cap = load_config()['agent'].get('daily_travel_minutes', 90)
        self.rows = {r['place_id']: r for r in rows}
        self.parsed = {k: hours(r.get('hours_text')) for k, r in self.rows.items()}
        self.starts = {}
        self.unknown = {}
        self.routes = {}
        self.dates = dates
        for row in rows:
            for day in dates:
                for slot in (('lunch', 'dinner') if row['category'] == 'eat' else ('evening' if row['category'] == 'drink' else 'morning',)):
                    self.allowed(row, day, slot)

    def allowed(self, row, day, slot):
        from backend.agent.scheduler import duration
        key = row['place_id'], day, slot
        if key in self.starts:
            return self.starts[key]
        parsed = self.parsed[row['place_id']]
        name = slot if row['category'] in {'eat', 'drink'} else row['category']
        lo, hi = (int(v[:2])*60 + int(v[3:]) for v in self.windows[name])
        values = [is_open(parsed, day, f'{m//60:02}:{m%60:02}') for m in range(480, 1320)]
        # Prefix counts make each interval check constant time.
        bad, unknown = [0], [0]
        for m, value in enumerate(values, 480):
            permitted = value is not False and (value is True or lo <= m < hi)
            if row['category'] in {'eat', 'drink'}:
                permitted = permitted and lo <= m < hi
            bad.append(bad[-1] + int(not permitted))
            unknown.append(unknown[-1] + int(value is None))
        n = duration(row)
        self.starts[key] = tuple(m for m in range(480, 1320-n+1) if bad[m-480+n] == bad[m-480])
        self.unknown[key] = unknown
        return self.starts[key]

    def known(self, row, day, slot, minute):
        from backend.agent.scheduler import duration
        counts = self.unknown[row['place_id'], day, slot]
        return counts[minute-480+duration(row)] == counts[minute-480]


@lru_cache(maxsize=16384)
def leg(a, b):
    from backend.agent.scheduler import distance
    if a is None or b is None:
        return 0, 'walking'
    km = distance(dict(zip(('lat', 'lon'), a, strict=True)), dict(zip(('lat', 'lon'), b, strict=True)))
    return math.ceil(km / (4.5 if km <= 1.5 else 18) * 60 + 10), 'walking' if km <= 1.5 else 'transit'


def point(row):
    from backend.agent.scheduler import located
    return (row['lat'], row['lon']) if row and located(row) else None


def route(rows, day, table, hotel=None, center=None):
    """Beam search over visit orders, enforcing hours, travel and 08:00–22:00.

    Keep the best feasible partial route when a full route cannot be constructed.
    Missing stops remain explicit issues; they are never silently accepted.
    """
    from backend.agent.scheduler import duration, slot_for, hotel_anchor
    rows = sorted(rows, key=lambda r: r['place_id'])
    key = day, tuple((r['place_id'], slot_for(r), tuple(r.get('_schedule_flags', []))) for r in rows), point(hotel_anchor(hotel)), tuple(center.values()) if center else None
    if key in table.routes:
        return table.routes[key]
    starts = [table.allowed(r, day, slot_for(r)) for r in rows]
    dinner = any(r['category'] == 'eat' and slot_for(r) == 'dinner' for r in rows)
    # mask, finish minute, activity travel, previous index, visits
    states = [(0, 495 if hotel else 480, 0, -1, ())]
    best = states[0]
    def rank(s):
        meals = sum(rows[v[0]]['category'] == 'eat' for v in s[4])
        return (-len(s[4]), -meals, s[2], s[1], tuple(v[0] for v in s[4]))
    for _ in rows:
        next_states = {}
        for mask, cursor, total, previous, visits in states:
            for i, row in enumerate(rows):
                if mask & (1 << i):
                    continue
                if point(row) is None and any(point(r) is not None and not mask & (1 << j) for j, r in enumerate(rows)):
                    continue
                origin = point(rows[previous]) if previous >= 0 else point(hotel_anchor(hotel))
                minutes, mode = leg(origin, point(row))
                new_total = total + (minutes if previous >= 0 else 0)
                if new_total > table.cap:
                    continue
                lower = cursor + minutes
                index = bisect_left(starts[i], lower)
                if index == len(starts[i]):
                    continue
                start = starts[i][index]
                end = start + duration(row)
                if dinner and row['category'] != 'eat' and end > 1110 and any(
                        r['category'] == 'eat' and slot_for(r) == 'dinner' and not mask & (1 << j) for j, r in enumerate(rows)):
                    continue
                state = (mask | (1 << i), end, new_total, i, (*visits, (i, start, end, minutes, mode)))
                identity = state[0], i
                old = next_states.get(identity)
                if old is None or (new_total, end) < (old[2], old[1]):
                    next_states[identity] = state
        if not next_states:
            break
        states = sorted(next_states.values(), key=rank)[:64]
        candidate = min(states, key=rank)
        if rank(candidate) < rank(best):
            best = candidate
    visits = [(rows[i], start, end, minutes, mode) for i, start, end, minutes, mode in best[4]]
    missing = [r for i, r in enumerate(rows) if not best[0] & (1 << i)]
    result = visits, missing, best[2]
    table.routes[key] = result
    return result


def render(visits, day, currency, table):
    from backend.agent.scheduler import slot_for
    items = []
    midnight = datetime.combine(day, time())
    for row, start, end, minutes, mode in visits:
        item = dict(id=f"{day}:{row['place_id']}", place_id=row['place_id'],
                    start=(midnight+timedelta(minutes=start)).isoformat(), end=(midnight+timedelta(minutes=end)).isoformat(),
                    place=row['name'], category=row['category'], cost=None, currency=currency,
                    chunk_ids=[], tool_result_ids=[row['_result_id']], duration_assumed=True,
                    hours_status='known' if table.known(row, day, slot_for(row), start) else 'unknown',
                    travel_minutes=minutes, travel_mode=mode, travel_estimate='estimated, not routed', flags=list(row.get('_schedule_flags', [])))
        if point(row):
            item.update(coords={'lat': row['lat'], 'lon': row['lon']}, coord_tool_result_id=row['_result_id'])
        else:
            item['flags'].append('approximate_location')
        items.append(item)
    return items

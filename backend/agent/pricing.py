"""Deterministic hotel choice and tool-evidenced listed activity costs."""
from decimal import Decimal
from statistics import median
import re

from backend.agent.scheduler import located, distance
from backend.rag.config import CONFIG_DIR, read_yaml


def choose_hotel(quotes, stops, budget):
    """Within configured budget share, minimize median stop distance, price, then ID.

    Located quotes outrank unlocated legacy quotes when stops are located. With no
    usable coordinates use price then ID, and the scheduler keeps centroid routing.
    """
    cap = Decimal(str(budget))*Decimal(str(read_yaml(CONFIG_DIR / 'inventory.yaml').get('budget', {}).get('hotel_budget_share', 0.6)))
    eligible = [h for h in quotes if Decimal(str(h['total_price'])) <= cap]
    points = [r for r in stops if located(r)]
    def key(h):
        km = median(distance({'lat': h['latitude'], 'lon': h['longitude']}, r) for r in points) if points and h.get('latitude') is not None and h.get('longitude') is not None else float('inf')
        return km, Decimal(str(h['total_price'])), int(h.get('id', 0))
    return min(eligible, key=key) if eligible else None


def traveler_count(message):
    words = {'one':1, 'two':2, 'three':3, 'four':4, 'five':5, 'six':6, 'seven':7, 'eight':8, 'nine':9, 'ten':10}
    message = re.sub(r'\b('+'|'.join(words)+r')\b', lambda m: str(words[m[0].lower()]), message, flags=re.I)
    match = re.search(r'\b(\d+)\s+(?:travelers?|travellers?|people|persons?|adults?)\b', message, re.I)
    if not match:
        return 1, True
    count = int(match[1])
    if not 1 <= count <= 100:
        raise ValueError('Traveler count outside supported range')
    return count, False


def listed_bounds(row, currency):
    price = row.get('price') or {}
    kind = price.get('kind')
    if kind not in {'listed', 'range', 'free'}:
        return None
    if kind == 'free' and not re.fullmatch(r'free[.!]?', (price.get('raw_text') or '').strip(), re.I):
        return None
    if price.get('min') is None or price.get('max') is None:
        return None
    low, high = Decimal(str(price['min'])), Decimal(str(price['max']))
    if not low.is_finite() or not high.is_finite() or low < 0 or high < low:
        return None
    if low == 0 and high == 0 and kind != 'free':
        return None
    source = price.get('currency') or (currency if kind == 'free' else None)
    return (low, high, source, 'free_listed' if kind == 'free' else 'listed') if source else None


async def price_activities(candidate, rows, execute, travelers=1, *, converted=None):
    by_id = {r['place_id']: r for r in rows}
    currency = candidate['trip']['currency']
    converted = {} if converted is None else converted
    for day in candidate['days']:
        for item in day['items']:
            if item['category'] in {'hotel', 'flight'}:
                continue
            row = by_id.get(item.get('place_id'))
            bounds = listed_bounds(row, currency) if row else None
            item.update(cost=None, cost_max=None, cost_basis='unknown', cost_travelers=travelers)
            if bounds is None:
                continue
            low, high, source, basis = bounds
            receipts = []
            for value in (low, high):
                amount = value*travelers
                key = (amount, source, currency)
                if key not in converted:
                    converted[key] = await execute('convert_currency', {'amount': str(amount), 'from': source, 'to': currency})
                result = converted[key]
                if result['status'] != 'ok':
                    break
                receipts.append(result)
            if len(receipts) != 2:
                continue
            item.update(cost=str(receipts[0]['data']['converted_amount']), cost_max=str(receipts[1]['data']['converted_amount']), cost_basis=basis)
            item['tool_result_ids'] = list(dict.fromkeys([*item['tool_result_ids'], *(r['tool_result_id'] for r in receipts)]))
            details = [f"{'identity conversion' if source == currency else r['source']}: {r['data']['rate']} on {r['data']['rate_date']}" for r in receipts]
            item['note'] = 'Listed per traveler; conversion ' + '; '.join(dict.fromkeys(details))

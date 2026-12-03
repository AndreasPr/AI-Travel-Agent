"""Conservative pure parsers for crowd-sourced price and opening-hours text."""
import re
from datetime import date
from decimal import Decimal


def plain(value):
    # Wikitext ingestion needs this dependency; offline hours validation does not.
    import mwparserfromhell

    if value is None:
        return None
    code = mwparserfromhell.parse(value)
    for template in reversed(code.filter_templates()):
        try:
            code.remove(template)
        except ValueError:
            pass
    return str(code.strip_code()).replace("''", '').strip()


def price(raw, tier=None, *, year=None, stale_years=3):
    result = dict(price_kind='unknown', price_currency=None, price_min=None, price_max=None,
                  price_raw=raw, price_tier=tier, price_as_of_year=None, flags=[])
    if not raw or not raw.strip():
        if tier:
            result['price_kind'] = 'tier_only'
        return result
    dated = re.search(r'\([^)]*\b((?:19|20)\d{2})\b[^)]*\)', raw)
    if dated:
        result['price_as_of_year'] = int(dated[1])
        if (year or date.today().year) - int(dated[1]) > stale_years:
            result['flags'].append('stale_price')
    codes = 'EUR|GBP|USD|CHF|CZK|HUF|PLN|DKK|SEK|NOK'
    text = re.sub(r'\{\{\s*(' + codes + r')\s*\|\s*([^}|]+).*?\}\}',
                  lambda match: match[1].upper() + ' ' + match[2], raw, flags=re.I)
    marker = r'(?:(?<!\w)(?:' + codes + r')(?!\w)|US\$|€|£|\$|(?<!\w)(?:Kč|Ft|zł|kr|Fr)(?!\w))'
    amount = r'\d+(?:[.,]\d+)?'
    text = re.sub(r'(' + marker + r')\s*(' + amount + r')\s*([-–])\s*\1\s*(' + amount + r')',
                  r'\1\2\3\4', text, flags=re.I)
    span = amount + r'(?:\s*[-–]\s*' + amount + r')?'
    pattern = re.compile(r'(?P<prefix>' + marker + r')\s*(?P<first>' + span + r')|(?P<second>' + span + r')\s*(?P<suffix>' + marker + r')', re.I)
    amounts = list(pattern.finditer(text))
    if amounts:
        match = amounts[0]
        symbol = (match['prefix'] or match['suffix']).casefold()
        currencies = {code.casefold(): code for code in codes.split('|')}
        currencies.update({'€': 'EUR', '£': 'GBP', 'us$': 'USD', 'kč': 'CZK', 'ft': 'HUF', 'zł': 'PLN'})
        # Bare $, kr and Fr are ambiguous without an explicit currency code.
        result['price_currency'] = currencies.get(symbol)
        values = re.split(r'\s*[-–]\s*', match['first'] or match['second'])
        result['price_min'] = str(Decimal(values[0].replace(',', '.')))
        result['price_max'] = str(Decimal(values[-1].replace(',', '.')))
        result['price_kind'] = 'range' if len(values) == 2 else 'listed'
        if len(amounts) > 1 or re.search(r'\bfree\b', text, re.I):
            result['flags'].append('multiple_prices')
    elif re.fullmatch(r'free[.!]?', text.strip(), re.I):
        result.update(price_kind='free', price_min='0', price_max='0')
    elif text.strip().casefold() in {'budget', 'mid-range', 'splurge'}:
        result.update(price_kind='tier_only', price_tier=text.strip())
    return result


DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
DAY = r'(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)'
TIME = r'(?:[01]?\d|2[0-4]):[0-5]\d'
INTERVAL = re.compile(rf'({TIME})\s*[-–]\s*({TIME})')


def _days(text):
    if text.strip().casefold() == 'daily':
        return DAYS[:]
    found = []
    for match in re.finditer(rf'({DAY})(?:\s*[-–]\s*({DAY}))?', text, re.I):
        first = DAYS.index(match[1].title())
        end = DAYS.index((match[2] or match[1]).title())
        while True:
            found.append(DAYS[first])
            if first == end:
                break
            first = (first + 1) % 7
    return list(dict.fromkeys(found))


def hours(raw):
    if raw is None or not raw.strip():
        return dict(hours_status='absent', hours_json=None, flags=[])
    weekly, seasons = {}, []
    note = bool(re.search(r'\(|\)|platform|shorter|winter|summer', raw, re.I))
    text = re.sub(r'\([^)]*\)', '', raw)
    seasonal = re.compile(r'\b(' + '|'.join(MONTHS) + r')\s*[-–]\s*(' + '|'.join(MONTHS) + r')\s*:?\s*', re.I)
    markers = list(seasonal.finditer(text))
    sections = [(None, text)] if not markers else [
        ((MONTHS.index(m[1].title()) + 1, MONTHS.index(m[2].title()) + 1),
         text[m.end():markers[i+1].start() if i+1 < len(markers) else len(text)]) for i, m in enumerate(markers)]
    parsed = False
    for season, section in sections:
        table = {}
        active = []
        residue = section
        for match in INTERVAL.finditer(section):
            before = section[:match.start()]
            # Select the last day expression preceding this interval.
            patterns = list(re.finditer(rf'\b(daily|{DAY}(?:\s*[-–, ]\s*{DAY})*)\b', before, re.I))
            if patterns:
                active = _days(patterns[-1][0])
            # Unrecognized qualifiers must not acquire a weekly interpretation.
            previous_end = max((m.end() for m in INTERVAL.finditer(before)), default=0)
            prefix = before[previous_end:]
            if re.search(r'platform', prefix, re.I):
                note = True
                continue
            start, end = match.groups()
            start = ':'.join(part.zfill(2) for part in start.split(':'))
            end = ':'.join(part.zfill(2) for part in end.split(':'))
            if not active or start.startswith('24:') or (end.startswith('24:') and end != '24:00'):
                note = True
                continue
            for day in active:
                table.setdefault(day, []).append(dict(start=start, end=end, overnight=end <= start))
            parsed = True
        closed = re.findall(rf'closed\s+({DAY}(?:\s*[-–, ]\s*{DAY})*)', section, re.I)
        for value in closed:
            for day in _days(value):
                table[day] = []
        residue = INTERVAL.sub('', residue)
        residue = re.sub(rf'\b(?:daily|closed|{DAY})\b', '', residue, flags=re.I)
        if re.sub(r'[\s,:;&–-]', '', residue):
            note = True
        if season:
            seasons.append(dict(month_start=season[0], month_end=season[1], weekly=table))
        else:
            weekly = table
    status = 'partial' if parsed and note else 'parsed' if parsed else 'unparsed'
    return dict(hours_status=status, hours_json={'weekly': weekly, 'seasons': seasons} if parsed else None,
                flags=['hours_note'] if note else [])


def is_open(parsed, day, local_time):
    """Evaluate known intervals; absent days/seasons remain unconfirmed.

    A date selects seasonal tables. Weekday strings retain the non-seasonal API.
    Partial text only establishes the intervals actually parsed by ingestion.
    """
    schedule = parsed.get('hours_json')
    if not schedule or parsed.get('hours_status') not in {'parsed', 'partial'}:
        return None
    table = schedule.get('weekly', {})
    if schedule.get('seasons'):
        if not isinstance(day, date):
            return None
        matches = [season for season in schedule['seasons']
                   if (season['month_start'] <= day.month <= season['month_end']
                       if season['month_start'] <= season['month_end']
                       else day.month >= season['month_start'] or day.month <= season['month_end'])]
        if len(matches) != 1:
            return None
        table = matches[0]['weekly']
    weekday = DAYS[day.weekday()] if isinstance(day, date) else day
    if weekday not in table:
        return None
    local_time = local_time.strftime('%H:%M') if hasattr(local_time, 'strftime') else local_time
    current = any(row['start'] <= local_time and (row['overnight'] or local_time < row['end']) for row in table[weekday])
    previous = DAYS[(DAYS.index(weekday) - 1) % 7]
    carry = any(row['overnight'] and local_time < row['end'] for row in table.get(previous, []))
    return current or carry

"""Cached, serialized public-data requests; no credentials in cached payloads."""
import hashlib
import json
import logging
import math
import re
import time
from datetime import datetime, timezone
from urllib.parse import quote
import fcntl

import requests

from backend.rag.ingestion.wikivoyage import CACHE_DIR, REQUEST_INTERVAL_SECONDS
from backend.rag.config import get_wikivoyage_user_agent, read_yaml, CONFIG_DIR
from backend.env import config


class ServiceUnavailable(RuntimeError):
    """Retryable service failure; successful earlier batches remain usable."""
    def __init__(self, message):
        super().__init__(message)
        self.coordinates = {}
        self.pending_ids = []


class Client:
    def __init__(self, cache=None, session=None, clock=time.time, sleep=time.sleep, settings=None):
        self.cache = (cache or CACHE_DIR / 'places')
        self.cache.mkdir(parents=True, exist_ok=True)
        self.session = session or requests.Session()
        self.clock, self.sleep = clock, sleep
        settings = settings if settings is not None else read_yaml(CONFIG_DIR / 'places.yaml')
        self.maxlag = settings['maxlag']
        if any(type(self.maxlag.get(key)) is not int or self.maxlag[key] <= 0 for key in ('wikivoyage', 'wikidata')):
            raise ValueError('Per-service maxlag must be positive integers')
        self.lag_observations = []

    def get(self, service, params, *, refresh=False):
        urls = {'wiki': 'https://en.wikivoyage.org/w/api.php', 'data': 'https://www.wikidata.org/w/api.php',
                'geo': 'https://nominatim.openstreetmap.org/search'}
        agent = config('NOMINATIM_USER_AGENT', default='') if service == 'geo' else get_wikivoyage_user_agent()
        if not agent or 'example.com' in agent:
            raise RuntimeError('M17: configure actual operator User-Agent before ingestion')
        key = hashlib.sha256(json.dumps([service, params], sort_keys=True).encode()).hexdigest()
        path = self.cache / f'{key}.json'
        if path.exists() and not refresh:
            return json.loads(path.read_text())
        for attempt in range(5):
            # File lock spans request start and response, shared by ingestion processes.
            with (self.cache / 'requests.lock').open('a+') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                lock.seek(0)
                last = float(lock.read() or '0')
                self.sleep(max(0, REQUEST_INTERVAL_SECONDS - (self.clock() - last)))
                lock.seek(0)
                lock.truncate()
                lock.write(str(self.clock()))
                lock.flush()
                response = self.session.get(urls[service], params=params, headers={'User-Agent': agent}, timeout=30)
            try:
                payload = response.json()
            except ValueError:
                if response.status_code < 400:
                    raise RuntimeError(f'Public data service={service} returned invalid JSON') from None
                payload = {}
            lag = payload.get('error', {}).get('code') == 'maxlag' if isinstance(payload, dict) else False
            observation = {}
            if lag:
                error = payload['error']
                def number(key, error=error):
                    value = error.get(key)
                    return value if type(value) in (int, float) and math.isfinite(value) else None
                def label(key, error=error):
                    value = error.get(key)
                    return value if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_.:-]{1,120}', value) else None
                observation = dict(service=service, lag=number('lag'), type=label('type'), host=label('host'),
                                   queryserviceLag=number('queryserviceLag'))
                self.lag_observations.append(observation)
            if response.status_code == 429 or response.status_code >= 500 or lag:
                from backend.llm.retry import retry_after_seconds
                reason = 'maxlag' if lag else 'throttled' if response.status_code == 429 else 'server_error'
                delay = max(5 if lag else 1, 2 ** attempt, retry_after_seconds(response.headers.get('Retry-After')) or 0)
                logging.getLogger(__name__).warning(
                    'Public data retry: service=%s status=%s reason=%s attempt=%s retry_after_seconds=%s observed_lag=%s type=%s host=%s',
                    service, response.status_code, reason, attempt + 1, delay, observation.get('lag'), observation.get('type'), observation.get('host'))
                if attempt == 4:
                    raise ServiceUnavailable(f'Public data service={service} retry budget exhausted: HTTP {response.status_code}, reason={reason}. Cached successes retained; retry ingestion later.')
                self.sleep(delay)
                continue
            response.raise_for_status()
            if isinstance(payload, dict) and payload.get('error'):
                raise RuntimeError('Public data API rejected the query')
            path.write_text(json.dumps(payload, ensure_ascii=False))
            return payload
        raise RuntimeError('No public data response')

    def wiki(self, **params):
        return self.get('wiki', dict(format='json', formatversion=2, maxlag=self.maxlag['wikivoyage'], **params))

    def pages(self, city):
        titles = [city]
        continuation = {}
        while True:
            payload = self.wiki(action='query', list='allpages', apprefix=city + '/', aplimit=500, apnamespace=0, **continuation)
            titles.extend(row['title'] for row in payload['query']['allpages'])
            continuation = payload.get('continue')
            if not continuation:
                break
        result = []
        for title in dict.fromkeys(titles):
            raw = self.wiki(action='query', prop='revisions|info', inprop='url', titles=title,
                            rvprop='content|ids', rvslots='main')
            page = raw['query']['pages'][0]
            if 'missing' in page or 'redirect' in page:
                continue
            revision = page['revisions'][0]
            text = revision['slots']['main']['content']
            if text.lstrip().upper().startswith('#REDIRECT'):
                continue
            directory = self.cache / 'revisions' / quote(title, safe='')
            directory.mkdir(parents=True, exist_ok=True)
            revision_path = directory / f"{revision['revid']}.json"
            if not revision_path.exists():
                revision_path.write_text(json.dumps(raw, ensure_ascii=False))
            result.append(dict(title=title, text=text, revision_id=revision['revid'],
                               url=page.get('fullurl') or 'https://en.wikivoyage.org/wiki/' + quote(title.replace(' ', '_')),
                               retrieved_at=datetime.fromtimestamp(revision_path.stat().st_mtime, timezone.utc).isoformat()))
        return result

    def wikidata(self, ids):
        result = {}
        ids = sorted(set(ids))
        for offset in range(0, len(ids), 50):
            try:
                payload = self.get('data', dict(action='wbgetentities', ids='|'.join(ids[offset:offset+50]), props='claims', format='json', maxlag=self.maxlag['wikidata']))
            except ServiceUnavailable as exc:
                exc.coordinates, exc.pending_ids = result, ids[offset:]
                raise
            for key, entity in payload['entities'].items():
                claims = entity.get('claims', {}).get('P625', [])
                for claim in sorted(claims, key=lambda c: c.get('rank') != 'preferred'):
                    value = claim.get('mainsnak', {}).get('datavalue', {}).get('value', {})
                    if not isinstance(value, dict):
                        continue
                    point = (value.get('latitude'), value.get('longitude'))
                    if (claim.get('rank') != 'deprecated' and str(value.get('globe', '')).endswith('/Q2')
                            and all(type(number) in (int, float) and math.isfinite(number) for number in point)):
                        result[key] = point
                        break
        return result

    def geocode(self, query):
        return self.get('geo', dict(q=query, format='jsonv2', limit=5))

    def bounds(self, city, country):
        for result in self.geocode(f'{city}, {country}'):
            if result.get('addresstype') in {'city', 'municipality'} and result.get('boundingbox'):
                return tuple(map(float, result['boundingbox']))
        raise RuntimeError('M17: no city bounding box found; review before ingestion')

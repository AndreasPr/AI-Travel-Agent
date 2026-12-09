"""Adapt attributed place evidence to the existing citation presentation contract."""
from hashlib import sha256
import json

from backend.agent.policy import safe_citations
from backend.security.content import clean_tool_result


def attach_place_citations(candidate, rows, existing):
    """Bind only scheduled places to their retrieved source; preserve older citations.

    The legacy chunk_id field is a presentation key here, not a prose-corpus ID.
    Include the revision in its identity so edits cannot overwrite older evidence.
    """
    by_id = {row['place_id']: row for row in rows}
    citations = {row['chunk_id']: row for row in existing}
    for day in candidate['days']:
        for item in day['items']:
            row = by_id.get(item.get('place_id'))
            if row is None or item['category'] in {'hotel', 'flight'}:
                continue
            source = row.get('source') or {}
            key = 'place-' + sha256(json.dumps([row['place_id'], source], sort_keys=True).encode()).hexdigest()
            citation = clean_tool_result(dict(
                chunk_id=key, title=source.get('title'), url=source.get('url'),
                license=source.get('license'), attribution=None,
                excerpt=f"{row['name']}: {row.get('description') or ''}"))
            if not citation['url'] or not citation['title'] or not citation['license'] or not safe_citations([citation]):
                continue
            citations[key] = citation
            item['chunk_ids'] = list(dict.fromkeys([*item.get('chunk_ids', []), key]))
    return list(citations.values())

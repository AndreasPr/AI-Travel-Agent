"""Shared lexical query construction; the default preserves existing planner SQL."""
import re
from sqlalchemy import func
from backend.rag.config import CONFIG_DIR, read_yaml

STOPWORDS = frozenset('a an the and or of to for in on at with around near where can i find me my we want would like please suggestions suggest visit places place some somewhere'.split())


def fts_input(city, interests=(), *, query_text=None, mode='and'):
    if mode not in {'and', 'or_terms'}:
        raise ValueError('Unknown full-text query mode')
    if query_text is not None:
        if mode == 'and':
            return query_text
        terms = list(dict.fromkeys(t for t in re.findall(r'\w+', query_text.lower()) if t not in STOPWORDS))
        return ' OR '.join(terms)
    keywords = read_yaml(CONFIG_DIR / 'place_tags.yaml')['keywords']
    words = sorted(set(list(interests) + [w for tag in interests for w in keywords.get(tag, [])]))
    return ' OR '.join(words) if words else city


def build_fts_query(city, interests=(), *, query_text=None, mode='and'):
    return func.websearch_to_tsquery('simple', fts_input(city, interests, query_text=query_text, mode=mode))

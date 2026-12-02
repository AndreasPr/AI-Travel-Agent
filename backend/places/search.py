"""Read-only bounded places retrieval with shared RRF/reranking and diverse selection."""
import math
from functools import lru_cache
from threading import Lock

from sqlalchemy import func, select, text

from backend.demo import enabled as lightweight_demo
from backend.places.storage import places
from backend.rag.config import CONFIG_DIR, read_yaml
from backend.rag.embeddings import LocalEmbedder
from backend.rag.retrieval.hybrid import reciprocal_rank_fusion
from backend.rag.retrieval.rerank import CrossEncoderReranker
from backend.security.content import clean_tool_result

_MODEL_LOCK = Lock()


@lru_cache(maxsize=1)
def embedder():
    return LocalEmbedder(local_files_only=True)


@lru_cache(maxsize=1)
def reranker():
    return CrossEncoderReranker(local_files_only=True)


def model_call(ctx, call):
    if not _MODEL_LOCK.acquire(timeout=ctx.remaining()):
        raise TimeoutError()
    try:
        ctx.check()
        result = call()
        ctx.check()
        return result
    finally:
        _MODEL_LOCK.release()


def cosine(left, right):
    if left is None or right is None or len(left) != len(right) or not len(left):
        return 0.0
    a, b = sum(float(x)**2 for x in left), sum(float(x)**2 for x in right)
    if not a or not b:
        return 0.0
    value = sum(float(x)*float(y) for x, y in zip(left, right, strict=True)) / math.sqrt(a*b)
    return max(-1.0, min(1.0, value)) if math.isfinite(value) else 0.0


def mmr(candidates, limit, *, weight=0.7, neighborhood_penalty=0.1, category_penalty=0.1):
    """Min-max relevance; max pairwise cosine plus soft metadata redundancy."""
    remaining = {row['id']: row for row in candidates}
    if not remaining:
        return []
    scores = [float(row['score']) for row in remaining.values()]
    low, high = min(scores), max(scores)
    def relevance(row):
        return (float(row['score']) - low) / (high - low) if high > low else 1.0
    selected = []
    def utility(row):
        redundancy = max((cosine(row.get('embedding'), other.get('embedding'))
            + (neighborhood_penalty if row.get('neighborhood_effective') is not None
               and row['neighborhood_effective'] == other.get('neighborhood_effective') else 0)
            + (category_penalty if row['category'] == other['category'] else 0)
            for other in selected), default=0.0)
        return weight * relevance(row) - (1 - weight) * redundancy
    while remaining and len(selected) < limit:
        chosen = min(remaining.values(), key=lambda row: (-utility(row), row['id']))
        selected.append(chosen)
        remaining.pop(chosen['id'])
    return selected


def eligible(row, request):
    """Mirror SQL constraints before returning evidence, including injected test adapters."""
    return (row['city'] == request.city and row['category'] in request.categories
        and row['category'] in {'see', 'do', 'eat', 'drink', 'buy'}
        and row['id'] not in request.exclude_place_ids
        and (request.neighborhood is None or row['neighborhood_effective'] == request.neighborhood)
        and 'out_of_area' not in (row.get('flags') or [])
        and (request.include_unlocated or (row['coord_quality'] != 'none'
             and row['lat'] is not None and row['lon'] is not None)))


def fetch_candidates(request, ctx, vector, pool_size):
    filters = [places.c.city == request.city, places.c.category.in_(request.categories),
               places.c.category.in_(['see', 'do', 'eat', 'drink', 'buy']),
               ~func.coalesce(places.c.flags.any('out_of_area'), False)]
    if request.exclude_place_ids:
        filters.append(places.c.id.not_in(request.exclude_place_ids))
    if request.neighborhood:
        filters.append(places.c.neighborhood_effective == request.neighborhood)
    if not request.include_unlocated:
        filters.extend([places.c.coord_quality != 'none', places.c.lat.is_not(None), places.c.lon.is_not(None)])
    config = read_yaml(CONFIG_DIR / 'place_tags.yaml')
    words = sorted(set(request.interests + [word for tag in request.interests for word in config['keywords'].get(tag, [])]))
    query = func.websearch_to_tsquery('simple', ' OR '.join(words) if words else request.city)
    ranked = func.ts_rank_cd(places.c.search_text, query)
    base = select(places).where(*filters)
    with ctx.runtime.session_factory() as session:
        # These searches never mutate inventory. The envelope ledger is saved separately.
        session.execute(text('SET TRANSACTION READ ONLY'))
        session.execute(select(func.set_config('statement_timeout', str(max(1, int(ctx.remaining()*1000))), True)))
        ctx.check()
        fts_base = base.where(places.c.search_text.op('@@')(query)) if words else base
        fts = [dict(row) for row in session.execute(fts_base
                .order_by(ranked.desc(), places.c.id).limit(pool_size)).mappings()]
        vectors = []
        if vector is not None:
            ctx.check()
            vectors = [dict(row) for row in session.execute(base.where(places.c.embedding.is_not(None))
                       .order_by(places.c.embedding.cosine_distance(vector), places.c.id).limit(pool_size)).mappings()]
    return fts, vectors


def present(row, mode):
    return clean_tool_result(dict(place_id=row['id'], name=row['name'], alt_name=row['alt_name'],
        category=row['category'], neighborhood=row['neighborhood_effective'], interest_tags=row['interest_tags'] or [],
        tags_confidence=row['tags_confidence'], lat=row['lat'], lon=row['lon'], coord_quality=row['coord_quality'],
        hours_text=row['hours_text'], hours_status=row['hours_status'],
        price=dict(kind=row['price_kind'], currency=row['price_currency'], min=row['price_min'], max=row['price_max'],
                   tier=row['price_tier'], raw_text=row['price_raw'], as_of_year=row['price_as_of_year']),
        flags=row['flags'] or [], url=row['url'], description=row['description'] or '',
        source=dict(title=row['source_title'], url=row['source_url'], revision_id=row['source_revision_id'],
                    license=row['license'], last_edit=row['last_edit']),
        score=row['score'], retrieval_mode=mode))


def search_places(request, ctx):
    settings = read_yaml(CONFIG_DIR / 'places.yaml')['search']
    pool_size = int(settings['candidate_pool_size'])
    weight = float(settings['mmr_lambda'])
    penalties = [float(settings[key]) for key in ('same_neighborhood_penalty', 'same_category_penalty')]
    if not 40 <= pool_size <= 500 or not 0 <= weight <= 1 or any(not 0 <= p <= 1 for p in penalties):
        raise ValueError('Invalid places retrieval limits')
    query = ' '.join([request.city, *request.interests, request.neighborhood or ''])
    vector = None
    if not lightweight_demo():
        try:
            vector = model_call(ctx, lambda: embedder().encode_query(query))
        except (ImportError, OSError, RuntimeError):
            vector = None
    mode = 'fts_only' if vector is None else 'hybrid'
    fts, vectors = fetch_candidates(request, ctx, vector, pool_size)
    fts = [row for row in fts if eligible(row, request)]
    vectors = [row for row in vectors if eligible(row, request)] if vector is not None else []
    rows = {row['id']: row for row in [*fts, *vectors]}
    fused = reciprocal_rank_fusion([row['id'] for row in fts], *([[row['id'] for row in vectors]] if vector is not None else []))
    candidates = [dict(rows[key], score=score) for key, score in fused[:pool_size]]
    if vector is not None and settings['rerank'] and candidates:
        for row in candidates[:40]:
            row['text'] = clean_tool_result({'description': row['name'] + '. ' + (row['description'] or '')})['description']
        try:
            reranked = model_call(ctx, lambda: reranker().rerank(candidates[:40], query, limit=40))
        except (ImportError, OSError, RuntimeError):
            pass  # Cached cross-encoder unavailable: retain honest hybrid scores/mode.
        else:
            candidates = [dict(row, score=row['rerank_score']) for row in reranked]
            mode = 'hybrid+rerank'
    ctx.check()
    selected = mmr(candidates, request.max_results, weight=weight,
                   neighborhood_penalty=penalties[0], category_penalty=penalties[1])
    return [present(row, mode) for row in selected]

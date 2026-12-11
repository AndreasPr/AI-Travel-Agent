"""Read-only bounded places retrieval with shared RRF/reranking and diverse selection."""
import math
from functools import lru_cache
from threading import Lock

from sqlalchemy import func, select, text

from backend.observability.telemetry import span
from backend.demo import enabled as lightweight_demo
from backend.places.storage import places
from backend.places.fts import build_fts_query
from backend.places.variants import QueryBuilder, model_spec, storage_column
from backend.places.experiments import cached, expand, stage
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
    """Incremental vectorized MMR with the original ID tie-break and penalties."""
    import numpy as np

    rows = list({row['id']: row for row in candidates}.values())
    if not rows or limit <= 0:
        return []
    scores = np.asarray([float(row['score']) for row in rows], dtype=np.float64)
    low, high = float(scores.min()), float(scores.max())
    relevance = (scores-low)/(high-low) if high > low else np.ones(len(rows))
    # Group dimensions to retain the scalar contract for missing/mismatched vectors.
    dimensions = np.asarray([len(r['embedding']) if r.get('embedding') is not None else 0 for r in rows])
    width = int(dimensions.max())
    matrix = np.zeros((len(rows), width), dtype=np.float64)
    for i, row in enumerate(rows):
        if dimensions[i]:
            matrix[i, :dimensions[i]] = row['embedding']
    norms = np.linalg.norm(matrix, axis=1)
    valid = np.isfinite(norms) & (norms > 0)
    matrix[~valid] = 0
    matrix[valid] /= norms[valid, None]
    redundancy = np.zeros(len(rows))
    available = set(range(len(rows)))
    chosen = []
    while available and len(chosen) < limit:
        utility = weight*relevance-(1-weight)*redundancy
        pick = min(available, key=lambda i: (-float(utility[i]), rows[i]['id']))
        chosen.append(rows[pick])
        available.remove(pick)
        similarity = np.clip(matrix @ matrix[pick], -1, 1)
        similarity[dimensions != dimensions[pick]] = 0
        similarity += np.asarray([
            (neighborhood_penalty if row.get('neighborhood_effective') is not None
             and row['neighborhood_effective'] == rows[pick].get('neighborhood_effective') else 0)
            + (category_penalty if row['category'] == rows[pick]['category'] else 0)
            for row in rows])
        redundancy = similarity if len(chosen) == 1 else np.maximum(redundancy, similarity)
    return chosen


def eligible(row, request):
    """Mirror SQL constraints before returning evidence, including injected test adapters."""
    return (row['city'] == request.city and row['category'] in request.categories
        and row['category'] in {'see', 'do', 'eat', 'drink', 'buy'}
        and row['id'] not in request.exclude_place_ids
        and (request.neighborhood is None or row['neighborhood_effective'] == request.neighborhood)
        and 'out_of_area' not in (row.get('flags') or [])
        and (request.include_unlocated or (row['coord_quality'] != 'none'
             and row['lat'] is not None and row['lon'] is not None)))


def fetch_candidates(request, ctx, vector, pool_size, *, column=None, query_text=None):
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
    query = build_fts_query(request.city, request.interests, query_text=query_text,
                            mode=read_yaml(CONFIG_DIR / 'places.yaml')['search'].get('fts_query_mode', 'and'))
    ranked = func.ts_rank_cd(places.c.search_text, query)
    base = select(places).where(*filters)
    if column is not None and column.table is not places:
        base = select(places, column.label('variant_embedding')).outerjoin(column.table, column.table.c.place_id == places.c.id).where(*filters)
    with ctx.runtime.session_factory() as session:
        # These searches never mutate inventory. The envelope ledger is saved separately.
        with span('retrieval.db_session_setup'):
            session.execute(text('SET TRANSACTION READ ONLY'))
            session.execute(select(func.set_config('statement_timeout', str(max(1, int(ctx.remaining()*1000))), True)))
        ctx.check()
        fts_base = base.where(places.c.search_text.op('@@')(query)) if words else base
        with stage('fts_sql'):
            fts = [dict(row) for row in session.execute(fts_base
                    .order_by(ranked.desc(), places.c.id).limit(pool_size)).mappings()]
        vectors = []
        if vector is not None:
            ctx.check()
            chosen_column = places.c.embedding if column is None else column
            vector_base = base
            if chosen_column.table is not places:
                vector_base = select(places, chosen_column.label('variant_embedding')).join(chosen_column.table, chosen_column.table.c.place_id == places.c.id).where(*filters)
            with stage('vector_sql'):
                vectors = [dict(row) for row in session.execute(vector_base.where(chosen_column.is_not(None))
                           .order_by(chosen_column.cosine_distance(vector), places.c.id).limit(pool_size)).mappings()]
            if chosen_column.table is not places:
                for row in vectors:
                    row['embedding'] = row.pop('variant_embedding')
        if column is not None and column.table is not places:
            for row in fts:
                row['embedding'] = row.pop('variant_embedding')
    return fts, vectors


def present(row, mode):
    with span('retrieval.sanitize'):
        return _present(row, mode)


def _present(row, mode):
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
    raw = ' '.join([request.city, *request.interests, request.neighborhood or ''])
    model = settings['embedding_model']
    spec = model_spec(model)
    builder = QueryBuilder(settings['query_variant'], settings, spec)
    query = builder.build(raw, city=request.city, interests=request.interests, neighborhood=request.neighborhood or '')
    queries = [query, *expand(raw, settings['multi_query'])]
    rankings, weights, rows = [], [], {}
    vector = None
    for index, variant in enumerate(queries):
        if index:
            variant = builder.build(variant, city=request.city, interests=(), neighborhood=request.neighborhood or '')
        vector = None
        if not lightweight_demo():
            try:
                with stage('query_embedding'):
                    encoder = embedder() if model == 'bge_small' else comparison_embedder(spec['model'], spec.get('revision'))
                    vector = cached(('embedding', spec['model'], spec.get('revision'), variant), lambda encoder=encoder, variant=variant: model_call(ctx, lambda: encoder.encode_query(variant)),
                                    enabled=settings['query_cache'], size=settings['cache_size'])
            except (ImportError, OSError, RuntimeError):
                vector = None
        options = {}
        if model != 'bge_small' or settings['embedding_variant'] != 'v1':
            options['column'] = storage_column(model, settings['embedding_variant'])
        if index:
            options['query_text'] = queries[index]
        fts, vectors = fetch_candidates(request, ctx, vector, pool_size, **options)
        fts = [row for row in fts if eligible(row, request)]
        vectors = [row for row in vectors if eligible(row, request)] if vector is not None else []
        rows.update({row['id']: row for row in [*fts, *vectors]})
        rankings.append([r['id'] for r in fts])
        weights.append(settings['fts_weight'])
        if vector is not None:
            rankings.append([r['id'] for r in vectors])
            weights.append(settings['vector_weight'])
    mode = 'fts_only' if vector is None else 'hybrid'
    with stage('rrf'):
        fused = reciprocal_rank_fusion(*rankings, k=settings['rrf_k'], weights=weights)
    candidates = [dict(rows[key], score=score) for key, score in fused[:pool_size]]
    depth = int(settings['rerank_depth'])
    if depth not in {20, 40, 80}:
        raise ValueError('Invalid rerank depth')
    if vector is not None and settings['rerank'] and candidates:
        for row in candidates[:depth]:
            row['text'] = clean_tool_result({'description': row['name'] + '. ' + (row['description'] or '')})['description']
        try:
            with stage('cross_encoder'):
                # Include content/model identity so changed rows cannot reuse stale scores.
                from hashlib import sha256
                key = ('rerank', getattr(reranker(), 'model_name', type(reranker()).__name__), query, tuple((r['id'], sha256(r['text'].encode()).hexdigest()) for r in candidates[:depth]))
                def compute():
                    return {r['id']: r['rerank_score'] for r in model_call(ctx, lambda: reranker().rerank(candidates[:depth], query, limit=depth))}
                scores = cached(key, compute, enabled=settings['rerank_cache'], size=settings['cache_size'])
                reranked = sorted([dict(r, rerank_score=scores[r['id']]) for r in candidates[:depth]], key=lambda r: -r['rerank_score'])
        except (ImportError, OSError, RuntimeError):
            pass
        else:
            candidates = [dict(row, score=row['rerank_score']) for row in reranked]
            mode = 'hybrid+rerank'
    ctx.check()
    with stage('mmr'):
        selected = mmr(candidates, request.max_results, weight=weight,
                       neighborhood_penalty=penalties[0], category_penalty=penalties[1])
    return [present(row, mode) for row in selected]


@lru_cache(maxsize=4)
def comparison_embedder(model, revision=None):
    return LocalEmbedder(model_name=model, revision=revision, local_files_only=True)

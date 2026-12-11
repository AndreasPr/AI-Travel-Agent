"""Read-only places evaluation adapter, reusing production fusion, reranking and MMR."""

from copy import deepcopy
from sqlalchemy import select, func
from backend.places.storage import places
from backend.places.fts import build_fts_query
from backend.places.variants import storage_column, model_spec, QueryBuilder
from backend.places.search import comparison_embedder, reranker, mmr, _MODEL_LOCK
from backend.places.experiments import expand
from backend.rag.config import CONFIG_DIR, read_yaml
from backend.rag.retrieval.hybrid import reciprocal_rank_fusion
from backend.security.content import clean_tool_result

MODES = ("vector", "fts", "bm25", "hybrid", "hybrid+rerank", "hybrid+rerank+MMR", "hybrid+rerank+MMR+multi-query")


def configurations():
    base = read_yaml(CONFIG_DIR / "places.yaml")["search"]
    output = {name: dict(mode=name, settings=deepcopy(base)) for name in MODES}
    for variant in ("v1", "v2_no_meta", "v3_tags"):
        for query in ("raw", "bge_instruction", "interest_template"):
            cfg = deepcopy(base)
            cfg.update(embedding_variant=variant, query_variant=query)
            output[f"text:{variant}:{query}"] = dict(mode="hybrid+rerank+MMR", settings=cfg)
    for model in ("bge_small", "bge_base", "e5_small", "minilm"):
        cfg = deepcopy(base)
        cfg.update(embedding_model=model, embedding_variant="v2_no_meta")
        output[f"model:{model}"] = dict(mode="hybrid+rerank+MMR", settings=cfg)
    import json
    from pathlib import Path

    design = json.loads(Path(__file__).with_name("design-v2.json").read_text())
    for key, values in design["one_at_a_time"].items():
        for value in values:
            if value == base[key]:
                continue
            cfg = deepcopy(base)
            cfg[key] = value
            output[f"sweep:{key}:{value}"] = dict(mode="hybrid+rerank+MMR", settings=cfg)
    for mode in ('fts', 'hybrid'):
        cfg = deepcopy(base)
        cfg['fts_query_mode'] = 'or_terms'
        output[mode + '(or_terms)'] = dict(mode=mode, settings=cfg)
    output['hybrid+rerank(header_text)'] = dict(mode='hybrid+rerank', settings={**deepcopy(base), 'rerank_header': True},
                                               exploratory='silver-biased; no default selection')
    for name, entry in list(output.items()):
        if name.startswith(('text:', 'model:')):
            for mode in ('vector', 'hybrid'):
                cfg = deepcopy(entry['settings'])
                cfg['fts_query_mode'] = 'or_terms'
                output['no-rerank:' + mode + ':' + name] = dict(mode=mode, settings=cfg)
    return output


def query_texts(query, settings, spec, use_multi=False):
    """Instruction prefixes affect model input, never PostgreSQL lexical terms."""
    raw = query["query"]
    builder = QueryBuilder(settings["query_variant"], settings, spec)
    vectors = [builder.build(raw, city=query["city"], interests=query.get("tags", []), neighborhood=query.get("neighborhood") or "")]
    lexical = [raw]
    if use_multi:
        extra = expand(raw, {**settings["multi_query"], "enabled": True})
        lexical.extend(extra)
        vectors.extend(builder.build(q, city=query["city"]) for q in extra)
    return vectors, lexical


def retrieve(query, config, connection, limit=10, *, diagnostics=None):
    diagnostics = {} if diagnostics is None else diagnostics
    fts_orders, vector_orders = [], []
    settings = config["settings"]
    mode = config["mode"]
    spec = model_spec(settings["embedding_model"])
    column = storage_column(settings["embedding_model"], settings["embedding_variant"])
    base = select(places)
    if column.table is not places:
        base = select(places, column.label("comparison_vector")).outerjoin(column.table, column.table.c.place_id == places.c.id)
    base = base.where(
        places.c.city == query["city"],
        places.c.category.in_(query.get("categories", ["see", "do", "eat", "drink", "buy"])),
        places.c.lat.is_not(None),
        places.c.lon.is_not(None),
        places.c.coord_quality != "none",
        ~func.coalesce(places.c.flags.any("out_of_area"), False),
    )
    queries, lexical_queries = query_texts(query, settings, spec, "multi-query" in mode)
    built = queries[0]
    raw = query["query"]
    pool = settings["candidate_pool_size"]
    rows = {}
    rankings = []
    weights = []
    for query_index, text in enumerate(queries):
        if mode in {"fts", "bm25"} or mode.startswith("hybrid"):
            if mode == "bm25":
                from rank_bm25 import BM25Okapi
                import re

                found = [dict(r) for r in connection.execute(base.order_by(places.c.id)).mappings()]

                def tokenize(s):
                    return re.findall(r"\w+", s.casefold())

                if found:
                    scores = BM25Okapi([tokenize(r["name"] + " " + (r["description"] or "")) or [""] for r in found]).get_scores(
                        tokenize(raw)
                    )
                    found = [dict(r, score=float(s)) for r, s in zip(found, scores, strict=True)]
                    found = sorted(found, key=lambda r: (-r["score"], r["id"]))[:pool]
            else:
                # Embedding instructions must never become lexical search terms.
                lexical = lexical_queries[query_index]
                ts = build_fts_query(query["city"], query.get("tags", []), query_text=lexical, mode=settings.get("fts_query_mode", "and"))
                found = [
                    dict(r)
                    for r in connection.execute(
                        base.where(places.c.search_text.op("@@")(ts))
                        .order_by(func.ts_rank_cd(places.c.search_text, ts).desc(), places.c.id)
                        .limit(pool)
                    ).mappings()
                ]
            if mode != "bm25":
                fts_orders.append([r["id"] for r in found])
            rows.update({r["id"]: r for r in found})
            rankings.append([r["id"] for r in found])
            weights.append(settings["fts_weight"])
        if mode == "vector" or mode.startswith("hybrid"):
            with _MODEL_LOCK:
                encoder = comparison_embedder(spec["model"], spec.get("revision"))
                vector = encoder.encode_query(text)
            found = [
                dict(r)
                for r in connection.execute(
                    base.where(column.is_not(None)).order_by(column.cosine_distance(vector), places.c.id).limit(pool)
                ).mappings()
            ]
            vector_orders.append([r["id"] for r in found])
            if not found:
                raise ValueError("No comparison vectors; populate model/variant first")
            rows.update({r["id"]: r for r in found})
            rankings.append([r["id"] for r in found])
            weights.append(settings["vector_weight"])
    fused = reciprocal_rank_fusion(*rankings, k=settings["rrf_k"], weights=weights)
    diagnostics['fts_empty'] = not any(fts_orders) if fts_orders else None
    diagnostics['hybrid_differs_from_vector'] = ([key for key, _ in fused[:limit]] != vector_orders[0][:limit]) if mode.startswith('hybrid') and len(vector_orders) == 1 else None
    candidates = [dict(rows[key], score=score) for key, score in fused[:pool]]
    for row in candidates:
        if column.table is not places:
            row["embedding"] = row.get("comparison_vector")
    if "rerank" in mode and candidates:
        depth = settings["rerank_depth"]
        for row in candidates[:depth]:
            row["text"] = rerank_text(row, header=settings.get("rerank_header", False))
        diagnostics["rerank_inputs"] = [{"id": r["id"], "text": r["text"]} for r in candidates[:depth]]
        with _MODEL_LOCK:
            candidates = [dict(r, score=r["rerank_score"]) for r in reranker().rerank(candidates[:depth], built, limit=depth)]
    if "MMR" in mode:
        return mmr(
            candidates,
            limit,
            weight=settings["mmr_lambda"],
            neighborhood_penalty=settings["same_neighborhood_penalty"],
            category_penalty=settings["same_category_penalty"],
        )
    return candidates[:limit]


def rerank_text(row, *, header=False):
    text = row['name'] + '. ' + (row['description'] or '')
    if header:
        text = f"{row['city']} > {row.get('neighborhood_effective') or ''} > {row['category']}: " + text
    return clean_tool_result({'description': text})['description']


def validity_modes():
    return [name for name in configurations() if name.startswith(('text:', 'model:', 'no-rerank:')) or name in {
        'vector', 'fts', 'bm25', 'hybrid', 'hybrid+rerank', 'hybrid+rerank+MMR',
        'fts(or_terms)', 'hybrid(or_terms)', 'hybrid+rerank(header_text)'}]

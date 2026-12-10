"""Blind human review queues; never infer or prefill relevance judgments."""
import argparse
import csv
import json
import random
from pathlib import Path

TYPES = {'vague_intent', 'exact_name', 'misspelling', 'neighborhood', 'price', 'hours', 'mood'}


def write_queue(path, rows, fields):
    path = Path(path)
    if path.exists():
        with path.open() as handle:
            if any(r.get('relevant', '').strip() for r in csv.DictReader(handle)):
                raise ValueError('Existing human labels must not be overwritten')
    with path.open('w') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def blind_pool(query, mode_rows, seed=42):
    pooled = {r['id']: r for rows in mode_rows for r in rows[:10]}
    items = [pooled[k] for k in sorted(pooled)]
    random.Random(seed).shuffle(items)
    return [dict(query=query['query'], type=query['type'], place_id=r['id'], name=r['name'],
                 category=r['category'], neighborhood=r.get('neighborhood_effective') or '',
                 description=r.get('description') or '', hours=r.get('hours_text') or '',
                 price=r.get('price_raw') or '', url=r.get('source_url') or '', relevant='') for r in items]


def prose_queue():
    known, positive = set(), set()
    for path in ['eval/retrieval/candidates.csv', 'eval/retrieval/new-candidates-v2.csv']:
        if Path(path).exists():
            with Path(path).open() as handle:
                for r in csv.DictReader(handle):
                    if r.get('relevant', '').strip() in {'0', '1', 'unsure'}:
                        known.add((r['query'], r['chunk_id']))
                    if r.get('relevant', '').strip() == '1':
                        positive.add(r['query'])
    for line in Path('eval/retrieval/queries.jsonl').read_text().splitlines():
        q = json.loads(line)
        if q.get('relevant_chunk_ids'):
            positive.add(q['query'])
        known.update((q['query'], k) for k in q.get('relevant_chunk_ids', []))
    pairs = {}
    for line in Path('eval/results/prose-v2-runs.jsonl').read_text().splitlines():
        r = json.loads(line)
        if r['query'] not in positive:
            continue
        for rank, key in enumerate(r['ranked_ids'][:5], 1):
            pair = r['query'], key
            if pair not in known:
                pairs[pair] = min(rank, pairs.get(pair, rank))
    rows = [dict(query=q, chunk_id=k, best_rank=rank, relevant='') for (q,k),rank in sorted(pairs.items())]
    write_queue('eval/retrieval/prose-label-queue.csv', rows, ['query', 'chunk_id', 'best_rank', 'relevant'])
    print(f'Unlabeled prose pairs with best_rank <= 5 and positive query: {len(rows)}')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--prose', action='store_true')
    parser.add_argument('--queries', default='eval/retrieval/gold-places-queries.csv')
    parser.add_argument('--output', default='eval/retrieval/gold-places-label-queue.csv')
    parser.add_argument('--city', default='Lisbon')
    args = parser.parse_args()
    if args.prose:
        prose_queue()
        return
    with Path(args.queries).open() as handle:
        queries = list(csv.DictReader(handle))
    if not queries or any(not q['query'].strip() or q['query'].startswith('EXAMPLE DELETE:') or q['type'] not in TYPES for q in queries):
        parser.error('M18: delete example rows and supply human-authored queries with supported types')
    if len({q['query'].strip().casefold() for q in queries}) != len(queries):
        parser.error('Duplicate queries')
    from backend.db.connect import engine
    from eval.retrieval.places_v2 import configurations, retrieve
    configs = configurations()
    rows = []
    with engine.connect() as conn:
        for q in queries:
            request = dict(query=q['query'], city=args.city, tags=[], neighborhood=None)
            selections = []
            for mode in ['vector', 'hybrid', 'hybrid+rerank', 'bm25']:
                cfg = configs[mode]
                cfg['settings']['fts_query_mode'] = 'or_terms'
                selections.append(retrieve(request, cfg, conn))
            rows.extend(blind_pool(q, selections))
    write_queue(args.output, rows, ['query', 'type', 'place_id', 'name', 'category', 'neighborhood', 'description', 'hours', 'price', 'url', 'relevant'])
    print(f'Blind places queue: {len(rows)} pairs; relevance blank; pending M18')


if __name__ == '__main__':
    main()

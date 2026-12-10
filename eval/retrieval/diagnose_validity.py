"""Read-only R2a validity diagnostics; preserves the original query construction."""
import json
from pathlib import Path
from sqlalchemy import select, func
from backend.db.connect import engine
from backend.places.storage import places
from backend.places.variants import passage
from backend.places.search import reranker
from backend.rag.config import CONFIG_DIR, read_yaml
from backend.security.content import clean_tool_result
from eval.retrieval.places_v2 import configurations, retrieve


def main():
    queries = [json.loads(s) for s in Path('eval/retrieval/silver-places.jsonl').read_text().splitlines()][:300]
    keywords = read_yaml(CONFIG_DIR / 'place_tags.yaml')['keywords']
    result = {'n': len(queries), 'empty_counts': {'evaluation': 0, 'planner': 0}, 'examples': [], 'rerank': []}
    with engine.connect() as conn:
        for q in queries:
            words = sorted(set(q['tags'] + [w for tag in q['tags'] for w in keywords.get(tag, [])]))
            example = {'query': q['query']}
            for name, lexical in [('evaluation', q['query']), ('planner', ' OR '.join(words) if words else q['city'])]:
                ts = func.websearch_to_tsquery('simple', lexical)
                filters = [places.c.city == q['city'], places.c.category.in_(['see', 'do', 'eat', 'drink', 'buy']),
                           places.c.lat.is_not(None), places.c.lon.is_not(None), places.c.coord_quality != 'none',
                           ~func.coalesce(places.c.flags.any('out_of_area'), False)]
                # Production does not apply an @@ filter for an empty interest list.
                if name == 'evaluation' or words:
                    filters.append(places.c.search_text.op('@@')(ts))
                count = conn.execute(select(func.count()).select_from(places).where(*filters)).scalar_one()
                result['empty_counts'][name] += count == 0
                example[name] = {'input': lexical, 'tsquery': str(conn.execute(select(ts)).scalar_one()), 'matches': count}
            if len(result['examples']) < 5:
                result['examples'].append(example)
        for q in queries[:5]:
            candidates = retrieve(q, configurations()['hybrid'], conn, limit=40)
            before = [r['id'] for r in candidates[:5]]
            for row in candidates:
                row['text'] = clean_tool_result({'description': row['name']+'. '+(row['description'] or '')})['description']
            after = reranker().rerank(candidates, q['query'], limit=5)
            result['rerank'].append({'query': q['query'], 'query_id': q['id'], 'before_top5': before,
                'after_top5': [r['id'] for r in after], 'relevant_ids': q['relevant_ids'],
                'inputs': [{'place_id': r['id'], 'rerank_text': r['text'], 'embedding_text': passage(r),
                            'source': {'url': r.get('source_url'), 'revision_id': r.get('source_revision_id'), 'license': r.get('license')},
                            'label_rule_relevant': r['id'] in q['relevant_ids']} for r in candidates]})
    result['empty_fts_rate'] = {k: v/len(queries) for k,v in result['empty_counts'].items()}
    path = Path('eval/results/retrieval-validity-diagnosis.json')
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False)+'\n')
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()

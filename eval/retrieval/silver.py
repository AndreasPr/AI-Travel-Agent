"""Automatic silver queries and labels from existing places, never human gold."""

import argparse
import hashlib
import json
import random
import re
from pathlib import Path


def normalized(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def contains_name(query, name):
    name = normalized(name)
    return bool(name and f" {name} " in f" {normalized(query)} ")


def compatible(category, tags):
    from backend.rag.config import CONFIG_DIR, read_yaml
    allowed = read_yaml(CONFIG_DIR / 'retrieval_eval.yaml')['category_tags'].get(category, [])
    return bool(tags) and set(tags) <= set(allowed)


def query_problem(query):
    words = re.findall(r"\w+", query.casefold())
    if not query.strip() or '{' in query or re.search(r'\bin\s*[,?]', query):
        return 'empty_slot'
    if '  ' in query:
        return 'double_spaces'
    stems = [{'activities': 'activity', 'drinks': 'drink'}.get(w, w) for w in words]
    if len(stems) != len(set(stems)):
        return 'repeated_word'
    return None


def generate(rows, minimum=300, seed=42, *, report=None):
    from collections import Counter
    removed = Counter({key: 0 for key in ('empty_slot', 'double_spaces', 'repeated_word', 'incompatible', 'exact_name', 'duplicate', 'no_relevance')})
    rows = sorted((r for r in rows if r['category'] in {'see', 'do', 'eat', 'drink', 'buy'}
                   and r.get('lat') is not None and r.get('lon') is not None
                   and 'out_of_area' not in (r.get('flags') or [])), key=lambda r: r['id'])
    templates = ['Find {topic} in {area}', 'Suggestions for {topic} near {area}',
                 'Where can I enjoy {topic} around {area}?', 'Explore {topic} during a visit to {area}',
                 'Recommend {topic} within {area}', 'Looking for {topic} around {area}',
                 'Help me discover {topic} in {area}', 'Options for {topic} near {area}']
    categories = {'see': 'sights', 'do': 'options', 'eat': 'places to eat', 'drink': 'venues', 'buy': 'stores'}
    candidates, seen = [], set()
    for row in rows:
        tags = sorted(set(row.get('interest_tags') or []))
        tag_sets = [tags] + [[tag] for tag in tags] if len(tags) > 1 else [tags]
        for tag_set in tag_sets:
            tag = ' '.join(tag_set)
            if not compatible(row['category'], tag_set):
                removed['incompatible'] += len(templates)
                continue
            area = row.get('neighborhood_effective') or row['city']
            if area != row['city']:
                area += ', ' + row['city']
            relevant = [r['id'] for r in rows if r['city'] == row['city'] and r['category'] == row['category']
                        and (not row.get('neighborhood_effective') or r.get('neighborhood_effective') == row['neighborhood_effective'])
                        and set(tag_set) <= set(r.get('interest_tags') or [])]
            for index, template in enumerate(templates):
                query = template.format(topic=tag+' '+categories[row['category']], area=area)
                problem = query_problem(query)
                if problem:
                    removed[problem] += 1
                    continue
                if any(contains_name(query, r['name']) for r in rows):
                    removed['exact_name'] += 1
                    continue
                if query in seen:
                    removed['duplicate'] += 1
                    continue
                if not relevant:
                    removed['no_relevance'] += 1
                    continue
                seen.add(query)
                candidates.append(dict(id=hashlib.sha256(query.encode()).hexdigest()[:20], query=query,
                    source='silver', track='places', target_id=row['id'], target_name=row['name'], city=row['city'],
                    category=row['category'], neighborhood=row.get('neighborhood_effective'), tags=tag_set,
                    query_type=f'template_{index}', relevant_ids=sorted(relevant), contains_target_name=False))
    random.Random(seed).shuffle(candidates)
    if report is not None:
        report.update(removed=dict(removed), final_count=len(candidates), requested_minimum=minimum,
                      below_minimum=len(candidates)<minimum, exact_name_leaks=0,
                      singleton_rule_groups=sum(len(q['relevant_ids']) == 1 for q in candidates),
                      note='All matching places under category/tag/city/neighborhood rule included; singleton groups cannot supply two labels.')
    return candidates


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--city", default="Lisbon")
    parser.add_argument("--output", default="eval/retrieval/silver-places-validity.jsonl")
    args = parser.parse_args()
    from backend.db.connect import engine
    from backend.places.storage import places
    from sqlalchemy import select

    with engine.connect() as conn:
        rows = [dict(r) for r in conn.execute(select(places).where(places.c.city == args.city)).mappings()]
    report = {}
    queries = generate(rows, report=report)
    Path(args.output).with_suffix(".report.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report, indent=2))
    Path(args.output).write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in queries))
    print(
        json.dumps(
            dict(
                source="silver",
                queries=len(queries),
                exact_name_leaks=sum(q["contains_target_name"] for q in queries),
                targets=len({q["target_id"] for q in queries}),
                seed=42,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

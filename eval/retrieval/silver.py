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


def generate(rows, minimum=300, seed=42):
    rows = sorted(
        (
            r
            for r in rows
            if r["category"] in {"see", "do", "eat", "drink", "buy"}
            and r.get("lat") is not None
            and r.get("lon") is not None
            and "out_of_area" not in (r.get("flags") or [])
        ),
        key=lambda r: r["id"],
    )
    categories = {"see": "sights", "do": "activities", "eat": "places to eat", "drink": "places for drinks", "buy": "shopping"}
    templates = [
        "Find {tags} {category} in {area}, {city}",
        "Where can I find {tags} {category} around {area} in {city}?",
        "{city} visit: {tags} and {category} around {area}",
        "Suggestions for {category} with {tags} in {area}, {city}",
    ]
    candidates = []
    seen = set()
    for row in rows:
        tags = sorted(set(row.get("interest_tags") or []))
        for tag_set in ([tags] + [[tag] for tag in tags]) if tags else [[]]:
            for index, template in enumerate(templates):
                query = template.format(
                    tags=" ".join(tag_set),
                    category=categories[row["category"]],
                    area=row.get("neighborhood_effective") or row["city"],
                    city=row["city"],
                )
                # Remove any accidentally included target name rather than giving lexical retrieval a shortcut.
                if contains_name(query, row["name"]):
                    continue
                if query in seen:
                    continue
                seen.add(query)
                relevant = {row["id"]}
                if row.get("neighborhood_effective") and tag_set:
                    relevant.update(
                        r["id"]
                        for r in rows
                        if r.get("neighborhood_effective") == row["neighborhood_effective"]
                        and set(tag_set) <= set(r.get("interest_tags") or [])
                    )
                identifier = hashlib.sha256(query.encode()).hexdigest()[:20]
                candidates.append(
                    dict(
                        id=identifier,
                        query=query,
                        source="silver",
                        track="places",
                        target_id=row["id"],
                        target_name=row["name"],
                        city=row["city"],
                        category=row["category"],
                        neighborhood=row.get("neighborhood_effective"),
                        tags=tag_set,
                        query_type=f"template_{index}",
                        relevant_ids=sorted(relevant),
                        contains_target_name=contains_name(query, row["name"]),
                    )
                )
    random.Random(seed).shuffle(candidates)
    if len(candidates) < minimum:
        raise ValueError(f"Only {len(candidates)} unique name-free queries; need {minimum}. No rows fabricated.")
    return candidates


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--city", default="Lisbon")
    parser.add_argument("--output", default="eval/retrieval/silver-places.jsonl")
    args = parser.parse_args()
    from backend.db.connect import engine
    from backend.places.storage import places
    from sqlalchemy import select

    with engine.connect() as conn:
        rows = [dict(r) for r in conn.execute(select(places).where(places.c.city == args.city)).mappings()]
    queries = generate(rows)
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

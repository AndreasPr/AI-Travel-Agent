"""Opt-in comparison embeddings; never overwrite the current places vector."""
import argparse
import json
from pathlib import Path
from time import perf_counter
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from backend.places.storage import places
from backend.places.variants import TABLES, VARIANTS, model_spec, passage
from backend.rag.embeddings import LocalEmbedder
from backend.rag.config import CONFIG_DIR, read_yaml


def reembed(connection, encoder, model, variant, batch_size=32):
    if model == 'bge_small' and variant == 'v1':
        raise ValueError('Current embedding is immutable here; use a comparison variant')
    table, column = TABLES[model], VARIANTS[variant]
    spec = model_spec(model)
    rows = list(connection.execute(select(places).order_by(places.c.id)).mappings())
    started = perf_counter()
    embedding_seconds = 0.0
    for offset in range(0, len(rows), batch_size):
        batch = rows[offset:offset+batch_size]
        embedding_started = perf_counter()
        vectors = encoder.encode([spec['passage_prefix'] + passage(row, variant) for row in batch])
        embedding_seconds += perf_counter()-embedding_started
        for row, vector in zip(batch, vectors, strict=True):
            if len(vector) != spec['dimensions']:
                raise ValueError('Embedding dimension mismatch')
            statement = insert(table).values(place_id=row['id'], **{column: vector})
            connection.execute(statement.on_conflict_do_update(index_elements=['place_id'], set_={column: getattr(statement.excluded, column)}))
    seconds = perf_counter()-started
    return dict(model=spec['model'], model_key=model, variant=variant, dimensions=spec['dimensions'], rows=len(rows),
                seconds=seconds, rows_per_second=len(rows)/seconds if seconds else 0,
                embedding_seconds=embedding_seconds, embedding_seconds_per_1000_rows=embedding_seconds*1000/len(rows) if rows else None)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--variant', choices=list(VARIANTS), required=True)
    parser.add_argument('--model', choices=list(TABLES), default='bge_small')
    parser.add_argument('--output', default='eval/results/embedding-comparison.jsonl')
    parser.add_argument('--all', action='store_true', help='Measure every configured candidate, retaining failed rows')
    args = parser.parse_args()
    from backend.db.connect import engine
    from huggingface_hub import snapshot_download
    results = []
    for key in (list(TABLES) if args.all else [args.model]):
        spec = model_spec(key)
        try:
            # Read only the already-installed snapshot; never initiate a download.
            snapshot = Path(snapshot_download(spec['model'], revision=spec.get('revision'), local_files_only=True))
            disk_bytes = sum(p.stat().st_size for p in snapshot.rglob('*') if p.is_file())
            loading = perf_counter()
            encoder = LocalEmbedder(model_name=spec['model'], revision=snapshot.name, local_files_only=True)
            encoder._load_model()
            loading = perf_counter()-loading
            with engine.begin() as connection:
                result = reembed(connection, encoder, key, args.variant,
                                 read_yaml(CONFIG_DIR / 'places.yaml')['embedding_batch_size'])
            result.update(model_snapshot_bytes=disk_bytes, revision=snapshot.name, status='measured', model_load_seconds=loading, measurement_version=2)
        except Exception as exc:
            result = dict(model=spec['model'], model_key=key, variant=args.variant, dimensions=spec['dimensions'],
                          status='not run', reason=type(exc).__name__, revision=spec.get('revision'))
        results.append(result)
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open('a') as handle:
            handle.write(json.dumps(result)+'\n')
        print(json.dumps(result, indent=2), flush=True)
    if any(row['status'] == 'not run' for row in results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()

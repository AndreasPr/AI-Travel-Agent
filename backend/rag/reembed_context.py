"""Read stored prose; write only optional contextual vectors, with no fetching."""
import argparse
from collections import Counter
import json
from time import perf_counter
from pathlib import Path
from sqlalchemy import select, update
from backend.db.models import Document, DocumentChunk
from backend.rag.context import embedding_text, existing_section
from backend.rag.config import get_embedding_model_name
from backend.rag.embeddings import LocalEmbedder


def reembed_context(connection, encoder, batch_size=32):
    rows = list(connection.execute(select(DocumentChunk.id, DocumentChunk.city, DocumentChunk.topic,
                DocumentChunk.text, Document.text.label('document_text')).join(Document, Document.id == DocumentChunk.document_id)
                .order_by(DocumentChunk.id)).mappings())
    counts = Counter()
    started = perf_counter()
    for offset in range(0, len(rows), batch_size):
        batch = rows[offset:offset+batch_size]
        texts = []
        for row in batch:
            heading, basis = existing_section(row, row['document_text'])
            counts[basis] += 1
            texts.append(embedding_text({**row, 'heading': heading}, True))
        vectors = encoder.encode(texts)
        for row, vector in zip(batch, vectors, strict=True):
            if len(vector) != 384:
                raise ValueError('Contextual prose requires the existing 384-dimensional model')
            connection.execute(update(DocumentChunk).where(DocumentChunk.id == row['id']).values(embedding_context=vector))
    return dict(rows=len(rows), seconds=perf_counter()-started, header_sources=dict(counts), model=get_embedding_model_name())


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output', default='eval/results/prose-context.json')
    args=parser.parse_args()
    from backend.db.connect import engine
    with engine.begin() as connection:
        result=reembed_context(connection,LocalEmbedder(local_files_only=True))
    Path(args.output).write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()

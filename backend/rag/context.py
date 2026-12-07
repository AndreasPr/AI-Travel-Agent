"""Optional embedding-only headers and bounded parent context with child citations."""
from backend.rag.config import CONFIG_DIR, read_yaml


def settings():
    return read_yaml(CONFIG_DIR / 'models.yaml')['retrieval'].get('prose', {})


def embedding_text(chunk, enabled=False):
    return f"{chunk['city']} > {chunk.get('heading') or chunk.get('topic') or 'overview'}\n{chunk['text']}" if enabled else chunk['text']


def parent_window(child, siblings, *, neighbors=1, max_chars=2400):
    if not 0 <= neighbors <= 3 or not 1 <= max_chars <= 10000:
        raise ValueError('Invalid parent context bound')
    matching = sorted((r for r in siblings if r['document_id'] == child['document_id'] and r.get('section', r.get('topic')) == child.get('section', child.get('topic')) and abs(r['chunk_index']-child['chunk_index']) <= neighbors), key=lambda r:r['chunk_index'])
    # Child remains the only cited text. Parent context is separate untrusted data.
    parent = '\n\n'.join(r['text'] for r in matching)[:max_chars]
    return {**child, 'parent_text': parent, 'citation_chunk_id': child['chunk_id']}


def expand_parents(rows):
    cfg = settings()
    if not cfg.get('parent_window'):
        return rows
    from sqlalchemy import select
    from backend.db.connect import SessionLocal
    from backend.db.models import DocumentChunk, Document
    result = []
    with SessionLocal() as session:
        for row in rows:
            n = cfg['parent_neighbors']
            if not 0 <= n <= 3:
                raise ValueError('Invalid parent neighbor bound')
            document = session.get(Document, row['document_id'])
            source = document.text if document else ''
            row = {**row, 'section': existing_section(row, source)[0]}
            chunks = session.execute(select(DocumentChunk).where(DocumentChunk.document_id == row['document_id'],
                DocumentChunk.chunk_index.between(row['chunk_index']-n, row['chunk_index']+n)).order_by(DocumentChunk.chunk_index)).scalars()
            siblings = [dict(document_id=c.document_id, chunk_index=c.chunk_index, text=c.text,
                             section=existing_section({'text': c.text, 'topic': c.topic}, source)[0]) for c in chunks]
            result.append(parent_window(row, siblings, neighbors=n, max_chars=cfg['parent_max_chars']))
    return result


def existing_section(chunk, document_text):
    """Recover a unique heading from stored source text; otherwise label its topic."""
    from backend.rag.ingestion.chunker import _sectionize
    headings = {heading for heading, body in _sectionize(document_text or '') if chunk['text'] in body}
    if len(headings) == 1:
        return next(iter(headings)), 'stored_heading'
    return chunk.get('topic') or 'overview', 'stored_topic_fallback'

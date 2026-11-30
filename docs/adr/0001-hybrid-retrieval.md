# 0001. Hybrid retrieval and local embeddings

## Status
Accepted — documents the implemented choice; operational verification is separate.

## Context and problem statement
Travel questions mix semantic intent and literal place names. Retrieval must retain source attribution and operate without a paid embedding API.

## Decision drivers
Grounded evidence, free operation, bounded resource usage, maintainability and reproducible verification.

## Considered options
Vector-only retrieval; lexical-only retrieval; a separate hosted vector service.

## Decision outcome
Use configurable local embeddings and PostgreSQL vector retrieval, lexical retrieval and optional reciprocal-rank fusion/reranking. Retain vector-only as a first-class baseline; the lightweight hosted profile uses full-text search.

## Evidence and validation
The saved retrieval report measures vector MRR 0.88 and nDCG@10 0.78 against naive hybrid MRR 0.53 and nDCG@10 0.59 on 29 labeled queries. Vector beat naive hybrid on these metrics; this does not prove universal superiority. The local default remains configurable hybrid and must not be advertised as the measured winner. Confidence intervals and pooled single-reviewer labels limit inference.

## Consequences
Fusion broadens candidates but can reduce ranking quality. Local models consume memory; hosted full-text avoids that footprint but has different quality. Cached BM25 needs refresh after ingestion.

## Links
[Implementation](../../backend/rag/search.py) · [Supporting documentation or result](../../eval/results/retrieval.md)

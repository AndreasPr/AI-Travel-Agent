# 0004. PostgreSQL and pgvector

## Status
Accepted — documents the implemented choice; operational verification is separate.

## Context and problem statement
The application needs transactions for ownership, quotas and itinerary versions alongside retrieval over attributed chunks.

## Decision drivers
Grounded evidence, free operation, bounded resource usage, maintainability and reproducible verification.

## Considered options
A separate vector database plus relational store; MariaDB/MindsDB prediction infrastructure.

## Decision outcome
Keep active state, synthetic inventory and retrieval in PostgreSQL with pgvector and Alembic migrations. Retire the MariaDB/MindsDB prediction path from active application behavior.

## Evidence and validation
The data model is implemented in backend/db/models.py. Separate-vector-service capacity advantage is [pending: run make eval]; no comparative infrastructure benchmark exists.

## Consequences
One datastore reduces operational work and supports transactional writes. Retrieval and chat compete for resources; JSON evidence references require application checks. Legacy tables/files may remain and are not active seed inputs.

## Links
[Implementation](../../backend/db/models.py) · [Supporting documentation or result](../INVENTORY_TRANSITION.md)

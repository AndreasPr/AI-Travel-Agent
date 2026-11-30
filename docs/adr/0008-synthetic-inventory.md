# 0008. Deterministic synthetic inventory

## Status
Accepted — documents the implemented choice; operational verification is separate.

## Context and problem statement
Flight and hotel integrations would introduce cost, licensing and availability assumptions that the demo cannot substantiate.

## Decision drivers
Grounded evidence, free operation, bounded resource usage, maintainability and reproducible verification.

## Considered options
Paid booking APIs; unlabeled fabricated quotes; reusing legacy datasets with unverified provenance.

## Decision outcome
Generate reproducible fictional inventory from city/airport and inventory configuration, label every row synthetic-v1, and seed idempotently. Display synthetic badges and validate quoted prices against ToolResults.

## Evidence and validation
Generator and seed behavior have unit/integration tests. The inventory is not a measurement of real market prices or availability. Legacy provenance warnings are documented separately.

## Consequences
Reproducibility supports testing but cannot validate booking usefulness. Unknown activity costs stay unpriced. Natural-key seeding avoids duplicate inventory; generation changes require deliberate reseeding.

## Links
[Implementation](../../backend/scripts/generate_inventory.py) · [Supporting documentation or result](../../datasets/README.md)

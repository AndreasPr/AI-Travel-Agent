# 0003. Provider-agnostic generation and routing

## Status
Accepted — documents the implemented choice; operational verification is separate.

## Context and problem statement
Free provider availability, limits and output capabilities vary; tests must not depend on a live account.

## Decision drivers
Grounded evidence, free operation, bounded resource usage, maintainability and reproducible verification.

## Considered options
Hardcode a single provider; expose SDK objects throughout the agent; silently retry every error.

## Decision outcome
Normalize responses/errors and route roles from configuration through bounded retries, quota admission and fallbacks. Keep provider-specific continuation metadata private. Replay uses explicit fixtures and never falls through to a network call.

## Evidence and validation
Saved model results are in eval/results/results.json, with different sample sizes and no claim of equivalent quality. Routing experiments must be read with their sample counts.

## Consequences
Normalization simplifies the loop but must preserve provider protocol state. Fallback cannot guarantee availability and may change quality. Paid adapters are not used as a free fallback.

## Links
[Implementation](../../backend/llm/router.py) · [Supporting documentation or result](../LLM_LAYER.md)

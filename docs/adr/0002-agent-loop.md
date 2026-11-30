# 0002. Bounded agent loop and patch edits

## Status
Accepted — documents the implemented choice; operational verification is separate.

## Context and problem statement
Plans require multiple evidence lookups, while unconstrained generation can invent prices or run indefinitely.

## Decision drivers
Grounded evidence, free operation, bounded resource usage, maintainability and reproducible verification.

## Considered options
A single unrestricted generation; unbounded autonomous execution; full-itinerary regeneration for each edit.

## Decision outcome
Use the shared plan/act loop with configured step limits, bounded semantic repairs and deterministic validation. Apply single-day patch operations and preserve unchanged days. Request rejection, provider outage and quota exhaustion bypass schema repair.

## Evidence and validation
Behavior is covered by scripted loop and streaming tests. Live success is not implied by those tests; hosted planning remains [pending: run make eval].

## Consequences
Limits bound cost but may stop useful work. Patches preserve locality but constrain ambiguous edits; ask for the day. Unknown costs prevent a complete budget guarantee.

## Links
[Implementation](../../backend/agent/loop.py) · [Supporting documentation or result](../architecture.md)

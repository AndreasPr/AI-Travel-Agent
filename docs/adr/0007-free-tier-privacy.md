# 0007. Free-tier operation and privacy

## Status
Accepted — documents the implemented choice; operational verification is separate.

## Context and problem statement
A public demo must operate without paid services, but external inference and public data APIs create trust boundaries.

## Decision drivers
Grounded evidence, free operation, bounded resource usage, maintainability and reproducible verification.

## Considered options
Send unrestricted personal data to free services; claim local-only privacy while using hosted inference; require paid private inference.

## Decision outcome
Disclose that hosted requests go to the configured provider. Keep prompt capture off by default, redact recognized personal data, reject sensitive state, require explicit preference confirmation and use owner-scoped storage. Offer local inference as a separately configured option.

## Evidence and validation
Privacy behavior is implemented and tested, but heuristic filters cannot establish comprehensive protection. Review current provider terms before enabling a public route; the project makes no data-retention guarantee on behalf of providers.

## Consequences
Free access is not a privacy guarantee. Authentication emails are stored for accounts; travel prompts should not contain sensitive information. External geocoding/weather queries expose request context. Local inference reduces external inference disclosure but does not make external tools local.

## Links
[Implementation](../../backend/security/content.py) · [Supporting documentation or result](../threat-model.md)

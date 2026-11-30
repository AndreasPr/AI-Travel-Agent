# 0005. Recorded responses for deterministic CI

## Status
Accepted — documents the implemented choice; operational verification is separate.

## Context and problem statement
Live models vary and consume free quota; a pull request must not require secrets or network inference.

## Decision drivers
Grounded evidence, free operation, bounded resource usage, maintainability and reproducible verification.

## Considered options
Call live models on every pull request; substitute synthetic outputs under real model names.

## Decision outcome
Use committed replay responses for deterministic evaluation, fail clearly when required fixtures are missing, and label approved synthetic pipeline fixtures separately. Baselines change deliberately; real model rows must not inherit synthetic scores.

## Evidence and validation
Historical recordings and baseline provenance are inspectable under eval/fixtures and eval/results. The saved offline security report records synthetic pipeline checks, not current live model behavior.

## Consequences
Replay tests contracts and regressions but not current model service quality. Fixtures need review for sensitive data and refresh via explicit operator action. Calibration requires real saved itineraries and human labels.

## Links
[Implementation](../../eval/gate.py) · [Supporting documentation or result](../../eval/README.md)

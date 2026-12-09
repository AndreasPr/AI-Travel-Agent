# CI on public pull requests

`.github/workflows/ci.yml` runs on pull requests, pushes to master and manual dispatch.
It uses hosted Ubuntu runners with read-only repository permissions. The smoke job
is pinned to Ubuntu 24.04 for compatibility with Playwright 1.51; its browser cache
includes the Ubuntu release and architecture. Diagnostics and cleanup use a
non-secret interpolation placeholder if failure occurs before the temporary JWT key
is generated. That placeholder is never used to start the stack. No PR job uses
repository secrets, paid providers, live models, model downloads, registry pushes,
`pull_request_target`, or `continue-on-error`. Test signing keys are generated in the
job, masked and discarded. The manual live evaluation workflow remains separate.

## What each job proves

These are engineering time budgets, **not measured hosted-run durations**. Target:
roughly 15 minutes end-to-end; queue time and cold caches can exceed that. Measure the
first PR's critical path before claiming the target was met.

| Job | Evidence | Target / hard timeout |
|---|---|---|
| lint | Ruff and ESLint accept tracked source | 2–3 / 5 min |
| type-check | Existing backend mypy policy passes | 3–5 / 10 min |
| unit | Offline tests and contracts; backend coverage >=70%; coverage.xml artifact | 3–5 / 10 min |
| integration | Disposable Testcontainers pgvector, migrations, synthetic pipeline, auth and quotas | 3–5 / 10 min |
| frontend | Clean npm install, Vitest and Next production build | 3–5 / 7 min |
| docker (api/web) | Production Dockerfiles build; local image artifacts, no publishing | 5–8 / 12 min each |
| trivy (api/web) | Exact built images have no unexcepted HIGH/CRITICAL advisories, including unfixed findings | 2–3 / 6 min after builds |
| pip-audit | Installed CPU Python dependency graph has no unexcepted known advisories | 3–5 / 10 min |
| npm-audit | npm dependency graph has no HIGH/CRITICAL advisory | 1–2 / 5 min |
| gitleaks | Full checked-out git history passes redacted CLI secret scan | 1–2 / 5 min |
| eval | Calls existing reusable eval-gate.yml; recorded/offline baseline gate, no credentials | 1–3 / 5 min |
| smoke | Exact built images: Playwright register/login/chat/citation flow and short two-session k6 SSE ramp | 3–5 / 7 min after builds |

Synthetic scenarios are **scripted tests of the pipeline**, not model behavior.
The real full-chat replay test explicitly skips until its actual transcript exists.
Legacy integration tests requiring a user's database are not included in the hosted
container target. The evaluation gate retains its existing recorded/synthetic
provenance rules. No test result is a claim of live model quality.

Independent jobs run in parallel. Docker builds are reused by both scanners and smoke;
the browser job never rebuilds them. Superseded runs are cancelled per PR. Old
`test-suite.yml` and `gitleaks.yml` are manual-only to avoid duplicate automatic jobs.
Existing branch protection requiring their old names must be updated deliberately.

## Caches and artifacts

- setup-python caches pip downloads; a platform/requirements-keyed .venv-ci cache
  shares the installed CPU environment between Python jobs.
- CPU PyTorch installs in its own pip process; its private index must never apply
  to the application/test requirements install.
- setup-node caches npm downloads using package-lock.json.
- Chromium cache is keyed by OS and the pinned Playwright version; OS browser
  dependencies are installed even on a cache hit.
- Hugging Face cache is keyed by platform, model configuration and dependencies.
  Offline tests do not populate it with new weights; an empty cache is normal.
- BuildKit's GitHub cache is scoped per image. Trivy caches its advisory database.
- Coverage, raw audit reports, and environment-labeled synthetic performance JSON
  are uploaded. Image artifacts expire after one day.

Caches contain no credentials, .env files or private model data. Fork PR caches
are untrusted inputs and are not reused by a privileged deployment workflow.
See [GitHub cache boundaries](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching).

## Security policy

Security jobs remain blocking. npm audit uses `--audit-level=high`. Trivy collects
all severities and the policy gate blocks HIGH/CRITICAL, even without an upstream fix.
pip-audit blocks every reported advisory except explicitly reviewed entries.

`config/security-exceptions.json` is the narrowly scoped exception registry:
package, exact installed version, advisory, scanner, severity, reachability, reason
and review date. `scripts/ci_security.py` fails on unknown findings, expired entries,
malformed reports or scanner errors. The native `.trivyignore` stays empty because
an advisory-only exclusion cannot express our package/version boundary. Raw findings
remain in artifacts; accepted findings are counted as excepted, never fixed.

See `docs/ci-security-exceptions.md` for every remaining finding and the follow-up
migration branches. No blanket package ignore or `--ignore-unfixed` is permitted.
A severity marked UNKNOWN means the scanner did not provide a score; it is not low risk.

## CodeQL and Dependabot

The owner reports CodeQL default setup is already enabled (repository settings/M7).
No duplicate CodeQL workflow is added. Confirm Python and JavaScript/TypeScript
analysis in the Security tab; settings were not independently verified locally.
Dependabot checks pip, npm, GitHub Actions and both Dockerfiles weekly. Its PRs run
this same secret-free pipeline; dependency updates are never automatically merged.

## Verification and manual step M14

Local checks: `actionlint .github/workflows/*.yml`, `make lint`, `make typecheck`,
`make test-ci`, `make test-containers`, `npm ci`, `npm test`, `npm run build`.
Python must be >=3.11.5 for the approved SoupSieve security update; Docker uses 3.12.
See docs/TEST_SUITE.md for synthetic stack/Playwright/k6 commands.

Push feat/ci and open its PR. Verify every job, inspect raw security reports and the
coverage/performance artifacts, and record total elapsed time. Configure required
checks for the new CI jobs, replacing obsolete Test suite names. Confirm README
badges render. Check a fork PR without repository secrets. These hosted/settings
checks cannot be claimed from local runs alone.

The k6 step alone sets `K6_BROWSER_ARGS=no-sandbox` for its disposable Chromium
process. This avoids the hosted Ubuntu user-namespace sandbox launch restriction
when using the Playwright-downloaded Chromium. It reduces isolation of that browser;
use it only for the verified local synthetic stack. Host AppArmor settings, application
containers and other jobs are not changed. The CPU `scaling_cur_freq` message in a
Chromium crash log alone does not establish the original crash cause; verify the
next hosted run. k6 must complete at least one successful SSE session, retain zero
SSE errors, and exit successfully. An aborted or zero-sample run is marked failed
in its JSON artifact, even if an empty error-rate metric displays zero.

## Optional notebook audit

`requirements-notebooks.txt` contains the optional interactive notebook stack,
removed from the application requirements. No application Dockerfile installs it.
Install it separately when working on notebooks. Shared runtime dependencies remain
in `requirements.txt`; development tools may still need notebook format libraries.
The `notebooks-audit` job resolves and audits this optional file and uploads its JSON
report. Advisory findings are informational and do not block merging; scanner errors
still fail the job. Its time budget is ten minutes. No `continue-on-error` is used.
Application and development dependency audits remain strict, as do the HIGH/CRITICAL
image gates and their package/version/advisory-scoped exceptions.

## December 2026 security maintenance

The missing Trivy `Title` fallback is `no details available`; findings still block
unless the normal exact exception matches. `virtualenv` moved from 21.14.10 to
21.14.13, the fixed version reported by pip-audit for PYSEC-2026-4402.
The runtime apt upgrade includes zlib1g, openssl, libssl3t64 and libzstd1.
See [December verification](ci-security-2026-12.md) for measured counts and limits.

## Gitleaks retrieval cache identities

The 2026-12-09 investigation reproduced 9,583 `generic-api-key` findings
in `eval/results/retrieval-v2-runs.jsonl`. All matches were the `key` field;
all 9,600 stored cache identities were independently recomputed from their
query, configuration and corpus fingerprints. These are SHA-256 hashes,
not credentials. `.gitleaks.toml` retains the default rules and allows only
that rule's exact `key` match with 64 lowercase hexadecimal characters in
that exact file. It does not allow the whole file, directory or commit.
Review this exception if the result schema changes. A credential placed
in that same field with that exact shape would be indistinguishable to
the scanner; the reproducibility unit test guards the committed data.

The full-history rescan reported no leaks. An actual Gitleaks scan of a
temporary synthetic canary beside the hash still failed as expected.
`tests/unit/test_gitleaks_policy.py` checks reproducibility and field/path
boundaries; `tests/unit/test_ci_workflow.py` checks full-history scanning
and the redacted artifact. CI uploads `gitleaks-redacted` even when the
strict scan fails, so future failures include actionable locations.
No history was rewritten. No leak-detection rule was disabled.

# Security maintenance — 2026-12-01

No npm dependency changes. No severity threshold changes. No continue-on-error.

## Scope and evidence

AST import inspection of Python files in backend/, tests/, eval/ and scripts/
found no imports of Jupyter, nbconvert, Mistune or Notebook. Notebook-only pins
moved to requirements-notebooks.txt; shared dependencies stay in the runtime file.
The development nbstripout dependency can still pull notebook format libraries.
No application Dockerfile installs the optional file. The final API image check printed:

```text
Notebook stack absent from final API image.
```

The optional notebook audit resolves dependencies and reports advisories without
blocking; scanner errors still fail. Application/development gates stay strict.

## Audit measurements

Local tools: pip-audit 2.10.1, Trivy 0.76.1. CI uses its existing Trivy 0.76.2.
The Trivy database was updated 2026-12-01. Image measurements are local ARM64;
the hosted CI image scan remains necessary. The before image is the previously
installed ai-travel-agent-api:latest, not a fresh rebuild of the previous commit.
Base-image and transitive dependency refreshes therefore also affect the difference.

| Scan | Before | After |
|---|---|---|
| Pinned application + development requirements | 23 advisory entries, 6 packages | 20 advisory entries, 4 packages |
| Trivy LOW | 98 | 87 |
| Trivy MEDIUM | 178 | 86 |
| Trivy HIGH | 144 | 64 |
| Trivy CRITICAL | 9 | 1 |
| Trivy UNKNOWN | 11 | 11 |

Pinned-file scans used `--no-deps --disable-pip`; these counts are not a full
transitive dependency audit. CI retains its installed-environment audit.
Entries can contain duplicate aliases. The separate resolved notebook audit printed
`Found 2 known vulnerabilities in 1 package` (Mistune 3.3.3; CVE-2026-97698 and
CVE-2026-97699, fixed version 3.3.4). Moving these packages is isolation, not a fix.

Final gate outputs:

```text
pip: 0 blocking findings; 20 explicitly excepted findings (not fixed).
trivy: 0 blocking findings; 65 explicitly excepted findings (not fixed).
```

Existing framework, ML and build-tool exceptions remain unresolved. This is not a
claim of zero vulnerabilities. Docker build and its pip check completed successfully.

## New narrow exceptions

Review date: **2026-12-15**. Exact entries are in config/security-exceptions.json.

| Package | Version | Advisory | Severity |
|---|---|---|---|
| openssl | 3.5.9-1~deb13u1 | CVE-2026-107494 | HIGH |
| openssl | 3.5.9-1~deb13u1 | CVE-2026-124709 | HIGH |
| libssl3t64 | 3.5.9-1~deb13u1 | CVE-2026-107494 | HIGH |
| libssl3t64 | 3.5.9-1~deb13u1 | CVE-2026-124709 | HIGH |
| openssl-provider-legacy | 3.5.9-1~deb13u1 | CVE-2026-107494 | HIGH |
| openssl-provider-legacy | 3.5.9-1~deb13u1 | CVE-2026-124709 | HIGH |

All concern OpenSSL QUIC denial of service. The Debian candidate is installed;
Trivy lists no fixed version. No QUIC/HTTP3 implementation or configuration was
found in backend or pinned requirements; TLS is used, so non-reachability is not
proven. The legacy provider package comes from the same OpenSSL source package.
libzstd1 upgraded to 1.5.7+dfsg-1+deb13u1 and needs no new exception.

## Reproduce

```bash
make lint
pytest -q
pip-audit -r requirements.txt -r requirements-dev.txt --no-deps --disable-pip --format json -o /tmp/pip-pins.json
python scripts/ci_security.py --scanner pip --report /tmp/pip-pins.json
pip-audit -r requirements-notebooks.txt --format json -o /tmp/notebooks-audit.json
docker build -f backend/Dockerfile -t travel-security-dec:final .
trivy image --scanners vuln --format json --output /tmp/trivy-after.json travel-security-dec:final
python scripts/ci_security.py --scanner trivy --report /tmp/trivy-after.json
```

pip-audit exits 1 when it reports advisories; run the gate afterward to evaluate
approved exceptions. Keep scanner errors distinct from advisory results.

## Web follow-up — 2026-12-02

The refreshed npm audit found two affected transitive packages: cross-spawn
(CRITICAL, GHSA-ghv9-86vm-4v8m) and minimatch (HIGH GHSA-cf2h-pxjq-68xw;
MODERATE GHSA-c859-jr93-m5j4). The targeted changes are cross-spawn 7.0.6 to
7.1.2 and the existing minimatch override 11.0.1 to 11.0.8. No other locked
package versions changed. Before: one CRITICAL and one HIGH affected package.
After: npm audit reports zero vulnerabilities.

The supplied CI image report contained four HIGH OpenSSL entries at Alpine
3.5.9-r0. Alpine now supplies 3.5.10-r0. The Dockerfile already upgrades these
packages; CI now disables cache only for the web runner stage to recheck updates.
The rebuilt local ARM64 image has zero HIGH/CRITICAL findings, no exceptions,
and three UNKNOWN findings. UNKNOWN does not mean harmless. No new exception
was added. Re-run hosted CI to verify its own architecture and current feed.

Verification: npm ci succeeded in a clean exported checkout and Docker build;
26 frontend tests, frontend lint and production build passed. The scripted
Playwright flow passed (1 test, 7.38s); no real model was called. Python lint
passed; pytest reported 444 passed, 42 deselected, 3 xfailed, 3 warnings in 58.90s.
The existing Node 20 Docker build emitted dev-tool engine warnings; this task
did not migrate the runtime. The build itself succeeded.

## BusyBox follow-up — 2026-12-02

The supplied hosted web scan reported three HIGH entries for CVE-2026-140044:
BusyBox, busybox-binsh and ssl-client at 1.37.0-r30. The runtime upgrade list now
includes busybox and busybox-binsh. An amd64 disposable-container check confirmed
both upgrade to 1.37.0-r31 and their ssl_client companion upgrades automatically.
Do not request `ssl-client` as a standalone apk package: that name was not found.

The rebuilt local web image passed the strict Trivy gate with zero findings and
zero exceptions. This is a dated scan result, not a guarantee about future feeds.
Hosted CI must still verify its built artifact. No npm dependencies, thresholds,
or exception entries changed. Lint passed; pytest reported 476 passed, 43 deselected,
3 xfailed, 3 warnings in 26.21s. The web Docker build completed successfully.

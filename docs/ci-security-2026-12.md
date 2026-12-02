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

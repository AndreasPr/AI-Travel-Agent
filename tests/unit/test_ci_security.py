"""Synthetic advisory reports exercise strict CI policy, not vulnerability measurements."""
from datetime import date
import pytest
from scripts.ci_security import evaluate


def synthetic_report():
    return {'Results': [{'Vulnerabilities': [{'PkgName': 'synthetic-package', 'InstalledVersion': '1.0',
        'VulnerabilityID': 'SYNTHETIC-1', 'Severity': 'HIGH', 'Title': 'Synthetic advisory'}]}]}


def synthetic_exception():
    return dict(package='synthetic-package', version='1.0', advisory='SYNTHETIC-1', severity='HIGH',
                reachability='synthetic scenario', reason='synthetic test only', review_date='2027-01-01', scanners=['trivy'])


def test_synthetic_security_gate_blocks_unapproved_high():
    blocked, accepted = evaluate('trivy', synthetic_report(), [], date(2026, 11, 19))
    assert len(blocked) == 1 and not accepted


def test_synthetic_security_exception_is_package_and_version_scoped():
    entry = synthetic_exception()
    assert not evaluate('trivy', synthetic_report(), [entry], date(2026, 11, 19))[0]
    entry['package'] = 'different-package'
    assert evaluate('trivy', synthetic_report(), [entry], date(2026, 11, 19))[0]
    entry['package'] = 'synthetic-package'
    entry['version'] = '2.0'
    assert evaluate('trivy', synthetic_report(), [entry], date(2026, 11, 19))[0]


def test_synthetic_expired_exception_fails():
    with pytest.raises(ValueError, match='Expired'):
        evaluate('trivy', synthetic_report(), [synthetic_exception()], date(2027, 1, 1))


def test_synthetic_malformed_report_fails():
    with pytest.raises(ValueError):
        evaluate('trivy', {}, [], date(2026, 11, 19))


def test_synthetic_trivy_node_pkg_without_title_blocks_unless_excepted():
    report = {'Results': [{'Type': 'node-pkg', 'Vulnerabilities': [{
        'PkgName': 'synthetic-node-package', 'InstalledVersion': '1.0',
        'VulnerabilityID': 'CVE-2026-140044', 'Severity': 'HIGH'}]}]}
    blocked, accepted = evaluate('trivy', report, [], date(2026, 12, 1))
    assert len(blocked) == 1 and not accepted
    assert blocked[0]['title'] == 'no details available'
    entry = synthetic_exception()
    entry.update(package='synthetic-node-package', advisory='CVE-2026-140044')
    blocked, accepted = evaluate('trivy', report, [entry], date(2026, 12, 1))
    assert not blocked and len(accepted) == 1


def test_notebook_stack_is_optional_and_not_in_docker_images():
    import ast
    from pathlib import Path
    roots = ('backend', 'tests', 'eval', 'scripts')
    forbidden = {'nbconvert', 'mistune', 'notebook'}
    for root in roots:
        for path in Path(root).rglob('*.py'):
            for node in ast.walk(ast.parse(path.read_text())):
                names = ([alias.name for alias in node.names] if isinstance(node, ast.Import)
                         else [node.module or ''] if isinstance(node, ast.ImportFrom) else [])
                assert not any(name.split('.')[0] in forbidden or name.startswith('jupyter') for name in names), path
    runtime = Path('requirements.txt').read_text().lower()
    optional = Path('requirements-notebooks.txt').read_text().lower()
    for name in ('jupyter', 'nbconvert', 'mistune', 'notebook'):
        assert not any(line.startswith(name) for line in runtime.splitlines())
        assert any(line.startswith(name) for line in optional.splitlines())
    for path in Path('.').rglob('*Dockerfile*'):
        if any(part in {'node_modules', 'venv', '.git', '.next'} for part in path.parts) or not path.is_file():
            continue
        assert 'requirements-notebooks.txt' not in path.read_text(), path

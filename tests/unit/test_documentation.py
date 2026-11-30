"""Documentation contracts use saved reports; no network or live services."""
import json
from pathlib import Path
import tomllib

from eval.retrieval.report import render_report


def test_readme_tables_match_saved_results():
    readme = Path('README.md').read_text()
    assert len(readme.splitlines()) < 300
    for name in ('RETRIEVAL', 'EVAL'):
        assert readme.count(f'<!-- {name}:START -->') == 1
        assert readme.count(f'<!-- {name}:END -->') == 1
    retrieval = render_report(json.loads(Path('eval/results/retrieval.json').read_text()))
    assert retrieval.strip() in readme
    evaluation = Path('eval/results/RESULTS.md').read_text().split('Routing experiment')[0].replace('# Evaluation results', '## Evaluation results')
    assert evaluation.strip() in readme


def test_documentation_metadata_matches_existing_license():
    package = json.loads(Path('package.json').read_text())
    lock = json.loads(Path('package-lock.json').read_text())
    project = tomllib.loads(Path('pyproject.toml').read_text())['project']
    assert Path('LICENSE').read_text().startswith('MIT License')
    assert package['license'] == project['license'] == lock['packages']['']['license'] == 'MIT'
    assert package['name'] == lock['name'] == lock['packages']['']['name']
    assert package['description'] == project['description']
    assert '/docs/TODO-results.md' in Path('.gitignore').read_text().splitlines()


def test_readme_security_count_matches_saved_report():
    import re
    report = Path('eval/results/security.md').read_text()
    matched = re.search(r'(\d+) passed; (\d+) failed; (\d+) synthetic cases', report)
    assert matched is not None
    passed, failed, total = matched.groups()
    assert int(passed) + int(failed) == int(total)
    assert f'{passed} synthetic cases passed; {failed} failed' in Path('README.md').read_text()

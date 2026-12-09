"""PR workflow contracts: no custom secrets and no silently weakened gates."""
from pathlib import Path
import os
import subprocess
import sys
import json
import pytest
import yaml


def test_ci_pr_jobs_do_not_require_secrets():
    text = Path('.github/workflows/ci.yml').read_text()
    assert 'secrets.' not in text
    assert 'pull_request_target' not in text
    assert 'continue-on-error' not in text
    config = yaml.safe_load(text)
    assert config['permissions'] == {'contents': 'read'}
    assert {'lint', 'type-check', 'unit', 'integration', 'frontend', 'docker', 'trivy',
            'pip-audit', 'npm-audit', 'gitleaks', 'eval', 'smoke'} <= set(config['jobs'])
    assert config['jobs']['eval']['uses'] == './.github/workflows/eval-gate.yml'
    assert 'secrets' not in config['jobs']['eval']


def test_gitleaks_scans_full_history_and_uploads_redacted_report_on_failure():
    job = yaml.safe_load(Path('.github/workflows/ci.yml').read_text())['jobs']['gitleaks']
    checkout = next(step for step in job['steps'] if step.get('uses') == 'actions/checkout@v4')
    assert checkout['with']['fetch-depth'] == 0
    command = next(step['run'] for step in job['steps'] if 'run' in step)
    for option in ('git /repo', '--config /repo/.gitleaks.toml', '--redact', '--exit-code 1', '--report-format json'):
        assert option in command
    upload = next(step for step in job['steps'] if step.get('uses') == 'actions/upload-artifact@v4')
    assert upload['if'] == 'always()'
    assert upload['with']['path'] == '/tmp/gitleaks-report/gitleaks.json'


def test_ci_smoke_reuses_images_and_limits_synthetic_load():
    config = yaml.safe_load(Path('.github/workflows/ci.yml').read_text())
    smoke = config['jobs']['smoke']
    scripts = '\n'.join(step.get('run', '') for step in smoke['steps'])
    assert smoke['needs'] == 'docker'
    assert 'up --no-build' in scripts
    assert 'PERF_SESSIONS=2 PERF_HOLD=10s make perf' in scripts
    assert 'make test-e2e' in scripts
    assert any(step.get('if') == 'always()' and ' down' in step.get('run', '') for step in smoke['steps'])


def test_smoke_runner_and_browser_cache_use_supported_ubuntu():
    smoke = yaml.safe_load(Path('.github/workflows/ci.yml').read_text())['jobs']['smoke']
    assert smoke['runs-on'] == 'ubuntu-24.04'
    cache = next(step for step in smoke['steps'] if step.get('uses') == 'actions/cache@v4')
    assert 'ubuntu-24.04' in cache['with']['key']
    assert '${{ runner.arch }}' in cache['with']['key']


def test_browser_sandbox_exception_is_limited_to_synthetic_load_step():
    config = yaml.safe_load(Path('.github/workflows/ci.yml').read_text())
    assert 'K6_BROWSER_ARGS' not in config.get('env', {})
    found = []
    for job_name, job in config['jobs'].items():
        assert 'K6_BROWSER_ARGS' not in job.get('env', {})
        for step in job.get('steps', []):
            if 'K6_BROWSER_ARGS' in step.get('env', {}):
                found.append((job_name, step['name'], step['env']['K6_BROWSER_ARGS']))
                assert step['run'] == 'PERF_SESSIONS=2 PERF_HOLD=10s make perf'
    assert found == [('smoke', 'Short synthetic SSE ramp', 'no-sandbox')]


@pytest.mark.parametrize('step_name', ['Container diagnostics', 'Remove isolated test stack'])
@pytest.mark.parametrize('existing_key', [None, 'synthetic-existing-test-key'])
def test_synthetic_smoke_cleanup_handles_early_failure(tmp_path, step_name, existing_key):
    smoke = yaml.safe_load(Path('.github/workflows/ci.yml').read_text())['jobs']['smoke']
    step = next(step for step in smoke['steps'] if step.get('name') == step_name)
    assert step['if'] == ('failure()' if step_name == 'Container diagnostics' else 'always()')
    fake_docker = tmp_path / 'docker'
    fake_docker.write_text('#!' + sys.executable + '\n'
                          'import os, sys, json\n'
                          'assert os.environ.get("TEST_JWT_SECRET")\n'
                          'print(json.dumps([sys.argv[1:], os.environ["TEST_JWT_SECRET"]]))\n'
                          'sys.exit(int(os.environ.get("SYNTHETIC_DOCKER_EXIT", "0")))\n')
    fake_docker.chmod(0o755)
    env = dict(os.environ, PATH=str(tmp_path) + os.pathsep + os.environ['PATH'])
    env.pop('TEST_JWT_SECRET', None)
    if existing_key:
        env['TEST_JWT_SECRET'] = existing_key
    result = subprocess.run(['bash', '-e', '-c', step['run']], env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    args, key = json.loads(result.stdout)
    assert key == (existing_key or 'unused-compose-cleanup')
    assert args == ['compose', '-f', 'compose.test.yaml', '-f', 'compose.ci.yaml',
                    *(['logs', '--tail=100'] if step_name == 'Container diagnostics' else ['down'])]
    env['SYNTHETIC_DOCKER_EXIT'] = '7'
    failed = subprocess.run(['bash', '-e', '-c', step['run']], env=env, capture_output=True, text=True)
    assert failed.returncode == 7

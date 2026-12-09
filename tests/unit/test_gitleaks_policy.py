"""Cache identities are reproducible; synthetic credential canaries remain in scope."""
import hashlib
import json
from pathlib import Path
import re
import tomllib

import pytest


def test_retrieval_cache_keys_are_reproducible_not_credentials():
    path = Path('eval/results/retrieval-v2-runs.jsonl')
    manifest = json.loads(path.with_suffix('.manifest.json').read_text())
    queries = {q['id']: q for q in map(json.loads, Path('eval/retrieval/silver-places.jsonl').read_text().splitlines())}
    for row in map(json.loads, path.read_text().splitlines()):
        identity = [row['mode'], queries[row['query_id']], manifest['configurations'][row['config_id']],
                    row['corpus_fingerprint'], manifest['comparison_vector_fingerprints']]
        assert row['key'] == hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


@pytest.mark.parametrize('path,field,value,allowed', [
    ('eval/results/retrieval-v2-runs.jsonl', 'key', hashlib.sha256(b'synthetic cache identity').hexdigest(), True),
    ('eval/results/other.jsonl', 'key', hashlib.sha256(b'synthetic credential').hexdigest(), False),
    ('eval/results/retrieval-v2-runs.jsonl', 'api_key', hashlib.sha256(b'synthetic credential').hexdigest(), False),
    ('eval/results/retrieval-v2-runs.jsonl', 'key', 'synthetic-non-hex-credential', False),
])
def test_synthetic_gitleaks_exception_is_field_and_path_scoped(path, field, value, allowed):
    config = tomllib.loads(Path('.gitleaks.toml').read_text())
    assert config['extend']['useDefault'] is True
    assert len(config['allowlists']) == 1
    rule = config['allowlists'][0]
    assert rule['targetRules'] == ['generic-api-key']
    assert rule['condition'] == 'AND' and rule['regexTarget'] == 'match'
    match = f'{field}": "{value}"'
    assert (any(re.search(p, path) for p in rule['paths']) and
            any(re.search(p, match) for p in rule['regexes'])) is allowed

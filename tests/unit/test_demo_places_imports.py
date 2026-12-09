"""Synthetic retrieval checks in a fresh interpreter without ingestion/ML packages."""
import subprocess
import sys


def test_synthetic_demo_places_search_without_ingestion_or_ml_dependencies():
    script = '''
import importlib.abc
import sys
from types import SimpleNamespace

class NoHeavyDependencies(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'mwparserfromhell', 'torch', 'sentence_transformers'}:
            raise ModuleNotFoundError('Unavailable in demo: ' + fullname)

sys.meta_path.insert(0, NoHeavyDependencies())
from backend.places import search
from backend.tools.models import PlacesInput
search.lightweight_demo = lambda: True
calls = []
def fetch(request, context, vector, limit, **options):
    assert vector is None
    calls.append(request.city)
    return [], []
search.fetch_candidates = fetch
assert search.search_places(PlacesInput(city='Lisbon'), SimpleNamespace(check=lambda: None)) == []
assert calls == ['Lisbon']
assert 'backend.places.parser' not in sys.modules
'''
    result = subprocess.run([sys.executable, '-c', script], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr

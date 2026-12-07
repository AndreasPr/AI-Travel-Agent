"""Measure stage latency; no quality claims and no model downloads."""
import argparse
import gc
import json
from pathlib import Path
from statistics import median
from time import monotonic
from types import SimpleNamespace

from backend.places.experiments import PROFILE, STAGES, CACHE
from backend.places.search import search_places, embedder, reranker, comparison_embedder
from backend.rag.config import CONFIG_DIR, read_yaml
from backend.tools.models import PlacesInput


def percentile(values, q):
    ordered = sorted(values)
    index = (len(ordered)-1)*q
    lo = int(index)
    return ordered[lo] + (ordered[min(lo+1, len(ordered)-1)]-ordered[lo])*(index-lo)


def summarize(samples):
    return {phase: {stage: {'n': len(rows), 'p50_ms': median(r[stage] for r in rows),
                           'p95_ms': percentile([r[stage] for r in rows], .95)} for stage in STAGES}
            for phase, rows in samples.items()}


def table(report):
    lines = ['| Phase | Stage | n | p50 ms | p95 ms |', '|---|---|---:|---:|---:|']
    for phase, stages in report['latency'].items():
        for name, values in stages.items():
            lines.append(f"| {phase} | {name} | {values['n']} | {values['p50_ms']:.3f} | {values['p95_ms']:.3f} |")
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--city', default='Lisbon')
    parser.add_argument('--calls', type=int, default=20, help='Calls per condition (cold and warm)')
    parser.add_argument('--output', default='eval/results/places-latency.json')
    parser.add_argument('--docs', action='store_true')
    args = parser.parse_args()
    if args.calls < 1:
        parser.error('--calls must be positive')
    from backend.db.connect import SessionLocal
    import platform
    samples = {'cold': [], 'warm': []}
    modes = set()
    for phase in samples:
        for _ in range(args.calls):
            if phase == 'cold':
                embedder.cache_clear()
                reranker.cache_clear()
                comparison_embedder.cache_clear()
                CACHE.clear()
                gc.collect()
            deadline = monotonic()+120
            def check(deadline=deadline):
                if monotonic() > deadline:
                    raise TimeoutError('Profile request exceeded 120 seconds')
            ctx = SimpleNamespace(runtime=SimpleNamespace(session_factory=SessionLocal), remaining=lambda deadline=deadline: max(0,deadline-monotonic()), check=check)
            sample = dict.fromkeys(STAGES, 0.0)
            token = PROFILE.set(sample)
            try:
                rows = search_places(PlacesInput(city=args.city, interests=['museum', 'food']), ctx)
            finally:
                PROFILE.reset(token)
            if not rows:
                raise RuntimeError('No places returned; migrate and ingest before profiling')
            modes.update(r['retrieval_mode'] for r in rows)
            samples[phase].append(sample)
            print(f'{phase} call {len(samples[phase])}/{args.calls} complete', flush=True)
    report = dict(latency=summarize(samples), samples=samples, retrieval_modes=sorted(modes),
                  settings=read_yaml(CONFIG_DIR / 'places.yaml')['search'],
                  environment={'system': platform.system(), 'machine': platform.machine(), 'python': platform.python_version()},
                  cold_definition='Python model and LRU caches cleared before each call; OS disk cache not flushed')
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2)+'\n')
    print(table(report))
    if args.docs:
        docs = Path('docs/RETRIEVAL.md')
        text = docs.read_text()
        before, tail = text.split('<!-- PLACES:PROFILE:START -->')
        _, after = tail.split('<!-- PLACES:PROFILE:END -->')
        docs.write_text(before+'<!-- PLACES:PROFILE:START -->\n'+table(report)+'\n<!-- PLACES:PROFILE:END -->'+after)


if __name__ == '__main__':
    main()

"""Seeded query-level statistics; no model or database imports."""

import random
import math
import numpy as np


def split_ids(ids, seed=42):
    ids = sorted(ids)
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate query IDs")
    random.Random(seed).shuffle(ids)
    midpoint = len(ids) // 2
    return sorted(ids[:midpoint]), sorted(ids[midpoint:])


def bootstrap(values, seed=42, resamples=1000):
    values = np.asarray(values, dtype=float)
    if not len(values):
        return None
    if not np.isfinite(values).all() or resamples < 2:
        raise ValueError("Finite metrics and at least two resamples required")
    rng = np.random.default_rng(seed)
    samples = rng.choice(values, size=(resamples, len(values)), replace=True).mean(axis=1)
    return dict(
        mean=float(values.mean()),
        low=float(np.quantile(samples, 0.025)),
        high=float(np.quantile(samples, 0.975)),
        n=len(values),
        resamples=resamples,
        seed=seed,
    )


def paired_difference(mode, baseline, seed=42, resamples=1000):
    if set(mode) != set(baseline) or not mode:
        raise ValueError("Paired comparison requires identical nonempty query IDs")
    result = bootstrap([mode[k] - baseline[k] for k in sorted(mode)], seed, resamples)
    result["supported"] = result["low"] > 0 or result["high"] < 0
    result["direction"] = "improvement" if result["low"] > 0 else "regression" if result["high"] < 0 else "inconclusive"
    return result


def diversity(rows):
    rows = rows[:10]
    similarity = []
    for i, a in enumerate(rows):
        for b in rows[i + 1 :]:
            x, y = a.get("embedding"), b.get("embedding")
            if x is None or y is None or len(x) != len(y):
                continue
            x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
            denominator = np.linalg.norm(x) * np.linalg.norm(y)
            if denominator and math.isfinite(denominator):
                similarity.append(float(np.clip(np.dot(x, y) / denominator, -1, 1)))
    return dict(
        neighborhoods=len({r.get("neighborhood_effective") for r in rows if r.get("neighborhood_effective")}),
        categories=len({r.get("category") for r in rows if r.get("category")}),
        mean_pairwise_similarity=float(np.mean(similarity)) if similarity else None,
        similarity_pairs=len(similarity),
    )


def source_groups(records):
    groups = {}
    for record in records:
        source = record.get("source")
        if source not in {"gold", "silver"}:
            raise ValueError("Explicit gold or silver source required")
        groups.setdefault((record["track"], source), []).append(record)
    return groups

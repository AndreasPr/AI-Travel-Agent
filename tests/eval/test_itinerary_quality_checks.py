"""Synthetic varied and repeated-place outputs, not model measurements."""
from eval.checks import run_check
from test_itinerary_quality import synthetic_plan


def record(varied=False):
    return {'output': {'itinerary': synthetic_plan(varied)}, 'constraints': {'interests': ['museums', 'food']}}


def test_no_duplicate_places_flags_castelo_output():
    assert not run_check('no_duplicate_places', record()).passed


def test_interest_coverage_flags_missing_category():
    row = record(True)
    for day in row['output']['itinerary']['days']:
        for item in day['items']:
            item['category'] = 'museum'
    assert not run_check('interest_coverage', row).passed


def test_interest_coverage_rejects_same_place_relabelled():
    assert not run_check('interest_coverage', record()).passed


def test_quality_checks_accept_varied_output():
    for name in ('no_duplicate_places', 'interest_coverage'):
        assert run_check(name, record(True)).passed


def test_duplicate_places_normalizes_case_and_whitespace_and_excludes_hotels():
    row = record(True)
    items = row['output']['itinerary']['days'][1]['items']
    items[0]['place'], items[1]['place'] = ' Synthetic Place ', 'synthetic   place'
    assert not run_check('no_duplicate_places', row).passed
    for item in items:
        item['category'] = 'hotel'
    assert run_check('no_duplicate_places', row).passed

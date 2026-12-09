"""Synthetic failures expose useful categories without disclosing payloads."""
from dataclasses import replace
import logging

import pytest
from sqlalchemy.exc import DBAPIError

from backend.tools.registry import REGISTRY
from backend.tools.runtime import ToolRuntime
from test_agent_tools import MemoryStore


class SyntheticDatabaseError(Exception):
    sqlstate = '42P01'


@pytest.mark.parametrize('error,expected', [
    (DBAPIError('synthetic private SQL', {'password': 'synthetic-secret'},
                SyntheticDatabaseError('synthetic private database message')), 'category=database sqlstate=42P01'),
    (ModuleNotFoundError('synthetic private import path', name='mwparserfromhell'),
     'category=dependency sqlstate=None dependency=mwparserfromhell'),
    (ValueError('synthetic private payload'), 'category=contract'),
    (RuntimeError('synthetic private exception'), 'category=unexpected'),
])
def test_synthetic_tool_failure_diagnostic_is_safe_and_preserves_error(error, expected, caplog):
    def fail(request, context):
        raise error
    definition = replace(REGISTRY['search_places'], handler=fail)
    runtime = ToolRuntime(definitions={'search_places': definition}, store=MemoryStore())
    try:
        with caplog.at_level(logging.WARNING, logger='backend.tools.runtime'):
            result = runtime.execute('search_places', {'city': 'Lisbon'})
        assert result.status == 'error'
        assert expected in caplog.text
        assert 'tool=search_places' in caplog.text
        assert 'location=tools/runtime.py:' in caplog.text
        assert 'synthetic private' not in caplog.text
        assert 'synthetic-secret' not in caplog.text
        assert 'Traceback' not in caplog.text
    finally:
        runtime.close()

"""Unmodified Alfama source plus synthetic realistic price examples."""
from pathlib import Path
import pytest
from backend.places.parser import page_center
from backend.places.parsing import price


def test_alfama_geo_precedes_mapframe():
    assert tuple(page_center(Path('tests/fixtures/wikivoyage/lisbon_alfama.wikitext').read_text())) == (38.7107, -9.1324)


def test_mapframe_only_center():
    assert page_center('{{mapframe|38.7224|-9.1291|zoom=14}}') == [38.7224, -9.1291]


def test_invalid_geo_does_not_fall_back_to_mapframe():
    assert page_center('{{geo|invalid|invalid}}{{mapframe|38.7|-9.1}}') is None


@pytest.mark.parametrize('code,local', [('EUR','€12'), ('GBP','£12'), ('USD','US$12'), ('CHF','12 CHF'),
    ('CZK','12 Kč'), ('HUF','12 Ft'), ('PLN','12 zł'), ('DKK','12 DKK'), ('SEK','12 SEK'), ('NOK','12 NOK')])
def test_currency_templates_codes_and_symbols(code, local):
    for raw in (f'Admission {{{{{code}|12}}}}', f'Admission {code} 12', f'Admission 12 {code}', f'Admission {local}'):
        result = price(raw)
        assert result['price_currency'] == code, raw
        assert result['price_min'] == result['price_max'] == '12', raw
        assert result['price_kind'] == 'listed'
        assert result['price_raw'] == raw
    result = price(f'{{{{{code}|12-18}}}}')
    assert result['price_kind'] == 'range' and result['price_min'] == '12' and result['price_max'] == '18'


@pytest.mark.parametrize('raw', ['$12', '12 kr', 'Fr 12', 'Admission 12'])
def test_ambiguous_currency_remains_null(raw):
    assert price(raw)['price_currency'] is None


def test_repeated_currency_symbol_range():
    result = price('Admission €5–€9')
    assert result['price_kind'] == 'range'
    assert result['price_currency'] == 'EUR'
    assert result['price_min'] == '5' and result['price_max'] == '9'

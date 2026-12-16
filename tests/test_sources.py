"""Тесты адаптеров источников данных Bot Watchdog."""

from datetime import datetime

import pytest
import requests

from sources.base import DataSource, Event
from sources.currency import CurrencySource
from sources.weather import WeatherSource


class FakeResponse:
    """Минимальная заглушка ответа requests."""

    def __init__(self, data, status_code=200):
        """Сохраняет тело и код ответа."""
        self._data = data
        self.status_code = status_code

    def json(self):
        """Возвращает заранее заданное тело ответа."""
        return self._data


def test_event_has_created_at():
    """У события проставляется время создания."""
    event = Event(source='demo', key='k', text='t')
    assert isinstance(event.created_at, datetime)


def test_datasource_is_abstract():
    """Базовый источник нельзя создать напрямую."""
    with pytest.raises(TypeError):
        DataSource()


def test_currency_current_fiat(monkeypatch):
    """Команда /now возвращает фиатный курс."""
    payload = {'Valute': {'USD': {'Nominal': 1, 'Value': 90.5}}}
    monkeypatch.setattr(
        requests, 'get', lambda url, **kwargs: FakeResponse(payload)
    )
    source = CurrencySource(code='USD')
    assert 'USD' in source.current({})


def test_currency_current_crypto(monkeypatch):
    """Команда /now возвращает курс криптовалюты."""
    payload = {'bitcoin': {'usd': 42000.0}}
    monkeypatch.setattr(
        requests, 'get', lambda url, **kwargs: FakeResponse(payload)
    )
    source = CurrencySource(code='BTC')
    assert 'BTC' in source.current({})


def test_currency_evaluate_threshold(monkeypatch):
    """Подписка срабатывает только при пересечении порога."""
    payload = {'Valute': {'USD': {'Nominal': 1, 'Value': 95.0}}}
    monkeypatch.setattr(
        requests, 'get', lambda url, **kwargs: FakeResponse(payload)
    )
    source = CurrencySource(code='USD')
    assert source.evaluate({'threshold': 90}) is not None
    assert source.evaluate({'threshold': 100}) is None


def test_currency_available_codes(monkeypatch):
    """Список кодов берётся из ответа ЦБ РФ."""
    payload = {
        'Valute': {
            'USD': {'Value': 90},
            'EUR': {'Value': 98},
            'CNY': {'Value': 12},
        }
    }
    monkeypatch.setattr(
        requests, 'get', lambda url, **kwargs: FakeResponse(payload)
    )
    source = CurrencySource()
    assert source.available_codes() == ['CNY', 'EUR', 'USD']


def test_currency_available_codes_fallback(monkeypatch):
    """При сбое сети возвращается резервный список кодов."""
    def boom(url, **kwargs):
        raise requests.RequestException('down')

    monkeypatch.setattr(requests, 'get', boom)
    source = CurrencySource()
    assert 'USD' in source.available_codes()


def test_weather_current(monkeypatch):
    """Команда /now возвращает погоду города."""
    def fake_get(url, params=None, **kwargs):
        if 'geocoding' in url:
            return FakeResponse({
                'results': [
                    {'latitude': 53.9, 'longitude': 27.5, 'name': 'Минск'}
                ]
            })
        return FakeResponse({
            'current': {'temperature_2m': 5.0, 'weather_code': 61}
        })

    monkeypatch.setattr(requests, 'get', fake_get)
    source = WeatherSource(city='Минск')
    result = source.current({})
    assert 'Минск' in result
    assert '°C' in result


def test_weather_evaluate_condition(monkeypatch):
    """Подписка на дождь срабатывает при дождливой погоде."""
    def fake_get(url, params=None, **kwargs):
        if 'geocoding' in url:
            return FakeResponse({
                'results': [
                    {'latitude': 53.9, 'longitude': 27.5, 'name': 'Минск'}
                ]
            })
        return FakeResponse({
            'current': {'temperature_2m': 5.0, 'weather_code': 61}
        })

    monkeypatch.setattr(requests, 'get', fake_get)
    source = WeatherSource(city='Минск')
    assert source.evaluate({'condition': 'дождь'}) is not None
    assert source.evaluate({'condition': 'снег'}) is None

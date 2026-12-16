"""Адаптер источника погоды Open-Meteo.

Использует открытый геокодинг и прогноз Open-Meteo. Ключи не требуются.
"""

import logging

from exceptions import SourceDataError
from sources.base import DataSource, Event
from sources.http_client import get_json

logger = logging.getLogger(__name__)

SOURCE_TYPE = 'weather'
GEOCODING_URL = 'https://geocoding-api.open-meteo.com/v1/search'
FORECAST_URL = 'https://api.open-meteo.com/v1/forecast'

WEATHER_CODES = {
    0: 'ясно',
    1: 'преимущественно ясно',
    2: 'переменная облачность',
    3: 'пасмурно',
    45: 'туман',
    48: 'изморозь',
    51: 'лёгкая морось',
    53: 'морось',
    55: 'сильная морось',
    61: 'небольшой дождь',
    63: 'дождь',
    65: 'сильный дождь',
    66: 'ледяной дождь',
    67: 'сильный ледяной дождь',
    71: 'небольшой снег',
    73: 'снег',
    75: 'сильный снег',
    77: 'снежные зёрна',
    80: 'небольшой ливень',
    81: 'ливень',
    82: 'сильный ливень',
    85: 'снегопад',
    86: 'сильный снегопад',
    95: 'гроза',
    96: 'гроза с градом',
    99: 'сильная гроза с градом',
}

CONDITION_KEYWORDS = {
    'дождь': {51, 53, 55, 61, 63, 65, 66, 67, 80, 81, 82},
    'снег': {71, 73, 75, 77, 85, 86},
    'гроза': {95, 96, 99},
    'ясно': {0, 1},
    'облачно': {2, 3, 45, 48},
}


class WeatherSource(DataSource):
    """Источник текущей погоды по названию города."""

    name = 'weather'
    source_type = SOURCE_TYPE

    def __init__(self, city=None, **kwargs):
        """Создаёт источник погоды для указанного города."""
        self.city = city
        self._geo_cache = {}

    def fetch(self):
        """Возвращает событие с текущей погодой для города."""
        if not self.city:
            logger.debug('Город для источника погоды не задан.')
            return []
        snapshot = self._snapshot(self.city)
        key = 'weather:{0}:{1}:{2}'.format(
            snapshot['city'], snapshot['code'], snapshot['temperature']
        )
        event = Event(
            source=self.name, key=key, text=self._describe(snapshot)
        )
        return [event]

    def current(self, params):
        """Возвращает мгновенную погоду для команды /now."""
        city = self._resolve_city(params)
        return self._describe(self._snapshot(city))

    def evaluate(self, params):
        """Проверяет условие подписки (например, дождь) для города."""
        city = self._resolve_city(params)
        condition = str(params.get('condition', '')).lower()
        codes = CONDITION_KEYWORDS.get(condition)
        if codes is None:
            raise SourceDataError(
                'Неизвестное условие погоды: {0!r}.'.format(condition)
            )
        snapshot = self._snapshot(city)
        if snapshot['code'] not in codes:
            return None
        return '{0}: {1}. Условие «{2}» выполняется.'.format(
            snapshot['city'], snapshot['description'], condition
        )

    def _resolve_city(self, params):
        """Определяет город из подписки или настроек источника."""
        if params and params.get('city'):
            return str(params['city'])
        if self.city:
            return self.city
        raise SourceDataError('Не указан город.')

    def _snapshot(self, city):
        """Возвращает снимок текущей погоды по городу."""
        latitude, longitude, name = self._geocode(city)
        data = get_json(FORECAST_URL, params={
            'latitude': latitude,
            'longitude': longitude,
            'current': 'temperature_2m,weather_code',
        })
        current = data.get('current')
        if not isinstance(current, dict):
            raise SourceDataError(
                'В ответе Open-Meteo нет текущей погоды.'
            )
        code = current.get('weather_code')
        temperature = current.get('temperature_2m')
        if code is None or temperature is None:
            raise SourceDataError(
                'В ответе Open-Meteo нет нужных полей.'
            )
        code = int(code)
        return {
            'city': name,
            'code': code,
            'temperature': float(temperature),
            'description': WEATHER_CODES.get(code, 'неизвестно'),
        }

    def _geocode(self, city):
        """Определяет координаты города и кэширует результат."""
        if city in self._geo_cache:
            return self._geo_cache[city]
        data = get_json(GEOCODING_URL, params={
            'name': city,
            'count': 1,
            'language': 'ru',
            'format': 'json',
        })
        results = data.get('results')
        if not results:
            raise SourceDataError('Город {0} не найден.'.format(city))
        first = results[0]
        name = first.get('name') or city
        result = (first['latitude'], first['longitude'], name)
        self._geo_cache[city] = result
        return result

    def _describe(self, snapshot):
        """Форматирует снимок погоды в дружелюбный текст."""
        temperature = snapshot['temperature']
        sign = '+' if temperature >= 0 else ''
        return '{0}: {1}{2:.0f} °C, {3}.'.format(
            snapshot['city'],
            sign,
            temperature,
            snapshot['description'],
        )

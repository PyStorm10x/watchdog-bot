"""Адаптер источника курсов валют и криптовалют.

Фиатные курсы берутся из открытого API ЦБ РФ (cbr-xml-daily.ru),
криптовалюты — из CoinGecko. Оба API не требуют ключей.
"""

import logging

from exceptions import BotError, SourceDataError
from sources.base import DataSource, Event
from sources.http_client import get_json

logger = logging.getLogger(__name__)

SOURCE_TYPE = 'currency'
CBR_URL = 'https://www.cbr-xml-daily.ru/daily_json.js'
COINGECKO_URL = 'https://api.coingecko.com/api/v3/simple/price'

CRYPTO_IDS = {
    'BTC': 'bitcoin',
    'ETH': 'ethereum',
}
DEFAULT_CODES = ('USD', 'EUR', 'BTC', 'ETH')
FALLBACK_CODES = (
    'USD', 'EUR', 'CNY', 'GBP', 'JPY', 'CHF', 'KZT', 'BYN',
    'UAH', 'TRY', 'PLN', 'CZK', 'SEK', 'NOK', 'CAD', 'AUD',
)


class CurrencySource(DataSource):
    """Источник курсов валют ЦБ РФ и криптовалют CoinGecko."""

    name = 'currency'
    source_type = SOURCE_TYPE

    def __init__(self, code=None, **kwargs):
        """Создаёт источник для конкретной валюты или всех сразу."""
        self.code = code.upper() if code else None

    def fetch(self):
        """Возвращает события с текущими курсами валют."""
        events = []
        for code in self._codes():
            try:
                events.append(self._build_event(code))
            except Exception as error:
                logger.error('Не удалось получить курс %s: %s', code, error)
        return events

    def available_codes(self):
        """Возвращает отсортированный список кодов валют ЦБ РФ."""
        try:
            data = get_json(CBR_URL)
        except BotError as error:
            logger.warning('Не удалось получить список валют: %s', error)
            return list(FALLBACK_CODES)
        valute = data.get('Valute')
        if not isinstance(valute, dict):
            return list(FALLBACK_CODES)
        return sorted(valute.keys())

    def current(self, params):
        """Возвращает мгновенный курс для команды /now."""
        code = self._resolve_code(params)
        value = self._value(code)
        return 'Курс {0}: {1}'.format(code, self._format(code, value))

    def evaluate(self, params):
        """Проверяет порог подписки и возвращает текст уведомления."""
        code = self._resolve_code(params)
        threshold = self._resolve_threshold(params)
        direction = params.get('direction', 'above')
        value = self._value(code)
        if direction == 'above':
            crossed = value >= threshold
        else:
            crossed = value <= threshold
        if not crossed:
            return None
        word = 'выше' if direction == 'above' else 'ниже'
        return '{0} сейчас {1}: это {2} порога {3}.'.format(
            code, self._format(code, value), word, threshold
        )

    def _codes(self):
        """Возвращает список кодов валют для опроса."""
        if self.code:
            return [self.code]
        return list(DEFAULT_CODES)

    def _resolve_code(self, params):
        """Определяет код валюты из подписки или настроек источника."""
        if params and params.get('code'):
            return str(params['code']).upper()
        if self.code:
            return self.code
        raise SourceDataError('Не указан код валюты.')

    def _resolve_threshold(self, params):
        """Извлекает числовой порог из параметров подписки."""
        raw = params.get('threshold') if params else None
        if raw is None:
            raise SourceDataError('В подписке не задан порог.')
        try:
            return float(raw)
        except (TypeError, ValueError) as error:
            raise SourceDataError(
                'Порог должен быть числом, получено {0!r}.'.format(raw)
            ) from error

    def _build_event(self, code):
        """Собирает событие с текущим курсом валюты."""
        value = self._value(code)
        key = 'currency:{0}:{1:.4f}'.format(code, value)
        text = 'Курс {0}: {1}'.format(code, self._format(code, value))
        return Event(source=self.name, key=key, text=text)

    def _value(self, code):
        """Возвращает числовой курс валюты или криптовалюты."""
        if code in CRYPTO_IDS:
            return self._crypto_value(code)
        return self._fiat_value(code)

    def _fiat_value(self, code):
        """Возвращает курс валюты ЦБ РФ за одну единицу."""
        data = get_json(CBR_URL)
        valute = data.get('Valute')
        if not isinstance(valute, dict):
            raise SourceDataError('В ответе ЦБ РФ нет курсов валют.')
        if code not in valute:
            raise SourceDataError('Курс валюты {0} не найден.'.format(code))
        entry = valute[code]
        nominal = entry.get('Nominal') or 1
        value = entry.get('Value')
        if value is None:
            raise SourceDataError(
                'У валюты {0} нет значения курса.'.format(code)
            )
        return float(value) / float(nominal)

    def _crypto_value(self, code):
        """Возвращает цену криптовалюты в долларах через CoinGecko."""
        coin_id = CRYPTO_IDS[code]
        data = get_json(COINGECKO_URL, params={
            'ids': coin_id,
            'vs_currencies': 'usd',
        })
        coin = data.get(coin_id)
        if not isinstance(coin, dict) or 'usd' not in coin:
            raise SourceDataError(
                'В ответе CoinGecko нет цены {0}.'.format(code)
            )
        return float(coin['usd'])

    def _format(self, code, value):
        """Форматирует значение курса с единицей измерения."""
        unit = ' $' if code in CRYPTO_IDS else ' \u20bd'
        return '{0:.2f}{1}'.format(value, unit)

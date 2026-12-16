
"""Собственные исключения бота-ассистента."""


class BotError(Exception):
    """Базовое исключение проекта."""


class EndpointNotFoundError(BotError):
    """Эндпоинт API недоступен или вернул код, отличный от 200."""


class APIResponseError(BotError):
    """Сбой при выполнении запроса к API или некорректный ответ API."""


class UnexpectedStatusError(BotError):
    """В ответе API недокументированный статус домашней работы."""


class MissingKeyError(BotError, KeyError):
    """В ответе API отсутствует ожидаемый ключ."""


class APITypeError(BotError, TypeError):
    """Структура данных в ответе API не соответствует документации."""


class JSONDecodeError(APIResponseError):
    """Ответ API не удалось декодировать как JSON."""


class SourceError(BotError):
    """Базовая ошибка при работе источника данных."""


class SourceDataError(SourceError):
    """Данные источника не соответствуют ожидаемой структуре."""

"""Утилита HTTP-запросов для источников данных.

Все сетевые ошибки оборачиваются в доменные исключения проекта,
чтобы fail-safe цикл обрабатывал их единообразно.
"""

import logging
from http import HTTPStatus

import requests

from exceptions import (
    APIResponseError,
    EndpointNotFoundError,
    JSONDecodeError,
)

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT = 10


def get_json(url, params=None):
    """Выполняет GET-запрос и возвращает декодированный JSON."""
    logger.debug('GET %s params=%s', url, params)
    try:
        response = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
    except requests.RequestException as error:
        raise APIResponseError(
            'Сбой при запросе к {0}: {1}'.format(url, error)
        ) from error
    if response.status_code != HTTPStatus.OK:
        raise EndpointNotFoundError(
            'Эндпоинт {0} вернул код {1}.'.format(
                url, response.status_code
            )
        )
    try:
        return response.json()
    except ValueError as error:
        raise JSONDecodeError(
            'Не удалось декодировать ответ {0}: {1}'.format(url, error)
        ) from error

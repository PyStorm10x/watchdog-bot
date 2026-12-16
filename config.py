"""Конфигурация продуктового бота Bot Watchdog.

Единственный обязательный секрет — TELEGRAM_TOKEN. Остальные источники
подключаются по мере наличия переменных окружения.
"""

import logging
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

DEFAULT_POLL_INTERVAL = 600
DEMO_POLL_INTERVAL = 60
DEFAULT_NOTIFY_COOLDOWN = 3600
DEFAULT_DB_PATH = os.path.join('data', 'bot.db')
TRUE_VALUES = ('1', 'true', 'yes', 'on')


@dataclass
class Config:
    """Настройки бота, собранные из переменных окружения."""

    telegram_token: str
    poll_interval: int
    notify_cooldown: int
    db_path: str
    demo_mode: bool

    @classmethod
    def from_env(cls):
        """Создаёт конфигурацию из переменных окружения."""
        demo_mode = _is_true(os.getenv('DEMO_MODE'))
        return cls(
            telegram_token=os.getenv('TELEGRAM_TOKEN'),
            poll_interval=_poll_interval(demo_mode),
            notify_cooldown=_int_env(
                'NOTIFY_COOLDOWN', DEFAULT_NOTIFY_COOLDOWN
            ),
            db_path=os.getenv('DB_PATH', DEFAULT_DB_PATH),
            demo_mode=demo_mode,
        )


def _is_true(value):
    """Проверяет, что значение переменной означает «истину»."""
    return str(value).strip().lower() in TRUE_VALUES


def _int_env(name, default):
    """Читает целочисленную переменную окружения с запасным значением."""
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        logger.warning(
            'Некорректное значение %s=%r, беру по умолчанию.', name, raw
        )
        return default


def _poll_interval(demo_mode):
    """Возвращает интервал опроса в секундах с учётом демо-режима."""
    raw = os.getenv('POLL_INTERVAL')
    if raw:
        try:
            return max(1, int(raw))
        except ValueError:
            logger.warning(
                'Некорректный POLL_INTERVAL=%r, беру значение по умолчанию.',
                raw,
            )
    return DEMO_POLL_INTERVAL if demo_mode else DEFAULT_POLL_INTERVAL

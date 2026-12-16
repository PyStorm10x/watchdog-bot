"""Базовые абстракции источников данных Bot Watchdog."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone


def utcnow():
    """Возвращает текущее время в часовом поясе UTC."""
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class Event:
    """Событие источника, готовое к отправке пользователю."""

    source: str
    key: str
    text: str
    created_at: datetime = field(default_factory=utcnow)


class DataSource(ABC):
    """Абстрактный источник данных системы мониторинга."""

    name = 'unknown'
    source_type = 'unknown'
    mode = 'condition'

    @abstractmethod
    def fetch(self) -> list[Event]:
        """Возвращает список новых событий источника."""

    def current(self, params):
        """Возвращает мгновенное значение для команды /now."""
        raise NotImplementedError(
            'Источник {0} не поддерживает мгновенный ответ.'.format(self.name)
        )

    def evaluate(self, params):
        """Проверяет условие подписки и возвращает текст уведомления."""
        return None

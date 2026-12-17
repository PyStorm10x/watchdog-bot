"""Реестр проектов на сервере владельца.

Кнопка «Сервер» в главном меню показывает inline-кнопки со ссылками.
Чтобы добавить проект — одна запись в PROJECTS.

Поле health_url зарезервировано под будущий /status-чек
(см. roadmap в README); сейчас не используется.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Project:
    """Проект на сервере."""

    name: str
    url: str
    health_url: str | None = None


PROJECTS = (
    Project(
        name='Watchdog',
        url='https://t.me/staholos_bot',
        # health_url='https://t.me/staholos_bot/health',
    ),
    Project(
        name='Consierge',
        url='https://t.me/pysupport_bot',
        # health_url='https://t.me/pysupport_bot/health',
    ),
    Project(
        name='InfraSentinel',
        url='https://infrasentineldev.duckdns.org/',
        # health_url='https://infrasentineldev.duckdns.org/health',
    ),
    Project(
        name='Foodgram',
        url='https://foodgramdev.duckdns.org/',
        # health_url='https://foodgramdev.duckdns.org/health',
    ),
    # Project(name='...', url='https://...'),
)

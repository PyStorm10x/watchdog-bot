# Changelog

Формат: [Keep a Changelog](https://keepachangelog.com/ru/1.1.0/),
версии — [SemVer](https://semver.org/lang/ru/).

## [1.0.0] — 2026-12-16

### Added
- Кнопка «🖥 Сервер» с inline-ссылками на проекты на VPS (`projects.py`).
- Напоминания по дате/времени: `/remind`, `/reminders`, `/cancel_reminder`.
  Время в UTC. Отдельный демон-поток с тиком 30 секунд.
- README-визитка, ADR-0008 (напоминания), `CHANGELOG.md`, шаблоны Issues,
  дорожная карта в README.

### Changed
- Лог-файл переименован в `bot.log`; репозиторий и Docker-образ —
  `watchdog-bot`.
- Планировщик: добавлен второй поток (напоминания), не тронут поток
  опроса подписок.

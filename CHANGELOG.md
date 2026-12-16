# Changelog

Формат: [Keep a Changelog](https://keepachangelog.com/ru/1.1.0/),
версии — [SemVer](https://semver.org/lang/ru/).

## [Unreleased]

### Added
- Reply-клавиатура быстрых действий (`/start`, постоянная панель).
- Нативное меню команд Telegram (`setMyCommands`).
- Deep-links `/start <payload>`.
- Edit-in-place для навигационных callback'ов.
- Списки уведомлений и напоминаний с inline-действиями и пагинацией.
- Подтверждение destructive-действий (отключение/отмена).
- Empty states с CTA, typing indicator, rate-limit, `is_persistent`.
- Эмодзи-константы в `messages.py`.

### Changed
- Команды возвращают `(text, keyboard)`; `_send_result` поддерживает tuple.
- `_handle_callback` парсит схему `namespace:action[:arg]` и передаёт `storage`.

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

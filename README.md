# Bot Watchdog

**Версия:** v1.0.0

**Bot Watchdog** — личный DevOps-ассистент в Telegram для одного VPS.
Алерты о деплоях из CI/CD, напоминания по расписанию, быстрый доступ
к сервисам на сервере, курсы и погода — всё в одном боте. SQLite-состояние
переживает перезапуск, Docker-образ и CI/CD-пайплайн — в комплекте.

[![CI/CD](https://github.com/PyStorm10x/watchdog-bot/actions/workflows/ci.yml/badge.svg)](https://github.com/PyStorm10x/watchdog-bot/actions/workflows/ci.yml)

## 🚀 Попробовать за 1 минуту

1. Откройте бота в Telegram: **[@staholos_bot](https://t.me/staholos_bot)**
   *(замените на ссылку своего бота)*.
2. Нажмите **/start**.
3. Введите **/now USD** — получите текущий курс доллара.

Никаких настроек, установки и токенов на вашей стороне не требуется —
всё уже работает на сервере.

![Экран /start](docs/img/start.png)

## Что умеет

- 🖥 **Сервер** — inline-кнопки с ссылками на проекты на VPS.
- ⏰ **Напоминания** — `/remind 2025-12-20 14:30 …` (UTC), список, отмена.
- 💱 **Валюта и крипта** — `/now USD`, `/now BTC`, `/track USD 90`.
- 🌤 **Погода** — `/now погода Минск`, `/track погода Минск дождь`.
- 🔔 **Уведомления** — edge-trigger + антифлаппинг (не спамит).
- 🧭 **Навигация** — постоянная reply-панель быстрых кнопок, inline-меню,
  нативное меню команд Telegram (☰) и deep-links.
- 💾 **Память** — подписки и напоминания в SQLite, переживают перезапуск.
- 👤 **Личный чат** — каждому пользователю в его чат.

## Скриншоты

| Старт | Валюта | Уведомление | Погода |
|-------|--------|----------|--------|
| ![Старт](docs/img/start.png) | ![Валюта](docs/img/now-usd.png) | ![Уведомление](docs/img/track.png) | ![Погода](docs/img/weather.png) |

> В `docs/img/` лежат сгенерированные мокапы диалога — замените их
> реальными скриншотами из Telegram.

## Команды

| Команда | Что делает | Пример |
|---|---|---|
| `/start` | Приветствие + reply-панель и inline-кнопки (включая «Сервер») | `/start` |
| `/menu` | Вернуться к главному меню | `/menu` |
| `/help` | Справка + список кодов валют ЦБ РФ | `/help` |
| `/server` | Ссылки на проекты на VPS | `/server` |
| `/now` | Мгновенное значение | `/now USD`, `/now погода Минск` |
| `/track` | Уведомление по порогу/условию | `/track USD 90`, `/track погода Минск дождь` |
| `/list` | Мои уведомления | `/list` |
| `/unsubscribe` | Отключить уведомление | `/unsubscribe 3` |
| `/remind` | Создать напоминание (UTC) | `/remind 2025-12-20 14:30 Позвонить маме` |
| `/reminders` | Список напоминаний | `/reminders` |
| `/cancel_reminder` | Отменить напоминание | `/cancel_reminder 3` |
| *(кнопка)* | **🖥 Мой сервер** — ссылки на сервисы VPS | — |

## Навигация

- После `/start` — постоянная панель быстрых кнопок внизу экрана (reply) + inline-меню.
- Нативное меню команд Telegram (☰) доступно после `/start`.
- Deep-links: `t.me/<bot>?start=currency|weather|server|help|list|reminders`.
- Уведомления и напоминания показываются списком с inline-действиями и пагинацией (по 5 на страницу).
- Навигационные кнопки редактируют текущее сообщение (edit-in-place), а опасные действия спрашивают подтверждение (`✅ Да` / `❌ Отмена`).

## Архитектура

Bot Watchdog построен вокруг **источников данных (адаптеров)**. Каждый
источник реализует интерфейс `DataSource` и отдаёт список событий `Event`.
Планировщик опрашивает подписки по расписанию, а команды обрабатываются
параллельно. Напоминания живут в отдельной таблице и отправляются
демон-потоком с тиком 30 секунд (ADR-0008).

```mermaid
graph LR
    TG[Telegram] <--> BOT[bot.py]
    BOT --> CMD[commands.py]
    BOT --> SCH[scheduler.py]
    BOT --> REM[reminder-worker - тик 30с]
    BOT --> PRJ[projects.py]
    CMD --> ST[storage.py - SQLite]
    CMD --> PRJ
    SCH --> ST
    REM --> ST
    CMD --> SRC[sources - адаптеры]
    SCH --> SRC
    SRC --> C[currency.py]
    SRC --> W[weather.py]
    C --> CA[ЦБ РФ и CoinGecko]
    W --> WA[Open-Meteo]
```

Источники бывают двух режимов:

- **stream** — дискретные события с дедупликацией по ключу (точка
  расширения для будущих источников);
- **condition** — пороговые условия с edge-trigger и антифлаппинг-кулдауном
  (валюты, погода).

Подробнее: [архитектура](docs/architecture.md), [API и интерфейсы](docs/api.md),
[ADR](docs/adr/README.md).

## Наблюдаемость

Логи пишутся в `stdout` (для `docker logs`) и в ротируемый файл
`bot.log` (`RotatingFileHandler`, 50 МБ × 5 бэкапов). Уровень
`DEBUG`, `urllib3` понижен до `WARNING`. См.
[ADR-0003](docs/adr/0003-rotating-file-logging.md).

## Для разработчика

### Запуск локально

```bash
git clone <ссылка на репозиторий>
cd watchdog-bot
python -m venv venv
source venv/Scripts/activate      # Windows; на Linux: source venv/bin/activate
pip install -r requirements.txt
```

Создайте `.env` в корне проекта — обязателен только `TELEGRAM_TOKEN`:

```
TELEGRAM_TOKEN=токен_бота_от_BotFather
# Необязательные настройки:
POLL_INTERVAL=600
DEMO_MODE=false
NOTIFY_COOLDOWN=3600
DB_PATH=data/bot.db
```

Запуск:

```bash
python bot.py
```

### Переменные окружения

| Переменная | Обязательна | По умолчанию | Назначение |
|------------|-------------|--------------|------------|
| `TELEGRAM_TOKEN` | **да** | — | Токен бота от `@BotFather` |
| `POLL_INTERVAL` | нет | `600` | Интервал опроса уведомлений, секунды |
| `DEMO_MODE` | нет | `false` | Если `true`, интервал становится `60` секунд |
| `NOTIFY_COOLDOWN` | нет | `3600` | Пауза между уведомлениями по одному условию |
| `DB_PATH` | нет | `data/bot.db` | Путь к файлу SQLite |

### Как добавить новый источник (три шага)

1. Создайте модуль в `sources/` — наследник `DataSource` из
   [`sources/base.py`](sources/base.py), реализуйте `fetch()` и задайте `mode`.
2. Зарегистрируйте класс в словаре `SOURCE_TYPES` в
   [`sources/__init__.py`](sources/__init__.py).
3. При необходимости добавьте разбор команды в
   [`commands.py`](commands.py) для `/now` и `/track`.

### Как добавить проект на сервер

Добавьте запись `Project(name='…', url='https://…')` в кортеж `PROJECTS`
в [`projects.py`](projects.py) — кнопка «🖥 Сервер» подхватит её
автоматически.

### Тесты и линтер

```bash
flake8 .
pytest
```

### Docker

```bash
docker compose up -d
```

Конфигурация: [`Dockerfile`](Dockerfile), [`docker-compose.yml`](docker-compose.yml).
На сервере переменные окружения берутся из `.env`; состояние SQLite хранится
в именованном томе `bot_data`.

### CI/CD

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) на каждый push и PR
запускает `flake8` и `pytest`, а по push в `main` собирает образ, публикует его
в GHCR и деплоит на сервер по SSH. Секреты: `SSH_HOST`, `SSH_USER`, `SSH_KEY`.

**Issues и Discussions** включены: баги — в Issues, идеи — в Discussions.
Шаблоны — в `.github/ISSUE_TEMPLATE/`.

## Дорожная карта

- ✅ **v1.0.0** — кнопка «🖥 Сервер» (inline URL-ссылки на проекты VPS),
  напоминания по дате/времени (UTC, ADR-0008), README-визитка, CHANGELOG.
- ✅ **v1.0.x** — reply-клавиатура, нативное меню, deep-links, edit-in-place,
  пагинация списков и подтверждения destructive-действий.
- ⏳ **v1.1** — `deploy`-источник: HTTP-webhook из CI/CD
  (`POST /deploy?secret=…&service=…&status=ok`) → уведомление в Telegram.
  Сценарий: успешный/провальный деплой в GitHub Actions пушит в бот.
- ⏳ **v1.2** — health-check проектов на VPS (`/status` → «InfraSentinel: OK»);
  поле `health_url` в `Project` уже заложено.
- ⏳ **v1.3** — локальная таймзона для напоминаний (`/timezone Europe/Moscow`);
  периодические напоминания (cron-like) через `ReminderSource(mode='condition')`.

## Лицензия

См. [LICENSE](LICENSE).

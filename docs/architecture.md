# Обзорная архитектурная документация

> **Тип:** обзорная архитектурная.
> **Аудитория:** разработчики, аналитики, архитекторы.
> **Цель:** за 5–10 минут понять, как устроена система и как ходят данные.

## 1. Назначение системы

**Bot Watchdog** — фоновый сервис (long-running worker), который:

1. периодически опрашивает несколько источников данных (курсы валют, погода);
2. проверяет условия подписок пользователей (порог, погодное условие);
3. отправляет напоминания по дате/времени отдельным быстрым тиком;
4. отправляет уведомление каждому пользователю в его личный Telegram-чат;
5. ведёт логи и не падает при ошибках сети или внешних API.

Bot Watchdog — личный DevOps-ассистент в Telegram для одного VPS:
курсы, погода, напоминания и портал к сервисам на сервере (см. ADR-0008).

## 2. Контекст системы (C4 Level 1)

```mermaid
graph LR
    User[Пользователь] -->|команды и уведомления| Telegram[Telegram]
    Bot[Bot Watchdog] -->|Bot API| Telegram
    Bot -->|HTTP| CBR[API ЦБ РФ и CoinGecko]
    Bot -->|HTTP| OpenMeteo[Open-Meteo]
    Bot -->|читает и пишет| DB[(SQLite data bot.db)]
    Admin[Разработчик] -->|docker compose| Bot
    Bot -->|пишет| Logs[Файл логов]
```

| Внешняя система | Роль | Протокол |
|-----------------|------|----------|
| API ЦБ РФ, CoinGecko | Курсы валют и крипты | HTTPS / REST (GET, без ключей) |
| Open-Meteo | Погода и геокодинг | HTTPS / REST (GET, без ключей) |
| Telegram Bot API | Приём команд и доставка | HTTPS / REST (pyTelegramBotAPI) |
| SQLite `data/bot.db` | Подписки, напоминания и дедупликация | Локальная ФС |

## 3. Компоненты (C4 Level 2)

```mermaid
graph TD
    subgraph "Процесс Bot Watchdog"
        BOT[bot.py - точка входа, 3 потока]
        SCHED[scheduler.py - цикл опроса]
        CMD[commands.py - команды]
        ST[storage.py - SQLite]
        SRC[sources - адаптеры]
        PRJ[projects.py - реестр проектов]
        CFG[config.py - конфигурация]
        MSG[messages.py - тексты]
        EX[exceptions.py]
        LOG[logging_conf.py]
    end
    BOT --> SCHED
    BOT --> CMD
    BOT --> ST
    BOT --> PRJ
    BOT --> CFG
    SCHED --> SRC
    SCHED --> ST
    CMD --> SRC
    CMD --> PRJ
    CMD --> MSG
    SRC --> EX
    BOT --> LOG
    BOT --> EX
```

| Модуль | Ответственность | Ключевые сущности |
|--------|-----------------|-------------------|
| [`bot.py`](../bot.py) | Точка входа: три потока, обработчики, graceful shutdown | `main`, `register_handlers`, `_polling_worker`, `_reminder_worker` |
| [`scheduler.py`](../scheduler.py) | Цикл опроса подписок, edge-trigger, дедуп | `Scheduler`, `tick` |
| [`commands.py`](../commands.py) | Разбор и ответы команд | `now_answer`, `create_subscription`, `create_reminder`, `projects_keyboard`, `CommandError` |
| [`storage.py`](../storage.py) | SQLite: подписки, напоминания и состояние | `Storage` |
| [`projects.py`](../projects.py) | Реестр проектов на VPS для кнопки «Сервер» | `Project`, `PROJECTS` |
| [`sources/`](../sources) | Адаптеры источников | `DataSource`, `Event`, `CurrencySource`, `WeatherSource` |
| [`config.py`](../config.py) | Конфигурация из окружения | `Config`, `from_env` |
| [`messages.py`](../messages.py) | Пользовательские тексты | `START`, `HELP` |
| [`exceptions.py`](../exceptions.py) | Доменные исключения | `BotError` и наследники |
| [`logging_conf.py`](../logging_conf.py) | Логирование с ротацией | `create_logger` |

## 4. Режимы источников

Источники делятся на два режима (см. ADR-0007):

- **stream** — источник отдаёт дискретные события; планировщик шлёт каждое
  событие один раз на пользователя, дедупликация по `Event.key`
  (таблица `last_sent`). Точка расширения для будущих источников событий.
- **condition** — источник описывает состояние; планировщик уведомляет только
  при переходе условия из «ложь» в «истину» (edge-trigger) и не чаще, чем раз
  в `NOTIFY_COOLDOWN` секунд (антифлаппинг). Пример: порог курса, погода.

```mermaid
stateDiagram-v2
    [*] --> Взведена
    Взведена --> Сработала : условие истинно и кулдаун истёк
    Сработала --> Сработала : условие истинно - молчать
    Сработала --> Взведена : условие ложно
```

## 5. Поток данных (happy path)

```mermaid
sequenceDiagram
    autonumber
    participant U as Пользователь
    participant B as bot.py
    participant C as commands.py
    participant S as sources
    participant SCH as scheduler.py
    participant DB as SQLite

    U->>B: /now USD
    B->>C: now_answer
    C->>S: build_source и current
    S-->>C: Курс USD
    C-->>U: ответ в личный чат
    U->>B: /track USD 90
    B->>DB: add_subscription
    Note over SCH: каждые POLL_INTERVAL секунд
    SCH->>S: evaluate params
    S-->>SCH: текст при выполнении условия
    SCH->>DB: last_state и last_notified_at
    SCH-->>U: уведомление
```

## 6. Схема базы данных

```mermaid
erDiagram
    SUBSCRIPTIONS {
        int id PK
        int chat_id
        text source_type
        text params
        text created_at
        int active
        text last_state
        text last_notified_at
    }
    LAST_SENT {
        int chat_id PK
        text event_key PK
        text sent_at
    }
    REMINDERS {
        int id PK
        int chat_id
        text text
        text remind_at
        int sent
        text created_at
    }
```

## 7. Потоки исполнения и завершение

```mermaid
graph TD
    Main[Главный поток - бесконечный цикл планировщика] --> DB[(SQLite)]
    Poller[Демон-поток - infinity_polling] --> DB
    Reminder[Демон-поток напоминаний - тик 30с] --> DB
    Main --> Src[Адаптеры источников]
    Poller --> Cmd[Команды]
    Sig[SIGTERM или SIGINT] --> Stop[Остановка цикла и закрытие SQLite]
```

- **Главный поток** — планировщик: бесконечный цикл опроса подписок
  (ADR-0001). Это «ядро» мониторинга.
- **Демон-поток** — `bot.infinity_polling()`: приём команд и кнопок.
  Выбор обоснован тем, что `infinity_polling` блокирующий, а мониторинг и
  приём команд должны идти параллельно. Все исключения потока логируются и не
  дают ему завершиться молча (fail-safe, ADR-0006).
- **Демон-поток напоминаний** — раз в 30 секунд отправляет наступившие
  напоминания и помечает их отправленными (ADR-0009). Отдельный тик нужен,
  потому что `POLL_INTERVAL=600` даёт задержку до 10 минут.
- **Graceful shutdown** — по `SIGTERM`/`SIGINT` цикл останавливается, SQLite
  закрывается корректно (важно для `docker compose stop`).

## 8. Конфигурация

| Переменная | Обязательна | Значение по умолчанию | Назначение |
|------------|-------------|-----------------------|------------|
| `TELEGRAM_TOKEN` | **да** | — | Токен бота от `@BotFather` |
| `POLL_INTERVAL` | нет | `600` | Интервал опроса подписок, секунды |
| `DEMO_MODE` | нет | `false` | Если `true` — интервал становится `60` |
| `NOTIFY_COOLDOWN` | нет | `3600` | Антифлаппинг-кулдаун для condition-подписок |
| `DB_PATH` | нет | `data/bot.db` | Путь к файлу SQLite |

## 9. Ключевые архитектурные принципы

1. **Разделение ответственности (SRP).** Источники, хранилище, планировщик,
   команды и точка входа разделены по модулям.
2. **Fail-safe цикл.** Ошибка одной подписки или источника не роняет процесс
   (ADR-0006).
3. **Доменные исключения.** Ошибки выражены классами
   [`exceptions.py`](../exceptions.py) (ADR-0002).
4. **Конфигурация через окружение.** Секреты не в коде (ADR-0004).
5. **Идемпотентность уведомлений.** Дедупликация по `Event.key` и
   edge-trigger с кулдауном (ADR-0005, ADR-0007).
6. **Наблюдаемость.** Логирование в stdout и ротируемый файл (ADR-0003).

## 10. Структура репозитория

```
watchdog-bot/
├── bot.py               # Точка входа (3 потока)
├── scheduler.py         # Цикл опроса подписок
├── commands.py          # Команды бота
├── projects.py          # Реестр проектов на VPS
├── storage.py           # SQLite-хранилище
├── config.py            # Конфигурация из окружения
├── messages.py          # Пользовательские тексты
├── exceptions.py        # Доменные исключения
├── logging_conf.py      # Логирование с ротацией
├── sources/             # Адаптеры источников
│   ├── base.py          # DataSource и Event
│   ├── currency.py      # Валюты и крипта
│   ├── weather.py       # Погода
│   └── http_client.py   # HTTP-утилита
├── docs/                # ← этот пакет документации
├── tests/               # Автотесты
├── data/                # SQLite-состояние (не в git)
├── Dockerfile           # Образ
├── docker-compose.yml   # Запуск на VPS
├── CHANGELOG.md         # История версий
└── requirements.txt     # Зависимости
```

## 11. Точки расширения

**Как добавить новый источник (три шага):**

1. Создать модуль в `sources/`, наследник `DataSource`, реализовать `fetch()`
   (и при необходимости `current()`/`evaluate()`), задать `mode`.
2. Зарегистрировать его в `SOURCE_TYPES` в
   [`sources/__init__.py`](../sources/__init__.py).
3. Добавить разбор команды в [`commands.py`](../commands.py), если нужен
   `/now`/`/track` для нового источника.

Связанные документы: [API и интерфейсы](./api.md), [ADR](./adr/README.md).

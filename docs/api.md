# Документация по API и интерфейсам

> **Тип:** API / интерфейсов.
> **Аудитория:** разработчики, интеграторы, тестировщики.
> **Цель:** зафиксировать контракты источников данных, команды бота,
> конфигурацию и диаграммы вызовов.

Документ описывает три группы интерфейсов:

1. **Источники данных** — контракт `DataSource` и реализованные адаптеры.
2. **Команды бота** — разбор ввода и ответы пользователя.
3. **Конфигурация** — переменные окружения и константы.

---

## Часть C. Модель исключений (`exceptions.py`)

```mermaid
classDiagram
    Exception <|-- BotError
    BotError <|-- EndpointNotFoundError
    BotError <|-- APIResponseError
    BotError <|-- UnexpectedStatusError
    BotError <|-- MissingKeyError
    BotError <|-- APITypeError
    BotError <|-- SourceError
    APIResponseError <|-- JSONDecodeError
    SourceError <|-- SourceDataError
    KeyError <|-- MissingKeyError
    TypeError <|-- APITypeError
```

| Исключение | Базовый класс | Смысл |
|------------|---------------|-------|
| `BotError` | `Exception` | Базовое исключение проекта |
| `EndpointNotFoundError` | `BotError` | Эндпоинт недоступен / код ≠ 200 |
| `APIResponseError` | `BotError` | Сбой запроса или некорректный ответ |
| `JSONDecodeError` | `APIResponseError` | Тело ответа не декодируется как JSON |
| `SourceError` | `BotError` | Базовая ошибка источника данных |
| `SourceDataError` | `SourceError` | Данные источника не соответствуют ожиданиям |
| `UnexpectedStatusError` | `BotError` | В ответе API недокументированный статус |
| `MissingKeyError` | `BotError`, `KeyError` | Нет ожидаемого ключа |
| `APITypeError` | `BotError`, `TypeError` | Тип данных не соответствует контракту |
| `CommandError` | `BotError` | Некорректный ввод пользователя (`commands.py`) |

> `MissingKeyError` наследует `KeyError`, а `APITypeError` — `TypeError`, чтобы
> сохранить совместимость с привычными обработчиками.

---

## Часть D. Конфигурация

### D.1. Переменные окружения (`.env`)

| Переменная | Тип | Обязательна | По умолчанию | Описание |
|------------|-----|-------------|--------------|----------|
| `TELEGRAM_TOKEN` | `str` | **да** | — | Токен бота от `@BotFather` |
| `POLL_INTERVAL` | `int` | нет | `600` | Интервал опроса подписок, секунды |
| `DEMO_MODE` | `bool` | нет | `false` | Если `true`, интервал опроса становится `60` секунд |
| `NOTIFY_COOLDOWN` | `int` | нет | `3600` | Антифлаппинг-кулдаун для condition-подписок |
| `DB_PATH` | `str` | нет | `data/bot.db` | Путь к файлу SQLite |

Загружаются через `python-dotenv` (`load_dotenv()`) в
[`config.py`](../config.py); сборка настроек — `Config.from_env`.

### D.2. Константы

| Константа | Модуль | Значение | Назначение |
|-----------|--------|----------|------------|
| `DEFAULT_POLL_INTERVAL` | [`config.py`](../config.py) | `600` | Интервал опроса подписок, секунды |
| `DEMO_POLL_INTERVAL` | [`config.py`](../config.py) | `60` | Интервал опроса в демо-режиме |
| `DEFAULT_NOTIFY_COOLDOWN` | [`config.py`](../config.py) | `3600` | Кулдаун condition-подписок |
| `DEFAULT_DB_PATH` | [`config.py`](../config.py) | `data/bot.db` | Путь к SQLite |
| `REMINDER_TICK_INTERVAL` | [`bot.py`](../bot.py) | `30` | Тик потока напоминаний, секунды |
| `REMIND_FORMAT` | [`commands.py`](../commands.py) | `%Y-%m-%d %H:%M` | Формат даты/времени `/remind` (UTC) |

### D.3. Конфигурация логирования

| Параметр | Значение |
|----------|----------|
| Формат | `%(asctime)s - %(name)s - %(levelname)s - %(message)s` |
| Уровень | `DEBUG` |
| Файл | `bot.log` |
| Ротация | `maxBytes=50_000_000` (50 МБ), `backupCount=5` |
| Кодировка | `utf-8` |
| Дополнительно | `urllib3` понижен до `WARNING` |

---

## Часть E. Диаграмма вызовов (обзор)

```mermaid
graph TD
    main --> Scheduler
    main --> Poller[_polling_worker]
    main --> ReminderWorker[_reminder_worker]
    main --> Handlers[register_handlers]
    Handlers --> Commands[commands.py]
    Scheduler --> build_source
    build_source --> Currency[CurrencySource]
    build_source --> Weather[WeatherSource]
    Currency --> HTTP[sources/http_client.py]
    Weather --> HTTP
    Scheduler --> Storage[storage.py - SQLite]
    ReminderWorker --> Storage
    Commands --> Storage
    Commands --> Projects[projects.py]
    HTTP --> CBR[(ЦБ РФ, CoinGecko)]
    HTTP --> OpenMeteo[(Open-Meteo)]
    Handlers --> Telegram[(Telegram Bot API)]
```

---

## Часть F. Контракт источника данных (адаптеры)

### F.1. `Event`

Неизменяемая запись о событии источника.

```python
@dataclass(frozen=True)
class Event:
    source: str
    key: str
    text: str
    created_at: datetime
```

| Поле | Тип | Описание |
|------|-----|----------|
| `source` | `str` | Имя источника (например, `currency`) |
| `key` | `str` | Уникальный идентификатор события для дедупликации |
| `text` | `str` | Готовый текст уведомления |
| `created_at` | `datetime` | Время создания (UTC, проставляется автоматически) |

---

### F.2. `DataSource`

Абстрактный источник данных
([`sources/base.py`](../sources/base.py)).

```python
class DataSource(ABC):
    name: str = 'unknown'
    source_type: str = 'unknown'
    mode: str = 'condition'

    @abstractmethod
    def fetch(self) -> list[Event]:
        ...

    def current(self, params) -> str:
        ...

    def evaluate(self, params) -> str | None:
        ...
```

| Метод | Контракт |
|-------|----------|
| `fetch()` | Возвращает `list[Event]` — текущие события источника. Обязателен |
| `current(params)` | Мгновенное значение для команды `/now`. Возвращает `str` |
| `evaluate(params)` | Условие подписки: `str` при выполнении, `None` иначе |

---

### F.3. Режимы источника (`mode`)

| Режим | Дедупликация | Примеры | Поведение планировщика |
|-------|--------------|---------|------------------------|
| `stream` | По `Event.key` в таблице `last_sent` (per-user) | будущий `deploy` | Шлёт каждое новое событие один раз |
| `condition` | Edge-trigger + кулдаун `NOTIFY_COOLDOWN` | `currency`, `weather` | Шлёт при переходе условия в «истину» |

---

### F.4. Реализованные адаптеры

| Модуль | `source_type` | `mode` | Внешний API |
|--------|---------------|--------|-------------|
| [`sources/currency.py`](../sources/currency.py) | `currency` | `condition` | ЦБ РФ, CoinGecko |
| [`sources/weather.py`](../sources/weather.py) | `weather` | `condition` | Open-Meteo |

Точка расширения — `DeploySource` (`mode='stream'`, roadmap v1.1).

**Исключения адаптеров** ([`exceptions.py`](../exceptions.py)):

| Исключение | Когда возникает |
|------------|-----------------|
| `APIResponseError` | Сетевой сбой при запросе |
| `EndpointNotFoundError` | Код ответа ≠ 200 |
| `JSONDecodeError` | Тело ответа не является валидным JSON |
| `SourceDataError` | Структура данных источника не соответствует ожиданиям |

---

## Часть G. Команды бота

| Команда | Пример | Ответ бота |
|---------|--------|------------|
| `/start` | `/start` | Приветствие + inline-кнопки (Валюта, Погода, Сервер, Помощь) |
| `/help` | `/help` | Справка с разделами и списком кодов валют ЦБ РФ |
| `/now` | `/now USD` | `Курс USD: 90.00 ₽` |
| `/now` | `/now BTC` | `Курс BTC: 42000.00 $` |
| `/now` | `/now погода Минск` | `Минск: +5 °C, небольшой дождь.` |
| `/track` | `/track USD 90` | Подписка на порог «выше» (по умолчанию) |
| `/track` | `/track USD 90 ниже` | Подписка на порог «ниже» |
| `/track` | `/track погода Минск дождь` | Подписка на погодное условие |
| `/list` | `/list` | Список активных уведомлений пользователя |
| `/unsubscribe` | `/unsubscribe 3` | Отключение уведомления №3 |
| `/remind` | `/remind 2025-12-20 14:30 Позвонить маме` | `Напоминание №1 создано (UTC): …` |
| `/reminders` | `/reminders` | Список активных напоминаний |
| `/cancel_reminder` | `/cancel_reminder 3` | Отмена напоминания №3 |
| *(кнопка)* | **🖥 Сервер** | Inline-кнопки со ссылками на проекты VPS |

Некорректный ввод возвращает подсказку с примером (исключение
[`CommandError`](../commands.py) перехватывается в [`bot.py`](../bot.py)).

---

Связанные документы: [Архитектура](./architecture.md), [Тестирование](./testing.md).

# Документация по тестированию

> **Тип:** техническая.
> **Аудитория:** разработчики, QA.
> **Цель:** объяснить, как устроены тесты, как их запускать и что именно они
> проверяют.

## 1. Структура тестов

| Файл | Назначение |
|------|-----------|
| [`tests/conftest.py`](../tests/conftest.py) | Настройка окружения и переменные-заглушки |
| [`tests/fixtures/fixture_data.py`](../tests/fixtures/fixture_data.py) | Pytest-фикстуры с тестовыми данными |
| [`tests/test_sources.py`](../tests/test_sources.py) | Адаптеры источников (валюты, погода) |
| [`tests/test_commands.py`](../tests/test_commands.py) | Разбор и ответы команд |
| [`tests/test_reminders.py`](../tests/test_reminders.py) | Напоминания (5 тестов): хранилище, парсинг, команды |
| [`tests/test_scheduler.py`](../tests/test_scheduler.py) | Планировщик: edge-trigger, кулдаун, дедупликация |
| [`tests/test_storage.py`](../tests/test_storage.py) | SQLite-хранилище и персистентность |

## 2. Запуск тестов

Установите зависимости:

```bash
pip install -r requirements.txt
```

Запустите тесты из корня проекта:

```bash
pytest
```

Полезные варианты:

```bash
pytest -v                       # подробный вывод
pytest tests/test_scheduler.py  # только один файл
pytest -k "currency or weather" # тесты по имени
```

Конфигурация в [`pytest.ini`](../pytest.ini): таймаут на тест — 2 секунды,
кэш отключён, вывод захвата скрыт. Флаг `-p no:lazy-fixture` отключает
несовместимый глобальный плагин `pytest-lazyfixture`, если он установлен в
окружении.

## 3. Что покрывают тесты

| Файл | Проверяет |
|------|-----------|
| `test_sources.py` | `current()` и `evaluate()` валют и погоды, список кодов ЦБ РФ и резервный набор |
| `test_commands.py` | `/now`, `/track` (валюта/погода), `/list`, `/unsubscribe`, справка `/help`, валидация ввода |
| `test_reminders.py` | создание, список, отмена и отправка напоминаний; парсинг `/remind` |
| `test_scheduler.py` | edge-trigger условия, повторное срабатывание после сброса, антифлаппинг-кулдаун, дедупликация событий по ключу |
| `test_storage.py` | добавление, список и отключение уведомлений; персистентность `last_sent` между перезапусками |

Внешние HTTP-запросы в тестах подменяются заглушками — реальная сеть не нужна.

## 4. Линтинг

Стиль проверяет `flake8` (конфигурация в [`setup.cfg`](../setup.cfg)):
`filename = *.py`, исключены `tests/`, `venv/`, `env/`, `.venv/`, `data/`.

```bash
flake8 .
```

Игнорируются правила `W503`, `D100`, `D205`, `D401`. Максимальная
цикломатическая сложность — 10.

## 5. Типичные причины падения тестов

| Сообщение | Причина |
|-----------|---------|
| `CommandError` без ожидания | Изменился разбор аргументов команды |
| `AttributeError` в тесте | Изменилась сигнатура функции или метода `Storage` |
| `AttributeError: 'CallSpec2' object has no attribute 'funcargs'` | Глобальный плагин `pytest-lazyfixture` несовместим; помогает `-p no:lazy-fixture` (уже в `pytest.ini`) |

Связанные документы: [Архитектура](./architecture.md), [API](./api.md).

"""Тесты разбора и формирования ответов команд."""

import pytest

import commands
from commands import (
    CommandError,
    create_subscription,
    list_answer,
    unsubscribe_answer,
)
from storage import Storage


class FakeConfig:
    """Заглушка конфигурации для команд."""


class StubSource:
    """Источник-заглушка для проверки /now."""

    def __init__(self, *args, **kwargs):
        """Игнорирует аргументы конструктора."""

    def current(self, params):
        """Возвращает фиксированный текст."""
        return 'Курс USD: 90.00 ₽'


class StubCodesSource:
    """Источник-заглушка со списком кодов валют."""

    def available_codes(self):
        """Возвращает фиксированный список кодов."""
        return ['USD', 'EUR', 'CNY']


def test_now_answer(monkeypatch):
    """Команда /now формирует ответ через источник."""
    monkeypatch.setattr(
        commands, 'build_source', lambda source_type, params: StubSource()
    )
    assert 'USD' in commands.now_answer(['USD'])


def test_now_without_arguments():
    """Пустая команда /now даёт подсказку."""
    with pytest.raises(CommandError):
        commands.now_answer([])


def test_help_answer(monkeypatch):
    """Справка содержит разделы и список кодов валют."""
    monkeypatch.setattr(
        commands, 'build_source',
        lambda source_type, params=None: StubCodesSource(),
    )
    text = commands.help_answer()
    assert 'Коды ЦБ РФ' in text
    assert 'USD' in text
    assert '/track' in text


def test_help_answer_on_source_failure(monkeypatch):
    """Справка формируется даже при сбое получения кодов."""
    def boom(source_type, params=None):
        raise RuntimeError('no network')

    monkeypatch.setattr(commands, 'build_source', boom)
    text = commands.help_answer()
    assert 'Коды ЦБ РФ' in text


def test_track_currency_default_direction(tmp_path):
    """Порог без направления трактуется как «выше»."""
    storage = Storage(str(tmp_path / 'bot.db'))
    message, keyboard = create_subscription(
        storage, 1, ['USD', '90'], FakeConfig()
    )
    params = storage.list_subscriptions(1)[0]['params']
    assert params['direction'] == 'above'
    assert 'USD' in message
    assert keyboard is not None
    storage.close()


def test_track_currency_below(tmp_path):
    """Явное направление «ниже» сохраняется."""
    storage = Storage(str(tmp_path / 'bot.db'))
    create_subscription(storage, 1, ['USD', '90', 'ниже'], FakeConfig())
    params = storage.list_subscriptions(1)[0]['params']
    assert params['direction'] == 'below'
    storage.close()


def test_track_weather(tmp_path):
    """Погодная подписка разбирает город и условие."""
    storage = Storage(str(tmp_path / 'bot.db'))
    create_subscription(
        storage, 1, ['погода', 'Минск', 'дождь'], FakeConfig()
    )
    params = storage.list_subscriptions(1)[0]['params']
    assert params == {'city': 'Минск', 'condition': 'дождь'}
    storage.close()


def test_track_bad_threshold(tmp_path):
    """Нечисловой порог отклоняется с подсказкой."""
    storage = Storage(str(tmp_path / 'bot.db'))
    with pytest.raises(CommandError):
        create_subscription(storage, 1, ['USD', 'abc'], FakeConfig())
    storage.close()


def test_list_and_unsubscribe(tmp_path):
    """Список показывает подписку, отписка её убирает."""
    storage = Storage(str(tmp_path / 'bot.db'))
    create_subscription(storage, 1, ['USD', '90'], FakeConfig())
    text, _ = list_answer(storage, 1)
    assert 'USD' in text
    sub_id = storage.list_subscriptions(1)[0]['id']
    unsub_text, keyboard = unsubscribe_answer(storage, 1, [str(sub_id)])
    assert 'отключено' in unsub_text
    assert keyboard is not None
    empty_text, _ = list_answer(storage, 1)
    assert empty_text.startswith('У вас пока нет уведомлений')
    storage.close()


def test_unsubscribe_unknown(tmp_path):
    """Отписка от несуществующей подписки даёт ошибку."""
    storage = Storage(str(tmp_path / 'bot.db'))
    with pytest.raises(CommandError):
        unsubscribe_answer(storage, 1, ['999'])
    storage.close()

"""Тесты разбора и формирования ответов команд."""

import pytest

import commands
from commands import (
    CommandError,
    create_reminder,
    create_subscription,
    list_answer,
    reminders_list_answer,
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


def test_create_subscription_returns_keyboard(tmp_path):
    """Создание подписки возвращает (текст, inline-клавиатуру)."""
    storage = Storage(str(tmp_path / 'bot.db'))
    result = create_subscription(storage, 1, ['USD', '90'], FakeConfig())
    assert isinstance(result, tuple) and len(result) == 2
    text, keyboard = result
    assert 'Готово' in text
    assert keyboard is not None
    assert 'menu:list' in _callbacks(keyboard)
    storage.close()


def test_create_reminder_returns_keyboard(tmp_path):
    """Создание напоминания возвращает (текст, inline-клавиатуру)."""
    storage = Storage(str(tmp_path / 'bot.db'))
    result = create_reminder(
        storage, 1, ['2025-12-20', '14:30', 'Позвонить', 'маме']
    )
    assert isinstance(result, tuple) and len(result) == 2
    text, keyboard = result
    assert 'Напоминание' in text
    assert keyboard is not None
    assert 'menu:reminders' in _callbacks(keyboard)
    storage.close()


def test_unsubscribe_returns_keyboard(tmp_path):
    """Отписка возвращает (текст, inline-клавиатуру)."""
    storage = Storage(str(tmp_path / 'bot.db'))
    sub_id = storage.add_subscription(
        1, 'currency',
        {'code': 'USD', 'threshold': 90, 'direction': 'above'},
    )
    result = unsubscribe_answer(storage, 1, [str(sub_id)])
    assert isinstance(result, tuple) and len(result) == 2
    text, keyboard = result
    assert 'отключено' in text
    assert keyboard is not None
    assert 'menu:list' in _callbacks(keyboard)
    storage.close()


def _callbacks(keyboard):
    """Возвращает список callback_data из inline-клавиатуры."""
    return [
        button.callback_data
        for row in keyboard.keyboard
        for button in row
        if getattr(button, 'callback_data', None)
    ]


def test_list_answer_empty(tmp_path):
    """Пустой список даёт текст с подсказкой и CTA-кнопку."""
    storage = Storage(str(tmp_path / 'bot.db'))
    text, keyboard = list_answer(storage, 1)
    assert 'Попробуйте: /track USD 90' in text
    assert 'menu:demo_track' in _callbacks(keyboard)
    storage.close()


def test_list_answer_has_unsub_buttons(tmp_path):
    """В клавиатуре списка есть кнопки отключения по каждой подписке."""
    storage = Storage(str(tmp_path / 'bot.db'))
    sub_id = storage.add_subscription(
        1, 'currency',
        {'code': 'USD', 'threshold': 90, 'direction': 'above'},
    )
    text, keyboard = list_answer(storage, 1)
    assert 'USD' in text
    assert 'act:unsub:{0}'.format(sub_id) in _callbacks(keyboard)
    storage.close()


def test_list_answer_pagination(tmp_path):
    """Список разбивается на страницы по 5 и clamp-ится."""
    storage = Storage(str(tmp_path / 'bot.db'))
    for _ in range(12):
        storage.add_subscription(
            1, 'currency',
            {'code': 'USD', 'threshold': 90, 'direction': 'above'},
        )
    text, keyboard = list_answer(storage, 1, page=1)
    assert '1–5 из 12' in text
    assert _callbacks(keyboard).count('menu:demo_track') == 1
    assert 'menu:list_page:2' in _callbacks(keyboard)
    assert 'menu:list_page:0' not in _callbacks(keyboard)
    unsub_buttons = [
        cb for cb in _callbacks(keyboard) if cb.startswith('act:unsub:')
    ]
    assert len(unsub_buttons) == 5

    text, keyboard = list_answer(storage, 1, page=2)
    assert '6–10 из 12' in text
    assert 'menu:list_page:1' in _callbacks(keyboard)
    assert 'menu:list_page:3' in _callbacks(keyboard)

    text, keyboard = list_answer(storage, 1, page=3)
    assert '11–12 из 12' in text
    assert 'menu:list_page:2' in _callbacks(keyboard)
    assert 'menu:list_page:4' not in _callbacks(keyboard)

    text, _ = list_answer(storage, 1, page=99)
    assert '11–12 из 12' in text

    text, _ = list_answer(storage, 1, page=0)
    assert '1–5 из 12' in text
    storage.close()


def test_reminders_list_answer_pagination(tmp_path):
    """Напоминания разбиваются на страницы, есть CTA и кнопки отмены."""
    storage = Storage(str(tmp_path / 'bot.db'))
    empty_text, empty_kb = reminders_list_answer(storage, 1)
    assert 'нет активных' in empty_text
    assert 'menu:demo_remind' in _callbacks(empty_kb)

    for index in range(12):
        storage.add_reminder(
            1, 'Задача {0}'.format(index), '2025-12-20T14:30:00+00:00'
        )
    text, keyboard = reminders_list_answer(storage, 1, page=1)
    assert '1–5 из 12' in text
    assert 'menu:reminders_page:2' in _callbacks(keyboard)
    del_buttons = [
        cb for cb in _callbacks(keyboard) if cb.startswith('act:del_rem:')
    ]
    assert len(del_buttons) == 5

    text, keyboard = reminders_list_answer(storage, 1, page=3)
    assert '11–12 из 12' in text
    assert 'menu:reminders_page:2' in _callbacks(keyboard)
    assert 'menu:reminders_page:4' not in _callbacks(keyboard)
    storage.close()

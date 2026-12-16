"""Тесты напоминаний Bot Watchdog."""

import pytest

from commands import CommandError, _parse_remind, cancel_reminder_answer
from commands import create_reminder, reminders_list_answer
from storage import Storage


def test_add_and_list_reminder(tmp_path):
    """Напоминание сохраняется и возвращается в списке."""
    storage = Storage(str(tmp_path / 'bot.db'))
    rid = storage.add_reminder(
        5, 'Позвонить маме', '2025-12-20T14:30:00+00:00'
    )
    reminders = storage.list_reminders(5)
    assert len(reminders) == 1
    assert reminders[0]['id'] == rid
    assert reminders[0]['text'] == 'Позвонить маме'
    storage.close()


def test_cancel_reminder(tmp_path):
    """Отменённое напоминание исчезает из списка."""
    storage = Storage(str(tmp_path / 'bot.db'))
    rid = storage.add_reminder(5, 'Задача', '2025-12-20T14:30:00+00:00')
    assert storage.cancel_reminder(5, rid)
    assert storage.list_reminders(5) == []
    assert not storage.cancel_reminder(5, rid)
    storage.close()


def test_due_reminders(tmp_path):
    """Наступившее напоминание отправляется один раз."""
    storage = Storage(str(tmp_path / 'bot.db'))
    past_id = storage.add_reminder(1, 'Прошлое', '2020-01-01T00:00:00+00:00')
    storage.add_reminder(1, 'Будущее', '2999-01-01T00:00:00+00:00')
    due = storage.due_reminders('2025-01-01T00:00:00+00:00')
    assert [r['id'] for r in due] == [past_id]
    storage.mark_reminder_sent(past_id)
    assert storage.due_reminders('2025-01-01T00:00:00+00:00') == []
    storage.close()


def test_parse_remind():
    """Корректный разбор и ошибки формата."""
    text, remind_at = _parse_remind(
        ['2025-12-20', '14:30', 'Позвонить', 'маме']
    )
    assert text == 'Позвонить маме'
    assert remind_at.startswith('2025-12-20T14:30:00')
    with pytest.raises(CommandError):
        _parse_remind(['2025-12-20', '14:30'])
    with pytest.raises(CommandError):
        _parse_remind(['not-a-date', '14:30', 'Текст'])
    with pytest.raises(CommandError):
        _parse_remind(['2025-12-20', '14:30', '   '])


def test_reminder_commands_flow(tmp_path):
    """Команды создают, показывают и отменяют напоминание."""
    storage = Storage(str(tmp_path / 'bot.db'))
    answer, keyboard = create_reminder(
        storage, 7, ['2025-12-20', '14:30', 'Позвонить', 'маме']
    )
    assert 'Напоминание №1' in answer
    assert keyboard is not None
    reminders_text, _ = reminders_list_answer(storage, 7)
    assert 'Позвонить маме' in reminders_text
    cancel_text, cancel_keyboard = cancel_reminder_answer(storage, 7, ['1'])
    assert 'отменено' in cancel_text
    assert cancel_keyboard is not None
    empty_text, _ = reminders_list_answer(storage, 7)
    assert 'нет активных' in empty_text
    with pytest.raises(CommandError):
        cancel_reminder_answer(storage, 7, ['1'])
    storage.close()

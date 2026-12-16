"""Тесты обработчиков и защитных механизмов Bot Watchdog."""

from types import SimpleNamespace

import bot


class FakeBot:
    """Минимальная заглушка TeleBot для проверки обработчиков."""

    def __init__(self):
        """Создаёт пустые списки ответов и обработчиков."""
        self.answers = []
        self.sent = []

    def answer_callback_query(self, callback_id, text=None):
        """Запоминает ответ на callback-запрос."""
        self.answers.append((callback_id, text))

    def send_message(self, chat_id, text, **kwargs):
        """Запоминает отправленное сообщение."""
        self.sent.append((chat_id, text))


def test_menu_buttons_cover_all_reply_buttons():
    """Все кнопки reply-панели описаны в MENU_BUTTONS."""
    keyboard = bot._reply_keyboard()
    labels = [
        button['text']
        for row in keyboard.keyboard
        for button in row
    ]
    assert labels
    for label in labels:
        assert label in bot.MENU_BUTTONS


def test_is_duplicate_callback(monkeypatch):
    """Повторный callback в течение cooldown считается дубликатом."""
    bot._recent_callbacks.clear()
    now = [1000.0]
    monkeypatch.setattr(bot.time, 'monotonic', lambda: now[0])
    assert not bot._is_duplicate_callback(1, 'menu:list')
    assert bot._is_duplicate_callback(1, 'menu:list')
    now[0] += 1.1
    assert not bot._is_duplicate_callback(1, 'menu:list')
    bot._recent_callbacks.clear()


def test_is_rate_limited(monkeypatch):
    """21-е действие за минуту отсекается rate-limit'ом."""
    bot._user_last_action.clear()
    now = [2000.0]
    monkeypatch.setattr(bot.time, 'monotonic', lambda: now[0])
    for _ in range(20):
        now[0] += 1.1
        assert not bot._is_rate_limited(42)
    now[0] += 1.1
    assert bot._is_rate_limited(42)
    bot._user_last_action.clear()


def test_handle_callback_parses_namespace(monkeypatch):
    """menu:* передаёт edit_message_id, act:* — нет."""
    captured = []

    def fake_action(bot_obj, storage, chat_id, action, arg=None,
                    edit_message_id=None):
        captured.append({
            'chat_id': chat_id,
            'action': action,
            'arg': arg,
            'edit_message_id': edit_message_id,
        })

    monkeypatch.setattr(bot, '_run_menu_action', fake_action)

    def make_call(data, message_id=555, chat_id=9):
        message = SimpleNamespace(
            message_id=message_id,
            chat=SimpleNamespace(id=chat_id),
        )
        return SimpleNamespace(id='cb', data=data, message=message)

    bot._recent_callbacks.clear()
    bot._user_last_action.clear()
    fake = FakeBot()
    bot._handle_callback(fake, 'storage', make_call('menu:list_page:2'))
    assert captured[-1] == {
        'chat_id': 9,
        'action': 'list_page',
        'arg': '2',
        'edit_message_id': 555,
    }

    bot._recent_callbacks.clear()
    bot._user_last_action.clear()
    bot._handle_callback(fake, 'storage', make_call('act:unsub:3'))
    assert captured[-1] == {
        'chat_id': 9,
        'action': 'unsub',
        'arg': '3',
        'edit_message_id': None,
    }
    bot._recent_callbacks.clear()
    bot._user_last_action.clear()

"""Смоук-тесты навигации: /start, deep-links, reply-кнопки."""

from types import SimpleNamespace

import bot
from config import Config
from storage import Storage


class RecordingBot:
    """Заглушка TeleBot, записывающая сообщения и обработчики."""

    def __init__(self):
        """Создаёт списки отправленных сообщений и обработчиков."""
        self.sent = []
        self.handlers = []

    def message_handler(self, **kwargs):
        """Регистрирует декоратор message_handler."""
        def decorator(func):
            self.handlers.append((kwargs, func))
            return func
        return decorator

    def callback_query_handler(self, **kwargs):
        """Регистрирует декоратор callback_query_handler."""
        def decorator(func):
            return func
        return decorator

    def send_message(self, chat_id, text, **kwargs):
        """Запоминает отправленное сообщение и его разметку."""
        self.sent.append({
            'chat_id': chat_id,
            'text': text,
            'reply_markup': kwargs.get('reply_markup'),
            'parse_mode': kwargs.get('parse_mode'),
        })

    def edit_message_text(self, **kwargs):
        """Запоминает редактирование сообщения."""
        self.sent.append({'edit': kwargs})

    def send_chat_action(self, *args, **kwargs):
        """Игнорирует индикатор набора текста."""


def _message(text, chat_id=77):
    """Создаёт сообщение с текстом и чатом."""
    return SimpleNamespace(
        text=text,
        chat=SimpleNamespace(id=chat_id),
    )


def test_start_no_payload(monkeypatch):
    """Обычный /start шлёт два сообщения: reply-панель и inline-меню."""
    called = []
    monkeypatch.setattr(
        bot, '_run_menu_action', lambda *a, **kw: called.append((a, kw))
    )
    fake = RecordingBot()
    bot._handle_start(fake, None, _message('/start'))
    assert not called
    assert len(fake.sent) == 2
    first = fake.sent[0]
    second = fake.sent[1]
    assert first['reply_markup'].__class__.__name__ == 'ReplyKeyboardMarkup'
    assert second['reply_markup'].__class__.__name__ == 'InlineKeyboardMarkup'
    assert second['text'] == 'Или выберите действие кнопкой:'


def test_start_with_currency_payload(monkeypatch):
    """Deep-link /start currency сразу запускает действие currency."""
    called = []
    monkeypatch.setattr(
        bot, '_run_menu_action',
        lambda *a, **kw: called.append((a, kw)),
    )
    fake = RecordingBot()
    bot._handle_start(fake, None, _message('/start currency'))
    assert len(called) == 1
    args = called[0][0]
    assert args[3] == 'currency'
    assert fake.sent == []


def test_handle_menu_button(tmp_path, monkeypatch):
    """Клик reply-кнопки «💱 Валюта» запускает действие currency."""
    db_path = str(tmp_path / 'bot.db')
    storage = Storage(db_path)
    config = Config(
        telegram_token='1234:abcdefg',
        poll_interval=60,
        notify_cooldown=3600,
        db_path=db_path,
        demo_mode=True,
    )
    fake = RecordingBot()
    bot.register_handlers(fake, storage, config)

    menu_handler = next(
        func for kwargs, func in fake.handlers
        if func.__name__ == 'handle_menu_button'
    )
    called = []
    monkeypatch.setattr(
        bot, '_run_menu_action',
        lambda *a, **kw: called.append((a, kw)),
    )
    bot._user_last_action.clear()
    menu_handler(_message('💱 Валюта'))
    assert len(called) == 1
    args = called[0][0]
    assert args[3] == 'currency'
    bot._user_last_action.clear()
    storage.close()

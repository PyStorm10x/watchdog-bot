"""Продуктовая точка входа Bot Watchdog.

Запускает три потока:
* главный — бесконечный цикл планировщика подписок (ADR-0001);
* демон-поток — infinity_polling для обработки команд Telegram;
* демон-поток напоминаний с тиком 30 секунд (ADR-0009).

Выбор обоснован тем, что infinity_polling блокирующий, а мониторинг
и приём команд должны идти параллельно. Сбой одного потока не роняет
другой (fail-safe, ADR-0006).
"""

import logging
import signal
import sys
import threading
import time

import telebot
from telebot import util
from telebot.types import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

import commands
from config import Config
from logging_conf import create_logger
from messages import (
    DEFAULT_CITY,
    GENERIC_ERROR,
    START,
)
from scheduler import Scheduler
from sources import enabled_source_types
from storage import Storage

logging.basicConfig(
    level=logging.DEBUG,
    stream=sys.stdout,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
)

logging.getLogger('urllib3').setLevel(logging.WARNING)

logger = create_logger(__name__)

REMINDER_TICK_INTERVAL = 30

_CALLBACK_COOLDOWN = 1.0
_recent_callbacks = {}

_RATE_BUCKET_SECONDS = 1.0
_RATE_PER_MINUTE = 20
_user_last_action = {}


def _is_rate_limited(chat_id):
    """True, если пользователь шлёт действия слишком часто."""
    now = time.monotonic()
    last, hist = _user_last_action.get(chat_id, (0.0, []))
    if now - last < _RATE_BUCKET_SECONDS:
        return True
    hist = [t for t in hist if now - t < 60]
    if len(hist) >= _RATE_PER_MINUTE:
        return True
    hist.append(now)
    _user_last_action[chat_id] = (now, hist)
    return False


def _is_duplicate_callback(chat_id, data):
    """True, если тот же callback уже был < _CALLBACK_COOLDOWN сек назад."""
    key = (chat_id, data)
    now = time.monotonic()
    last = _recent_callbacks.get(key, 0.0)
    if now - last < _CALLBACK_COOLDOWN:
        return True
    _recent_callbacks[key] = now
    if len(_recent_callbacks) > 1000:
        for old_key in list(_recent_callbacks):
            if now - _recent_callbacks[old_key] > 60:
                del _recent_callbacks[old_key]
    return False


def _register_commands(bot):
    """Регистрирует список команд в нативном меню Telegram (☰)."""
    try:
        bot.set_my_commands([
            BotCommand('start', '🏠 Главное меню'),
            BotCommand('menu', '🏠 Главное меню'),
            BotCommand('help', '❓ Справка'),
            BotCommand('server', '🖥 Мой сервер'),
            BotCommand('now', '💱 Мгновенное значение (/now USD)'),
            BotCommand('track', '🔔 Уведомление (/track USD 90)'),
            BotCommand('list', '📋 Мои уведомления'),
            BotCommand('unsubscribe', '❌ Отключить уведомление'),
            BotCommand(
                'remind', '⏰ Напоминание (/remind 2026-12-20 14:30 Текст)'
            ),
            BotCommand('reminders', '📋 Мои напоминания'),
            BotCommand('cancel_reminder', '❌ Отменить напоминание'),
        ])
    except Exception as error:
        logger.debug('Не удалось установить меню команд: %s', error)


def _arguments(message):
    """Возвращает аргументы команды из текста сообщения."""
    parts = (message.text or '').split()
    return parts[1:]


def _menu_keyboard():
    """Собирает inline-клавиатуру с основными действиями.

    Лимиты (правило):
      reply — ≤6 кнопок, ≤3 ряда, нижний ряд — 🏠 Меню.
      inline — ≤3 кнопки в ряд, ≤3 ряда. Больше → пагинация.
      label ≤15 символов.
    """
    keyboard = InlineKeyboardMarkup()
    keyboard.row(
        InlineKeyboardButton('💱 Валюта', callback_data='menu:currency'),
        InlineKeyboardButton('🌤 Погода', callback_data='menu:weather'),
    )
    keyboard.row(
        InlineKeyboardButton('🖥 Мой сервер', callback_data='menu:server'),
        InlineKeyboardButton('❓ Помощь', callback_data='menu:help'),
    )
    return keyboard


def _reply_keyboard():
    """Собирает постоянную панель быстрых кнопок под полем ввода.

    Лимиты (правило):
      reply — ≤6 кнопок, ≤3 ряда, нижний ряд — 🏠 Меню.
      inline — ≤3 кнопки в ряд, ≤3 ряда. Больше → пагинация.
      label ≤15 символов.
    """
    keyboard = ReplyKeyboardMarkup(
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder='Выберите действие или введите команду…',
    )
    keyboard.row(
        KeyboardButton('💱 Валюта'),
        KeyboardButton('🌤 Погода'),
    )
    keyboard.row(
        KeyboardButton('🔔 Уведомления'),
        KeyboardButton('❓ Помощь'),
    )
    keyboard.row(
        KeyboardButton('🖥 Мой сервер'),
        KeyboardButton('🏠 Меню'),
    )
    return keyboard


MENU_BUTTONS = {
    '💱 Валюта': 'currency',
    '🌤 Погода': 'weather',
    '🔔 Уведомления': 'list',
    '❓ Помощь': 'help',
    '🖥 Мой сервер': 'server',
    '🏠 Меню': 'home',
}

_DEEP_LINK_ACTIONS = frozenset(
    ('currency', 'weather', 'server', 'help', 'list', 'reminders')
)


def _start_payload(message):
    """Возвращает payload deep-link'а из текста /start <payload>."""
    parts = (message.text or '').split(maxsplit=1)
    return parts[1].strip().lower() if len(parts) > 1 else ''


_PAGE_ACTIONS = frozenset(
    ('list_page', 'reminders_page', 'demo_track', 'demo_remind')
)
_CONFIRM_ACTIONS = frozenset((
    'unsub', 'unsub_confirm', 'unsub_decline',
    'del_rem', 'del_rem_confirm', 'del_rem_decline',
))


def _run_menu_action(bot, storage, chat_id, action, arg=None,
                     edit_message_id=None):
    """Выполняет действие меню: общее для inline-кнопок и reply-панели.

    action: см. _menu_nav / _menu_pages / _menu_confirm.
    arg: опциональный аргумент (номер id, номер страницы).
    edit_message_id: если задан — редактировать это сообщение, иначе — новое.
    """
    if action in _PAGE_ACTIONS:
        _menu_pages(bot, storage, chat_id, action, arg, edit_message_id)
    elif action in _CONFIRM_ACTIONS:
        _menu_confirm(bot, storage, chat_id, action, arg, edit_message_id)
    else:
        _menu_nav(bot, storage, chat_id, action, edit_message_id)


def _menu_nav(bot, storage, chat_id, action, edit_message_id):
    """Навигационные действия меню (currency, weather, list, server, ...)."""
    if action == 'currency':
        _send_result(bot, chat_id, lambda: commands.now_answer(['USD']),
                     edit_message_id=edit_message_id)
    elif action == 'weather':
        _send_result(
            bot, chat_id,
            lambda: commands.now_answer(['погода', DEFAULT_CITY]),
            edit_message_id=edit_message_id,
        )
    elif action == 'list':
        _send_result(
            bot, chat_id,
            lambda: commands.list_answer(storage, chat_id),
            edit_message_id=edit_message_id,
        )
    elif action == 'reminders':
        _send_result(
            bot, chat_id,
            lambda: commands.reminders_list_answer(storage, chat_id),
            edit_message_id=edit_message_id,
        )
    elif action == 'server':
        _show_projects(bot, chat_id, edit_message_id=edit_message_id)
    elif action == 'help':
        _send_result(bot, chat_id, commands.help_answer, parse_mode='HTML',
                     edit_message_id=edit_message_id)
    elif action == 'home':
        _edit_or_send(bot, chat_id, edit_message_id, START,
                      reply_markup=_menu_keyboard(), parse_mode='HTML')


def _menu_pages(bot, storage, chat_id, action, arg, edit_message_id):
    """Пагинация списков и CTA-подсказки."""
    if action == 'list_page':
        _send_result(
            bot, chat_id,
            lambda: commands.list_answer(
                storage, chat_id, page=int(arg or 1)
            ),
            edit_message_id=edit_message_id,
        )
    elif action == 'reminders_page':
        _send_result(
            bot, chat_id,
            lambda: commands.reminders_list_answer(
                storage, chat_id, page=int(arg or 1)
            ),
            edit_message_id=edit_message_id,
        )
    elif action == 'demo_track':
        bot.send_message(
            chat_id,
            'Пример: /track USD 90 — уведомлю, когда доллар станет '
            'дороже 90 ₽.',
        )
    elif action == 'demo_remind':
        bot.send_message(
            chat_id,
            'Пример: /remind 2026-12-20 14:30 Позвонить маме (время UTC).',
        )


def _confirm_keyboard(action, arg):
    """Собирает клавиатуру подтверждения destructive-действия."""
    keyboard = InlineKeyboardMarkup()
    keyboard.row(
        InlineKeyboardButton(
            '✅ Да', callback_data=f'act:{action}_confirm:{arg}',
        ),
        InlineKeyboardButton(
            '❌ Отмена', callback_data=f'act:{action}_decline:{arg}',
        ),
    )
    return keyboard


def _show_confirm(bot, chat_id, edit_message_id, text, action, arg):
    """Показывает вопрос-подтверждение с кнопками Да / Отмена."""
    keyboard = _confirm_keyboard(action, arg)
    if edit_message_id:
        _edit_or_send(bot, chat_id, edit_message_id, text,
                      reply_markup=keyboard)
    else:
        bot.send_message(chat_id, text, reply_markup=keyboard)


def _menu_confirm(bot, storage, chat_id, action, arg, edit_message_id):
    """Подтверждения отключения уведомлений и отмены напоминаний."""
    if action == 'unsub':
        _show_confirm(
            bot, chat_id, edit_message_id,
            'Отключить уведомление №{0}?'.format(arg), 'unsub', arg,
        )
    elif action == 'unsub_confirm':
        _send_result(
            bot, chat_id,
            lambda: commands.unsubscribe_answer(storage, chat_id, [str(arg)]),
        )
    elif action == 'unsub_decline':
        _send_result(
            bot, chat_id,
            lambda: commands.list_answer(storage, chat_id),
            edit_message_id=edit_message_id,
        )
    elif action == 'del_rem':
        _show_confirm(
            bot, chat_id, edit_message_id,
            'Отменить напоминание №{0}?'.format(arg), 'del_rem', arg,
        )
    elif action == 'del_rem_confirm':
        _send_result(
            bot, chat_id,
            lambda: commands.cancel_reminder_answer(
                storage, chat_id, [str(arg)]
            ),
        )
    elif action == 'del_rem_decline':
        _send_result(
            bot, chat_id,
            lambda: commands.reminders_list_answer(storage, chat_id),
            edit_message_id=edit_message_id,
        )


def _show_projects(bot, chat_id, edit_message_id=None):
    """Показывает список проектов на сервере."""
    try:
        keyboard = commands.projects_keyboard()
    except Exception as error:
        logger.error('Не удалось собрать список проектов: %s', error)
        bot.send_message(chat_id, GENERIC_ERROR)
        return
    try:
        _edit_or_send(bot, chat_id, edit_message_id, 'Проекты на сервере:',
                      reply_markup=keyboard)
    except Exception as error:
        logger.error('Не удалось отправить список проектов: %s', error)
        bot.send_message(chat_id, GENERIC_ERROR)


def _edit_or_send(bot, chat_id, message_id, text,
                  reply_markup=None, parse_mode=None):
    """Редактирует сообщение, если возможно; иначе шлёт новое."""
    if not message_id:
        bot.send_message(chat_id, text, reply_markup=reply_markup,
                         parse_mode=parse_mode)
        return
    try:
        bot.edit_message_text(
            chat_id=chat_id, message_id=message_id, text=text,
            reply_markup=reply_markup, parse_mode=parse_mode,
        )
        return
    except Exception as error:
        # message is not modified — не ошибка, просто не дублируем
        if 'message is not modified' in str(error).lower():
            return
        logger.debug('edit_message_text failed, sending new: %s', error)
    bot.send_message(chat_id, text, reply_markup=reply_markup,
                     parse_mode=parse_mode)


def _send_result(bot, chat_id, producer, parse_mode=None,
                 reply_markup=None, edit_message_id=None):
    """Отправляет результат команды; producer → str или (str, markup)."""
    try:
        bot.send_chat_action(chat_id, 'typing')
    except Exception:
        pass
    try:
        result = producer()
    except commands.CommandError as error:
        bot.send_message(chat_id, str(error))
        return
    except Exception as error:
        logger.error('Сбой обработки команды: %s', error, exc_info=True)
        bot.send_message(chat_id, GENERIC_ERROR)
        return
    if isinstance(result, tuple) and len(result) == 2:
        text, markup = result
        if markup is not None:
            reply_markup = markup
    else:
        text = result
    if edit_message_id:
        _edit_or_send(bot, chat_id, edit_message_id, text,
                      reply_markup=reply_markup, parse_mode=parse_mode)
    else:
        bot.send_message(chat_id, text, parse_mode=parse_mode,
                         reply_markup=reply_markup)


def _handle_start(bot, storage, message):
    """Обрабатывает /start: deep-link payload или обычное приветствие."""
    payload = _start_payload(message)
    if payload in _DEEP_LINK_ACTIONS:
        _run_menu_action(bot, storage, message.chat.id, payload)
        return
    bot.send_message(
        message.chat.id,
        START,
        reply_markup=_reply_keyboard(),
        parse_mode='HTML',
    )
    bot.send_message(
        message.chat.id,
        'Или выберите действие кнопкой:',
        reply_markup=_menu_keyboard(),
    )


def register_handlers(bot, storage, config):
    """Регистрирует обработчики команд и кнопок."""

    @bot.message_handler(commands=['start'])
    def handle_start(message):
        _handle_start(bot, storage, message)

    @bot.message_handler(commands=['menu'])
    def handle_menu(message):
        _run_menu_action(bot, storage, message.chat.id, 'home')

    @bot.message_handler(commands=['server'])
    def handle_server(message):
        _run_menu_action(bot, storage, message.chat.id, 'server')

    @bot.message_handler(commands=['help'])
    def handle_help(message):
        _send_result(
            bot, message.chat.id, commands.help_answer, parse_mode='HTML'
        )

    @bot.message_handler(
        func=lambda message: bool(message.text)
        and message.text in MENU_BUTTONS
    )
    def handle_menu_button(message):
        if _is_rate_limited(message.chat.id):
            return
        _run_menu_action(
            bot, storage, message.chat.id, MENU_BUTTONS[message.text]
        )

    _register_subscription_handlers(bot, storage, config)
    _register_reminder_handlers(bot, storage)

    @bot.callback_query_handler(func=lambda call: True)
    def handle_callback(call):
        _handle_callback(bot, storage, call)


def _register_subscription_handlers(bot, storage, config):
    """Регистрирует обработчики подписок: /now, /track, /list, /unsubscribe."""

    @bot.message_handler(commands=['now'])
    def handle_now(message):
        _send_result(
            bot, message.chat.id,
            lambda: commands.now_answer(_arguments(message)),
        )

    @bot.message_handler(commands=['track'])
    def handle_track(message):
        _send_result(
            bot, message.chat.id,
            lambda: commands.create_subscription(
                storage, message.chat.id, _arguments(message), config
            ),
        )

    @bot.message_handler(commands=['list'])
    def handle_list(message):
        _send_result(
            bot, message.chat.id,
            lambda: commands.list_answer(storage, message.chat.id),
        )

    @bot.message_handler(commands=['unsubscribe'])
    def handle_unsubscribe(message):
        _send_result(
            bot, message.chat.id,
            lambda: commands.unsubscribe_answer(
                storage, message.chat.id, _arguments(message)
            ),
        )


def _register_reminder_handlers(bot, storage):
    """Регистрирует обработчики команд напоминаний."""

    @bot.message_handler(commands=['remind'])
    def handle_remind(message):
        _send_result(
            bot, message.chat.id,
            lambda: commands.create_reminder(
                storage, message.chat.id, _arguments(message)
            ),
        )

    @bot.message_handler(commands=['reminders'])
    def handle_reminders(message):
        _send_result(
            bot, message.chat.id,
            lambda: commands.reminders_list_answer(storage, message.chat.id),
        )

    @bot.message_handler(commands=['cancel_reminder'])
    def handle_cancel_reminder(message):
        _send_result(
            bot, message.chat.id,
            lambda: commands.cancel_reminder_answer(
                storage, message.chat.id, _arguments(message)
            ),
        )


def _parse_callback_data(data):
    """Разбирает callback_data по схеме <namespace>:<action>[:<arg>]."""
    parts = (data or '').split(':')
    namespace = parts[0]
    action = parts[1] if len(parts) > 1 else ''
    arg = parts[2] if len(parts) > 2 else None
    return namespace, action, arg


def _handle_callback(bot, storage, call):
    """Обрабатывает нажатия кнопок меню."""
    chat_id = call.message.chat.id
    data = call.data or ''
    if _is_duplicate_callback(chat_id, data):
        try:
            bot.answer_callback_query(call.id, text='⏳ Уже обрабатываю…')
        except Exception:
            pass
        return
    if _is_rate_limited(chat_id):
        try:
            bot.answer_callback_query(call.id, text='⏳ Слишком часто')
        except Exception:
            pass
        return
    namespace, action, arg = _parse_callback_data(data)
    edit_id = call.message.message_id if namespace == 'menu' else None
    try:
        bot.answer_callback_query(call.id)
    except Exception as error:
        logger.debug('Не удалось ответить на callback: %s', error)
    _run_menu_action(bot, storage, chat_id, action, arg=arg,
                     edit_message_id=edit_id)


def _make_sender(bot):
    """Создаёт функцию отправки для планировщика."""
    def send(chat_id, text):
        bot.send_message(chat_id, text)
    return send


def _polling_worker(bot, stop_event):
    """Демон-поток: опрос Telegram с логированием всех сбоев."""
    logger.info('Поток опроса Telegram запущен.')
    while not stop_event.is_set():
        try:
            bot.infinity_polling(
                timeout=10,
                long_polling_timeout=5,
                allowed_updates=util.update_types,
            )
        except Exception as error:
            logger.error(
                'Сбой потока опроса Telegram: %s', error, exc_info=True
            )
        if stop_event.wait(5):
            break
    logger.info('Поток опроса Telegram остановлен.')


def _reminder_worker(storage, sender, stop_event):
    """Демон-поток: раз в 30 секунд отправляет наступившие напоминания."""
    from storage import utc_iso
    logger.info('Поток напоминаний запущен.')
    while not stop_event.is_set():
        try:
            for reminder in storage.due_reminders(utc_iso()):
                try:
                    sender(reminder['chat_id'],
                           '⏰ Напоминание: ' + reminder['text'])
                except Exception as error:
                    logger.error(
                        'Не удалось отправить напоминание №%s: %s',
                        reminder['id'], error,
                    )
                    continue
                storage.mark_reminder_sent(reminder['id'])
        except Exception as error:
            logger.error(
                'Сбой в потоке напоминаний: %s', error, exc_info=True
            )
        if stop_event.wait(REMINDER_TICK_INTERVAL):
            break
    logger.info('Поток напоминаний остановлен.')


def _install_signal_handlers(scheduler, stop_event):
    """Ставит обработчики SIGTERM/SIGINT для graceful shutdown."""
    def handle(signum, frame):
        logger.info('Получен сигнал %s, завершаю работу.', signum)
        scheduler.stop()
        stop_event.set()

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            signal.signal(sig, handle)
        except (ValueError, OSError, AttributeError):
            pass


def main():
    """Точка входа Bot Watchdog."""
    config = Config.from_env()
    if not config.telegram_token:
        logger.critical('Не задан TELEGRAM_TOKEN — запуск невозможен.')
        sys.exit(1)
    logger.info(
        'Bot Watchdog запускается. Активные источники: %s',
        ', '.join(enabled_source_types(config)),
    )
    storage = Storage(config.db_path)
    bot = telebot.TeleBot(token=config.telegram_token)
    _register_commands(bot)
    register_handlers(bot, storage, config)
    scheduler = Scheduler(storage, config, sender=_make_sender(bot))
    stop_event = threading.Event()
    _install_signal_handlers(scheduler, stop_event)
    poller = threading.Thread(
        target=_polling_worker,
        args=(bot, stop_event),
        name='telegram-poller',
        daemon=True,
    )
    poller.start()
    reminder_thread = threading.Thread(
        target=_reminder_worker,
        args=(storage, _make_sender(bot), stop_event),
        name='reminder-worker',
        daemon=True,
    )
    reminder_thread.start()
    try:
        scheduler.run_forever()
    finally:
        stop_event.set()
        try:
            bot.stop_polling()
        except Exception as error:
            logger.debug('Не удалось остановить polling: %s', error)
        storage.close()
        logger.info('Bot Watchdog остановлен.')


if __name__ == '__main__':
    main()

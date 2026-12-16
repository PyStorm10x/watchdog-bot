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

import telebot
from telebot import util
from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup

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


def _arguments(message):
    """Возвращает аргументы команды из текста сообщения."""
    parts = (message.text or '').split()
    return parts[1:]


def _menu_keyboard():
    """Собирает inline-клавиатуру с основными действиями."""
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


def _send_result(bot, chat_id, producer, parse_mode=None):
    """Отправляет результат команды или дружелюбную подсказку."""
    try:
        text = producer()
    except commands.CommandError as error:
        bot.send_message(chat_id, str(error))
    except Exception as error:
        logger.error('Сбой обработки команды: %s', error, exc_info=True)
        bot.send_message(chat_id, GENERIC_ERROR)
    else:
        bot.send_message(chat_id, text, parse_mode=parse_mode)


def register_handlers(bot, storage, config):
    """Регистрирует обработчики команд и кнопок."""

    @bot.message_handler(commands=['start'])
    def handle_start(message):
        bot.send_message(
            message.chat.id,
            START,
            reply_markup=_menu_keyboard(),
            parse_mode='HTML',
        )

    @bot.message_handler(commands=['help'])
    def handle_help(message):
        _send_result(
            bot, message.chat.id, commands.help_answer, parse_mode='HTML'
        )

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

    _register_reminder_handlers(bot, storage)

    @bot.callback_query_handler(func=lambda call: True)
    def handle_callback(call):
        _handle_callback(bot, call)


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


def _handle_callback(bot, call):
    """Обрабатывает нажатия кнопок меню."""
    chat_id = call.message.chat.id
    try:
        bot.answer_callback_query(call.id)
    except Exception as error:
        logger.debug('Не удалось ответить на callback: %s', error)
    action = (call.data or '').split(':')[-1]
    if action == 'currency':
        _send_result(bot, chat_id, lambda: commands.now_answer(['USD']))
    elif action == 'weather':
        _send_result(
            bot, chat_id,
            lambda: commands.now_answer(['погода', DEFAULT_CITY]),
        )
    elif action == 'server':
        try:
            bot.send_message(
                chat_id,
                'Проекты на сервере:',
                reply_markup=commands.projects_keyboard(),
            )
        except Exception as error:
            logger.error('Не удалось отправить список проектов: %s', error)
            bot.send_message(chat_id, GENERIC_ERROR)
    elif action == 'help':
        _send_result(bot, chat_id, commands.help_answer, parse_mode='HTML')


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

"""Команды бота Bot Watchdog: разбор ввода и формирование ответов."""

import logging
from datetime import datetime, timezone

from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup

from exceptions import BotError
from messages import EMOJI_LIST, EMOJI_MENU, help_text
from projects import PROJECTS
from sources import build_source

logger = logging.getLogger(__name__)

WEATHER_WORDS = ('погода', 'weather')
CONDITIONS = ('дождь', 'снег', 'гроза', 'ясно', 'облачно')
REMIND_FORMAT = '%Y-%m-%d %H:%M'
DIRECTIONS = {
    'выше': 'above',
    'больше': 'above',
    'ниже': 'below',
    'меньше': 'below',
}


class CommandError(BotError):
    """Некорректный ввод пользователя в команде."""


# Схема callback_data: <namespace>:<action>[:<arg>], ≤ 64 байт.
# menu:* — навигация (edit-in-place), act:* — действия (новое сообщение).
def projects_keyboard():
    """Возвращает inline-клавиатуру со ссылками на проекты сервера."""
    keyboard = InlineKeyboardMarkup()
    for project in PROJECTS:
        keyboard.add(InlineKeyboardButton(
            text='🔗 ' + project.name,
            url=project.url,
        ))
    return keyboard


def _nav_keyboard(list_action='list', menu_action='home'):
    """Собирает навигационные inline-кнопки: список + меню."""
    keyboard = InlineKeyboardMarkup()
    row = []
    if list_action:
        row.append(InlineKeyboardButton(
            f'{EMOJI_LIST} Список', callback_data=f'menu:{list_action}',
        ))
    if menu_action:
        row.append(InlineKeyboardButton(
            f'{EMOJI_MENU} Меню', callback_data=f'menu:{menu_action}',
        ))
    if row:
        keyboard.row(*row)
    return keyboard


def now_answer(arguments):
    """Формирует мгновенный ответ для команды /now."""
    source_type, params = _parse_now(arguments)
    source = build_source(source_type, params)
    return source.current(params)


def help_answer():
    """Формирует справку /help со списком доступных кодов валют."""
    try:
        source = build_source('currency')
        codes = source.available_codes()
    except Exception as error:
        logger.error('Не удалось получить список валют: %s', error)
        codes = []
    return help_text(codes)


def create_subscription(storage, chat_id, arguments, config):
    """Создаёт уведомление и возвращает подтверждение с кнопками."""
    source_type, params = _parse_track(arguments, chat_id, config)
    sub_id = storage.add_subscription(chat_id, source_type, params)
    text = 'Готово! Уведомление №{0} создано.\n{1}'.format(
        sub_id, describe_subscription(source_type, params)
    )
    return text, _nav_keyboard('list')


def list_answer(storage, chat_id, page=1, page_size=5):
    """Возвращает список уведомлений пользователя."""
    subscriptions = storage.list_subscriptions(chat_id)
    if not subscriptions:
        return ('У вас пока нет уведомлений.\nПример: /track USD 90', None)
    lines = ['Ваши уведомления:']
    for sub in subscriptions:
        lines.append('№{0} — {1}'.format(
            sub['id'],
            describe_subscription(sub['source_type'], sub['params']),
        ))
    return '\n'.join(lines), None


def unsubscribe_answer(storage, chat_id, arguments):
    """Отключает уведомление пользователя по номеру."""
    if not arguments:
        raise CommandError('Укажите номер уведомления. Пример: /unsubscribe 3')
    try:
        sub_id = int(arguments[0])
    except ValueError:
        raise CommandError(
            'Номер уведомления — это число. Пример: /unsubscribe 3'
        )
    if storage.deactivate_subscription(chat_id, sub_id):
        return (
            'Уведомление №{0} отключено.'.format(sub_id),
            _nav_keyboard('list'),
        )
    raise CommandError(
        'Уведомление №{0} не найдено. Посмотреть список: /list'.format(sub_id)
    )


def describe_subscription(source_type, params):
    """Описывает уведомление человеческим языком."""
    if source_type == 'currency':
        word = 'дороже' if params['direction'] == 'above' else 'дешевле'
        return 'Уведомлю, когда {0} станет {1} {2}.'.format(
            params['code'], word, params['threshold']
        )
    if source_type == 'weather':
        return 'Уведомлю, когда в городе {0} будет «{1}».'.format(
            params['city'], params['condition']
        )
    return 'Уведомление.'


def _parse_now(arguments):
    """Разбирает аргументы команды /now."""
    if not arguments:
        raise CommandError('Укажите, что показать. Пример: /now USD')
    first = arguments[0].lower()
    if first in WEATHER_WORDS:
        city = ' '.join(arguments[1:]).strip()
        if not city:
            raise CommandError(
                'Укажите город. Пример: /now погода Могилев'
            )
        return 'weather', {'city': city}
    return 'currency', {'code': first.upper()}


def _parse_track(arguments, chat_id, config):
    """Разбирает аргументы команды /track."""
    if not arguments:
        raise CommandError(
            'Укажите, за чем следить. Пример: /track USD 90'
        )
    first = arguments[0].lower()
    if first in WEATHER_WORDS:
        return _parse_weather(arguments)
    return _parse_currency(arguments)


def _parse_weather(arguments):
    """Разбирает уведомление на погодное условие."""
    if len(arguments) < 3:
        raise CommandError(
            'Формат: /track погода Город условие. '
            'Пример: /track погода Могилев дождь'
        )
    condition = arguments[-1].lower()
    if condition not in CONDITIONS:
        raise CommandError(
            'Условие может быть: {0}. '
            'Пример: /track погода Могилев дождь'
            .format(', '.join(CONDITIONS))
        )
    city = ' '.join(arguments[1:-1]).strip()
    if not city:
        raise CommandError(
            'Укажите город. Пример: /track погода Могилев дождь'
        )
    return 'weather', {'city': city, 'condition': condition}


def _parse_currency(arguments):
    """Разбирает уведомление на порог курса валюты."""
    code = arguments[0].upper()
    if len(arguments) < 2:
        raise CommandError(
            'Укажите порог. Пример: /track {0} 90'.format(code)
        )
    threshold = _parse_threshold(arguments[1])
    direction = 'above'
    if len(arguments) >= 3:
        direction = DIRECTIONS.get(arguments[2].lower())
        if direction is None:
            raise CommandError(
                'Направление: «выше» или «ниже». '
                'Пример: /track USD 90 ниже'
            )
    return 'currency', {
        'code': code,
        'threshold': threshold,
        'direction': direction,
    }


def _parse_threshold(raw):
    """Преобразует строку порога в число."""
    try:
        return float(str(raw).replace(',', '.'))
    except ValueError:
        raise CommandError(
            'Порог должен быть числом. Пример: /track USD 90'
        )


def _parse_remind(arguments):
    """Разбирает аргументы /remind: '<YYYY-MM-DD> <HH:MM> <текст>' (UTC)."""
    if len(arguments) < 3:
        raise CommandError(
            'Формат: /remind 2025-12-20 14:30 Позвонить маме (время UTC)'
        )
    try:
        naive = datetime.strptime(
            arguments[0] + ' ' + arguments[1], REMIND_FORMAT
        )
    except ValueError:
        raise CommandError(
            'Дата/время в формате YYYY-MM-DD HH:MM (UTC). '
            'Пример: /remind 2025-12-20 14:30 Позвонить маме'
        )
    text = ' '.join(arguments[2:]).strip()
    if not text:
        raise CommandError('Текст напоминания не может быть пустым.')
    return text, naive.replace(tzinfo=timezone.utc).isoformat()


def create_reminder(storage, chat_id, arguments):
    """Создаёт напоминание и возвращает подтверждение с кнопками."""
    text, remind_at_iso = _parse_remind(arguments)
    rid = storage.add_reminder(chat_id, text, remind_at_iso)
    answer = 'Напоминание №{0} создано (UTC): {1}\n{2}'.format(
        rid, remind_at_iso, text
    )
    return answer, _nav_keyboard('reminders')


def reminders_list_answer(storage, chat_id, page=1, page_size=5):
    """Возвращает список активных напоминаний пользователя."""
    reminders = storage.list_reminders(chat_id, only_pending=True)
    if not reminders:
        return ('У вас нет активных напоминаний.\n'
                'Пример: /remind 2025-12-20 14:30 Позвонить маме', None)
    lines = ['Ваши напоминания (время UTC):']
    for r in reminders:
        lines.append('№{0} — {1}: {2}'.format(
            r['id'], r['remind_at'], r['text']
        ))
    return '\n'.join(lines), None


def cancel_reminder_answer(storage, chat_id, arguments):
    """Отменяет напоминание по номеру."""
    if not arguments:
        raise CommandError(
            'Укажите номер. Пример: /cancel_reminder 3'
        )
    try:
        rid = int(arguments[0])
    except ValueError:
        raise CommandError(
            'Номер — число. Пример: /cancel_reminder 3'
        )
    if storage.cancel_reminder(chat_id, rid):
        return (
            'Напоминание №{0} отменено.'.format(rid),
            _nav_keyboard('reminders'),
        )
    raise CommandError(
        'Напоминание №{0} не найдено. Список: /reminders'.format(rid)
    )

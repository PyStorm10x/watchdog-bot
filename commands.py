"""Команды бота Bot Watchdog: разбор ввода и формирование ответов."""

import logging
import math
from datetime import datetime, timezone

from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup

from exceptions import BotError
from messages import (
    EMOJI_ADD,
    EMOJI_LIST,
    EMOJI_MENU,
    EMOJI_REMOVE,
    help_text,
)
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


def _paginate(items, page, page_size):
    """Возвращает срез страницы, номер страницы и всего страниц."""
    total_pages = max(1, math.ceil(len(items) / page_size))
    try:
        page = int(page)
    except (TypeError, ValueError):
        page = 1
    page = max(1, min(page, total_pages))
    start = (page - 1) * page_size
    return items[start:start + page_size], page, total_pages


def _pagination_buttons(page_action, page, total_pages):
    """Собирает ряд кнопок пагинации: ◀, счётчик, ▶."""
    buttons = []
    if page > 1:
        buttons.append(InlineKeyboardButton(
            '◀', callback_data=f'menu:{page_action}:{page - 1}',
        ))
    buttons.append(InlineKeyboardButton(
        f'{page}/{total_pages}', callback_data=f'menu:{page_action}:{page}',
    ))
    if page < total_pages:
        buttons.append(InlineKeyboardButton(
            '▶', callback_data=f'menu:{page_action}:{page + 1}',
        ))
    return buttons


def _empty_keyboard(example, callback_data):
    """Собирает inline-клавиатуру для empty state с CTA-кнопкой."""
    keyboard = InlineKeyboardMarkup()
    keyboard.row(InlineKeyboardButton(
        f'{EMOJI_ADD} Пример: {example}', callback_data=callback_data,
    ))
    return keyboard


def list_answer(storage, chat_id, page=1, page_size=5):
    """Возвращает список уведомлений с inline-действиями и пагинацией."""
    subscriptions = storage.list_subscriptions(chat_id)
    if not subscriptions:
        return (
            'У вас пока нет уведомлений.\nПопробуйте: /track USD 90',
            _empty_keyboard('/track USD 90', 'menu:demo_track'),
        )
    items, page, total_pages = _paginate(subscriptions, page, page_size)
    first = (page - 1) * page_size + 1
    last = first + len(items) - 1
    lines = ['Ваши уведомления ({0}–{1} из {2}):'.format(
        first, last, len(subscriptions)
    )]
    keyboard = InlineKeyboardMarkup()
    for sub in items:
        lines.append('№{0} — {1}'.format(
            sub['id'],
            describe_subscription(sub['source_type'], sub['params']),
        ))
        keyboard.row(InlineKeyboardButton(
            f'{EMOJI_REMOVE} Отключить №{sub["id"]}',
            callback_data='act:unsub:{0}'.format(sub['id']),
        ))
    if total_pages > 1:
        keyboard.row(*_pagination_buttons('list_page', page, total_pages))
    keyboard.row(InlineKeyboardButton(
        f'{EMOJI_ADD} Новое', callback_data='menu:demo_track',
    ))
    return '\n'.join(lines), keyboard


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
    """Возвращает список напоминаний с inline-действиями и пагинацией."""
    reminders = storage.list_reminders(chat_id, only_pending=True)
    if not reminders:
        return (
            'У вас нет активных напоминаний.\n'
            'Попробуйте: /remind 2026-12-20 14:30 Позвонить маме',
            _empty_keyboard('/remind', 'menu:demo_remind'),
        )
    items, page, total_pages = _paginate(reminders, page, page_size)
    first = (page - 1) * page_size + 1
    last = first + len(items) - 1
    lines = ['Ваши напоминания ({0}–{1} из {2}, время UTC):'.format(
        first, last, len(reminders)
    )]
    keyboard = InlineKeyboardMarkup()
    for r in items:
        lines.append('№{0} — {1}: {2}'.format(
            r['id'], r['remind_at'], r['text']
        ))
        keyboard.row(InlineKeyboardButton(
            f'{EMOJI_REMOVE} Отменить №{r["id"]}',
            callback_data='act:del_rem:{0}'.format(r['id']),
        ))
    if total_pages > 1:
        keyboard.row(*_pagination_buttons(
            'reminders_page', page, total_pages,
        ))
    keyboard.row(InlineKeyboardButton(
        f'{EMOJI_ADD} Новое', callback_data='menu:demo_remind',
    ))
    return '\n'.join(lines), keyboard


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

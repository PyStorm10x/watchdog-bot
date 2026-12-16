"""Дружелюбные тексты бота Bot Watchdog.

Тексты с разметкой используют HTML-теги <b> и <code> и отправляются
с parse_mode='HTML'.
"""

EMOJI_CURRENCY = '💱'
EMOJI_WEATHER = '🌤'
EMOJI_REMINDER = '⏰'
EMOJI_NOTIFY = '🔔'
EMOJI_SERVER = '🖥'
EMOJI_MENU = '🏠'
EMOJI_LIST = '📋'
EMOJI_ADD = '➕'
EMOJI_REMOVE = '❌'
EMOJI_OK = '✅'
EMOJI_ERROR = '⚠️'

DEFAULT_CITY = 'Могилев'

START = (
    'Привет! Я <b>Bot Watchdog</b> — слежу за тем, что важно, '
    'и присылаю уведомления.\n\n'
    '<b>Что я умею прямо сейчас:</b>\n'
    '• 💱 Валюта и крипта — <code>/now USD</code> '
    '(любая валюта: EUR, CNY, BTC…)\n'
    '• 🌤 Погода — <code>/now погода Могилев</code> (любой город)\n'
    '• 🖥 Сервер — ссылки на мои проекты\n'
    '• ⏰ Напоминания — <code>/remind 2025-12-20 14:30 '
    'Позвонить маме</code> (UTC)\n'
    '• 🔔 Уведомления:\n'
    '     <code>/track USD 90</code> — сообщу о курсе\n'
    '     <code>/track погода Могилев дождь</code> — сообщу о погоде\n\n'
    'Погодные условия на выбор: дождь, снег, гроза, ясно, облачно.\n'
    'Список кодов валют — в /help'
)

HELP_INTRO = (
    '🤖 <b>Bot Watchdog</b> на связи!\n\n'
    'Слежу за курсами и погодой и присылаю уведомления в этот чат.'
)

HELP_CURRENCY = (
    '\n\n💱 <b>Валюта и крипта</b>\n'
    '<code>/now USD</code> — курс доллара\n'
    '<code>/now BTC</code> — цена биткоина\n'
    '<code>/track USD 90</code> — уведомлю, когда станет дороже 90 ₽\n'
    '<code>/track USD 90 ниже</code> — уведомлю, когда станет дешевле\n\n'
    'Коды ЦБ РФ: {codes}\n'
    'Крипта: BTC, ETH'
)

HELP_WEATHER = (
    '\n\n🌤 <b>Погода</b>\n'
    '<code>/now погода Могилев</code> — погода в городе\n'
    '<code>/track погода Могилев дождь</code> — уведомлю о дожде\n'
    'Условия: дождь, снег, гроза, ясно, облачно'
)

HELP_MANAGE = (
    '\n\n🔔 <b>Уведомления</b>\n'
    '<code>/list</code> — мои уведомления\n'
    '<code>/unsubscribe 3</code> — отключить уведомление №3'
    '\n\n⏰ <b>Напоминания</b> (время в UTC)\n'
    '<code>/remind 2025-12-20 14:30 Текст</code> — создать\n'
    '<code>/reminders</code> — список\n'
    '<code>/cancel_reminder 3</code> — отменить'
)

HELP_FOOTER = (
    '\n\nПодсказка: порог по умолчанию сравнивается как «выше».'
    '\n\n🖥 Кнопка «Сервер» в меню /start — быстрые ссылки '
    'на сервисы на моём VPS.'
)

DEFAULT_CODES_HINT = 'USD, EUR, CNY, GBP, JPY'

GENERIC_ERROR = (
    'Что-то пошло не так, попробуйте позже. '
    'Если не сработает — введите /help.'
)


def help_text(codes):
    """Собирает расширенную подсказку /help со списком кодов валют."""
    codes_line = ', '.join(codes) if codes else DEFAULT_CODES_HINT
    return (
        HELP_INTRO
        + HELP_CURRENCY.format(codes=codes_line)
        + HELP_WEATHER
        + HELP_MANAGE
        + HELP_FOOTER
    )

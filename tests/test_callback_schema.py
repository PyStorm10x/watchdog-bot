"""Проверка схемы callback_data: namespace, формат и длина."""

import re
from pathlib import Path

import bot
import commands
from storage import Storage

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = re.compile(r'^(menu|act):[a-z_]+(:[0-9a-z_]+)?$')
MAX_BYTES = 64

SAMPLES = {
    '{list_action}': 'list',
    '{menu_action}': 'home',
    '{page_action}': 'list_page',
    '{page}': '1',
    '{page + 1}': '2',
    '{page - 1}': '1',
    '{arg}': '1',
    '{action}': 'unsub',
    '{0}': '1',
    "{sub['id']}": '1',
    '{r["id"]}': '1',
}


def _render(template):
    """Подставляет образцы значений в шаблон callback_data."""
    rendered = template
    for placeholder, value in SAMPLES.items():
        rendered = rendered.replace(placeholder, value)
    return rendered


def _source_templates():
    """Собирает шаблоны callback_data из исходников bot.py и commands.py."""
    templates = []
    pattern = re.compile(r"callback_data\s*=\s*(f?)(['\"])(.+?)\2")
    for name in ('bot.py', 'commands.py'):
        text = (ROOT / name).read_text(encoding='utf-8')
        for match in pattern.finditer(text):
            templates.append((name, match.group(3)))
    return templates


def test_source_callback_templates_match_schema():
    """Все callback_data из исходников соответствуют схеме и лимиту."""
    templates = _source_templates()
    assert templates
    for name, template in templates:
        rendered = _render(template)
        assert SCHEMA.match(rendered), f'{name}: {template!r} -> {rendered!r}'
        assert len(rendered.encode('utf-8')) <= MAX_BYTES, (
            f'{name}: слишком длинный callback_data {rendered!r}'
        )


def _callbacks_from_keyboard(keyboard):
    """Извлекает callback_data из inline-клавиатуры."""
    if keyboard is None:
        return []
    result = []
    for row in keyboard.keyboard:
        for button in row:
            data = getattr(button, 'callback_data', None)
            if data:
                result.append(data)
    return result


def test_generated_callbacks_match_schema(tmp_path):
    """Реально сгенерированные клавиатуры используют корректную схему."""
    storage = Storage(str(tmp_path / 'bot.db'))
    storage.add_subscription(
        1, 'currency',
        {'code': 'USD', 'threshold': 90, 'direction': 'above'},
    )
    storage.add_reminder(1, 'Задача', '2025-12-20T14:30:00+00:00')

    keyboards = [
        bot._menu_keyboard(),
        bot._confirm_keyboard('unsub', '3'),
        bot._confirm_keyboard('del_rem', '3'),
        commands._empty_keyboard('/track USD 90', 'menu:demo_track'),
        commands._empty_keyboard('/remind', 'menu:demo_remind'),
        commands._nav_keyboard('list'),
        commands._nav_keyboard('reminders'),
        commands.list_answer(storage, 1)[1],
        commands.reminders_list_answer(storage, 1)[1],
    ]
    keyboards.append(commands.list_answer(storage, 999)[1])
    keyboards.append(commands.reminders_list_answer(storage, 999)[1])

    all_callbacks = []
    for keyboard in keyboards:
        all_callbacks.extend(_callbacks_from_keyboard(keyboard))
    assert all_callbacks
    for data in all_callbacks:
        assert SCHEMA.match(data), f'некорректный callback_data: {data!r}'
        assert len(data.encode('utf-8')) <= MAX_BYTES
    storage.close()

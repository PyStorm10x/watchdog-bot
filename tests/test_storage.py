"""Тесты SQLite-хранилища Bot Watchdog."""

from storage import Storage


def test_add_and_list(tmp_path):
    """Подписка добавляется и возвращается в списке."""
    storage = Storage(str(tmp_path / 'bot.db'))
    sub_id = storage.add_subscription(
        7, 'currency',
        {'code': 'USD', 'threshold': 90, 'direction': 'above'},
    )
    subs = storage.list_subscriptions(7)
    assert len(subs) == 1
    assert subs[0]['id'] == sub_id
    assert subs[0]['params']['code'] == 'USD'
    storage.close()


def test_persistence_across_reopen(tmp_path):
    """Подписки и last_sent переживают перезапуск процесса."""
    path = str(tmp_path / 'bot.db')
    storage = Storage(path)
    sub_id = storage.add_subscription(
        1, 'weather', {'city': 'Минск', 'condition': 'дождь'}
    )
    storage.mark_sent(1, 'weather:Минск:61:5.0')
    storage.close()

    reopened = Storage(path)
    assert reopened.list_subscriptions(1)[0]['id'] == sub_id
    assert reopened.has_sent(1, 'weather:Минск:61:5.0')
    reopened.close()


def test_deactivate(tmp_path):
    """Отключённая подписка исчезает из списка."""
    storage = Storage(str(tmp_path / 'bot.db'))
    sub_id = storage.add_subscription(
        3, 'currency',
        {'code': 'BTC', 'threshold': 100, 'direction': 'above'},
    )
    assert storage.deactivate_subscription(3, sub_id)
    assert storage.list_subscriptions(3) == []
    assert not storage.deactivate_subscription(3, sub_id)
    storage.close()


def test_last_sent_is_per_user(tmp_path):
    """Дедупликация событий не смешивается между пользователями."""
    storage = Storage(str(tmp_path / 'bot.db'))
    storage.mark_sent(1, 'event')
    assert storage.has_sent(1, 'event')
    assert not storage.has_sent(2, 'event')
    storage.close()

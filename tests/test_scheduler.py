"""Тесты планировщика подписок Bot Watchdog."""

import scheduler as scheduler_module
from scheduler import Scheduler
from sources.base import DataSource, Event
from storage import Storage


class FakeConfig:
    """Заглушка конфигурации для планировщика."""

    poll_interval = 1
    notify_cooldown = 3600


class FakeConditionSource(DataSource):
    """Источник-условие с управляемым результатом evaluate."""

    name = 'fake'
    source_type = 'currency'
    mode = 'condition'

    def __init__(self, result=None, **kwargs):
        """Сохраняет текущий результат условия."""
        self.result = result

    def fetch(self):
        """У источника-условия событий потока нет."""
        return []

    def evaluate(self, params):
        """Возвращает заранее заданный результат условия."""
        return self.result


class FakeStreamSource(DataSource):
    """Источник-поток с управляемым списком событий."""

    name = 'demo'
    source_type = 'stream_demo'
    mode = 'stream'

    def __init__(self, events=None, **kwargs):
        """Сохраняет текущий список событий."""
        self.events = events or []

    def fetch(self):
        """Возвращает текущий список событий."""
        return list(self.events)


def make_scheduler(tmp_path, monkeypatch, source):
    """Собирает планировщик с подменённым источником и ловушкой отправки."""
    storage = Storage(str(tmp_path / 'bot.db'))
    sent = []
    monkeypatch.setattr(
        scheduler_module, 'build_source', lambda st, params: source
    )
    sched = Scheduler(
        storage,
        FakeConfig(),
        sender=lambda chat_id, text: sent.append((chat_id, text)),
    )
    return sched, storage, sent


def test_condition_edge_trigger(tmp_path, monkeypatch):
    """Условие уведомляет один раз за эпизод."""
    source = FakeConditionSource(result='сработало')
    sched, storage, sent = make_scheduler(tmp_path, monkeypatch, source)
    storage.add_subscription(
        5, 'currency', {'code': 'USD', 'threshold': 90, 'direction': 'above'}
    )
    sched.tick()
    assert len(sent) == 1
    sched.tick()
    assert len(sent) == 1
    storage.close()


def test_condition_rearms_after_false(tmp_path, monkeypatch):
    """После возврата условия в ложь подписка срабатывает снова."""
    source = FakeConditionSource(result='сработало')
    sched, storage, sent = make_scheduler(tmp_path, monkeypatch, source)
    now = {'t': 1000.0}
    sched.clock = lambda: now['t']
    storage.add_subscription(
        5, 'currency', {'code': 'USD', 'threshold': 90, 'direction': 'above'}
    )
    sched.tick()
    source.result = None
    now['t'] = 2000
    sched.tick()
    source.result = 'сработало'
    now['t'] = 9000
    sched.tick()
    assert len(sent) == 2
    storage.close()


def test_condition_cooldown_suppresses_flapping(tmp_path, monkeypatch):
    """Кулдаун глушит «мигающий» порог."""
    source = FakeConditionSource(result='сработало')
    sched, storage, sent = make_scheduler(tmp_path, monkeypatch, source)
    now = {'t': 1000.0}
    sched.clock = lambda: now['t']
    storage.add_subscription(
        5, 'currency', {'code': 'USD', 'threshold': 90, 'direction': 'above'}
    )
    sched.tick()
    assert len(sent) == 1

    source.result = None
    now['t'] = 1100
    sched.tick()

    source.result = 'сработало'
    now['t'] = 1200
    sched.tick()
    assert len(sent) == 1

    source.result = None
    now['t'] = 2000
    sched.tick()

    source.result = 'сработало'
    now['t'] = 5000
    sched.tick()
    assert len(sent) == 2
    storage.close()


def test_stream_dedup_by_key(tmp_path, monkeypatch):
    """Поток дедуплицируется по Event.key."""
    event = Event(source='demo', key='ev1:approved', text='Статус 1')
    source = FakeStreamSource(events=[event])
    sched, storage, sent = make_scheduler(tmp_path, monkeypatch, source)
    storage.add_subscription(9, 'stream_demo', {})
    sched.tick()
    assert len(sent) == 1
    sched.tick()
    assert len(sent) == 1

    source.events = [Event(source='demo', key='ev1:rejected', text='2')]
    sched.tick()
    assert len(sent) == 2
    storage.close()

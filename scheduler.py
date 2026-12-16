"""Планировщик опроса источников и рассылки уведомлений.

Работает в главном потоке: бесконечный цикл, опрос подписок, отправка.
Поддерживает два режима источников: stream (дедуп по Event.key) и
condition (edge-trigger с антифлаппинг-кулдауном).
"""

import logging
import threading
import time
from datetime import datetime, timezone

from sources import build_source

logger = logging.getLogger(__name__)


def _iso(timestamp):
    """Переводит epoch-секунды в ISO 8601 UTC."""
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()


class Scheduler:
    """Опрашивает подписки и рассылает уведомления."""

    def __init__(self, storage, config, sender, clock=time.time):
        """Создаёт планировщик с хранилищем, конфигом и отправителем."""
        self.storage = storage
        self.config = config
        self.sender = sender
        self.clock = clock
        self._stop = threading.Event()

    def stop(self):
        """Просит цикл завершиться."""
        self._stop.set()

    def run_forever(self):
        """Бесконечный цикл опроса до запроса остановки."""
        logger.info(
            'Планировщик запущен, интервал опроса: %s секунд.',
            self.config.poll_interval,
        )
        while not self._stop.is_set():
            self.tick()
            self._stop.wait(self.config.poll_interval)
        logger.info('Планировщик остановлен.')

    def tick(self):
        """Один проход по всем активным подпискам."""
        for subscription in self.storage.active_subscriptions():
            try:
                self._process(subscription)
            except Exception as error:
                logger.error(
                    'Сбой обработки подписки %s: %s',
                    subscription.get('id'),
                    error,
                    exc_info=True,
                )

    def _process(self, subscription):
        """Обрабатывает одну подписку в зависимости от режима источника."""
        source = build_source(
            subscription['source_type'], subscription['params']
        )
        if getattr(source, 'mode', 'condition') == 'stream':
            self._process_stream(subscription, source)
        else:
            self._process_condition(subscription, source)

    def _process_stream(self, subscription, source):
        """Отправляет новые события потока по уникальному ключу."""
        chat_id = subscription['chat_id']
        for event in source.fetch():
            if self.storage.has_sent(chat_id, event.key):
                continue
            if not self._send(chat_id, event.text):
                continue
            self.storage.mark_sent(chat_id, event.key)

    def _process_condition(self, subscription, source):
        """Edge-trigger: уведомляет о переходе условия в истину."""
        text = source.evaluate(subscription['params'])
        if text is None:
            if subscription.get('last_state') is not None:
                self.storage.update_subscription_state(
                    subscription['id'],
                    None,
                    subscription.get('last_notified_at'),
                )
            return
        key = 'sub:{0}:triggered'.format(subscription['id'])
        if key == subscription.get('last_state'):
            return
        now = self.clock()
        notified_at = subscription.get('last_notified_at')
        if self._in_cooldown(notified_at, now):
            logger.debug(
                'Уведомление подписки %s пропущено по кулдауну.',
                subscription['id'],
            )
            self.storage.update_subscription_state(
                subscription['id'], key, notified_at
            )
            return
        if not self._send(subscription['chat_id'], text):
            return
        self.storage.update_subscription_state(
            subscription['id'], key, _iso(now)
        )

    def _send(self, chat_id, text):
        """Пытается отправить сообщение и логирует сбой."""
        try:
            self.sender(chat_id, text)
        except Exception as error:
            logger.error('Не удалось отправить уведомление: %s', error)
            return False
        return True

    def _in_cooldown(self, notified_at, now):
        """Проверяет, не истёк ли кулдаун с прошлого уведомления."""
        if not notified_at:
            return False
        try:
            last_ts = datetime.fromisoformat(notified_at).timestamp()
        except (TypeError, ValueError):
            return False
        return (now - last_ts) < self.config.notify_cooldown

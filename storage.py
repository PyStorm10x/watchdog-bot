"""Хранилище состояния Bot Watchdog на SQLite.

Хранит подписки пользователей и состояние дедупликации, чтобы оно
переживало перезапуск процесса. Доступ к соединению защищён
threading.Lock, включён режим WAL для конкурентного чтения.
"""

import json
import logging
import os
import sqlite3
import threading
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

SCHEMA = (
    '''
    CREATE TABLE IF NOT EXISTS subscriptions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        chat_id INTEGER NOT NULL,
        source_type TEXT NOT NULL,
        params TEXT NOT NULL,
        created_at TEXT NOT NULL,
        active INTEGER NOT NULL DEFAULT 1,
        last_state TEXT,
        last_notified_at TEXT
    )
    ''',
    '''
    CREATE TABLE IF NOT EXISTS last_sent (
        chat_id INTEGER NOT NULL,
        event_key TEXT NOT NULL,
        sent_at TEXT NOT NULL,
        PRIMARY KEY (chat_id, event_key)
    )
    ''',
    '''
    CREATE TABLE IF NOT EXISTS reminders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        chat_id INTEGER NOT NULL,
        text TEXT NOT NULL,
        remind_at TEXT NOT NULL,
        sent INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    )
    ''',
)


def utc_iso():
    """Возвращает текущее время в UTC в формате ISO 8601."""
    return datetime.now(timezone.utc).isoformat()


class Storage:
    """Потокобезопасное хранилище подписок и состояния."""

    def __init__(self, db_path):
        """Открывает базу и создаёт схему при необходимости."""
        self.db_path = db_path
        directory = os.path.dirname(db_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        with self._lock:
            self._conn.execute('PRAGMA journal_mode=WAL;')
            for statement in SCHEMA:
                self._conn.execute(statement)
            self._conn.commit()

    def add_subscription(self, chat_id, source_type, params):
        """Добавляет активную подписку и возвращает её номер."""
        with self._lock:
            cursor = self._conn.execute(
                'INSERT INTO subscriptions '
                '(chat_id, source_type, params, created_at) '
                'VALUES (?, ?, ?, ?)',
                (
                    chat_id,
                    source_type,
                    json.dumps(params, ensure_ascii=False),
                    utc_iso(),
                ),
            )
            self._conn.commit()
            return cursor.lastrowid

    def list_subscriptions(self, chat_id):
        """Возвращает активные подписки пользователя."""
        with self._lock:
            rows = self._conn.execute(
                'SELECT * FROM subscriptions '
                'WHERE chat_id = ? AND active = 1 ORDER BY id',
                (chat_id,),
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def active_subscriptions(self):
        """Возвращает все активные подписки всех пользователей."""
        with self._lock:
            rows = self._conn.execute(
                'SELECT * FROM subscriptions WHERE active = 1 ORDER BY id'
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def deactivate_subscription(self, chat_id, sub_id):
        """Отключает подписку. Возвращает True, если что-то изменено."""
        with self._lock:
            cursor = self._conn.execute(
                'UPDATE subscriptions SET active = 0 '
                'WHERE id = ? AND chat_id = ? AND active = 1',
                (sub_id, chat_id),
            )
            self._conn.commit()
            return cursor.rowcount > 0

    def update_subscription_state(self, sub_id, last_state, last_notified_at):
        """Обновляет состояние edge-trigger для подписки."""
        with self._lock:
            self._conn.execute(
                'UPDATE subscriptions SET last_state = ?, '
                'last_notified_at = ? WHERE id = ?',
                (last_state, last_notified_at, sub_id),
            )
            self._conn.commit()

    def has_sent(self, chat_id, event_key):
        """Проверяет, отправлялось ли событие этому пользователю."""
        with self._lock:
            row = self._conn.execute(
                'SELECT 1 FROM last_sent WHERE chat_id = ? AND event_key = ?',
                (chat_id, event_key),
            ).fetchone()
        return row is not None

    def mark_sent(self, chat_id, event_key):
        """Отмечает событие как отправленное пользователю."""
        with self._lock:
            self._conn.execute(
                'INSERT OR REPLACE INTO last_sent '
                '(chat_id, event_key, sent_at) VALUES (?, ?, ?)',
                (chat_id, event_key, utc_iso()),
            )
            self._conn.commit()

    def add_reminder(self, chat_id, text, remind_at_iso):
        """Добавляет напоминание и возвращает его номер."""
        with self._lock:
            cursor = self._conn.execute(
                'INSERT INTO reminders '
                '(chat_id, text, remind_at, created_at) '
                'VALUES (?, ?, ?, ?)',
                (chat_id, text, remind_at_iso, utc_iso()),
            )
            self._conn.commit()
            return cursor.lastrowid

    def list_reminders(self, chat_id, only_pending=True):
        """Возвращает напоминания пользователя."""
        query = 'SELECT * FROM reminders WHERE chat_id = ?'
        if only_pending:
            query += ' AND sent = 0'
        query += ' ORDER BY remind_at'
        with self._lock:
            rows = self._conn.execute(query, (chat_id,)).fetchall()
        return [dict(row) for row in rows]

    def cancel_reminder(self, chat_id, reminder_id):
        """Удаляет неотправленное напоминание. Возвращает True при успехе."""
        with self._lock:
            cursor = self._conn.execute(
                'DELETE FROM reminders '
                'WHERE id = ? AND chat_id = ? AND sent = 0',
                (reminder_id, chat_id),
            )
            self._conn.commit()
            return cursor.rowcount > 0

    def due_reminders(self, now_iso):
        """Возвращает наступившие неотправленные напоминания."""
        with self._lock:
            rows = self._conn.execute(
                'SELECT * FROM reminders '
                'WHERE sent = 0 AND remind_at <= ? ORDER BY remind_at',
                (now_iso,),
            ).fetchall()
        return [dict(row) for row in rows]

    def mark_reminder_sent(self, reminder_id):
        """Отмечает напоминание как отправленное."""
        with self._lock:
            self._conn.execute(
                'UPDATE reminders SET sent = 1 WHERE id = ?',
                (reminder_id,),
            )
            self._conn.commit()

    def close(self):
        """Закрывает соединение с базой."""
        with self._lock:
            self._conn.close()

    @staticmethod
    def _row_to_dict(row):
        """Преобразует строку БД в словарь с разобранными параметрами."""
        result = dict(row)
        result['params'] = json.loads(result['params'])
        return result

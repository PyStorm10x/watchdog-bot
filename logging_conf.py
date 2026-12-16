"""Конфигурация логирования для бота-ассистента."""

import logging
from logging.handlers import RotatingFileHandler

LOG_FILE = 'bot.log'
FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'


def create_logger(name):
    """Возвращает логгер для модуля с именем name."""
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)

    if logger.handlers:
        return logger

    handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=50_000_000,
        backupCount=5,
        encoding='utf-8',
    )
    handler.setFormatter(logging.Formatter(FORMAT))
    logger.addHandler(handler)

    return logger

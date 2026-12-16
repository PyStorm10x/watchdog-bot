# Образ Bot Watchdog: python:3.12-slim, непривилегированный пользователь.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Слой зависимостей (кэшируется отдельно от кода).
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Код приложения.
COPY . .

# Непривилегированный пользователь и каталог состояния SQLite.
RUN useradd --create-home --uid 1000 appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app
USER appuser

# Каталог для SQLite монтируется томом.
VOLUME ["/app/data"]

# Корректное завершение по SIGTERM (docker compose stop).
STOPSIGNAL SIGTERM

CMD ["python", "bot.py"]

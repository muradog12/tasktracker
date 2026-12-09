# syntax=docker/dockerfile:1
#
# Multi-stage Dockerfile для TaskTracker.
#
# Стадии (каждая начинается с FROM ... AS <имя>):
#   base    — общая основа: Python 3.12 slim + переменные окружения
#   builder — ставит зависимости приложения в виртуальное окружение /opt/venv
#   test    — builder + dev-зависимости + тесты; используется в CI (Jenkins)
#   runtime — финальный прод-образ: только Python, /opt/venv и код. Без pip-кэша,
#             без тестов, без dev-зависимостей, запускается НЕ от root.
#
# Сборка:
#   docker build -t tasktracker:local .                 # прод-образ (последняя стадия)
#   docker build --target test -t tasktracker:test .    # образ для тестов

ARG PYTHON_VERSION=3.12

# ---------------------------------------------------------------- base ---
FROM python:${PYTHON_VERSION}-slim AS base

# PYTHONDONTWRITEBYTECODE — не создавать .pyc файлы (в контейнере они не нужны)
# PYTHONUNBUFFERED       — сразу писать логи в stdout, без буфера (иначе
#                          `docker logs` показывает их с задержкой)
# PIP_NO_CACHE_DIR       — не хранить кэш pip внутри образа (меньше размер)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# ------------------------------------------------------------- builder ---
FROM base AS builder

# Ставим зависимости в отдельное виртуальное окружение: потом скопируем
# в runtime только одну папку /opt/venv — просто и предсказуемо.
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:${PATH}"

# Сначала копируем ТОЛЬКО requirements.txt и ставим зависимости, а код —
# позже. Docker кэширует слои: пока requirements.txt не меняется, этот
# (долгий) слой берётся из кэша, и пересборка после правки кода занимает секунды.
COPY requirements.txt .
RUN pip install -r requirements.txt

# ---------------------------------------------------------------- test ---
FROM builder AS test

COPY requirements-dev.txt .
RUN pip install -r requirements-dev.txt

# Здесь копируем всё (кроме того, что исключено в .dockerignore): код и тесты.
COPY . .

# По умолчанию запускаем линтер и тесты. В Jenkinsfile команды заданы явно.
CMD ["sh", "-c", "ruff check . && pytest -v"]

# ------------------------------------------------------------- runtime ---
FROM base AS runtime

# Версию передаёт CI: docker build --build-arg APP_VERSION=42-abc1234 .
# Она попадает в переменную окружения и видна в ответе /health.
ARG APP_VERSION=dev
ENV APP_VERSION=${APP_VERSION} \
    PATH="/opt/venv/bin:${PATH}"

# Отдельный системный пользователь без shell и домашней папки.
# Числовой UID важен для Kubernetes: опция runAsNonRoot умеет проверять
# только числовой UID, а не имя пользователя.
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app

# Берём из стадии builder только готовое окружение с зависимостями.
COPY --from=builder /opt/venv /opt/venv
# Код принадлежит root, а запускается от app: процесс может читать код,
# но не может его изменить (если сервис взломают, подменить код не выйдет).
COPY app ./app
COPY wsgi.py .

USER 10001:10001

# EXPOSE ничего не открывает наружу, это документация: "сервис слушает 8000".
# Пробросить порт на хост — это `-p 8000:8000` в docker run / ports в compose.
EXPOSE 8000

# Docker сам периодически дёргает /health и помечает контейнер
# healthy / unhealthy (видно в `docker ps`). curl в slim-образе нет,
# поэтому проверяем средствами самого Python.
#   --start-period/--start-interval: первые 20 секунд проверяем часто (раз в 2с)
#   и неудачи не считаем — приложению нужно время, чтобы стартовать.
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --start-interval=2s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]

# Exec-форма (JSON-массив): gunicorn становится PID 1 и сам получает сигнал
# SIGTERM от `docker stop` / Kubernetes, корректно завершая запросы.
# --access-logfile - : access-логи в stdout.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "--access-logfile", "-", "wsgi:app"]

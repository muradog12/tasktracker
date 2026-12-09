# TaskTracker

Учебный DevOps-проект: небольшое REST API для списка задач на **Python 3.12 + Flask + PostgreSQL**.
Само приложение намеренно простое — главное в проекте то, что мы будем с ним делать дальше:
Docker → CI/CD (GitHub Actions + Jenkins) → Terraform (AWS) → Kubernetes (kind, потом EKS) → Ansible → Prometheus/Grafana.

## Структура

```
tasktracker/
├── app/
│   ├── __init__.py     # create_app(): собирает приложение (конфиг, БД, роуты, метрики)
│   ├── config.py       # настройки из переменных окружения
│   ├── models.py       # таблица tasks (SQLAlchemy)
│   ├── routes.py       # REST API /api/tasks и /health
│   └── metrics.py      # метрики Prometheus и эндпоинт /metrics
├── tests/              # тесты pytest
├── wsgi.py             # точка входа для gunicorn / flask run
├── requirements.txt    # зависимости приложения
├── requirements-dev.txt# + зависимости для тестов
├── docker-compose.yml  # локальный PostgreSQL
└── .env.example        # пример переменных окружения
```

## Быстрый старт (macOS)

Нужны: Python 3.12 (`brew install python@3.12`) и Docker.

```bash
# 1. Поднять PostgreSQL в Docker
docker compose up -d
docker compose ps            # STATUS должен стать "healthy"

# 2. Создать виртуальное окружение и поставить зависимости
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

# 3. Переменные окружения
cp .env.example .env
set -a; source .env; set +a  # экспортировать все переменные из .env в текущий shell

# 4. Запустить приложение (режим разработки, автоперезапуск при изменении кода)
flask --app wsgi run --debug --port 8000
```

> На macOS порт 5000 часто занят AirPlay Receiver, поэтому используем 8000.
> Если порт 5432 занят локальным Postgres, поменяй в `docker-compose.yml` на `"5433:5432"` и порт в `DATABASE_URL`.

Запуск «как в проде» — через WSGI-сервер gunicorn (именно так приложение будет работать в контейнере):

```bash
gunicorn -b 0.0.0.0:8000 -w 2 wsgi:app
```

## API

| Метод    | URL                 | Что делает                                   |
|----------|---------------------|----------------------------------------------|
| `GET`    | `/health`           | Проверка: жив ли сервис и доступна ли БД     |
| `GET`    | `/metrics`          | Метрики для Prometheus                       |
| `GET`    | `/api/tasks`        | Список задач (`?done=true` / `?done=false`)  |
| `POST`   | `/api/tasks`        | Создать задачу                               |
| `GET`    | `/api/tasks/<id>`   | Получить задачу                              |
| `PATCH`  | `/api/tasks/<id>`   | Изменить задачу (любые поля)                 |
| `DELETE` | `/api/tasks/<id>`   | Удалить задачу                               |

Поля задачи: `title` (строка, обязательно), `description` (строка), `done` (true/false).

### Примеры с curl

```bash
curl -s localhost:8000/health

curl -s -X POST localhost:8000/api/tasks \
  -H 'Content-Type: application/json' \
  -d '{"title": "Написать Dockerfile", "description": "Stage 2"}'

curl -s localhost:8000/api/tasks
curl -s -X PATCH localhost:8000/api/tasks/1 -H 'Content-Type: application/json' -d '{"done": true}'
curl -s -X DELETE localhost:8000/api/tasks/1 -i

curl -s localhost:8000/metrics | grep http_requests_total
```

Если БД остановить (`docker compose stop db`), `/health` вернёт **503** — это и есть сигнал для Kubernetes/балансировщика, что под не готов принимать трафик.

## Тесты

```bash
pytest -v
```

По умолчанию тесты используют SQLite в памяти, Postgres для них не нужен.
Прогнать на настоящем Postgres (так будет в CI):

```bash
TEST_DATABASE_URL=postgresql+psycopg://tasktracker:tasktracker@localhost:5432/tasktracker pytest -v
```

⚠️ Тесты в конце удаляют таблицы (`drop_all`), поэтому для `TEST_DATABASE_URL` лучше использовать отдельную базу, а не ту, где лежат твои задачи.

## Переменные окружения

| Переменная     | По умолчанию                                                         | Описание                    |
|----------------|----------------------------------------------------------------------|-----------------------------|
| `DATABASE_URL` | `postgresql+psycopg://tasktracker:tasktracker@localhost:5432/tasktracker` | Подключение к PostgreSQL |
| `LOG_LEVEL`    | `INFO`                                                               | Уровень логов               |
| `APP_VERSION`  | `dev`                                                                | Версия, видна в `/health`   |

## Известные упрощения (исправим на следующих этапах)

- Таблицы создаются через `db.create_all()` при старте — без миграций (в реальных проектах: Alembic).
- Метрики `prometheus_client` хранятся в памяти процесса: при нескольких воркерах gunicorn каждый отдаёт свои цифры. В Kubernetes это решается так: 1 воркер на под + несколько подов.
- Пароль БД лежит открытым текстом в `docker-compose.yml` — нормально для локальной машины, но в AWS/K8s будем использовать Secrets.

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
├── scripts/
│   └── smoke_test.sh   # проверка готового Docker-образа (app + чистый Postgres)
├── jenkins/            # Jenkins в Docker для локального CI (Stage 2)
│   ├── Dockerfile      # jenkins/jenkins:lts + docker CLI + плагины
│   ├── plugins.txt     # список плагинов
│   └── docker-compose.yml
├── wsgi.py             # точка входа для gunicorn / flask run
├── requirements.txt    # зависимости приложения
├── requirements-dev.txt# + зависимости для тестов и линтер ruff
├── ruff.toml           # настройки линтера
├── Dockerfile          # multi-stage образ приложения (base → builder → test → runtime)
├── .dockerignore       # что не отправлять в docker build
├── Jenkinsfile         # CI-пайплайн
├── docker-compose.yml  # локально: PostgreSQL + приложение
└── .env.example        # пример переменных окружения
```

## Быстрый старт (macOS)

Нужны: Python 3.12 (`brew install python@3.12`) и Docker.

```bash
# 1. Поднять только PostgreSQL в Docker
docker compose up -d db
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

## Docker (Stage 2)

```bash
# Собрать прод-образ и посмотреть размер
docker build -t tasktracker:local .
docker image ls tasktracker

# Поднять всё в контейнерах: Postgres + приложение
docker compose up -d --build
docker compose ps            # app и db должны стать "healthy"
curl -s localhost:8000/health
docker compose logs -f app

# Линтер и тесты внутри контейнера (так же, как в Jenkins)
docker build --target test -t tasktracker:test .
docker run --rm tasktracker:test

# Smoke test готового образа
./scripts/smoke_test.sh tasktracker:local
```

> Порт 8000 может быть занят только одним процессом: если запущен `flask run` из venv, останови его перед `docker compose up`.

## Jenkins (Stage 2)

Jenkins работает локально в Docker и использует Docker Desktop через `/var/run/docker.sock`.

```bash
cd jenkins
docker compose up -d --build
docker compose logs -f jenkins          # ждём строку "Jenkins is fully up and running", Ctrl+C
docker exec jenkins cat /var/jenkins_home/secrets/initialAdminPassword   # пароль для первого входа
```

1. Открыть http://localhost:8080, ввести пароль.
2. «Select plugins to install» → «None» (нужные плагины уже в образе) → создать admin-пользователя.
3. New Item → имя `tasktracker` → **Pipeline** → OK.
4. Pipeline → Definition: **Pipeline script from SCM** → SCM: Git →
   Repository URL: `https://github.com/muradog12/tasktracker.git`, Branch: `*/main`, Script Path: `Jenkinsfile` → Save.
5. **Build Now**. Первый запуск подхватит параметры и триггер `pollSCM` из Jenkinsfile; дальше кнопка называется «Build with Parameters».

Webhook от GitHub до `localhost` не дойдёт, поэтому новые коммиты в `main` Jenkins находит сам опросом раз в ~5 минут.

Push в Docker Hub (опционально): создать в Docker Hub Access Token, в Jenkins добавить credential
*Username with password* с ID `dockerhub`, запустить сборку с `PUSH_IMAGE=true` и `DOCKERHUB_REPO=<user>/tasktracker`.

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
- Jenkins запущен от root и с доступом к `docker.sock` — допустимо только локально; на EC2 настроим правильно.
- Healthcheck Docker обращается к `/health`, поэтому в логах приложения каждые 10 секунд видны такие запросы.

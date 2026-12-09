#!/usr/bin/env bash
# Smoke test: запускает собранный образ вместе с чистым PostgreSQL
# и проверяет, что приложение реально работает (health + создание задачи).
#
# Использование:
#   ./scripts/smoke_test.sh tasktracker:local
#
# Почему не просто pytest? Unit-тесты проверяют код на SQLite. Smoke test
# проверяет именно ОБРАЗ: что зависимости установились, gunicorn стартует,
# пользователь без root может всё запустить, приложение подключается к Postgres.
#
# Всё работает через `docker` (без проброса портов на хост и без монтирования
# папок), поэтому скрипт одинаково работает и на Mac, и внутри Jenkins.

# -e: упасть на первой ошибке; -u: ошибка на неизвестной переменной;
# -o pipefail: ошибка в любой части конвейера (a | b) — это ошибка всего конвейера.
set -euo pipefail

IMAGE="${1:?Укажи образ, например: $0 tasktracker:local}"
# Уникальное имя, чтобы параллельные/повторные запуски не мешали друг другу.
NAME="tt-smoke-${BUILD_NUMBER:-local}-$$"
NET="${NAME}-net"
DB="${NAME}-db"
APP="${NAME}-app"

cleanup() {
  echo "--- cleanup"
  docker rm -f "$APP" "$DB" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
}
# trap: выполнить cleanup при ЛЮБОМ выходе из скрипта — и при успехе, и при ошибке.
trap cleanup EXIT

# Ждём, пока healthcheck контейнера станет healthy (максимум ~60 секунд).
wait_healthy() {
  local container="$1"
  for _ in $(seq 1 30); do
    status="$(docker inspect -f '{{.State.Health.Status}}' "$container")"
    echo "$container: $status"
    if [ "$status" = "healthy" ]; then return 0; fi
    sleep 2
  done
  echo "ERROR: $container не стал healthy. Логи:"
  docker logs "$container" || true
  return 1
}

echo "--- network $NET"
docker network create "$NET" >/dev/null

echo "--- start postgres"
docker run -d --name "$DB" --network "$NET" \
  -e POSTGRES_USER=tasktracker -e POSTGRES_PASSWORD=tasktracker -e POSTGRES_DB=tasktracker \
  --health-cmd "pg_isready -U tasktracker -d tasktracker" \
  --health-interval 2s --health-retries 30 \
  postgres:16-alpine >/dev/null
wait_healthy "$DB"

echo "--- start app ($IMAGE)"
docker run -d --name "$APP" --network "$NET" \
  -e DATABASE_URL="postgresql+psycopg://tasktracker:tasktracker@${DB}:5432/tasktracker" \
  "$IMAGE" >/dev/null
wait_healthy "$APP"

echo "--- functional check: create + list task"
# Запросы выполняем изнутри контейнера приложения (там есть Python),
# поэтому не нужен ни curl, ни проброс портов.
# -i обязателен: без него docker exec не передаст скрипт (heredoc) в stdin python,
# python получит пустой ввод и "успешно" ничего не проверит.
docker exec -i "$APP" python - <<'PY'
import json
import urllib.request

base = "http://127.0.0.1:8000"
req = urllib.request.Request(
    f"{base}/api/tasks",
    data=json.dumps({"title": "smoke test"}).encode(),
    headers={"Content-Type": "application/json"},
    method="POST",
)
created = json.load(urllib.request.urlopen(req, timeout=5))
assert created["title"] == "smoke test", created

tasks = json.load(urllib.request.urlopen(f"{base}/api/tasks", timeout=5))
assert any(t["id"] == created["id"] for t in tasks), tasks

health = json.load(urllib.request.urlopen(f"{base}/health", timeout=5))
print("health:", health)
print("OK: created task", created["id"])
PY

echo "--- SMOKE TEST PASSED"

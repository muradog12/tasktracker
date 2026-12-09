"""HTTP-эндпоинты: REST API для задач и health check."""
from flask import Blueprint, abort, current_app, jsonify, request
from sqlalchemy import text

from .models import Task, db

bp = Blueprint("api", __name__)


# ---------- Служебные эндпоинты ----------

@bp.get("/health")
def health():
    """Health check: жив ли сервис и доступна ли база.

    Позже Kubernetes будет дёргать этот URL (readiness/liveness probe),
    а балансировщик AWS — решать, слать ли сюда трафик.
    """
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify(status="ok", database="ok", version=current_app.config["APP_VERSION"])
    except Exception as exc:  # БД недоступна
        current_app.logger.error("Health check failed: %s", exc)
        return jsonify(status="error", database="unavailable"), 503


# ---------- CRUD для задач ----------

def _get_task_or_404(task_id: int) -> Task:
    task = db.session.get(Task, task_id)
    if task is None:
        abort(404, description=f"Task {task_id} not found")
    return task


def _validate(data, partial=False):
    """Простая ручная валидация входного JSON. Возвращает текст ошибки или None."""
    if not isinstance(data, dict):
        return "Request body must be a JSON object"
    if not partial and "title" not in data:
        return "Field 'title' is required"
    if "title" in data:
        title = data["title"]
        if not isinstance(title, str) or not title.strip():
            return "Field 'title' must be a non-empty string"
        if len(title) > 200:
            return "Field 'title' must be at most 200 characters"
    if "description" in data and not isinstance(data["description"], str):
        return "Field 'description' must be a string"
    if "done" in data and not isinstance(data["done"], bool):
        return "Field 'done' must be true or false"
    return None


@bp.get("/api/tasks")
def list_tasks():
    """Список задач. Можно отфильтровать: /api/tasks?done=true"""
    query = db.select(Task).order_by(Task.id)
    done = request.args.get("done")
    if done is not None:
        query = query.where(Task.done == (done.lower() == "true"))
    tasks = db.session.scalars(query).all()
    return jsonify([t.to_dict() for t in tasks])


@bp.post("/api/tasks")
def create_task():
    data = request.get_json(silent=True)
    error = _validate(data)
    if error:
        abort(400, description=error)
    task = Task(
        title=data["title"].strip(),
        description=data.get("description", ""),
        done=data.get("done", False),
    )
    db.session.add(task)
    db.session.commit()
    current_app.logger.info("Created task id=%s", task.id)
    return jsonify(task.to_dict()), 201


@bp.get("/api/tasks/<int:task_id>")
def get_task(task_id):
    return jsonify(_get_task_or_404(task_id).to_dict())


@bp.patch("/api/tasks/<int:task_id>")
def update_task(task_id):
    task = _get_task_or_404(task_id)
    data = request.get_json(silent=True)
    error = _validate(data, partial=True)
    if error:
        abort(400, description=error)
    if "title" in data:
        task.title = data["title"].strip()
    if "description" in data:
        task.description = data["description"]
    if "done" in data:
        task.done = data["done"]
    db.session.commit()
    return jsonify(task.to_dict())


@bp.delete("/api/tasks/<int:task_id>")
def delete_task(task_id):
    task = _get_task_or_404(task_id)
    db.session.delete(task)
    db.session.commit()
    current_app.logger.info("Deleted task id=%s", task_id)
    return "", 204

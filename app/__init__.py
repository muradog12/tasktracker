"""Точка сборки приложения (паттерн "application factory").

create_app() создаёт и настраивает Flask-приложение. Так удобно:
  - в тестах создаём приложение с тестовой БД;
  - в проде gunicorn вызывает create_app() с настройками из окружения.
"""
import logging

from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

from .config import Config
from .metrics import init_metrics
from .models import db
from .routes import bp


def create_app(config_overrides: dict | None = None) -> Flask:
    app = Flask(__name__)
    # Отдавать кириллицу в JSON как есть, а не как \u041a...
    app.json.ensure_ascii = False
    app.config.from_object(Config)
    if config_overrides:
        app.config.update(config_overrides)

    # Логи в stdout: в Docker/K8s логи собираются именно оттуда.
    logging.basicConfig(
        level=app.config["LOG_LEVEL"],
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    db.init_app(app)
    app.register_blueprint(bp)
    init_metrics(app)

    # Все ошибки (404, 400, ...) отдаём в виде JSON, а не HTML-страницы.
    @app.errorhandler(HTTPException)
    def handle_http_error(err):
        return jsonify(error=err.name, message=err.description), err.code

    # Создаём таблицы, если их ещё нет. Для учебного проекта этого хватит;
    # в реальных проектах используют миграции (Alembic / Flask-Migrate).
    with app.app_context():
        try:
            db.create_all()
        except Exception as exc:
            # Не падаем, если БД ещё не поднялась: /health покажет проблему.
            app.logger.error("Could not create tables: %s", exc)

    return app

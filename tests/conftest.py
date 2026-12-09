"""Общие фикстуры pytest.

По умолчанию тесты используют SQLite в памяти: не нужен запущенный Postgres,
тесты быстрые и изолированные. Чтобы прогнать тесты на настоящем Postgres,
задай переменную TEST_DATABASE_URL (так будем делать позже в CI).
"""
import os

import pytest

from app import create_app
from app.models import db


@pytest.fixture
def app():
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": os.getenv("TEST_DATABASE_URL", "sqlite://"),
        }
    )
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    """HTTP-клиент, который шлёт запросы в приложение без реального сервера."""
    return app.test_client()

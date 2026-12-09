"""Конфигурация приложения.

Все настройки берутся из переменных окружения (принцип 12-factor app).
Так один и тот же код работает локально, в Docker, в Kubernetes и в AWS:
меняются только переменные, а не код.
"""
import os


class Config:
    # Строка подключения к БД в формате SQLAlchemy.
    # postgresql+psycopg:// означает: PostgreSQL через драйвер psycopg (v3).
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://tasktracker:tasktracker@localhost:5432/tasktracker",
    )
    # Отключаем лишнее отслеживание изменений объектов (экономит память).
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Проверять соединение перед использованием: если Postgres перезапустился,
    # приложение не упадёт на "мёртвом" соединении из пула.
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # Уровень логирования: DEBUG, INFO, WARNING, ERROR.
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    # Версия приложения. Позже CI будет подставлять сюда git commit / тег.
    APP_VERSION = os.getenv("APP_VERSION", "dev")

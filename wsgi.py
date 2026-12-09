"""Точка входа для WSGI-сервера (gunicorn).

Запуск в "боевом" режиме:  gunicorn -b 0.0.0.0:8000 wsgi:app
Запуск для разработки:     flask --app wsgi run --debug
"""
from app import create_app

app = create_app()

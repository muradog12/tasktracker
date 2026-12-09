"""Модели базы данных (таблицы) через SQLAlchemy ORM."""
from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy

# Один общий объект БД на всё приложение. Подключается к Flask в create_app().
db = SQLAlchemy()


def utcnow():
    return datetime.now(timezone.utc)


class Task(db.Model):
    """Задача. Хранится в таблице "tasks"."""

    __tablename__ = "tasks"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False, default="")
    done = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    def to_dict(self):
        """Превращаем объект в словарь, чтобы отдать его как JSON."""
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "done": self.done,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

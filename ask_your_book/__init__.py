# Імпортуємо Celery app щоб Django завжди його завантажував при старті
from .celery import app as celery_app

__all__ = ('celery_app',)
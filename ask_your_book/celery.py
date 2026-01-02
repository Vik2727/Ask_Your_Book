import os
from celery import Celery

# Set Django settings module for Celery
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'ask_your_book.settings')

app = Celery('ask_your_book')

# Use string for configuration from Django settings
# namespace='CELERY' means all Celery settings must have `CELERY_` prefix
app.config_from_object('django.conf:settings', namespace='CELERY')

# Automatically discover tasks in all registered Django apps
app.autodiscover_tasks()
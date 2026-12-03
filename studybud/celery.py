"""Celery application for StudyBud.

The worker is started with::

    celery -A studybud worker -l info

All AI provider calls live in ``base.tasks`` so HTTP requests only enqueue work
and return immediately.
"""

import os

from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'studybud.settings')

app = Celery('studybud')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()


@app.task(bind=True, ignore_result=True)
def debug_task(self):
    print(f'Request: {self.request!r}')

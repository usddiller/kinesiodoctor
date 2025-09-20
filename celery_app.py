# celery_app.py
import os
from celery import Celery

# Устанавливаем переменную окружения для настроек Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'settings.settings')

app = Celery('kinesiodoctor')

# Используем строку конфигурации Django
app.config_from_object('django.conf:settings', namespace='CELERY')

# Автоматически находим задачи в приложениях Django
app.autodiscover_tasks()

# Настройки для периодических задач
app.conf.beat_schedule = {
    'daily-cleanup': {
        'task': 'schedule.tasks.daily_cleanup',
        'schedule': 86400.0,  # Каждые 24 часа
    },
    'archive-inactive-appointments': {
        'task': 'schedule.tasks.archive_inactive_appointments',
        'schedule': 3600.0,  # Каждый час
    },
    'cleanup-old-stubs': {
        'task': 'schedule.tasks.cleanup_old_appointment_stubs',
        'schedule': 86400.0,  # Каждые 24 часа
    },
}

app.conf.timezone = 'UTC'

# settings/__init__.py
import os
import sys
from pathlib import Path

# Добавляем корневую директорию проекта в Python path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from celery_app import app as celery_app

__all__ = ('celery_app',)

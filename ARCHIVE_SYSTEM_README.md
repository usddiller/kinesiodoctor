# Система архивирования заявок

## Обзор

Система автоматически разделяет заявки на активные и неактивные:

- **Активные заявки** (PENDING, CONFIRMED) - отображаются в основной таблице
- **Неактивные заявки** (DONE, CANCELLED_BY_PATIENT, CANCELLED_BY_DOCTOR, DECLINED) - автоматически архивируются в stub записи

## Архитектура

### Модели

1. **Appointment** - основная модель заявок
   - Добавлены поля `visible_to_doctor` и `visible_to_patient`
   - Методы `is_active` и `is_inactive` для проверки статуса

2. **AppointmentStub** - архивная модель
   - Содержит только необходимые данные для отображения
   - Связана с оригинальной заявкой через `original_appointment_id`
   - Флаги видимости для врача и пациента

### API Endpoints

#### Врач
- `GET /api/schedule/doctor/appointments/?date=YYYY-MM-DD` - возвращает активные и архивные заявки
- `PATCH /api/schedule/doctor/appointments/?id=UUID` - обновление статуса (автоматическое архивирование)
- `DELETE /api/schedule/doctor/appointments/?stub_id=UUID` - скрытие архивной заявки

#### Пациент
- `GET /api/schedule/patient/appointments/` - возвращает активные и архивные заявки
- `DELETE /api/schedule/patient/appointments/?stub_id=UUID` - скрытие архивной заявки

### Celery Tasks

1. **archive_inactive_appointments** - архивирует неактивные заявки (каждый час)
2. **cleanup_old_appointment_stubs** - удаляет старые stub записи (каждые 24 часа)
3. **daily_cleanup** - общая очистка (каждые 24 часа)

## Установка и запуск

### 1. Установка зависимостей
```bash
pip install -r requirements.txt
```

### 2. Настройка Redis (для Celery)
```bash
# macOS
brew install redis
brew services start redis

# Ubuntu/Debian
sudo apt-get install redis-server
sudo systemctl start redis
```

### 3. Применение миграций
```bash
python manage.py migrate
```

### 4. Запуск сервера
```bash
python manage.py runserver
```

### 5. Запуск Celery Worker
```bash
celery -A kinesiodoctor worker --loglevel=info
```

### 6. Запуск Celery Beat (планировщик)
```bash
celery -A kinesiodoctor beat --loglevel=info
```

## Конфигурация

### Переменные окружения (.env)
```env
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/0
```

### Настройки Celery (settings.py)
- Автоматическое обнаружение задач
- Периодические задачи настроены
- Часовой пояс синхронизирован с Django

## Использование

### Врач
1. Заходит в "Заявки на приём"
2. Видит активные заявки с кнопками действий
3. Видит историю заявок с кнопкой "Удалить из истории"
4. При завершении заявки она автоматически архивируется

### Пациент
1. Заходит в "Мои записи"
2. Видит активные записи
3. Видит историю записей с кнопкой "Удалить из истории"

## Автоматическая очистка

- **Архивирование**: неактивные заявки архивируются каждый час
- **Очистка**: stub записи, скрытые от всех пользователей и старше 30 дней, удаляются автоматически
- **Логирование**: все операции логируются в Celery

## Безопасность

- Только авторизованные пользователи могут видеть свои заявки
- Врачи видят только свои заявки
- Пациенты видят только свои заявки
- Флаги видимости позволяют скрывать записи индивидуально

## Мониторинг

Для мониторинга Celery задач можно использовать:
```bash
# Просмотр активных задач
celery -A kinesiodoctor inspect active

# Просмотр запланированных задач
celery -A kinesiodoctor inspect scheduled

# Просмотр статистики
celery -A kinesiodoctor inspect stats
```

# schedule/tasks.py
from celery import shared_task
from django.utils import timezone
from .models import Appointment, AppointmentStub
from .archive_utils import should_archive_appointment, archive_appointment, cleanup_old_stubs


@shared_task
def archive_inactive_appointments():
    """
    Celery-таска для архивирования неактивных заявок
    """
    inactive_appointments = Appointment.objects.filter(
        status__in=[
            Appointment.Status.DONE,
            Appointment.Status.CANCELLED_BY_PATIENT,
            Appointment.Status.CANCELLED_BY_DOCTOR,
            Appointment.Status.DECLINED
        ]
    )

    archived_count = 0
    for appointment in inactive_appointments:
        if should_archive_appointment(appointment):
            try:
                archive_appointment(appointment)
                archived_count += 1
            except Exception as e:
                print(f"Ошибка при архивировании заявки {appointment.id}: {e}")

    return f"Архивировано {archived_count} заявок"


@shared_task
def cleanup_old_appointment_stubs(days_old=30):
    """
    Celery-таска для очистки старых stub записей
    """
    deleted_count = cleanup_old_stubs(days_old)
    return f"Удалено {deleted_count} старых stub записей"


@shared_task
def daily_cleanup():
    """
    Ежедневная очистка: архивирование и удаление старых записей
    """
    # Архивируем неактивные заявки
    archive_result = archive_inactive_appointments.delay()

    # Удаляем старые stub записи (старше 30 дней)
    cleanup_result = cleanup_old_appointment_stubs.delay(30)

    return {
        "archive_result": archive_result.get(),
        "cleanup_result": cleanup_result.get()
    }

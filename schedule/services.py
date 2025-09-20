# schedule/services.py
from django.db import transaction
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings
from datetime import timedelta
from .models import Appointment, TimeOff


def _notify_delay_email(appt: Appointment):
    """Уведомление пациенту о задержке и новом ожидаемом времени."""
    # ожидаемое локальное время старта для пациента
    eta = timezone.localtime(appt.start + timedelta(minutes=appt.expected_delay_min))
    starts_at = eta.strftime("%Y-%m-%d %H:%M")

    subject = "Обновление времени приёма (задержка)"
    body = (
        f"Здравствуйте, {appt.patient_name}!\n\n"
        f"Врач задерживается. Ожидаемое время начала вашего приёма: {starts_at}.\n"
        f"Если новое время неудобно — ответьте на письмо, и мы предложим альтернативные слоты.\n\n"
        f"Спасибо за понимание!"
    )
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [appt.patient_email], fail_silently=True)
    except Exception:
        pass


@transaction.atomic
def start_appointment(appt: Appointment):
    if appt.status not in [Appointment.Status.CONFIRMED, Appointment.Status.DELAYED]:
        raise ValueError("Можно начать только подтверждённый/задержанный приём")
    appt.status = Appointment.Status.RUNNING
    appt.actual_start = timezone.now()
    appt.save(update_fields=["status", "actual_start"])


@transaction.atomic
def extend_current(appt: Appointment, minutes: int):
    """
    Продлить текущий приём и увеличить задержку у следующих записей сегодняшнего дня.
    Всем затронутым пациентам уходят письма с обновлённым ETA.
    """
    if appt.status != Appointment.Status.RUNNING:
        raise ValueError("Продлевать можно только текущий приём")

    # фиксируем «ожидаемое окончание» текущего приёма (опционально для UI)
    appt.actual_end = (appt.actual_end or timezone.now()) + timedelta(minutes=minutes)
    appt.save(update_fields=["actual_end"])

    # наращиваем задержку у следующих записей сегодняшнего дня
    qs = Appointment.objects.filter(
        doctor=appt.doctor,
        start__date=appt.start.date(),
        status__in=[
            Appointment.Status.PENDING,
            Appointment.Status.CONFIRMED,
            Appointment.Status.DELAYED
        ],
        start__gt=appt.start
    ).order_by("start")

    affected = []
    for nxt in qs:
        nxt.expected_delay_min += minutes
        nxt.status = Appointment.Status.DELAYED
        nxt.save(update_fields=["expected_delay_min", "status"])
        affected.append(nxt)

    # уведомления пациентам о задержке
    for nxt in affected:
        _notify_delay_email(nxt)


@transaction.atomic
def mark_no_show(appt: Appointment):
    appt.status = Appointment.Status.NO_SHOW
    appt.actual_end = timezone.now()
    appt.save(update_fields=["status", "actual_end"])


@transaction.atomic
def emergency_close_until_end_of_day(doctor):
    """Экстренно закрыть до конца текущего дня (оставлено на будущее, если понадобится вернуть кнопку)."""
    now = timezone.localtime()
    end = now.replace(hour=23, minute=59, second=59, microsecond=0)
    TimeOff.objects.create(doctor=doctor, start_datetime=now, end_datetime=end, reason="Emergency")
    qs = Appointment.objects.filter(
        doctor=doctor,
        start__gte=now,
        start__lte=end,
        status__in=[
            Appointment.Status.PENDING,
            Appointment.Status.CONFIRMED,
            Appointment.Status.DELAYED
        ]
    )
    qs.update(status=Appointment.Status.NEEDS_RESCHEDULE)
    return qs.count()

# schedule/smart_delay.py
from datetime import timedelta
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings
from django.db import transaction
from .models import Appointment

BASE_DURATION = timedelta(hours=2)  # стандартная длительность приёма


def _fmt_local(dt):
    return timezone.localtime(dt).strftime("%Y-%m-%d %H:%M")


def _notify_shift_email(next_appt):
    new_time = _fmt_local(next_appt.start)
    subject = "Перенос времени приёма"
    body = (
        f"Здравствуйте, {next_appt.patient_name}!\n\n"
        f"Ваш приём перенесён на {new_time}.\n"
        f"Если время неудобно — ответьте на письмо, мы подберём альтернативу.\n\n"
        f"Спасибо за понимание!"
    )
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [next_appt.patient_email], fail_silently=True)
    except Exception:
        pass


@transaction.atomic
def extend_and_shift_next(appt: Appointment, added_minutes: int) -> dict:
    """
    Умная задержка:
      1) Увеличиваем длительность текущего приёма (накапливаем).
      2) Сдвигаем ТОЛЬКО ближайший следующий приём, если новый конец текущего перекрывает его старт.
      3) Обновляем expected_delay_min у обоих.
      4) Отправляем e-mail пациенту следующего приёма.
    """
    added_minutes = int(added_minutes)

    # 1) накапливаем продление у текущего
    appt.extra_duration_min = (appt.extra_duration_min or 0) + added_minutes
    appt.expected_delay_min = (appt.expected_delay_min or 0) + added_minutes
    appt.save(update_fields=["extra_duration_min", "expected_delay_min"])

    # 2) новый конец текущего
    new_current_end = appt.start + BASE_DURATION + timedelta(minutes=appt.extra_duration_min)

    # 3) ближайшая следующая запись в тот же день
    next_appt = (
        Appointment.objects
        .filter(doctor=appt.doctor, start__date=appt.start.date(), start__gt=appt.start)
        .order_by("start")
        .first()
    )

    shifted = False
    old_start_iso = None
    new_start_iso = None

    if next_appt and new_current_end > next_appt.start:
        old_start = next_appt.start
        # переносим start следующей записи РОВНО на new_current_end
        next_appt.start = new_current_end
        # фиксируем для UI — насколько перенесли следующего
        delta_min = int((next_appt.start - old_start).total_seconds() // 60)
        next_appt.expected_delay_min = (next_appt.expected_delay_min or 0) + max(delta_min, 0)
        next_appt.save(update_fields=["start", "expected_delay_min"])

        shifted = True
        old_start_iso = timezone.localtime(old_start).isoformat()
        new_start_iso = timezone.localtime(next_appt.start).isoformat()

        # 4) уведомляем пациента следующего приёма
        _notify_shift_email(next_appt)

    return {
        "current_id": str(appt.id),
        "current_expected_delay_min": appt.expected_delay_min,
        "current_extra_duration_min": appt.extra_duration_min,
        "next_shifted": shifted,
        "next_id": str(next_appt.id) if (next_appt and shifted) else None,
        "next_old_start_iso": old_start_iso,
        "next_new_start_iso": new_start_iso,
    }

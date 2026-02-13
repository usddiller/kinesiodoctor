# schedule/smart_delay.py
from datetime import timedelta

from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings
from django.db import transaction

from .models import Appointment

# стандартная длительность приёма (без задержки)
BASE_DURATION = timedelta(hours=2)


def _fmt_local(dt):
    return timezone.localtime(dt).strftime("%Y-%m-%d %H:%M")


def _notify_shift_email(appt: Appointment):
    """
    Уведомление пациента о переносе его приёма.
    """
    new_time = _fmt_local(appt.start)
    subject = "Перенос времени приёма"
    body = (
        f"Здравствуйте, {appt.patient_name}!\n\n"
        f"Ваш приём перенесён на {new_time}.\n"
        f"Если время неудобно — ответьте на письмо, мы подберём альтернативу.\n\n"
        f"Спасибо за понимание!"
    )
    try:
        send_mail(
            subject,
            body,
            settings.DEFAULT_FROM_EMAIL,
            [appt.patient_email],
            fail_silently=True,
        )
    except Exception:
        # не роняем транзакцию из-за проблем с почтой
        pass


@transaction.atomic
def extend_and_shift_next(appt: Appointment, added_minutes: int) -> dict:
    """
    Умная задержка с каскадным переносом, НО без нарастающего «раздувания»:

      - продлеваем ТОЛЬКО текущий приём (его конец = start + BASE_DURATION + delay)
      - все последующие приёмы считаем фиксированной длительности BASE_DURATION
      - если следующий начинается раньше конца предыдущего — двигаем его вперёд до конца
      - expected_delay_min у всех последующих = общее смещение их старта относительно исходного

    В результате:
      • первый сдвинули на +90 → все последующие тоже окажутся сдвинуты на +90,
        а не на +180, +270 и т.д.
    """
    added_minutes = int(added_minutes)

    # 1) увеличиваем задержку текущего приёма
    current_delay = appt.expected_delay_min or 0
    current_delay += added_minutes
    appt.expected_delay_min = current_delay
    appt.save(update_fields=["expected_delay_min"])

    # 2) фактический конец текущего приёма:
    #    только для него учитываем задержку как расширение длительности
    current_end = appt.start + BASE_DURATION + timedelta(minutes=current_delay)

    # 3) все последующие активные приёмы этого врача в тот же день
    later_appts = (
        Appointment.objects
        .filter(
            doctor=appt.doctor,
            start__date=appt.start.date(),
            start__gt=appt.start,
            status__in={"PENDING", "CONFIRMED"},
        )
        .order_by("start")
    )

    shifted_any = False
    first_shifted = None
    first_old_start = None
    first_new_start = None

    for nxt in later_appts:
        # для всех этих приёмов длительность — всегда BASE_DURATION,
        # delay влияет только на "на сколько они опоздали от исходного времени"
        if nxt.start < current_end:
            # нужно сдвинуть приём вперёд к current_end
            old_start = nxt.start
            delta = current_end - old_start
            minutes_delta = int(delta.total_seconds() // 60)

            # новый старт — ровно в конце предыдущего
            nxt.start = nxt.start + delta
            # накапливаем задержку: на сколько этот приём сместился от своего исходного
            nxt.expected_delay_min = (nxt.expected_delay_min or 0) + max(minutes_delta, 0)
            nxt.save(update_fields=["start", "expected_delay_min"])

            if not shifted_any:
                shifted_any = True
                first_shifted = nxt
                first_old_start = old_start
                first_new_start = nxt.start

            # уведомляем пациента
            _notify_shift_email(nxt)

        # новый "конец цепочки" — старт этого приёма + базовая длительность
        current_end = nxt.start + BASE_DURATION

    return {
        "current_id": str(appt.id),
        "current_expected_delay_min": appt.expected_delay_min,
        "next_shifted": shifted_any,
        "next_id": str(first_shifted.id) if shifted_any and first_shifted else None,
        "next_old_start_iso": timezone.localtime(first_old_start).isoformat() if first_old_start else None,
        "next_new_start_iso": timezone.localtime(first_new_start).isoformat() if first_new_start else None,
    }

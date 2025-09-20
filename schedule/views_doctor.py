# schedule/views_doctor.py
from datetime import date as date_cls, timedelta
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import permissions

from .models import SpecialDay, Appointment
from .serializers import (
    SpecialDaySerializer,
    DoctorDayPayloadSerializer,
    DoctorAppointmentListItemSerializer,
    DoctorAppointmentUpdateSerializer,
    DoctorAppointmentStubSerializer,
)
from .archive_utils import (
    get_active_appointments_for_doctor,
    get_inactive_appointments_for_doctor,
    hide_appointment_from_doctor,
    should_archive_appointment,
    archive_appointment,
)

User = get_user_model()


class IsDoctor(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and getattr(request.user, "role", "") == "DOCTOR"
        )


class DoctorDayView(APIView):
    permission_classes = [IsDoctor]

    def get(self, request, *args, **kwargs):
        qs_date = request.query_params.get("date")
        if not qs_date:
            return Response({"detail": "date обязательный параметр YYYY-MM-DD"}, status=400)
        try:
            y, m, d = map(int, qs_date.split("-"))
            the_date = date_cls(y, m, d)
        except Exception:
            return Response({"detail": "Некорректный формат даты"}, status=400)

        from .models import WorkingHours
        sd = SpecialDay.objects.filter(doctor=request.user, date=the_date).first()
        if sd:
            return Response(SpecialDaySerializer(sd).data)

        wh = WorkingHours.objects.filter(doctor=request.user, weekday=the_date.weekday()).first()
        if wh:
            return Response({
                "date": str(the_date),
                "start_time": wh.start_time,
                "end_time": wh.end_time,
                "is_closed": False
            })
        return Response({
            "date": str(the_date),
            "start_time": None,
            "end_time": None,
            "is_closed": True
        })

    def put(self, request, *args, **kwargs):
        ser = DoctorDayPayloadSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        is_closed = data.get("is_closed", False)
        if data.get("start_time") and data.get("end_time"):
            is_closed = False

        sd, _ = SpecialDay.objects.update_or_create(
            doctor=request.user,
            date=data["date"],
            defaults={
                "start_time": data.get("start_time"),
                "end_time": data.get("end_time"),
                "is_closed": is_closed,
            },
        )
        return Response(SpecialDaySerializer(sd).data, status=200)


class DoctorAppointmentsView(APIView):
    """
    GET:
      - без параметров -> вернуть ВСЕ активные и архивные заявки врача
      - с ?date=YYYY-MM-DD -> фильтр по дате (опционально)

    PATCH ?id=UUID body={"action": "..."}:
      - confirm / cancel / complete / start / extend_15|30|45 / no_show

    DELETE ?stub_id=UUID:
      - скрыть архивную заявку у врача
    """
    permission_classes = [IsDoctor]

    def get(self, request, *args, **kwargs):
        qs_date = request.query_params.get("date")
        the_date = None
        if qs_date:
            try:
                y, m, d = map(int, qs_date.split("-"))
                the_date = date_cls(y, m, d)
            except Exception:
                return Response({"detail": "Некорректная дата"}, status=400)

        active_qs = get_active_appointments_for_doctor(request.user, the_date)
        inactive_qs = get_inactive_appointments_for_doctor(request.user, the_date)

        return Response({
            "active_appointments": DoctorAppointmentListItemSerializer(active_qs, many=True).data,
            "inactive_appointments": DoctorAppointmentStubSerializer(inactive_qs, many=True).data
        })

    @transaction.atomic
    def patch(self, request, *args, **kwargs):
        appt_id = request.query_params.get("id")
        if not appt_id:
            return Response({"detail": "нужен id заявки (?id=...)"}, status=400)

        try:
            appt = Appointment.objects.select_for_update().get(id=appt_id, doctor=request.user)
        except Appointment.DoesNotExist:
            return Response({"detail": "Заявка не найдена"}, status=404)

        ser = DoctorAppointmentUpdateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        action = ser.validated_data["action"]

        # --- стандартные действия ---
        if action == "confirm":
            appt.status = "CONFIRMED"
            appt.save(update_fields=["status"])
            self._notify(appt, doctor_confirmed=True)
            return Response({"detail": "Заявка подтверждена"})

        if action == "cancel":
            appt.status = "CANCELLED_BY_DOCTOR"
            appt.save(update_fields=["status"])
            self._notify(appt, doctor_canceled=True)
            if should_archive_appointment(appt):
                archive_appointment(appt)
            return Response({"detail": "Заявка отменена"})

        if action == "complete":
            appt.status = "DONE"
            appt.save(update_fields=["status"])
            self._notify(appt, doctor_done=True)
            if should_archive_appointment(appt):
                archive_appointment(appt)
            return Response({"detail": "Заявка завершена и архивирована"})

        # --- логика приёма/задержки ---
        if action == "start":
            # статус не меняем (RUNNING не требуется) — фронт использует как «флажок», что приём начат
            return Response({"detail": "Приём запущен"})

        if action in {"extend_15", "extend_30", "extend_45"}:
            add_min = int(action.split("_")[1])
            prev_delay = appt.expected_delay_min
            appt.expected_delay_min = prev_delay + add_min
            appt.save(update_fields=["expected_delay_min"])

            # сдвигаем только ближайшую следующую запись, если она попадает в коридор задержки
            bumped = self._bump_next_if_needed(appt, add_min)

            msg = f"Продлили на +{add_min} мин."
            if bumped:
                msg += " Следующая запись сдвинута и пациенту отправлено уведомление."
            return Response({"detail": msg})

        if action == "no_show":
            # нет отдельного статуса — отметим как DECLINED и сразу в архив
            appt.status = "DECLINED"
            appt.save(update_fields=["status"])
            if should_archive_appointment(appt):
                archive_appointment(appt)
            return Response({"detail": "Отмечено как неявка"})

        return Response({"detail": "Неизвестное действие"}, status=400)

    def delete(self, request, *args, **kwargs):
        stub_id = request.query_params.get("stub_id")
        if not stub_id:
            return Response({"detail": "нужен stub_id заявки (?stub_id=...)"}, status=400)

        if hide_appointment_from_doctor(stub_id):
            return Response({"detail": "Заявка скрыта из истории"})
        else:
            return Response({"detail": "Заявка не найдена"}, status=404)

    # ---------- helpers ----------

    def _notify(self, appt, doctor_confirmed=False, doctor_canceled=False, doctor_done=False):
        starts_at = timezone.localtime(appt.start).strftime("%Y-%m-%d %H:%M")
        subj_p, body_p = None, None
        subj_d, body_d = None, None

        if doctor_confirmed:
            subj_p = "Ваша запись подтверждена"
            body_p = f"Запись на {starts_at} подтверждена врачом."
            subj_d = "Подтверждение записи отправлено"
            body_d = f"Вы подтвердили запись {appt.patient_name} на {starts_at}."

        if doctor_canceled:
            subj_p = "Ваша запись отменена"
            body_p = f"Запись на {starts_at} отменена врачом."
            subj_d = "Запись отменена"
            body_d = f"Вы отменили запись {appt.patient_name} на {starts_at}."

        if doctor_done:
            subj_p = "Ваша запись выполнена"
            body_p = f"Приём на {starts_at} отмечен как выполненный. Спасибо!"
            subj_d = "Приём отмечен выполненным"
            body_d = f"Вы отметили запись {appt.patient_name} на {starts_at} как выполненную."

        try:
            if subj_p:
                send_mail(subj_p, body_p, settings.DEFAULT_FROM_EMAIL, [appt.patient_email], fail_silently=True)
            if subj_d:
                send_mail(subj_d, body_d, settings.DEFAULT_FROM_EMAIL, [appt.doctor.email], fail_silently=True)
        except Exception:
            pass

    def _bump_next_if_needed(self, appt, add_min: int) -> bool:
        """
        Сдвигаем только ближайшую следующую запись, если её старт попадает в «окно задержки»
        текущего приёма. Окно = [appt.start, appt.start + expected_delay_min].
        """
        doctor = appt.doctor
        day = timezone.localtime(appt.start).date()

        # ближайшая после текущей
        next_appt = (
            Appointment.objects
            .filter(doctor=doctor, start__date=day, start__gt=appt.start, status__in={"PENDING", "CONFIRMED"})
            .order_by("start")
            .first()
        )
        if not next_appt:
            return False

        delay_window_end = appt.start + timedelta(minutes=appt.expected_delay_min)
        if next_appt.start <= delay_window_end:
            new_start = next_appt.start + timedelta(minutes=add_min)
            next_appt.start = new_start
            next_appt.save(update_fields=["start"])

            # письмо пациенту
            try:
                local_new = timezone.localtime(new_start).strftime("%Y-%m-%d %H:%M")
                send_mail(
                    "Перенос времени приёма",
                    f"Ваш приём перенесён на {local_new} из-за небольшой задержки предыдущего пациента.",
                    settings.DEFAULT_FROM_EMAIL,
                    [next_appt.patient_email],
                    fail_silently=True,
                )
            except Exception:
                pass
            return True

        return False

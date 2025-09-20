# schedule/views_patient.py
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import permissions, status

from .models import Appointment
from .serializers import PatientAppointmentSerializer, PatientAppointmentStubSerializer
from .archive_utils import (
    get_active_appointments_for_patient,
    get_inactive_appointments_for_patient,
    hide_appointment_from_patient,
    should_archive_appointment,
    archive_appointment,
)

User = get_user_model()


class IsPatient(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and getattr(request.user, "role", "") == "PATIENT"
        )


class PatientAppointmentsView(APIView):
    permission_classes = [IsPatient]

    def get(self, request, *args, **kwargs):
        """Получить все записи пациента"""
        active_appts = get_active_appointments_for_patient(request.user)
        active_data = PatientAppointmentSerializer(active_appts, many=True).data

        inactive_appts = get_inactive_appointments_for_patient(request.user)
        inactive_data = PatientAppointmentStubSerializer(inactive_appts, many=True).data

        return Response(
            {
                "active_appointments": active_data,
                "inactive_appointments": inactive_data,
            }
        )

    def patch(self, request, *args, **kwargs):
        """Отмена записи пациентом"""
        appt_id = request.query_params.get("id")
        if not appt_id:
            return Response({"detail": "нужен id заявки (?id=...)"}, status=400)

        try:
            appt = Appointment.objects.get(id=appt_id, patient=request.user)
        except Appointment.DoesNotExist:
            return Response({"detail": "Заявка не найдена"}, status=404)

        if appt.status == "PENDING":
            # тихая отмена
            appt.status = "CANCELLED_BY_PATIENT"
            appt.save(update_fields=["status"])
            if should_archive_appointment(appt):
                archive_appointment(appt)
            return Response({"detail": "Заявка отменена"})

        if appt.status == "CONFIRMED":
            # отмена + уведомление врачу
            appt.status = "CANCELLED_BY_PATIENT"
            appt.save(update_fields=["status"])
            if should_archive_appointment(appt):
                archive_appointment(appt)

            starts_at = appt.start.strftime("%Y-%m-%d %H:%M")
            subject_doc = "Запись отменена пациентом"
            body_doc = (
                f"Пациент {appt.patient_name} отменил запись на {starts_at}.\n"
                f"Контакты: {appt.patient_phone}, {appt.patient_email}"
            )
            try:
                send_mail(
                    subject_doc,
                    body_doc,
                    settings.DEFAULT_FROM_EMAIL,
                    [appt.doctor.email],
                    fail_silently=True,
                )
            except Exception:
                pass

            return Response({"detail": "Заявка отменена и врач уведомлён"})

        return Response(
            {"detail": f"Нельзя отменить запись в статусе {appt.status}"},
            status=400,
        )

    def delete(self, request, *args, **kwargs):
        """Скрыть архивную заявку от пациента"""
        stub_id = request.query_params.get("stub_id")
        if not stub_id:
            return Response(
                {"detail": "нужен stub_id заявки (?stub_id=...)"}, status=400
            )

        if hide_appointment_from_patient(stub_id):
            return Response({"detail": "Заявка скрыта из истории"})
        else:
            return Response({"detail": "Заявка не найдена"}, status=404)

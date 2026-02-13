# schedule/views_public.py
from uuid import UUID
from datetime import datetime
from django.utils import timezone
from django.core.mail import send_mail, EmailMessage
from django.conf import settings

from django.contrib.auth import get_user_model
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import permissions, status

from .serializers import (
    AvailabilityQuerySerializer,
    AppointmentCreateSerializer,
)
from .utils import generate_day_slots
# вверху файла:
from datetime import datetime, timedelta
# ...
from .utils import generate_day_slots, generate_available_dates
from urllib.parse import unquote
User = get_user_model()


class PublicAvailabilityView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request, *args, **kwargs):
        doctor_id = request.query_params.get("doctor")
        if not doctor_id:
            return Response({"detail": "Не указан doctor"}, status=400)

        try:
            doctor_uuid = UUID(doctor_id)
        except ValueError:
            return Response({"detail": "Некорректный UUID доктора"}, status=400)

        try:
            doctor = User.objects.get(id=doctor_uuid, role="DOCTOR", is_active=True)
        except User.DoesNotExist:
            return Response({"detail": "Врач не найден"}, status=404)

        q = AvailabilityQuerySerializer(data=request.query_params)
        q.is_valid(raise_exception=True)
        date = q.validated_data["date"]

        slots = generate_day_slots(doctor, date)
        return Response({"slots": slots})


class PublicAppointmentCreateView(APIView):
    """
    Принимает как JSON, так и multipart/form-data.
    Если есть files в поле 'attachments' — шлём врачу письмо с вложениями
    и дописываем к описанию '[Файлы приложены]'.
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request, *args, **kwargs):
        # DRF сам объединит query/POST/FILES => request.data (для multipart)
        ser = AppointmentCreateSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        appt = ser.save()

        # если есть вложения — отправим врачу EmailMessage с файлами
        files = request.FILES.getlist("attachments")
        had_files = bool(files)

        if had_files:
            # пометим в описании
            try:
                appt.description = (appt.description or "") + (" " if appt.description else "") + "[Файлы приложены]"
                appt.save(update_fields=["description"])
            except Exception:
                pass

            try:
                doctor_email = appt.doctor.email
                starts_at = timezone.localtime(appt.start).strftime("%Y-%m-%d %H:%M")
                subject = "Новая заявка с вложениями"
                body = (
                    f"Новая заявка от {appt.patient_name} ({appt.patient_email}, {appt.patient_phone}).\n"
                    f"Время: {starts_at}\n"
                    f"Описание: {appt.description or '-'}\n"
                    f"Количество вложений: {len(files)}\n"
                )
                msg = EmailMessage(subject, body, settings.DEFAULT_FROM_EMAIL, [doctor_email])
                for f in files:
                    # f.name, f.content_type, f.size — доступны
                    msg.attach(f.name, f.read(), getattr(f, "content_type", "application/octet-stream"))
                msg.send(fail_silently=True)
            except Exception:
                # не роняем запрос
                pass

        # стандартные письма пациенту и врачу (без вложений)
        try:
            doctor_email = appt.doctor.email
            patient_email = appt.patient_email
            starts_at = timezone.localtime(appt.start).strftime("%Y-%m-%d %H:%M")

            subject_patient = "Заявка на приём отправлена"
            body_patient = (
                f"Здравствуйте!\n\n"
                f"Вы записались на приём к доктору {doctor_email} на {starts_at}.\n"
                f"Описание: {appt.description or '-'}\n\n"
                f"{'Вы приложили файлы к заявке.' if had_files else ''}\n"
                f"Если это были не вы, просто игнорируйте письмо."
            )

            subject_doctor = "Новая заявка на приём"
            body_doctor = (
                f"Новая заявка от {appt.patient_name} ({appt.patient_email}, {appt.patient_phone}).\n"
                f"Время: {starts_at}\n"
                f"Описание: {appt.description or '-'}\n"
                f"{'Вложенные файлы отправлены отдельным письмом с вложениями.' if had_files else ''}\n"
            )

            send_mail(subject_patient, body_patient, settings.DEFAULT_FROM_EMAIL, [patient_email], fail_silently=True)
            send_mail(subject_doctor, body_doctor, settings.DEFAULT_FROM_EMAIL, [doctor_email], fail_silently=True)
        except Exception:
            pass

        out = {
            "id": appt.id,
            "doctor_id": str(appt.doctor.id),
            "start": appt.start.isoformat(),
            "status": appt.status,
            "patient_name": appt.patient_name,
            "patient_email": appt.patient_email,
            "patient_phone": appt.patient_phone,
            "description": appt.description
        }
        return Response(out, status=status.HTTP_201_CREATED)
class PublicAvailabilityDatesView(APIView):
    """
    Доступные даты с количеством слотов за диапазон.
    GET-параметры:
      - doctor: UUID (обязательно)
      - start: YYYY-MM-DD (необязательно, по умолчанию сегодня)
      - end:   YYYY-MM-DD (необязательно, по умолчанию +21 день)
    Ограничение: не более 62 дней за раз.
    """
    permission_classes = [permissions.AllowAny]

    def get(self, request, *args, **kwargs):
        doctor_id = request.query_params.get("doctor")
        if not doctor_id:
            return Response({"detail": "Не указан doctor"}, status=400)

        try:
            doctor_uuid = UUID(doctor_id)
        except ValueError:
            return Response({"detail": "Некорректный UUID доктора"}, status=400)

        try:
            doctor = User.objects.get(id=doctor_uuid, role="DOCTOR", is_active=True)
        except User.DoesNotExist:
            return Response({"detail": "Врач не найден"}, status=404)

        # даты
        tz_today = timezone.localdate()
        start_str = request.query_params.get("start")
        end_str   = request.query_params.get("end")

        def _parse(dstr, default):
            if not dstr:
                return default
            try:
                return datetime.strptime(dstr, "%Y-%m-%d").date()
            except ValueError:
                return None

        start_date = _parse(start_str, tz_today)
        end_date   = _parse(end_str, tz_today + timedelta(days=21))

        if not start_date or not end_date:
            return Response({"detail": "Неверный формат дат. Ожидается YYYY-MM-DD."}, status=400)

        # нормализация и лимит
        if end_date < start_date:
            start_date, end_date = end_date, start_date
        if (end_date - start_date).days > 62:
            end_date = start_date + timedelta(days=62)

        days = generate_available_dates(doctor, start_date, end_date)
        return Response({"days": days})


class PublicAvailabilityView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request, *args, **kwargs):
        doctor_raw = request.query_params.get("doctor")
        if not doctor_raw:
            return Response({"detail": "Не указан doctor"}, status=400)

        # нормализуем то, что пришло в query (?doctor=%3CID%3E или ' <id> ')
        doctor_id = unquote(doctor_raw).strip().strip("<>").strip()

        # ищем по pk, это универсально и для UUIDField, и для IntegerField
        try:
            doctor = User.objects.get(pk=doctor_id, role="DOCTOR", is_active=True)
        except User.DoesNotExist:
            return Response({"detail": "Врач не найден"}, status=404)

        q = AvailabilityQuerySerializer(data=request.query_params)
        q.is_valid(raise_exception=True)
        date = q.validated_data["date"]

        slots = generate_day_slots(doctor, date)
        return Response({"slots": slots})
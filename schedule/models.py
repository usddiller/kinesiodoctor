# schedule/models.py
from django.db import models
from django.conf import settings
from django.utils import timezone
from datetime import time, timedelta
import uuid

User = settings.AUTH_USER_MODEL


class WorkingHours(models.Model):
    """Недельный шаблон: в какие часы врач обычно работает в конкретный день недели"""
    class Weekday(models.IntegerChoices):
        MON = 0, "Mon"
        TUE = 1, "Tue"
        WED = 2, "Wed"
        THU = 3, "Thu"
        FRI = 4, "Fri"
        SAT = 5, "Sat"
        SUN = 6, "Sun"

    doctor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="working_hours")
    weekday = models.IntegerField(choices=Weekday.choices)
    start_time = models.TimeField()
    end_time = models.TimeField()
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ("doctor", "weekday", "start_time", "end_time")
        ordering = ("doctor", "weekday", "start_time")

    def __str__(self):
        return f"{self.doctor} {self.get_weekday_display()} {self.start_time}-{self.end_time}"


class SpecialDay(models.Model):
    """
    Индивидуальная настройка рабочего дня врача
    """
    doctor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="special_days")
    date = models.DateField()
    is_closed = models.BooleanField(default=False)
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("doctor", "date")
        ordering = ["date"]

    def __str__(self):
        return f"{self.doctor} {self.date} " + ("CLOSED" if self.is_closed else f"{self.start_time}-{self.end_time}")


class TimeOff(models.Model):
    """Отгулы/блокировки времени поверх расписания"""
    doctor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="time_off")
    start_datetime = models.DateTimeField(db_index=True)
    end_datetime = models.DateTimeField(db_index=True)
    reason = models.CharField(max_length=255, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["doctor", "start_datetime"]),
            models.Index(fields=["doctor", "end_datetime"]),
        ]
        ordering = ("doctor", "start_datetime")

    def __str__(self):
        return f"{self.doctor} OFF {self.start_datetime}..{self.end_datetime}"


class Appointment(models.Model):
    """Заявка/запись на приём"""
    class Status(models.TextChoices):
        PENDING = "PENDING", "В ожидании"
        CONFIRMED = "CONFIRMED", "Подтверждено"
        CANCELLED_BY_PATIENT = "CANCELLED_BY_PATIENT", "Отменено пациентом"
        CANCELLED_BY_DOCTOR = "CANCELLED_BY_DOCTOR", "Отменено врачом"
        DECLINED = "DECLINED", "Отклонено"
        DONE = "DONE", "Выполнено"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    doctor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="appointments_as_doctor")
    patient = models.ForeignKey(User, on_delete=models.CASCADE, related_name="appointments_as_patient", null=True, blank=True)

    start = models.DateTimeField(db_index=True)
    end = models.DateTimeField(db_index=True, null=True, blank=True)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.PENDING)

    patient_name = models.CharField(max_length=100)
    patient_phone = models.CharField(max_length=32)
    patient_email = models.EmailField()

    description = models.TextField(blank=True)
    reschedule_of = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL)
    cancellation_reason = models.TextField(blank=True)

    # 👇 Новое: были ли приложены файлы при создании (храним флаг, сами файлы не складываем в БД)
    has_attachments = models.BooleanField(default=False)

    # Флаги видимости для архивирования
    visible_to_doctor = models.BooleanField(default=True)
    visible_to_patient = models.BooleanField(default=True)

    # Доп.поля (если используешь)
    expected_delay_min = models.IntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["doctor", "start"]),
            models.Index(fields=["patient", "start"]),
        ]
        ordering = ("start",)

    def __str__(self):
        return f"{self.start} {self.doctor} -> {self.patient_name} [{self.status}]"

    @property
    def is_active(self):
        return self.status in [self.Status.PENDING, self.Status.CONFIRMED]

    @property
    def is_inactive(self):
        return self.status in [self.Status.DONE, self.Status.CANCELLED_BY_PATIENT,
                               self.Status.CANCELLED_BY_DOCTOR, self.Status.DECLINED]


class AppointmentStub(models.Model):
    """Архивная запись о завершенной/отмененной заявке"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    original_appointment_id = models.UUIDField(unique=True)

    doctor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="appointment_stubs_as_doctor")
    patient = models.ForeignKey(User, on_delete=models.CASCADE, related_name="appointment_stubs_as_patient", null=True, blank=True)

    start = models.DateTimeField(db_index=True)
    status = models.CharField(max_length=24, choices=Appointment.Status.choices)

    patient_name = models.CharField(max_length=100)
    patient_phone = models.CharField(max_length=32)
    patient_email = models.EmailField()
    description = models.TextField(blank=True)

    # 👇 Новый флаг переносим и в архив
    has_attachments = models.BooleanField(default=False)

    visible_to_doctor = models.BooleanField(default=True)
    visible_to_patient = models.BooleanField(default=True)

    archived_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["doctor", "start"]),
            models.Index(fields=["patient", "start"]),
            models.Index(fields=["archived_at"]),
        ]
        ordering = ("-start",)

    def __str__(self):
        return f"[STUB] {self.start} {self.doctor} -> {self.patient_name} [{self.status}]"


class SlotHold(models.Model):
    """Удержание слота на время оформления записи (предотвращает гонки)"""
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        USED = "USED", "Used"
        EXPIRED = "EXPIRED", "Expired"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    doctor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="slot_holds")
    start_datetime = models.DateTimeField(db_index=True)
    end_datetime = models.DateTimeField(db_index=True)
    patient_email = models.EmailField()
    expires_at = models.DateTimeField(db_index=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["doctor", "start_datetime"]),
            models.Index(fields=["expires_at"]),
        ]
        ordering = ("-created_at",)

    def is_active(self) -> bool:
        return self.status == self.Status.ACTIVE and self.expires_at >= timezone.now()

    def __str__(self):
        return f"{self.doctor} HOLD {self.start_datetime} ({self.status})"


class DoctorProfile(models.Model):
    doctor = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    bio = models.TextField(blank=True)
    specialization = models.CharField(max_length=255, blank=True)
    clinic_address = models.CharField(max_length=255, blank=True)
    phone = models.CharField(max_length=32, blank=True)
    photo = models.ImageField(upload_to="doctors/photos/", blank=True, null=True)

    slot_duration_minutes = models.PositiveSmallIntegerField(default=30)
    cancel_window_hours = models.PositiveSmallIntegerField(default=12)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Profile of {self.doctor}"

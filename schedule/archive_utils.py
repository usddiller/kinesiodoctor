# schedule/archive_utils.py
from django.utils import timezone
from .models import Appointment, AppointmentStub

# Активные статусы — без жёсткой привязки к несуществующим enum
ACTIVE_STATUSES = {"PENDING", "CONFIRMED"}  # если появится RUNNING — добавим динамически
INACTIVE_STATUSES = {"DONE", "CANCELLED_BY_PATIENT", "CANCELLED_BY_DOCTOR", "DECLINED"}

def _add_if_exists(name_set):
    # безопасно расширяем множества при наличии статуса в модели
    for name in list(name_set):
        pass
    try:
        choices = dict(Appointment.Status.choices)  # type: ignore[attr-defined]
    except Exception:
        choices = {}
    if "RUNNING" in choices:
        ACTIVE_STATUSES.add("RUNNING")
    if "NO_SHOW" in choices:
        INACTIVE_STATUSES.add("NO_SHOW")


_add_if_exists(ACTIVE_STATUSES)


def should_archive_appointment(appt: Appointment) -> bool:
    return (appt.status in INACTIVE_STATUSES)


def archive_appointment(appt: Appointment) -> AppointmentStub:
    stub, _ = AppointmentStub.objects.get_or_create(
        original_appointment_id=appt.id,
        defaults=dict(
            doctor=appt.doctor,
            patient=appt.patient,
            patient_name=appt.patient_name,
            patient_phone=appt.patient_phone,
            patient_email=appt.patient_email,
            description=appt.description,
            start=appt.start,
            status=appt.status,
            visible_to_doctor=True,
            visible_to_patient=True,
            archived_at=timezone.now(),
        ),
    )
    # можно обновлять статус/описание при повторном вызове
    if stub.status != appt.status:
        stub.status = appt.status
        stub.save(update_fields=["status"])
    return stub


def get_active_appointments_for_doctor(doctor, the_date=None):
    qs = Appointment.objects.filter(doctor=doctor, status__in=ACTIVE_STATUSES)
    if the_date:
        qs = qs.filter(start__date=the_date)
    return qs.order_by("start")


def get_inactive_appointments_for_doctor(doctor, the_date=None):
    qs = AppointmentStub.objects.filter(doctor=doctor, visible_to_doctor=True)
    if the_date:
        qs = qs.filter(start__date=the_date)
    return qs.order_by("-archived_at")


def hide_appointment_from_doctor(stub_id):
    try:
        stub = AppointmentStub.objects.get(id=stub_id)
    except AppointmentStub.DoesNotExist:
        return False
    stub.visible_to_doctor = False
    stub.save(update_fields=["visible_to_doctor"])
    return True


def get_active_appointments_for_patient(user):
    return Appointment.objects.filter(patient=user, status__in=ACTIVE_STATUSES).order_by("start")


def get_inactive_appointments_for_patient(user):
    return AppointmentStub.objects.filter(patient=user, visible_to_patient=True).order_by("-archived_at")


def hide_appointment_from_patient(stub_id):
    try:
        stub = AppointmentStub.objects.get(id=stub_id)
    except AppointmentStub.DoesNotExist:
        return False
    stub.visible_to_patient = False
    stub.save(update_fields=["visible_to_patient"])
    return True

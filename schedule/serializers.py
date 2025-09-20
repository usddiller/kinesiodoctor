# schedule/serializers.py
from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.utils import timezone
from .models import Appointment, AppointmentStub, SpecialDay
from .utils import generate_day_slots
from datetime import datetime

User = get_user_model()


class AvailabilityQuerySerializer(serializers.Serializer):
    date = serializers.DateField(required=True)


class AvailabilityResponseSerializer(serializers.Serializer):
    slots = serializers.ListField(child=serializers.DateTimeField())


class AppointmentCreateSerializer(serializers.Serializer):
    doctor_id = serializers.UUIDField()
    date = serializers.DateField()
    time = serializers.TimeField()
    name = serializers.CharField(max_length=255)
    phone = serializers.CharField(max_length=32)
    email = serializers.EmailField()
    description = serializers.CharField(allow_blank=True, required=False)

    def validate(self, attrs):
        from users.models import User
        try:
            doctor = User.objects.get(id=attrs["doctor_id"], role="DOCTOR", is_active=True)
        except User.DoesNotExist:
            raise serializers.ValidationError({"doctor_id": "Врач не найден."})

        dt = datetime.combine(attrs["date"], attrs["time"])
        start_dt = timezone.make_aware(dt) if timezone.is_naive(dt) else dt

        available = set(generate_day_slots(doctor, attrs["date"]))
        if start_dt.isoformat() not in available:
            raise serializers.ValidationError({"time": "Слот недоступен."})

        attrs["doctor"] = doctor
        attrs["start_dt"] = start_dt
        return attrs

    def create(self, validated):
        doctor = validated["doctor"]
        start_dt = validated["start_dt"]
        appointment = Appointment.objects.create(
            doctor=doctor,
            patient=self.context.get("request").user
                if self.context.get("request")
                and self.context["request"].user
                and self.context["request"].user.is_authenticated
                else None,
            patient_name=validated["name"],
            patient_phone=validated["phone"],
            patient_email=validated["email"],
            description=validated.get("description", ""),
            start=start_dt,
            status="PENDING",
        )
        return appointment


class AppointmentPublicSerializer(serializers.ModelSerializer):
    doctor_id = serializers.CharField(source="doctor.id")

    class Meta:
        model = Appointment
        fields = ["id", "doctor_id", "start", "status", "patient_name", "patient_email", "patient_phone", "description"]


class SpecialDaySerializer(serializers.ModelSerializer):
    class Meta:
        model = SpecialDay
        fields = ["date", "start_time", "end_time", "is_closed"]


class DoctorDayPayloadSerializer(serializers.Serializer):
    date = serializers.DateField()
    start_time = serializers.TimeField(required=False, allow_null=True)
    end_time = serializers.TimeField(required=False, allow_null=True)
    is_closed = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        is_closed = attrs.get("is_closed", False)
        st = attrs.get("start_time")
        en = attrs.get("end_time")
        if not is_closed:
            if not st or not en:
                raise serializers.ValidationError("Нужно указать start_time и end_time, либо is_closed=True")
            if st >= en:
                raise serializers.ValidationError("start_time должен быть раньше end_time")
        return attrs


class DoctorAppointmentListItemSerializer(serializers.ModelSerializer):
    patient_name = serializers.CharField()
    patient_email = serializers.EmailField()
    patient_phone = serializers.CharField()
    start_iso = serializers.SerializerMethodField()
    status_code = serializers.CharField(source="status")
    status_display = serializers.SerializerMethodField()
    expected_delay_min = serializers.IntegerField()

    class Meta:
        model = Appointment
        fields = [
            "id", "start_iso",
            "status_code", "status_display", "expected_delay_min",
            "patient_name", "patient_email", "patient_phone", "description"
        ]

    def get_start_iso(self, obj):
        return timezone.localtime(obj.start).isoformat()

    def get_status_display(self, obj):
        return obj.get_status_display() if hasattr(obj, "get_status_display") else obj.status


class DoctorAppointmentUpdateSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=[
        "confirm", "cancel", "complete",
        "start", "extend_15", "extend_30", "extend_45",
        "no_show",
    ])


class PatientAppointmentSerializer(serializers.ModelSerializer):
    start_iso = serializers.SerializerMethodField()
    doctor_email = serializers.CharField(source="doctor.email")

    class Meta:
        model = Appointment
        fields = ["id", "start_iso", "status", "doctor_email", "patient_name", "patient_phone", "patient_email", "description"]

    def get_start_iso(self, obj):
        return timezone.localtime(obj.start).isoformat()


class DoctorAppointmentStubSerializer(serializers.ModelSerializer):
    patient_name = serializers.CharField()
    patient_email = serializers.EmailField()
    patient_phone = serializers.CharField()
    start_iso = serializers.SerializerMethodField()
    status_code = serializers.CharField(source="status")
    status_display = serializers.SerializerMethodField()

    class Meta:
        model = AppointmentStub
        fields = [
            "id", "start_iso",
            "status_code", "status_display",
            "patient_name", "patient_email", "patient_phone",
            "description", "archived_at"
        ]

    def get_start_iso(self, obj):
        return timezone.localtime(obj.start).isoformat()

    def get_status_display(self, obj):
        return obj.get_status_display() if hasattr(obj, "get_status_display") else obj.status


class PatientAppointmentStubSerializer(serializers.ModelSerializer):
    start_iso = serializers.SerializerMethodField()
    doctor_email = serializers.CharField(source="doctor.email")
    status = serializers.CharField()

    class Meta:
        model = AppointmentStub
        fields = ["id", "start_iso", "status", "doctor_email", "patient_name", "patient_phone", "patient_email", "description", "archived_at"]

    def get_start_iso(self, obj):
        return timezone.localtime(obj.start).isoformat()

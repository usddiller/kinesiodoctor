from django.contrib import admin
from .models import WorkingHours, SpecialDay, TimeOff, Appointment, SlotHold, DoctorProfile


@admin.register(SpecialDay)
class SpecialDayAdmin(admin.ModelAdmin):
    list_display = ("doctor", "date", "is_closed", "start_time", "end_time")
    list_filter = ("doctor", "is_closed", "date")
    search_fields = ("doctor__email",)
    ordering = ("-date",)


@admin.register(WorkingHours)
class WorkingHoursAdmin(admin.ModelAdmin):
    list_display = ("doctor", "weekday", "start_time", "end_time", "is_active")
    list_filter = ("doctor", "weekday", "is_active")
    search_fields = ("doctor__email",)
    ordering = ("doctor", "weekday")


@admin.register(TimeOff)
class TimeOffAdmin(admin.ModelAdmin):
    list_display = ("doctor", "start_datetime", "end_datetime", "reason")
    list_filter = ("doctor",)
    search_fields = ("doctor__email", "reason")
    ordering = ("-start_datetime",)


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    def display_start(self, obj):
        return obj.start
    display_start.short_description = "Начало"

    list_display = ("doctor", "patient_email", "display_start", "status")
    list_filter = ("doctor", "status")
    search_fields = ("doctor__email", "patient_email")
    ordering = ("-start",)


@admin.register(SlotHold)
class SlotHoldAdmin(admin.ModelAdmin):
    list_display = ("doctor", "patient_email", "start_datetime", "end_datetime", "expires_at", "status")
    list_filter = ("doctor", "status")
    search_fields = ("doctor__email", "patient_email")
    ordering = ("-expires_at",)


@admin.register(DoctorProfile)
class DoctorProfileAdmin(admin.ModelAdmin):
    list_display = ("doctor", "phone")
    search_fields = ("doctor__email", "phone")

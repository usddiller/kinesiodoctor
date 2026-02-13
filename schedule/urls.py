# schedule/urls.py
from django.urls import path
from .views_public import PublicAvailabilityView, PublicAppointmentCreateView
from .views_doctor import DoctorDayView, DoctorAppointmentsView
from .views_patient import PatientAppointmentsView
from .views_public import PublicAvailabilityView, PublicAppointmentCreateView, PublicAvailabilityDatesView
urlpatterns = [
    # публичные эндпоинты
    path("public/availability/", PublicAvailabilityView.as_view()),
    path("public/appointments/", PublicAppointmentCreateView.as_view()),

    # кабинет врача
    path("doctor/day/", DoctorDayView.as_view()),
    path("doctor/appointments/", DoctorAppointmentsView.as_view()),

    # кабинет пациента
    path("patient/appointments/", PatientAppointmentsView.as_view()),
    path("public/availability/dates/", PublicAvailabilityDatesView.as_view()),
]

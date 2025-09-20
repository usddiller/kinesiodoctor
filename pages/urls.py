# pages/urls.py
from django.urls import path
from .views import (
    home, results_page,
    register_page, verify_email_page, login_page, logout_page,
    forgot_password_page, reset_password_page, change_password_page,
    book_page,
    doctor_dashboard, doctor_appointments_page,
    patient_profile,
    home_edit_page,
)

urlpatterns = [
    path("", home, name="home"),
    path("results/", results_page, name="results"),
    path("home/edit/", home_edit_page, name="home-edit"),

    # auth pages
    path("auth/register/", register_page, name="register"),
    path("auth/verify/", verify_email_page, name="verify-email"),
    path("auth/login/", login_page, name="login"),
    path("auth/logout/", logout_page, name="logout"),
    path("auth/forgot/", forgot_password_page, name="forgot-password"),
    path("auth/reset/", reset_password_page, name="reset-password"),
    path("auth/change-password/", change_password_page, name="change-password"),

    # public booking page
    path("book/", book_page, name="book"),

    # doctor pages
    path("doctor/", doctor_dashboard, name="doctor-dashboard"),
    path("doctor/appointments/", doctor_appointments_page, name="doctor-appointments"),

    # patient pages
    path("patient/", patient_profile, name="patient-profile"),
]

# users/urls.py
from django.urls import path
from .views import (
    RegisterView,
    ResendVerificationCodeView,
    VerifyEmailView,
    LoginView,
    LogoutView,
    PasswordResetRequestView, PasswordResetConfirmView, ChangePasswordView
)

urlpatterns = [
    path("register", RegisterView.as_view()),
    path("resend-code", ResendVerificationCodeView.as_view()),
    path("verify-email", VerifyEmailView.as_view()),
    path("login", LoginView.as_view()),
    path("logout", LogoutView.as_view()),
    path("password-reset/request", PasswordResetRequestView.as_view()),
    path("password-reset/confirm", PasswordResetConfirmView.as_view()),
    path("change-password", ChangePasswordView.as_view()),
]
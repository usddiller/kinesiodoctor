# pages/views.py
from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth import login, logout, get_user_model
from django.contrib.auth.decorators import login_required, user_passes_test

from users.serializers import (
    RegisterSerializer,
    VerifyEmailSerializer,
    LoginSerializer,
    PasswordResetRequestSerializer,
    PasswordResetConfirmSerializer,
    ChangePasswordSerializer,
)

from .forms import (
    RegisterForm, VerifyEmailForm, LoginForm,
    ForgotPasswordForm, ResetPasswordForm, ChangePasswordForm,
    HomePageForm,
)
from .models import HomePage

# лента результатов/постов
from content.models import DoctorPost

User = get_user_model()


def home(request):
    # гарантируем существование записи контента главной
    hp = HomePage.objects.first()
    if not hp:
        hp = HomePage.objects.create(
            title="О кинезиологии",
            body=(
                "Кинезиология — это наука о движении, которая помогает восстановить "
                "функции организма через работу с мышечно-связочным аппаратом. "
                "Записывайтесь на приём и получите персональный план восстановления."
            ),
        )
    return render(request, "pages/home.html", {"hp": hp})


def results_page(request):
    posts = (
        DoctorPost.objects.filter(published=True)
        .select_related("doctor")
        .prefetch_related("media")
        .order_by("-created_at")
    )
    return render(request, "content/posts_list.html", {"posts": posts})


def register_page(request):
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            ser = RegisterSerializer(data=form.cleaned_data)
            if ser.is_valid():
                ser.save()
                request.session["email_for_verification"] = form.cleaned_data["email"]
                messages.success(request, "Код подтверждения отправлен на e-mail.")
                return redirect("verify-email")
            else:
                for f, errs in ser.errors.items():
                    messages.error(request, f"{f}: {errs}")
    else:
        form = RegisterForm()
    return render(request, "auth/register.html", {"form": form})


def verify_email_page(request):
    initial_email = request.session.get("email_for_verification")
    if request.method == "POST":
        form = VerifyEmailForm(request.POST)
        if form.is_valid():
            ser = VerifyEmailSerializer(data=form.cleaned_data)
            if ser.is_valid():
                ser.save()
                try:
                    user = User.objects.get(email__iexact=form.cleaned_data["email"])
                    login(request, user)
                except User.DoesNotExist:
                    messages.error(request, "Пользователь не найден после подтверждения.")
                    return redirect("login")
                request.session.pop("email_for_verification", None)
                messages.success(request, "E-mail подтверждён. Вы вошли в систему.")
                return redirect("home")
            else:
                for f, errs in ser.errors.items():
                    messages.error(request, f"{f}: {errs}")
    else:
        form = VerifyEmailForm(initial={"email": initial_email} if initial_email else None)
    return render(request, "auth/verify_email.html", {"form": form})


def login_page(request):
    if request.method == "POST":
        form = LoginForm(request.POST)
        if form.is_valid():
            ser = LoginSerializer(data=form.cleaned_data)
            if ser.is_valid():
                user = ser.validated_data["user"]
                login(request, user)
                messages.success(request, "Вход выполнен.")
                return redirect("home")
            else:
                for f, errs in ser.errors.items():
                    messages.error(request, f"{f}: {errs}")
    else:
        form = LoginForm()
    return render(request, "auth/login.html", {"form": form})


def logout_page(request):
    logout(request)
    messages.success(request, "Вы вышли из системы.")
    return redirect("login")


def forgot_password_page(request):
    if request.method == "POST":
        form = ForgotPasswordForm(request.POST)
        if form.is_valid():
            ser = PasswordResetRequestSerializer(data=form.cleaned_data)
            if ser.is_valid():
                ser.save()
                request.session["email_for_reset"] = form.cleaned_data["email"]
                messages.success(request, "Код для сброса отправлен на e-mail.")
                return redirect("reset-password")
            else:
                for f, errs in ser.errors.items():
                    messages.error(request, f"{f}: {errs}")
    else:
        form = ForgotPasswordForm()
    return render(request, "auth/forgot_password.html", {"form": form})


def reset_password_page(request):
    initial_email = request.session.get("email_for_reset")
    if request.method == "POST":
        form = ResetPasswordForm(request.POST)
        if form.is_valid():
            payload = {
                "email": form.cleaned_data["email"],
                "code": form.cleaned_data["code"],
                "new_password": form.cleaned_data["new_password"],
            }
            ser = PasswordResetConfirmSerializer(data=payload)
            if ser.is_valid():
                ser.save()
                request.session.pop("email_for_reset", None)
                messages.success(request, "Пароль обновлён. Войдите с новым паролем.")
                return redirect("login")
            else:
                for f, errs in ser.errors.items():
                    messages.error(request, f"{f}: {errs}")
    else:
        form = ResetPasswordForm(initial={"email": initial_email} if initial_email else None)
    return render(request, "auth/reset_password.html", {"form": form})


@login_required
def change_password_page(request):
    if request.method == "POST":
        form = ChangePasswordForm(request.POST)
        if form.is_valid():
            if form.cleaned_data["new_password"] != form.cleaned_data["new_password2"]:
                form.add_error("new_password2", "Пароли не совпадают.")
            else:
                ser = ChangePasswordSerializer(
                    data={
                        "current_password": form.cleaned_data["current_password"],
                        "new_password": form.cleaned_data["new_password"],
                    },
                    context={"request": request},
                )
                if ser.is_valid():
                    ser.save()
                    messages.success(request, "Пароль изменён.")
                    return redirect("home")
                else:
                    for f, errs in ser.errors.items():
                        messages.error(request, f"{f}: {errs}")
    else:
        form = ChangePasswordForm()
    return render(request, "auth/change_password.html", {"form": form})


def _is_doctor(user):
    return user.is_authenticated and getattr(user, "role", "") == "DOCTOR"


@user_passes_test(_is_doctor, login_url="login")
def doctor_dashboard(request):
    return render(request, "doctor/dashboard.html")


@user_passes_test(_is_doctor, login_url="login")
def doctor_appointments_page(request):
    return render(request, "doctor/appointments.html")


def _is_patient(user):
    return user.is_authenticated and getattr(user, "role", "") == "PATIENT"


@user_passes_test(_is_patient, login_url="login")
def patient_profile(request):
    return render(request, "patient/profile.html")


@user_passes_test(_is_doctor, login_url="login")
def home_edit_page(request):
    hp = HomePage.objects.first()
    if not hp:
        hp = HomePage.objects.create(title="О кинезиологии", body="")
    if request.method == "POST":
        form = HomePageForm(request.POST)
        if form.is_valid():
            hp.title = form.cleaned_data["title"]
            hp.body = form.cleaned_data["body"]
            hp.save()
            messages.success(request, "Главная страница обновлена.")
            return redirect("home")
    else:
        form = HomePageForm(initial={"title": hp.title, "body": hp.body})
    return render(request, "pages/home_edit.html", {"form": form})


# === ПУБЛИЧНАЯ СТРАНИЦА ЗАПИСИ ===
def book_page(request):
    """
    Простая форма записи:
    - Выбор даты
    - Автоподгрузка слотов по API /api/schedule/public/availability/
    - Отправка заявки на /api/schedule/public/appointments/
    Доктора берём первого активного DOCTOR (MVP).
    """
    doctor = User.objects.filter(role="DOCTOR", is_active=True).first()
    doctor_id = str(doctor.id) if doctor else ""
    return render(request, "book.html", {"doctor_id": doctor_id})

# users/serializers.py
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import User, EmailVerificationCode
from .emails import generate_code, send_verification_code

# users/serializers.py
from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.contrib.auth import update_session_auth_hash

User = get_user_model()

class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=8)

    def validate(self, attrs):
        request = self.context.get("request")
        user = request.user
        if not user.is_authenticated:
            raise serializers.ValidationError("Требуется аутентификация.")

        if not user.check_password(attrs["current_password"]):
            raise serializers.ValidationError({"current_password": "Неверный текущий пароль."})
        return attrs

    def save(self, **kwargs):
        request = self.context.get("request")
        user = request.user
        new_password = self.validated_data["new_password"]
        user.set_password(new_password)
        user.save()
        # <<< ВАЖНО: остаёмся залогиненными после смены пароля
        update_session_auth_hash(request, user)
        return {"detail": "Пароль изменён."}

class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Пользователь с таким e-mail уже существует.")
        return value

    def validate_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as e:
            raise serializers.ValidationError(e.messages)
        return value

    def create(self, validated_data):
        email = validated_data["email"].lower()
        password = validated_data["password"]
        user = User.objects.create_user(email=email, password=password)
        # выдаём код
        code = generate_code()
        EmailVerificationCode.objects.filter(email=email, used=False).update(used=True)
        EmailVerificationCode.create_code(email=email, code=code, ttl_minutes=10, attempts=5)
        send_verification_code(email, code)
        return user


class VerifyEmailSerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.CharField(min_length=6, max_length=6)

    def validate(self, attrs):
        email = attrs["email"].lower()
        code = attrs["code"]
        try:
            obj = (
                EmailVerificationCode.objects
                .filter(email=email, used=False)
                .order_by("-created_at")
                .first()
            )
        except EmailVerificationCode.DoesNotExist:
            obj = None

        if not obj or obj.code != code:
            raise serializers.ValidationError({"code": "Неверный код."})

        if not obj.is_valid():
            raise serializers.ValidationError({"code": "Код недействителен или истёк."})

        attrs["code_obj"] = obj
        return attrs

    def save(self, **kwargs):
        email = self.validated_data["email"].lower()
        code_obj: EmailVerificationCode = self.validated_data["code_obj"]
        # помечаем код как использованный
        code_obj.used = True
        code_obj.save(update_fields=["used"])
        # активируем пользователя
        User.objects.filter(email=email).update(is_email_verified=True)
        return {"email": email, "verified": True}


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        email = attrs.get("email", "").lower()
        password = attrs.get("password", "")

        # находим пользователя по email (без authenticate)
        try:
            user = User.objects.get(email__iexact=email)
        except User.DoesNotExist:
            raise serializers.ValidationError("Неверные учётные данные.")

        if not user.check_password(password):
            raise serializers.ValidationError("Неверные учётные данные.")

        if not user.is_email_verified:
            raise serializers.ValidationError("E-mail не подтверждён.")

        if not user.is_active:
            raise serializers.ValidationError("Аккаунт деактивирован.")

        attrs["user"] = user
        return attrs

# users/serializers.py (добавить в конец)
from .models import PasswordResetCode

class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value):
        if not User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Пользователь с таким e-mail не найден.")
        return value

    def save(self, **kwargs):
        email = self.validated_data["email"].lower()
        # инвалидируем старые коды
        PasswordResetCode.objects.filter(email=email, used=False).update(used=True)
        code = generate_code()
        PasswordResetCode.create_code(email=email, code=code, ttl_minutes=10, attempts=5)
        from .emails import send_password_reset_code
        send_password_reset_code(email, code)
        return {"detail": "Код отправлен."}


class PasswordResetConfirmSerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.CharField(min_length=6, max_length=6)
    new_password = serializers.CharField(write_only=True, min_length=8)

    def validate_new_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as e:
            raise serializers.ValidationError(e.messages)
        return value

    def validate(self, attrs):
        email = attrs["email"].lower()
        code = attrs["code"]
        obj = (
            PasswordResetCode.objects
            .filter(email=email, used=False)
            .order_by("-created_at")
            .first()
        )
        if not obj or obj.code != code:
            raise serializers.ValidationError({"code": "Неверный код."})
        if not obj.is_valid():
            raise serializers.ValidationError({"code": "Код недействителен или истёк."})
        attrs["code_obj"] = obj
        return attrs

    def save(self, **kwargs):
        email = self.validated_data["email"].lower()
        new_password = self.validated_data["new_password"]
        code_obj: PasswordResetCode = self.validated_data["code_obj"]

        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            raise serializers.ValidationError({"email": "Пользователь не найден."})

        user.set_password(new_password)
        user.save(update_fields=["password"])
        code_obj.used = True
        code_obj.save(update_fields=["used"])
        return {"detail": "Пароль обновлён."}


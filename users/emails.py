# users/emails.py
import random
from django.core.mail import send_mail

def generate_code() -> str:
    return f"{random.randint(0, 999999):06d}"

def send_verification_code(email: str, code: str) -> None:
    subject = "Подтверждение e-mail"
    body = f"Ваш код подтверждения: {code}\nКод действует 10 минут."
    send_mail(subject, body, None, [email], fail_silently=False)

def send_password_reset_code(email: str, code: str) -> None:
    subject = "Сброс пароля"
    body = f"Код для сброса пароля: {code}\nКод действует 10 минут."
    send_mail(subject, body, None, [email], fail_silently=False)

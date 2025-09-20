from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth import get_user_model
from datetime import time
from schedule.models import DoctorProfile, WorkingHours

User = get_user_model()

WEEKDAY_MAP = {
    "mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6
}

def parse_hhmm(s: str) -> time:
    try:
        h, m = s.split(":")
        return time(int(h), int(m))
    except Exception:
        raise CommandError(f"Неверный формат времени '{s}'. Ожидается HH:MM")


class Command(BaseCommand):
    help = "Создать/обновить врача, профиль и рабочие часы."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True, help="Email врача")
        parser.add_argument("--password", required=True, help="Пароль врача")
        parser.add_argument("--slot", type=int, default=30, help="Длительность слота, минуты (по умолчанию 30)")
        parser.add_argument("--start", default="09:00", help="Начало рабочего дня, HH:MM (по умолчанию 09:00)")
        parser.add_argument("--end", default="17:00", help="Конец рабочего дня, HH:MM (по умолчанию 17:00)")
        parser.add_argument(
            "--weekdays",
            default="mon,tue,wed,thu,fri",
            help="Дни недели через запятую (mon,tue,wed,thu,fri,sat,sun). По умолчанию будни.",
        )

    def handle(self, *args, **opts):
        email = opts["email"].strip().lower()
        password = opts["password"]
        slot_minutes = opts["slot"]
        start_t = parse_hhmm(opts["start"])
        end_t = parse_hhmm(opts["end"])

        # парсим дни недели
        weekdays = []
        for token in opts["weekdays"].split(","):
            token = token.strip().lower()
            if token not in WEEKDAY_MAP:
                raise CommandError(f"Неизвестный день недели '{token}'. Используй: mon,tue,wed,thu,fri,sat,sun")
            weekdays.append(WEEKDAY_MAP[token])

        # создаем/обновляем пользователя
        user, created = User.objects.get_or_create(email=email, defaults={
            "role": "DOCTOR",
            "is_email_verified": True,
            "is_active": True,
            "is_staff": True,
        })
        if created:
            user.set_password(password)
            user.save()
            self.stdout.write(self.style.SUCCESS(f"Создан врач: {email}"))
        else:
            user.role = "DOCTOR"
            user.is_email_verified = True
            user.is_active = True
            user.is_staff = True
            if password:
                user.set_password(password)
            user.save()
            self.stdout.write(self.style.SUCCESS(f"Обновлён врач: {email}"))

        # профиль врача
        DoctorProfile.objects.update_or_create(
            doctor=user,
            defaults={"slot_duration_minutes": slot_minutes},
        )

        # рабочие часы
        for wd in weekdays:
            WorkingHours.objects.update_or_create(
                doctor=user, weekday=wd,
                defaults={"start_time": start_t, "end_time": end_t}
            )

        self.stdout.write(self.style.SUCCESS(f"DOCTOR ID: {user.id}"))
        self.stdout.write(self.style.SUCCESS("Готово."))

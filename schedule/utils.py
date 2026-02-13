# schedule/utils.py
from datetime import datetime, timedelta
from django.utils import timezone
from .models import WorkingHours, SpecialDay, TimeOff, Appointment, SlotHold, DoctorProfile

BUFFER_AFTER_APPT = timedelta(minutes=120)  # 2-часовая «подушка» между записями

def _get_work_intervals(doctor, date):
    wd = date.weekday()
    special = SpecialDay.objects.filter(doctor=doctor, date=date).first()
    if special and special.is_closed:
        return []
    if special and special.start_time and special.end_time:
        return [(datetime.combine(date, special.start_time),
                 datetime.combine(date, special.end_time))]
    wh = WorkingHours.objects.filter(doctor=doctor, weekday=wd).first()
    if not wh or not wh.start_time or not wh.end_time:
        return []
    return [(datetime.combine(date, wh.start_time),
             datetime.combine(date, wh.end_time))]

def _aware(dt):
    if timezone.is_naive(dt):
        return timezone.make_aware(dt, timezone.get_current_timezone())
    return dt

def _clip_intervals_by_timeoffs(doctor, intervals, date):
    offs = TimeOff.objects.filter(
        doctor=doctor,
        start_datetime__date=date
    ).order_by('start_datetime')

    if not offs:
        return intervals

    result = []
    for start, end in intervals:
        cur = start
        for off in offs:
            off_start = _aware(off.start_datetime)
            off_end = _aware(off.end_datetime)
            if off_end <= cur or off_start >= end:
                continue
            if off_start > cur:
                result.append((cur, off_start))
            cur = max(cur, off_end)
        if cur < end:
            result.append((cur, end))
    return result

def _get_appointment_start(a):
    val = getattr(a, "start", None)
    return _aware(val)

def generate_day_slots(doctor, date):
    """
    Возвращает список ISO-строк начала слотов за день с учётом:
    - рабочие окна (WorkingHours / SpecialDay)
    - TimeOff
    - занятые апойтменты (+ 2 часа «хвост» после старта)
    - холды
    - текущего времени (не отдаём прошлое)
    - длительности слота из DoctorProfile (по умолчанию 120 мин)
    """
    tz = timezone.get_current_timezone()
    now = timezone.localtime(timezone.now(), tz)

    profile = DoctorProfile.objects.filter(doctor=doctor).first()
    duration = timedelta(minutes=(profile.slot_duration_minutes if profile else 120))
    buffer_minutes = 120  # 2 часа буфер между записями

    # базовые интервалы (naive) -> aware
    intervals = [(_aware(s), _aware(e)) for s, e in _get_work_intervals(doctor, date)]
    # исключаем TimeOff
    intervals = _clip_intervals_by_timeoffs(doctor, intervals, date)

    # занятость: апойтменты (PENDING/CONFIRMED/DONE блокируют слоты)
    busy_ranges = []
    appts = Appointment.objects.filter(doctor=doctor, status__in=["PENDING", "CONFIRMED", "DONE"])
    for a in appts:
        start_dt = _get_appointment_start(a)
        if start_dt.date() != date:
            continue
        busy_ranges.append((start_dt, start_dt + timedelta(minutes=buffer_minutes)))

    # занятость: холды
    holds = SlotHold.objects.filter(doctor=doctor, start_datetime__date=date, expires_at__gt=now)
    for h in holds:
        h_start = _aware(h.start_datetime)
        h_end = _aware(h.end_datetime) if getattr(h, "end_datetime", None) else (h_start + duration)
        busy_ranges.append((h_start, h_end))

    # функция: проверить, попадает ли момент в занятый диапазон
    def is_busy(moment):
        for b_start, b_end in busy_ranges:
            if b_start <= moment < b_end:
                return True
        return False

    # раскладываем интервалы на сетку слотов
    slots = []
    for start, end in intervals:
        cur = max(start, now)
        # округление к шагу слота относительно начала интервала
        step = duration.total_seconds()
        if step > 0:
            delta_seconds = (cur - start).total_seconds()
            rem = delta_seconds % step
            if rem:
                cur = cur + timedelta(seconds=(step - rem))

        while cur + duration <= end:
            if cur.date() == date and not is_busy(cur):
                slots.append(cur.isoformat())
            cur += duration

    return slots
# --- AVAILABLE DATES OVER RANGE ---

def generate_available_dates(doctor, start_date, end_date):
    """
    Считает доступность по дням в диапазоне [start_date; end_date].
    Возвращает список словарей: {"date": "YYYY-MM-DD", "count": <число слотов>},
    только для дат, где слотов > 0.
    """
    if start_date > end_date:
        return []

    out = []
    cur = start_date
    while cur <= end_date:
        slots = generate_day_slots(doctor, cur)
        c = len(slots)
        if c > 0:
            out.append({"date": cur.isoformat(), "count": c})
        cur += timedelta(days=1)
    return out

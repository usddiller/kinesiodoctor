from django.db import models
from django.conf import settings


class HomePage(models.Model):
    """
    Один документ с текстом для главной страницы.
    Сайт про одного врача, поэтому одна запись.
    """
    title = models.CharField(max_length=200, default="О кинезиологии")
    body = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Главная страница (контент)"
        verbose_name_plural = "Главная страница (контент)"

    def __str__(self):
        return f"Главная страница (обновлено {self.updated_at:%Y-%m-%d %H:%M})"

# content/models.py
from __future__ import annotations

from django.db import models
from django.conf import settings

# === Путь для загрузок ===
def post_media_path(instance, filename: str) -> str:
    # media/doctor_posts/<post_id>/<filename>
    return f"doctor_posts/{instance.post_id}/{filename}"


class DoctorPost(models.Model):
    doctor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="doctor_posts",
    )
    title = models.CharField(max_length=255)
    text = models.TextField(blank=True)
    published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} (#{self.pk})"


class DoctorPostMedia(models.Model):
    KIND_IMAGE = "image"
    KIND_VIDEO = "video"
    KIND_CHOICES = (
        (KIND_IMAGE, "Image"),
        (KIND_VIDEO, "Video"),
    )

    post = models.ForeignKey(
        DoctorPost,
        on_delete=models.CASCADE,      # каскадно удалит записи медиа в БД
        related_name="media",          # шаблоны используют p.media.all
    )
    file = models.FileField(upload_to=post_media_path)
    kind = models.CharField(max_length=10, choices=KIND_CHOICES)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return f"{self.kind} for post {self.post_id}"

    @staticmethod
    def infer_kind_from_content_type(ct: str) -> str:
        ct = (ct or "").lower()
        if ct.startswith("image/"):
            return DoctorPostMedia.KIND_IMAGE
        if ct.startswith("video/") or ct in {"video/mp4", "video/webm", "video/ogg"}:
            return DoctorPostMedia.KIND_VIDEO
        return DoctorPostMedia.KIND_IMAGE


# === Сигналы: удаляем файлы с диска ===
from django.db.models.signals import pre_delete, post_delete
from django.dispatch import receiver


@receiver(post_delete, sender=DoctorPostMedia)
def _delete_media_file_after_row_removed(sender, instance: DoctorPostMedia, **kwargs):
    """
    Когда удаляем отдельную запись медиа (через чекбокс в форме или из админки),
    удаляем и сам файл с хранилища. post_delete — запись уже удалена из БД.
    """
    file_field = getattr(instance, "file", None)
    if file_field and file_field.name:
        # save=False — чтобы повторно не сохранять модель
        file_field.delete(save=False)


@receiver(pre_delete, sender=DoctorPost)
def _delete_all_post_files_before_post_row(sender, instance: DoctorPost, **kwargs):
    """
    Перед удалением поста удаляем ВСЕ его файлы с диска.
    Потом сработает CASCADE и строки DoctorPostMedia удалятся из БД.
    Используем pre_delete, чтобы гарантированно иметь доступ к instance.media.all().
    """
    try:
        for m in instance.media.all():
            f = getattr(m, "file", None)
            if f and f.name:
                f.delete(save=False)
    except Exception:
        # Не роняем удаление поста, даже если что-то с файлами пошло не так
        pass

# content/views.py
from __future__ import annotations

import logging
from typing import Iterable, List

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db import transaction
from django.http import Http404, HttpRequest
from django.urls import reverse_lazy
from django.views.generic import ListView, CreateView, UpdateView, DeleteView

from .forms import DoctorPostForm
from .models import DoctorPost, DoctorPostMedia

log = logging.getLogger(__name__)


# ====== Права доступа ======
class DoctorOnlyMixin(UserPassesTestMixin):
    def test_func(self) -> bool:
        u = self.request.user
        return bool(u.is_authenticated and getattr(u, "role", None) == "DOCTOR")

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            from django.contrib.auth.views import redirect_to_login
            return redirect_to_login(self.request.get_full_path())
        raise Http404("Недостаточно прав.")


class PostOwnerOnlyMixin(DoctorOnlyMixin):
    def dispatch(self, request: HttpRequest, *args, **kwargs):
        if hasattr(self, "get_object"):
            try:
                obj = self.get_object()
            except Exception:
                obj = None
            if obj is not None and obj.doctor_id != request.user.id:
                raise Http404("Пост не найден или нет прав.")
            self.object = obj
        return super().dispatch(request, *args, **kwargs)


# ====== Утилиты ======
def _infer_kind(content_type: str) -> str:
    ct = (content_type or "").lower()
    if ct.startswith("image/"):
        return DoctorPostMedia.KIND_IMAGE
    if ct.startswith("video/") or ct in {"video/mp4", "video/webm", "video/ogg"}:
        return DoctorPostMedia.KIND_VIDEO
    return DoctorPostMedia.KIND_IMAGE


def _coalesce_files(request) -> List:
    """
    Собираем файлы со всех возможных имён:
    - 'media_files' (наш шаблон)
    - 'files'       (запасной вариант)
    - и вообще все значения из request.FILES, если вдруг имя другое
    """
    files = request.FILES.getlist("media_files")
    if not files:
        files = request.FILES.getlist("files")
    if not files and request.FILES:
        # flatten всех списков
        tmp = []
        for key in request.FILES:
            tmp.extend(request.FILES.getlist(key))
        files = tmp
    return files


def _save_uploaded_media(post: DoctorPost, files: Iterable) -> int:
    last = (
        DoctorPostMedia.objects.filter(post=post)
        .order_by("-sort_order")
        .values_list("sort_order", flat=True)
        .first()
        or 0
    )
    order = last
    created = 0
    for f in files:
        order += 1
        kind = _infer_kind(getattr(f, "content_type", "") or "")
        m = DoctorPostMedia.objects.create(
            post=post,
            file=f,
            kind=kind,
            sort_order=order,
        )
        created += 1
        log.info("DoctorPostMedia created: id=%s post=%s kind=%s file=%s",
                 m.id, m.post_id, m.kind, m.file.name)
    return created


# ====== Вьюхи ======
class PostsListView(ListView):
    model = DoctorPost
    template_name = "content/posts_list.html"
    context_object_name = "posts"
    paginate_by = 20

    def get_queryset(self):
        qs = (
            DoctorPost.objects.filter(published=True)
            .select_related("doctor")
            .prefetch_related("media")
            .order_by("-created_at")
        )
        return qs


class PostCreateView(LoginRequiredMixin, DoctorOnlyMixin, CreateView):
    model = DoctorPost
    form_class = DoctorPostForm
    template_name = "content/post_form.html"
    success_url = reverse_lazy("content:posts_list")

    @transaction.atomic
    def form_valid(self, form):
        # ЛОГИРУЕМ ВСЁ, прежде чем сохранять
        files_debug = {k: [getattr(x, "name", "?") for x in self.request.FILES.getlist(k)]
                       for k in self.request.FILES.keys()}
        log.info("CREATE request.FILES keys=%s", list(self.request.FILES.keys()))
        log.info("CREATE request.FILES names=%s", files_debug)

        form.instance.doctor = self.request.user
        resp = super().form_valid(form)

        files = _coalesce_files(self.request)
        log.info("CREATE coalesced files: count=%d names=%s",
                 len(files), [getattr(f, 'name', '?') for f in files])

        n = _save_uploaded_media(self.object, files)
        messages.success(self.request, f"Пост создан. Добавлено файлов: {n}.")
        if n == 0 and not self.request.FILES:
            messages.warning(self.request, "Файлы не отправлены формой. Проверь enctype и имя поля.")
        return resp


class PostUpdateView(LoginRequiredMixin, PostOwnerOnlyMixin, UpdateView):
    model = DoctorPost
    form_class = DoctorPostForm
    template_name = "content/post_form.html"
    success_url = reverse_lazy("content:posts_list")

    @transaction.atomic
    def form_valid(self, form):
        log.info("UPDATE request.FILES keys=%s", list(self.request.FILES.keys()))

        ids_to_delete = self.request.POST.getlist("delete_media")
        if ids_to_delete:
            deleted = DoctorPostMedia.objects.filter(post=self.object, id__in=ids_to_delete).delete()[0]
            log.info("UPDATE deleted media rows=%d ids=%s", deleted, ids_to_delete)

        resp = super().form_valid(form)

        files = _coalesce_files(self.request)
        log.info("UPDATE coalesced files: count=%d names=%s",
                 len(files), [getattr(f, 'name', '?') for f in files])

        n = _save_uploaded_media(self.object, files)
        messages.success(self.request, f"Пост обновлён. Добавлено файлов: {n}.")
        return resp


class PostDeleteView(LoginRequiredMixin, PostOwnerOnlyMixin, DeleteView):
    model = DoctorPost
    template_name = "content/post_confirm_delete.html"
    success_url = reverse_lazy("content:posts_list")

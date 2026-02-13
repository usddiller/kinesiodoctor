# content/views.py
from __future__ import annotations

import json
import logging
import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.files.storage import default_storage
from django.db import transaction
from django.http import Http404, HttpRequest, JsonResponse
from django.urls import reverse_lazy
from django.views.decorators.http import require_http_methods
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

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
    template_name = "content/post_form_ajax.html"
    success_url = reverse_lazy("content:posts_list")

    @transaction.atomic
    def form_valid(self, form):
        form.instance.doctor = self.request.user
        resp = super().form_valid(form)
        
        # Получаем файлы из сессии
        session_files = self.request.session.get('temp_post_media', [])
        log.info("CREATE: Found %d files in session", len(session_files))
        
        # Привязываем временные файлы к созданному посту
        created_count = 0
        for file_info in session_files:
            try:
                temp_path = file_info['path']
                if default_storage.exists(temp_path):
                    # Создаем постоянную запись медиа
                    with default_storage.open(temp_path, 'rb') as f:
                        media = DoctorPostMedia.objects.create(
                            post=self.object,
                            file=f,
                            kind=file_info['kind'],
                            sort_order=file_info['order']
                        )
                        created_count += 1
                        log.info("Attached media: %s", media.file.name)
                    
                    # Удаляем временный файл
                    default_storage.delete(temp_path)
            except Exception as e:
                log.error("Error attaching media: %s", e)
        
        # Очищаем сессию
        self.request.session.pop('temp_post_media', None)
        
        messages.success(self.request, f"Пост создан. Добавлено файлов: {created_count}.")
        return resp


class PostUpdateView(LoginRequiredMixin, PostOwnerOnlyMixin, UpdateView):
    model = DoctorPost
    form_class = DoctorPostForm
    template_name = "content/post_form_ajax.html"
    success_url = reverse_lazy("content:posts_list")

    @transaction.atomic
    def form_valid(self, form):
        resp = super().form_valid(form)
        
        # Получаем новые файлы из сессии (добавленные через AJAX)
        session_files = self.request.session.get('temp_post_media', [])
        log.info("UPDATE: Found %d new files in session", len(session_files))
        
        # Привязываем новые временные файлы к посту
        created_count = 0
        for file_info in session_files:
            try:
                temp_path = file_info['path']
                if default_storage.exists(temp_path):
                    # Создаем постоянную запись медиа
                    with default_storage.open(temp_path, 'rb') as f:
                        media = DoctorPostMedia.objects.create(
                            post=self.object,
                            file=f,
                            kind=file_info['kind'],
                            sort_order=file_info['order']
                        )
                        created_count += 1
                        log.info("Attached new media: %s", media.file.name)
                    
                    # Удаляем временный файл
                    default_storage.delete(temp_path)
            except Exception as e:
                log.error("Error attaching media: %s", e)
        
        # Очищаем сессию
        self.request.session.pop('temp_post_media', None)
        
        messages.success(self.request, f"Пост обновлён. Добавлено новых файлов: {created_count}.")
        return resp


class PostDeleteView(LoginRequiredMixin, PostOwnerOnlyMixin, DeleteView):
    model = DoctorPost
    template_name = "content/post_confirm_delete.html"
    success_url = reverse_lazy("content:posts_list")


# ====== AJAX Views для загрузки медиа ======

@login_required
@require_http_methods(["POST"])
def ajax_upload_media(request):
    """
    AJAX endpoint для загрузки медиафайлов партиями.
    Файлы сохраняются временно и отслеживаются в сессии.
    """
    # Проверка прав (только врачи)
    if not hasattr(request.user, 'role') or request.user.role != 'DOCTOR':
        return JsonResponse({'error': 'Недостаточно прав'}, status=403)
    
    files = request.FILES.getlist('files')
    if not files:
        return JsonResponse({'error': 'Файлы не найдены'}, status=400)
    
    # Получаем текущий список временных файлов из сессии
    temp_media = request.session.get('temp_post_media', [])
    
    # Определяем следующий порядковый номер
    max_order = max([f['order'] for f in temp_media], default=0)
    
    uploaded = []
    for file in files:
        try:
            # Определяем тип файла
            content_type = getattr(file, 'content_type', '') or ''
            kind = DoctorPostMedia.infer_kind_from_content_type(content_type)
            
            # Генерируем уникальное имя для временного файла
            file_id = str(uuid.uuid4())
            ext = file.name.split('.')[-1] if '.' in file.name else 'jpg'
            temp_filename = f"temp_post_media/{file_id}.{ext}"
            
            # Сохраняем файл временно
            saved_path = default_storage.save(temp_filename, file)
            
            max_order += 1
            file_info = {
                'id': file_id,
                'path': saved_path,
                'url': default_storage.url(saved_path),
                'name': file.name,
                'kind': kind,
                'order': max_order,
                'size': file.size
            }
            
            temp_media.append(file_info)
            uploaded.append(file_info)
            
            log.info("Uploaded temp media: %s (%s)", file.name, kind)
            
        except Exception as e:
            log.error("Error uploading file %s: %s", file.name, e)
            return JsonResponse({'error': f'Ошибка загрузки файла: {str(e)}'}, status=500)
    
    # Сохраняем обновленный список в сессии
    request.session['temp_post_media'] = temp_media
    request.session.modified = True
    
    return JsonResponse({
        'success': True,
        'files': uploaded,
        'total': len(temp_media)
    })


@login_required
@require_http_methods(["POST"])
def ajax_delete_media(request):
    """
    AJAX endpoint для удаления временного медиафайла.
    """
    # Проверка прав
    if not hasattr(request.user, 'role') or request.user.role != 'DOCTOR':
        return JsonResponse({'error': 'Недостаточно прав'}, status=403)
    
    try:
        data = json.loads(request.body)
        file_id = data.get('file_id')
    except:
        return JsonResponse({'error': 'Неверный формат данных'}, status=400)
    
    if not file_id:
        return JsonResponse({'error': 'ID файла не указан'}, status=400)
    
    temp_media = request.session.get('temp_post_media', [])
    
    # Находим и удаляем файл
    file_to_delete = None
    for i, file_info in enumerate(temp_media):
        if file_info['id'] == file_id:
            file_to_delete = temp_media.pop(i)
            break
    
    if not file_to_delete:
        return JsonResponse({'error': 'Файл не найден'}, status=404)
    
    # Удаляем физический файл
    try:
        if default_storage.exists(file_to_delete['path']):
            default_storage.delete(file_to_delete['path'])
            log.info("Deleted temp media: %s", file_to_delete['path'])
    except Exception as e:
        log.error("Error deleting temp file: %s", e)
    
    # Обновляем сессию
    request.session['temp_post_media'] = temp_media
    request.session.modified = True
    
    return JsonResponse({
        'success': True,
        'remaining': len(temp_media)
    })


@login_required
@require_http_methods(["GET"])
def ajax_get_media(request):
    """
    AJAX endpoint для получения списка временных медиафайлов.
    """
    # Проверка прав
    if not hasattr(request.user, 'role') or request.user.role != 'DOCTOR':
        return JsonResponse({'error': 'Недостаточно прав'}, status=403)
    
    temp_media = request.session.get('temp_post_media', [])
    
    return JsonResponse({
        'success': True,
        'files': temp_media,
        'total': len(temp_media)
    })


@login_required
@require_http_methods(["POST"])
def ajax_delete_post_media(request):
    """
    AJAX endpoint для удаления существующего медиафайла поста (при редактировании).
    """
    # Проверка прав
    if not hasattr(request.user, 'role') or request.user.role != 'DOCTOR':
        return JsonResponse({'error': 'Недостаточно прав'}, status=403)
    
    try:
        data = json.loads(request.body)
        media_id = data.get('media_id')
    except:
        return JsonResponse({'error': 'Неверный формат данных'}, status=400)
    
    if not media_id:
        return JsonResponse({'error': 'ID медиа не указан'}, status=400)
    
    try:
        # Находим медиафайл
        media = DoctorPostMedia.objects.select_related('post').get(id=media_id)
        
        # Проверяем, что пользователь - владелец поста
        if media.post.doctor_id != request.user.id:
            return JsonResponse({'error': 'Недостаточно прав'}, status=403)
        
        # Удаляем (сигнал автоматически удалит файл с диска)
        media.delete()
        log.info("Deleted post media: id=%s", media_id)
        
        return JsonResponse({
            'success': True,
            'message': 'Файл удален'
        })
        
    except DoctorPostMedia.DoesNotExist:
        return JsonResponse({'error': 'Файл не найден'}, status=404)
    except Exception as e:
        log.error("Error deleting post media: %s", e)
        return JsonResponse({'error': str(e)}, status=500)

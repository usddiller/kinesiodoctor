# settings/urls.py
from django.contrib import admin
from django.urls import path, include
from django.http import JsonResponse
from django.middleware.csrf import get_token
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from drf_spectacular.renderers import OpenApiJsonRenderer
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

def health(request):
    return JsonResponse({"status": "ok"})

def csrf(request):
    return JsonResponse({"csrfToken": get_token(request)})

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health", health),
    path("api/csrf", csrf),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/schema.json", SpectacularAPIView.as_view(renderer_classes=[OpenApiJsonRenderer]), name="schema-json"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),

    path("api/auth/", include("users.urls")),
    path("api/schedule/", include("schedule.urls")),   # <-- ДОБАВЬ ЭТО
    path("", include("pages.urls")),
    path("content/", include("content.urls", namespace="content")),
    path("users/", include("users.urls")),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
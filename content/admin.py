from django.contrib import admin
from .models import DoctorPost, DoctorPostMedia

class DoctorPostMediaInline(admin.TabularInline):
    model = DoctorPostMedia
    extra = 0
    fields = ("file", "kind", "sort_order")

@admin.register(DoctorPost)
class DoctorPostAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "doctor", "published", "created_at")
    list_filter = ("published", "created_at")
    search_fields = ("title", "text", "doctor__username", "doctor__email")
    inlines = [DoctorPostMediaInline]

@admin.register(DoctorPostMedia)
class DoctorPostMediaAdmin(admin.ModelAdmin):
    list_display = ("id", "post", "kind", "sort_order")
    list_filter = ("kind",)
    search_fields = ("post__title",)

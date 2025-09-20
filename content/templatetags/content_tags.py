from django import template
from content.models import DoctorPost

register = template.Library()

@register.inclusion_tag("content/_posts_list.html", takes_context=True)
def doctor_posts(context, limit=None):
    qs = DoctorPost.objects.filter(published=True).order_by("-created_at")
    if limit:
        qs = qs[:limit]
    return {"posts": qs, "request": context.get("request")}

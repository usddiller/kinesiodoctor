from django.urls import path
from .views import PostsListView, PostCreateView, PostUpdateView, PostDeleteView

app_name = "content"

urlpatterns = [
    path("posts/", PostsListView.as_view(), name="posts_list"),
    path("posts/new/", PostCreateView.as_view(), name="post_create"),
    path("posts/<int:pk>/edit/", PostUpdateView.as_view(), name="post_edit"),
    path("posts/<int:pk>/delete/", PostDeleteView.as_view(), name="post_delete"),
]

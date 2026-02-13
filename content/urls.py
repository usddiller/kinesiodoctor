from django.urls import path
from .views import (
    PostsListView, PostCreateView, PostUpdateView, PostDeleteView,
    ajax_upload_media, ajax_delete_media, ajax_get_media, ajax_delete_post_media
)

app_name = "content"

urlpatterns = [
    path("posts/", PostsListView.as_view(), name="posts_list"),
    path("posts/new/", PostCreateView.as_view(), name="post_create"),
    path("posts/<int:pk>/edit/", PostUpdateView.as_view(), name="post_edit"),
    path("posts/<int:pk>/delete/", PostDeleteView.as_view(), name="post_delete"),
    
    # AJAX endpoints
    path("ajax/upload-media/", ajax_upload_media, name="ajax_upload_media"),
    path("ajax/delete-media/", ajax_delete_media, name="ajax_delete_media"),
    path("ajax/get-media/", ajax_get_media, name="ajax_get_media"),
    path("ajax/delete-post-media/", ajax_delete_post_media, name="ajax_delete_post_media"),
]

from django.urls import path
from . import views

urlpatterns = [
    path("", views.articles), path("admin/", views.admin_articles),
    path("admin/unpublished-count/", views.admin_unpublished_count),
    path("admin/image/", views.upload_image),
    path("admin/<uuid:article_id>/", views.admin_detail),
    path("admin/<uuid:article_id>/actions/", views.admin_action),
    path("<uuid:article_id>/", views.detail),
]

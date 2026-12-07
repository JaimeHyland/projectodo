from django.urls import path
from . import views

urlpatterns = [
    path("", views.videos),
    path("admin/", views.admin_videos),
    path("admin/audience-options/", views.audience_options),
    path("admin/<uuid:video_id>/", views.admin_detail),
    path("admin/<uuid:video_id>/actions/", views.admin_action),
    path("<uuid:video_id>/", views.detail),
]

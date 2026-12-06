from django.urls import path
from . import views

urlpatterns = [
    path("entries/", views.entries),
    path("admin/", views.admin_entries),
    path("admin/pending-count/", views.admin_pending_count),
    path("admin/<uuid:entry_id>/", views.admin_action),
]

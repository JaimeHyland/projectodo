from django.urls import path

from . import views

urlpatterns = [
    path("", views.releases),
    path("admin/", views.admin_create),
    path("admin/boilerplates/", views.boilerplates),
    path("admin/<uuid:release_id>/", views.admin_detail),
    path("admin/<uuid:release_id>/photos/", views.admin_photos),
    path("admin/<uuid:release_id>/photos/<uuid:photo_id>/", views.admin_photos),
    path("<uuid:release_id>/", views.detail),
    path("<uuid:release_id>/pdf/", views.pdf),
    path("<uuid:release_id>/photos/<uuid:photo_id>/", views.photograph),
]

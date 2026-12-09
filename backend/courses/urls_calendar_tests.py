from django.urls import include, path

urlpatterns = [
    path("api/courses/", include("courses.urls")),
    path("api/auth/", include("user_accounts.urls")),
]

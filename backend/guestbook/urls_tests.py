"""Only Guestbook URLs, no application settings or unrelated workflows."""
from django.urls import include, path
urlpatterns = [path("api/guestbook/", include("guestbook.urls"))]

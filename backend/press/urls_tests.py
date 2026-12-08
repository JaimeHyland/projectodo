from django.urls import include, path

urlpatterns = [path("api/press/", include("press.urls"))]

"""
URL configuration for backend_project project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from .views import home
from core.contact import contact


urlpatterns = [
    path('api/contact/', contact),
    path('api/guestbook/', include('guestbook.urls')),
    path('api/videos/', include('videos.urls')),
    path('api/news/', include('news.urls')),
    path('api/press/', include('press.urls')),
    path('', home),
    path('admin/', admin.site.urls),
    path('api/auth/', include('user_accounts.urls')),
    path("api/courses/", include("courses.urls")),
    path("api/bands/", include("bands.urls")),
    path("api/content/", include("core.urls")),
]

if settings.DEBUG:
    urlpatterns += static("/cms-media/", document_root=settings.CMS_MEDIA_ROOT)

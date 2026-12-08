"""Disposable PostgreSQL only. Never imports application settings or .env."""
SECRET_KEY = "press-disposable-tests-only"
INSTALLED_APPS = ["django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions", "press"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "UTC"
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql", "HOST": "127.0.0.1", "PORT": "55439",
    "NAME": "postgres", "USER": "postgres", "TEST": {"NAME": "test_projectodo_press"},
    "OPTIONS": {"connect_timeout": 5},
}}
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
ROOT_URLCONF = "press.urls_tests"
ALLOWED_HOSTS = ["testserver"]
MIDDLEWARE = ["django.contrib.sessions.middleware.SessionMiddleware", "django.middleware.csrf.CsrfViewMiddleware",
              "django.contrib.auth.middleware.AuthenticationMiddleware"]
STORAGES = {"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
            "press_private": {"BACKEND": "django.core.files.storage.InMemoryStorage"}}

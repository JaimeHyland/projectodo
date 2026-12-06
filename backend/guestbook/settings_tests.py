"""Isolated Guestbook tests; never imports application settings or .env.

Only use with the disposable loopback PostgreSQL cluster described in README.
The Django test runner creates/drops ONLY test_projectodo_guestbook_stage1.
"""
SECRET_KEY = "guestbook-disposable-tests-only"
INSTALLED_APPS = ["django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions", "django.contrib.postgres", "guestbook"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "UTC"
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "HOST": "127.0.0.1",
    "PORT": "55439",
    "NAME": "postgres",
    "USER": "postgres",
    "TEST": {"NAME": "test_projectodo_guestbook_stage1"},
    "OPTIONS": {"connect_timeout": 5},
}}
# In-memory email makes unintended delivery observable in tests.
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

ROOT_URLCONF = "guestbook.urls_tests"
ALLOWED_HOSTS = ["testserver"]
MIDDLEWARE = [
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
]

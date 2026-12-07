import re
from datetime import date, datetime
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.conf import settings
from django.core.validators import URLValidator

LANGUAGES = ("de", "en", "es")


def fail(code):
    raise ValidationError(code, code=code)


def localized(value, maximum, required=False):
    if (not isinstance(value, dict) or set(value) - set(LANGUAGES) or (required and not value)
            or any(not isinstance(text, str) or not text.strip() or len(text) > maximum
                   or "\x00" in text for text in value.values())):
        fail("invalid_translations")


def headlines(value):
    localized(value, 500, required=True)


def subheadlines(value):
    localized(value, 2000)


def alt_text(value):
    localized(value, 1000)


def bodies(value):
    localized(value, 100000)


def image_url(value):
    url = urlsplit(value)
    local_upload = (settings.DEBUG and url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"}
                    and re.fullmatch(r"/cms-media/news/[0-9a-f]{32}\.jpg", url.path)
                    and not url.query and not url.fragment)
    URLValidator(schemes=["https", "http"] if local_upload else ["https"])(value)
    if url.username or url.password or any(ord(char) <= 32 for char in value):
        fail("invalid_image_url")


def date_value(value):
    if value is None or (isinstance(value, date) and not isinstance(value, datetime)):
        return value
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    fail("invalid_date")


def period(start, end):
    if start is not None and end is not None and end < start:
        fail("invalid_period")


def pin_period(article, start, end):
    period(start, end)
    if (article.available_from is not None and (start is None or start < article.available_from)
            or article.available_until is not None and (end is None or end > article.available_until)):
        fail("pin_outside_publication")

"""Plain metadata and YouTube identity validation; never accepts embed markup."""
import re
from datetime import date, datetime
from urllib.parse import parse_qs, urlsplit

from django.core.exceptions import ValidationError

# Supported site languages, ordered for displaying supplied content only.
LANGUAGES = ("de", "en", "es")
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}\Z")


def youtube_id(value):
    if not isinstance(value, str):
        raise ValidationError("invalid_youtube", code="invalid_youtube")
    value = value.strip()
    if VIDEO_ID.fullmatch(value):
        return value
    try:
        url = urlsplit(value)
        if (url.scheme != "https" or url.username or url.password or url.port
                or url.fragment or any(char.isspace() for char in value)):
            raise ValueError
        parts = url.path.strip("/").split("/")
        if url.hostname == "youtu.be" and len(parts) == 1:
            candidate = parts[0]
        elif url.hostname in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
            if url.path == "/watch":
                values = parse_qs(url.query).get("v", [])
                candidate = values[0] if len(values) == 1 else ""
            elif len(parts) == 2 and parts[0] in {"shorts", "embed", "live"}:
                candidate = parts[1]
            else:
                raise ValueError
        elif url.hostname == "www.youtube-nocookie.com" and len(parts) == 2 and parts[0] == "embed":
            candidate = parts[1]
        else:
            raise ValueError
        if not VIDEO_ID.fullmatch(candidate):
            raise ValueError
        return candidate
    except ValueError:
        raise ValidationError("invalid_youtube", code="invalid_youtube") from None


def validate_youtube_id(value):
    if not isinstance(value, str) or not VIDEO_ID.fullmatch(value):
        raise ValidationError("invalid_youtube", code="invalid_youtube")


def _translations(value, maximum, required=False):
    if (not isinstance(value, dict) or set(value) - set(LANGUAGES)
            or (required and not value)
            or any(not isinstance(text, str) or not text.strip() or len(text) > maximum
                   or "\x00" in text for text in value.values())):
        raise ValidationError("invalid_translations", code="invalid_translations")


def validate_titles(value):
    _translations(value, 500, required=True)


def validate_descriptions(value):
    _translations(value, 20000)


def date_value(value):
    if value is None:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise ValidationError("invalid_date", code="invalid_date")


def validate_period(start, end):
    if start is not None and end is not None and end < start:
        raise ValidationError("invalid_date_range", code="invalid_date_range")

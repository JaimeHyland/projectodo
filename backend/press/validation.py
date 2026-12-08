import re
from datetime import date, datetime, timezone
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator

BERLIN = ZoneInfo("Europe/Berlin")


def fail(code):
    raise ValidationError(code, code=code)


def date_value(value, optional=False):
    if optional and value is None:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    fail("invalid_date")


def embargo_value(value):
    """Local inputs are Berlin time. Reject nonexistent/ambiguous DST wall times.

    Offset-bearing input can disambiguate a repeated hour, but its offset must
    agree with Berlin at that instant; arbitrary timezone assumptions are refused.
    """
    if not isinstance(value, str) or not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:[+-]\d{2}:\d{2})?", value):
        fail("invalid_embargo")
    try:
        stamp = datetime.fromisoformat(value)
        wall = stamp.replace(tzinfo=None)
        candidates = [wall.replace(tzinfo=BERLIN, fold=fold) for fold in (0, 1)]
        valid = [item for item in candidates if item.astimezone(timezone.utc).astimezone(BERLIN).replace(tzinfo=None) == wall]
        if not valid:
            fail("invalid_embargo")
        if stamp.tzinfo is None:
            if len({item.utcoffset() for item in valid}) != 1:
                fail("ambiguous_embargo")
            return valid[0]
        if stamp.utcoffset() not in {item.utcoffset() for item in valid}:
            fail("invalid_embargo")
        return stamp.astimezone(BERLIN)
    except ValueError:
        fail("invalid_embargo")


def external_url(value):
    URLValidator(schemes=["https"])(value)
    url = urlsplit(value)
    if url.username or url.password or any(ord(char) <= 32 for char in value):
        fail("invalid_photo_url")
    return value

import io
import logging
import uuid
import warnings
from html import unescape
from pathlib import Path

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import storages
from django.db import models, transaction
from django.utils import timezone
from django.utils.html import strip_tags
from PIL import Image, UnidentifiedImageError

from user_accounts.permissions import is_press_or_webmaster, is_webmaster
from .content import sanitize_html
from .models import Boilerplate, Photograph, PressRelease
from .validation import BERLIN, date_value, embargo_value, external_url, fail


def is_manager(user):
    return bool(user and user.is_active and is_webmaster(user))


def require_manager(user):
    if not is_manager(user):
        raise PermissionDenied


def visible_releases(user):
    if is_manager(user):
        return PressRelease.objects.all()
    if not user or not user.is_active or not is_press_or_webmaster(user):
        raise PermissionDenied
    day = timezone.now().astimezone(BERLIN).date()
    return PressRelease.objects.filter(published=True).filter(
        models.Q(available_from__isnull=True) | models.Q(available_from__lte=day)).filter(
        models.Q(available_until__isnull=True) | models.Q(available_until__gte=day))


def boilerplate_for(release):
    if not release.include_boilerplate:
        return ""
    text = release.boilerplate_snapshot
    if text is None:
        text = Boilerplate.objects.filter(locale=release.locale).values_list("body", flat=True).first() or ""
    return sanitize_html(text)


@transaction.atomic
def save_release(user, data, release_id=None):
    require_manager(user)
    allowed = {"release_group", "locale", "headline", "subheadline", "issue_date", "dateline", "category",
               "embargo_at", "available_from", "available_until", "published", "body", "contact", "include_boilerplate"}
    if not isinstance(data, dict) or set(data) - allowed:
        fail("invalid_fields")
    release = PressRelease.objects.select_for_update().get(pk=release_id) if release_id else PressRelease()
    if (release.boilerplate_snapshot is not None and "locale" in data and data["locale"] != release.locale):
        fail("published_locale_locked")
    for field, value in data.items():
        if field in {"published", "include_boilerplate"}:
            if type(value) is not bool:
                fail("invalid_fields")
        elif field in {"available_from", "available_until", "issue_date"}:
            value = date_value(value, optional=field != "issue_date")
        elif field == "embargo_at":
            value = embargo_value(value)
        elif field == "release_group":
            try:
                value = uuid.UUID(str(value))
            except (ValueError, TypeError, AttributeError):
                fail("invalid_group")
        elif field == "body":
            value = sanitize_html(value)
        elif not isinstance(value, str) or "\x00" in value:
            fail("invalid_fields")
        elif field != "contact":
            value = value.strip()
        setattr(release, field, value)
    if (release.available_from and release.available_until and release.available_until < release.available_from):
        fail("invalid_period")
    if len(release.contact.encode("utf-8")) > 10000:
        fail("invalid_contact")
    if not unescape(strip_tags(release.body)).strip():
        fail("invalid_body")
    if release.published and release.boilerplate_snapshot is None:
        release.boilerplate_snapshot = Boilerplate.objects.filter(locale=release.locale).values_list("body", flat=True).first() or ""
    try:
        release.full_clean()
    except ValidationError:
        fail("invalid_release")
    release.save()
    return release


@transaction.atomic
def save_boilerplate(user, locale, body):
    require_manager(user)
    if not isinstance(locale, str) or locale not in {"en", "de", "es"}:
        fail("invalid_locale")
    cleaned = sanitize_html(body)
    if not unescape(strip_tags(cleaned)).strip():
        cleaned = ""
    return Boilerplate.objects.update_or_create(locale=locale, defaults={"body": cleaned})[0]


def delete_file(key):
    if key:
        try:
            storages["press_private"].delete(key)
        except Exception:
            # A failed cleanup must not roll back an already committed release edit.
            logging.getLogger(__name__).exception("Private Press file cleanup failed")


def original_image(upload):
    if not upload or upload.size > 5 * 1024 * 1024:
        fail("image_size")
    raw = upload.read(5 * 1024 * 1024 + 1)
    if len(raw) > 5 * 1024 * 1024:
        fail("image_size")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as image:
                formats = {"JPEG": ("jpg", "image/jpeg"), "PNG": ("png", "image/png"), "WEBP": ("webp", "image/webp")}
                if image.format not in formats or image.width * image.height > 20000000:
                    raise ValueError
                extension, content_type = formats[image.format]
                image.verify()
            with Image.open(io.BytesIO(raw)) as image:
                image.load()
    except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        fail("image_format")
    return raw, extension, content_type


def save_photo(user, release_id, data, upload=None, photo_id=None):
    require_manager(user)
    if not isinstance(data, dict) or set(data) - {"label", "external_url"}:
        fail("invalid_fields")
    label = data.get("label", "")
    if not isinstance(label, str) or len(label) > 250 or "\x00" in label:
        fail("invalid_fields")
    key = None
    try:
        with transaction.atomic():
            release = PressRelease.objects.select_for_update().get(pk=release_id)
            photo = Photograph.objects.get(pk=photo_id, release=release) if photo_id else Photograph(release=release)
            old_key = photo.storage_key
            photo.label = label.strip()
            if upload:
                if data.get("external_url"):
                    fail("invalid_photo_url")
                raw, extension, photo.content_type = original_image(upload)
                key = storages["press_private"].save(f"photos/{uuid.uuid4().hex}.{extension}", ContentFile(raw))
                photo.storage_key = key
                photo.external_url = ""
                # Generate a safe extension while retaining the downloadable original bytes.
                photo.original_name = f"{Path(upload.name).stem[:180]}.{extension}"
            else:
                url = data.get("external_url")
                if not isinstance(url, str):
                    fail("invalid_photo_url")
                try:
                    photo.external_url = external_url(url)
                except (ValidationError, ValueError):
                    fail("invalid_photo_url")
                photo.storage_key = photo.original_name = photo.content_type = ""
            photo.full_clean()
            photo.save()
            if old_key and old_key != photo.storage_key:
                transaction.on_commit(lambda: delete_file(old_key))
            return photo
    except Exception:
        delete_file(key)
        raise


@transaction.atomic
def delete_photo(user, release_id, photo_id):
    require_manager(user)
    PressRelease.objects.select_for_update().get(pk=release_id)
    photo = Photograph.objects.get(pk=photo_id, release_id=release_id)
    key = photo.storage_key
    photo.delete()
    transaction.on_commit(lambda: delete_file(key))


@transaction.atomic
def delete_release(user, release_id):
    require_manager(user)
    release = PressRelease.objects.select_for_update().get(pk=release_id)
    keys = list(release.photographs.exclude(storage_key="").values_list("storage_key", flat=True))
    release.delete()
    transaction.on_commit(lambda: [delete_file(key) for key in keys])

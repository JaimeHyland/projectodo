"""Atomic News writers lock all slots numerically, then the article."""
from zoneinfo import ZoneInfo

from django.core.exceptions import PermissionDenied
from django.db import models, transaction
from django.utils import timezone

from user_accounts.permissions import is_webmaster
from .content import sanitize_html
from .models import NewsArticle, NewsImage, NewsPinSlot
from .validation import LANGUAGES, bodies, date_value, fail, pin_period

BERLIN = ZoneInfo("Europe/Berlin")


def require_manager(user):
    if not user or not user.is_active or not is_webmaster(user):
        raise PermissionDenied


def today():
    return timezone.now().astimezone(BERLIN).date()


def active_period(start, end, day):
    return (models.Q(**{f"{start}__isnull": True}) | models.Q(**{f"{start}__lte": day})) & (
        models.Q(**{f"{end}__isnull": True}) | models.Q(**{f"{end}__gte": day}))


def public_articles():
    pins = NewsPinSlot.objects.filter(article_id=models.OuterRef("pk")).filter(active_period("starts_on", "ends_on", today()))
    return (NewsArticle.objects.filter(published=True).filter(active_period("available_from", "available_until", today()))
            .annotate(is_pinned=models.Exists(pins)).order_by("-is_pinned", "-created_at", "-id"))


def lock_slots():
    slots = list(NewsPinSlot.objects.select_for_update().order_by("number"))
    if [slot.number for slot in slots] != [1, 2, 3]:
        fail("pin_slots_missing")
    return slots


def clear_slot(slot):
    slot.article = None
    slot.starts_on = slot.ends_on = None
    slot.save(update_fields=["article", "starts_on", "ends_on"])


def assign_pin(slots, article, data):
    if not isinstance(data, dict) or set(data) - {"enabled", "slot", "starts_on", "ends_on"} or type(data.get("enabled")) is not bool:
        fail("invalid_pin")
    previous = next((slot for slot in slots if slot.article_id == article.pk), None)
    if not data["enabled"]:
        if previous:
            clear_slot(previous)
        return
    if not article.published:
        fail("pin_requires_published")
    start, end = date_value(data.get("starts_on")), date_value(data.get("ends_on"))
    pin_period(article, start, end)
    number = data.get("slot")
    if number is not None and (type(number) is not int or number not in (1, 2, 3)):
        fail("invalid_pin_slot")
    if (end is not None and end < today()
            and not (previous and previous.starts_on == start and previous.ends_on == end
                     and number in (None, previous.number))):
        fail("pin_expiry_past")
    # A future pin reserves its slot; only empty or expired assignments are reusable.
    slot = (slots[number - 1] if number is not None else previous
            or next((slot for slot in slots if slot.article_id is None
                     or slot.ends_on is not None and slot.ends_on < today()), None))
    if slot is None:
        fail("pin_limit")
    if previous and previous != slot:
        clear_slot(previous)
    slot.article, slot.starts_on, slot.ends_on = article, start, end
    slot.full_clean()
    slot.save(update_fields=["article", "starts_on", "ends_on"])


def replace_images(article, values):
    if not isinstance(values, list) or len(values) > 3:
        fail("image_limit")
    images = []
    for number, value in enumerate(values, 1):
        if (not isinstance(value, dict) or set(value) - {"url", "alt_translations", "position", "alignment", "collapsed"}
                or type(value.get("collapsed", False)) is not bool):
            fail("invalid_image")
        image = NewsImage(article=article, number=number, **value)
        # Existing rows will be replaced; validate the new set's uniqueness separately.
        image.full_clean(validate_unique=False, validate_constraints=False)
        images.append(image)
    if sum(image.collapsed for image in images) > 1:
        fail("collapsed_image_limit")
    article.images.all().delete()
    NewsImage.objects.bulk_create(images)


@transaction.atomic
def save_article(user, data, article_id=None):
    require_manager(user)
    allowed = {"headline_translations", "subheadline_translations", "body_translations", "published",
               "available_from", "available_until", "images", "pin"}
    if not isinstance(data, dict) or set(data) - allowed:
        fail("invalid_fields")
    if "pin" in data and (not isinstance(data["pin"], dict)
                          or type(data["pin"].get("enabled")) is not bool
                          or set(data["pin"]) - {"enabled", "slot", "starts_on", "ends_on"}):
        fail("invalid_pin")
    slots = lock_slots()
    article = NewsArticle.objects.select_for_update().get(pk=article_id) if article_id else NewsArticle(created_by=user)
    for field in allowed - {"images", "pin"}:
        if field not in data:
            continue
        value = data[field]
        if field in {"available_from", "available_until"}:
            value = date_value(value)
        elif field == "published" and type(value) is not bool:
            fail("invalid_publication")
        elif field == "body_translations":
            bodies(value)
            value = {language: sanitize_html(text) for language, text in value.items() if language in LANGUAGES}
        setattr(article, field, value)
    article.published_at = (article.published_at or timezone.now()) if article.published else None
    article.full_clean()
    article.save()
    if "images" in data:
        replace_images(article, data["images"])
    if not article.published:
        for slot in slots:
            if slot.article_id == article.pk:
                clear_slot(slot)
        if data.get("pin", {}).get("enabled"):
            fail("pin_requires_published")
    elif "pin" in data:
        assign_pin(slots, article, data["pin"])
    else:
        for slot in slots:
            if slot.article_id == article.pk:
                pin_period(article, slot.starts_on, slot.ends_on)
    return article


@transaction.atomic
def delete_article(user, article_id):
    require_manager(user)
    slots = lock_slots()
    article = NewsArticle.objects.select_for_update().get(pk=article_id)
    for slot in slots:
        if slot.article_id == article.pk:
            clear_slot(slot)
    article.delete()


def pin_article(user, article_id, *, starts_on=None, ends_on=None, slot=None):
    return save_article(user, {"pin": {"enabled": True, "starts_on": starts_on, "ends_on": ends_on, "slot": slot}}, article_id)


def unpin_article(user, article_id):
    return save_article(user, {"pin": {"enabled": False}}, article_id)

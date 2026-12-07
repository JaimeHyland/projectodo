"""All management writers use these atomic services: slots (1..3), then video.

No signals/jobs publish or expire content. Public eligibility never bypasses
audiences for administrators. Call visible_videos(), not the management queryset.
"""
from zoneinfo import ZoneInfo

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models, transaction
from django.utils import timezone

from user_accounts.permissions import is_webmaster
from .models import Video, VideoPinSlot, VideoVisibilityRule
from .validation import date_value, youtube_id

BERLIN = ZoneInfo("Europe/Berlin")


def require_manager(actor):
    if not actor or not actor.is_active or not is_webmaster(actor):
        raise PermissionDenied


def fail(code):
    raise ValidationError(code, code=code)


def today():
    return timezone.now().astimezone(BERLIN).date()


def active_period(start, end, day):
    return (models.Q(**{f"{start}__isnull": True}) | models.Q(**{f"{start}__lte": day})) & (
        models.Q(**{f"{end}__isnull": True}) | models.Q(**{f"{end}__gte": day}))


def visible_videos(user):
    day = today()
    rules = VideoVisibilityRule.objects.filter(video_id=models.OuterRef("pk"))
    matching = rules.none()
    if user and user.is_authenticated and user.is_active:
        matching = rules.filter(models.Q(user_id=user.pk) | models.Q(group__in=user.groups.all())).filter(
            active_period("starts_on", "ends_on", day))
    pins = VideoPinSlot.objects.filter(video_id=models.OuterRef("pk")).filter(
        models.Q(expires_on__isnull=True) | models.Q(expires_on__gte=day))
    return (Video.objects.filter(published=True).filter(active_period("available_from", "available_until", day))
            .alias(has_restrictions=models.Exists(rules), has_access=models.Exists(matching))
            .filter(models.Q(has_restrictions=False) | models.Q(has_access=True))
            .annotate(is_pinned=models.Exists(pins)).order_by("-is_pinned", "-published_at", "-id"))


def _lock_slots():
    slots = list(VideoPinSlot.objects.select_for_update().order_by("number"))
    if [slot.number for slot in slots] != [1, 2, 3]:
        fail("pin_slots_missing")
    return slots


def _clear(slot):
    slot.video = None
    slot.expires_on = None
    slot.save(update_fields=["video", "expires_on"])


def _clear_video(slots, video):
    for slot in slots:
        if slot.video_id == video.pk:
            _clear(slot)


def _rules(video, values):
    if not isinstance(values, list) or len(values) > 500:
        fail("invalid_rules")
    rules = []
    for value in values:
        if not isinstance(value, dict) or set(value) - {"user_id", "group_id", "starts_on", "ends_on"}:
            fail("invalid_rules")
        for key in ("user_id", "group_id"):
            if value.get(key) is not None and (type(value[key]) is not int or value[key] < 1):
                fail("invalid_target")
        rule = VideoVisibilityRule(video=video, user_id=value.get("user_id"), group_id=value.get("group_id"),
                                   starts_on=date_value(value.get("starts_on")),
                                   ends_on=date_value(value.get("ends_on")))
        rule.full_clean()
        rules.append(rule)
    return rules


@transaction.atomic
def save_video(actor, data, video_id=None):
    require_manager(actor)
    allowed = {"youtube_id", "title_translations", "description_translations", "published",
               "available_from", "available_until", "visibility_rules"}
    if not isinstance(data, dict) or set(data) - allowed:
        fail("invalid_fields")
    slots = _lock_slots()
    video = (Video.objects.select_for_update().get(pk=video_id) if video_id else Video(created_by=actor))
    for field in allowed - {"visibility_rules"}:
        if field not in data:
            continue
        value = data[field]
        if field == "youtube_id":
            value = youtube_id(value)
        elif field in {"available_from", "available_until"}:
            value = date_value(value)
        elif field == "published" and type(value) is not bool:
            fail("invalid_publication")
        setattr(video, field, value)
    video.published_at = (video.published_at or timezone.now()) if video.published else None
    video.full_clean()
    video.save()
    if "visibility_rules" in data:
        # Validate replacements before deleting; the enclosing transaction also
        # keeps readers on the old complete version until commit.
        rules = _rules(video, data["visibility_rules"])
        video.visibility_rules.all().delete()
        VideoVisibilityRule.objects.bulk_create(rules)
    if not video.published:
        _clear_video(slots, video)
    return video


@transaction.atomic
def delete_video(actor, video_id):
    require_manager(actor)
    slots = _lock_slots()
    video = Video.objects.select_for_update().get(pk=video_id)
    _clear_video(slots, video)
    video.delete()


@transaction.atomic
def pin_video(actor, video_id, *, expires_on=None, slot_number=None):
    require_manager(actor)
    expiry = date_value(expires_on)
    if slot_number is not None and (type(slot_number) is not int or slot_number not in (1, 2, 3)):
        fail("invalid_pin_slot")
    slots = _lock_slots()
    video = Video.objects.select_for_update().get(pk=video_id)
    day = today()
    if expiry is not None and expiry < day:
        fail("pin_expiry_past")
    if not video.published:
        fail("pin_requires_published")
    previous = next((slot for slot in slots if slot.video_id == video.pk), None)
    slot = (slots[slot_number - 1] if slot_number is not None else previous
            or next((slot for slot in slots if slot.video_id is None
                     or (slot.expires_on is not None and slot.expires_on < day)), None))
    if slot is None:
        fail("pin_limit")
    if previous and previous != slot:
        _clear(previous)
    slot.video = video
    slot.expires_on = expiry
    slot.full_clean()
    slot.save(update_fields=["video", "expires_on"])
    return slot


@transaction.atomic
def unpin_video(actor, video_id):
    require_manager(actor)
    slots = _lock_slots()
    video = Video.objects.select_for_update().get(pk=video_id)
    _clear_video(slots, video)

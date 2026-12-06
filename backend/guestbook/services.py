"""Atomic Guestbook operations. All writers must use these services.

Moderation/pins lock slots in numeric order, then author and entry. Submissions
lock author then user-limit row. The author lock also serializes first-ever
submissions before a limit row exists.
"""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models, transaction
from django.utils import timezone

from user_accounts.permissions import is_webmaster
from .content import prepare_greeting
from .models import (
    GuestbookEntry, GuestbookPinSlot, GuestbookUserLimit,
    PENDING_LIMIT, SUBMISSION_LIMIT,
)

BERLIN = ZoneInfo("Europe/Berlin")
SUBMISSION_WINDOW = timedelta(minutes=10)
def fail(code):
    # Stable codes for the localized API/UI in later stages.
    raise ValidationError(code, code=code)


def _lock_author(user_id):
    return get_user_model().objects.select_for_update().get(pk=user_id)


def _lock_slots():
    slots = list(GuestbookPinSlot.objects.select_for_update().order_by("number"))
    if [slot.number for slot in slots] != [1, 2, 3]:
        fail("pin_slots_missing")
    return slots


def _today(now):
    return now.astimezone(BERLIN).date()


def _active(slot, today):
    return slot.entry_id is not None and (slot.expires_on is None or slot.expires_on >= today)


def submit_greeting(user, text):
    if not user or not user.is_authenticated or not user.is_active:
        raise PermissionDenied
    text = prepare_greeting(text)
    return _submit_text(user, text)


@transaction.atomic
def _submit_text(user, text):
    author = _lock_author(user.pk)
    if not author.is_active:
        raise PermissionDenied
    GuestbookUserLimit.objects.get_or_create(user=author)
    limit = GuestbookUserLimit.objects.select_for_update().get(user=author)
    now = timezone.now()
    accepted = [stamp for stamp in limit.accepted_at if stamp > now - SUBMISSION_WINDOW]
    if len(accepted) >= SUBMISSION_LIMIT:
        fail("submission_limit")
    if GuestbookEntry.objects.filter(author=author, status=GuestbookEntry.Status.PENDING).count() >= PENDING_LIMIT:
        fail("pending_limit")
    entry = GuestbookEntry.objects.create(author=author, text=text, text_is_html=True, created_at=now)
    limit.accepted_at = [*accepted, now]
    limit.save(update_fields=["accepted_at"])
    return entry


def _require_webmaster(actor):
    if not actor or not actor.is_active or not is_webmaster(actor):
        raise PermissionDenied


def _locked_entry(entry_id):
    # The author FK is immutable through these services.
    author_id = GuestbookEntry.objects.values_list("author_id", flat=True).get(pk=entry_id)
    _lock_author(author_id)
    return GuestbookEntry.objects.select_for_update().get(pk=entry_id)


def _clear_slot(slot):
    slot.entry = None
    slot.expires_on = None
    slot.save(update_fields=["entry", "expires_on"])


@transaction.atomic
def moderate_greeting(actor, entry_id, action):
    _require_webmaster(actor)
    if action not in ("publish", "pending", "unpublish", "delete"):
        fail("invalid_action")
    slots = _lock_slots()
    entry = _locked_entry(entry_id)
    now = timezone.now()
    if action != "publish":
        for slot in slots:
            if slot.entry_id == entry.pk:
                _clear_slot(slot)
    if action == "delete":
        entry.delete()
        return None
    target = GuestbookEntry.Status.PUBLISHED if action == "publish" else GuestbookEntry.Status.PENDING
    # Publishing twice keeps the original publication timestamp.
    if entry.status != target:
        if (target == GuestbookEntry.Status.PENDING
                and GuestbookEntry.objects.filter(author_id=entry.author_id, status=target).count() >= PENDING_LIMIT):
            fail("pending_limit")
        entry.status = target
        entry.published_at = now if target == GuestbookEntry.Status.PUBLISHED else None
        entry.save(update_fields=["status", "published_at", "updated_at"])
    return entry


@transaction.atomic
def pin_greeting(actor, entry_id, *, expires_on=None, slot_number=None):
    """Allocate or explicitly replace a slot; expiry includes the selected Berlin day."""
    _require_webmaster(actor)
    if expires_on is not None and (not isinstance(expires_on, date) or isinstance(expires_on, datetime)):
        fail("invalid_pin_expiry")
    if slot_number is not None and (type(slot_number) is not int or slot_number not in (1, 2, 3)):
        fail("invalid_pin_slot")
    slots = _lock_slots()
    entry = _locked_entry(entry_id)
    today = _today(timezone.now())
    if expires_on is not None and expires_on < today:
        fail("pin_expiry_past")
    if entry.status != GuestbookEntry.Status.PUBLISHED:
        fail("pin_requires_published")
    previous = next((slot for slot in slots if slot.entry_id == entry.pk), None)
    slot = (slots[slot_number - 1] if slot_number is not None else previous
            or next((slot for slot in slots if not _active(slot, today)), None))
    if slot is None:
        fail("pin_limit")
    if previous and previous != slot:
        _clear_slot(previous)
    slot.entry = entry
    slot.expires_on = expires_on
    slot.save(update_fields=["entry", "expires_on"])
    return slot


@transaction.atomic
def unpin_greeting(actor, entry_id):
    _require_webmaster(actor)
    slots = _lock_slots()
    entry = _locked_entry(entry_id)
    for slot in slots:
        if slot.entry_id == entry.pk:
            _clear_slot(slot)


def published_greetings():
    """Lazy queryset; expired pins stop affecting ordering without a write/job."""
    active = GuestbookPinSlot.objects.filter(entry_id=models.OuterRef("pk")).filter(
        models.Q(expires_on__isnull=True) | models.Q(expires_on__gte=_today(timezone.now())))
    return (GuestbookEntry.objects.filter(status=GuestbookEntry.Status.PUBLISHED)
            .annotate(is_pinned=models.Exists(active))
            .order_by("-is_pinned", "-created_at", "-id"))

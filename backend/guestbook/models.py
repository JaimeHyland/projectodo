"""Guestbook persistence only: no storage, email, API or admin hooks."""
import uuid

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models.functions import Length
from django.db.models.lookups import GreaterThanOrEqual, LessThanOrEqual
from django.utils import timezone
from .content import MAX_CONTENT_BYTES

SUBMISSION_LIMIT = 5
PENDING_LIMIT = 10


class GuestbookEntry(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PUBLISHED = "PUBLISHED", "Published"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Protect authors until a deliberate account-deletion policy is implemented.
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                               related_name="guestbook_entries")
    text = models.TextField()
    # False preserves literal display of greetings written before rich text.
    text_is_html = models.BooleanField(default=False)
    status = models.CharField(max_length=9, choices=Status, default=Status.PENDING)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["status", "-created_at", "-id"], name="gb_public_order"),
            models.Index(fields=["author", "status"], name="gb_author_pending"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(GreaterThanOrEqual(Length("text"), 1)
                           & LessThanOrEqual(Length("text"), MAX_CONTENT_BYTES)),
                name="gb_text_length"),
            models.CheckConstraint(
                condition=(models.Q(status="PENDING", published_at__isnull=True)
                           | models.Q(status="PUBLISHED", published_at__isnull=False)),
                name="gb_publication_state"),
        ]


class GuestbookPinSlot(models.Model):
    # A finite set of legal primary keys enforces the maximum even under races.
    number = models.PositiveSmallIntegerField(primary_key=True)
    entry = models.OneToOneField(GuestbookEntry, null=True, blank=True,
                                 on_delete=models.SET_NULL, related_name="pin_slot")
    # Inclusive final date in Europe/Berlin; NULL means permanent when occupied.
    expires_on = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(number__in=[1, 2, 3]), name="gb_three_slots"),
            models.CheckConstraint(condition=(models.Q(entry__isnull=False)
                                              | models.Q(expires_on__isnull=True)),
                                   name="gb_empty_slot_no_expiry"),
        ]


class GuestbookUserLimit(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, primary_key=True,
                                on_delete=models.CASCADE, related_name="guestbook_limit")
    # Retain accepted timestamps independently of entry deletion/moderation.
    accepted_at = ArrayField(models.DateTimeField(), size=SUBMISSION_LIMIT, default=list, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(accepted_at__len__lte=SUBMISSION_LIMIT), name="gb_five_timestamps"),
        ]

from datetime import date, datetime, timedelta, timezone as dt_timezone
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser, Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.utils import timezone

from .models import GuestbookEntry, GuestbookPinSlot, GuestbookUserLimit
from .services import (
    moderate_greeting, pin_greeting, published_greetings,
    submit_greeting, unpin_greeting,
)


class GuestbookTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="visitor", email="private@example.test")
        self.admin = get_user_model().objects.create_user(username="webmaster")
        self.admin.groups.add(Group.objects.get_or_create(name="webmaster")[0])

    def test_initial_migration_seeds_exactly_three_empty_slots(self):
        self.assertEqual(list(GuestbookPinSlot.objects.order_by("number").values_list(
            "number", "entry_id", "expires_on")), [(1, None, None), (2, None, None), (3, None, None)])

    def entry(self, *, status="PENDING", created_at=None):
        return GuestbookEntry.objects.create(
            author=self.user, text="Grüße — ¡hola! こんにちは", status=status,
            created_at=created_at or timezone.now(),
            published_at=timezone.now() if status == "PUBLISHED" else None)

    def assert_code(self, code, function, *args, **kwargs):
        with self.assertRaises(ValidationError) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def test_submission_pending_sanitizes_text_and_preserves_author(self):
        text = "  Grüße — ¡hola! こんにちは <script>alert(1)</script>  "
        entry = submit_greeting(self.user, text)
        self.assertEqual((entry.status, entry.published_at), ("PENDING", None))
        self.assertTrue(entry.text_is_html)
        self.assertNotIn("<script>", entry.text)
        self.assertNotIn("alert(1)", entry.text)
        self.assertEqual(entry.author.username, "visitor")
        self.assertEqual(list(published_greetings()), [])
        self.assertEqual(len(GuestbookUserLimit.objects.get(user=self.user).accepted_at), 1)

    def test_text_validation_and_exact_maximum(self):
        for text in (None, [], "", " \n\t", "x" * 2001, "a\x00b"):
            self.assert_code("invalid_text", submit_greeting, self.user, text)
        self.assertEqual(GuestbookUserLimit.objects.count(), 0)
        self.assertEqual(len(submit_greeting(self.user, "x" * 2000).text), 2000)

    def test_authenticated_active_registered_user_required(self):
        for user in (None, AnonymousUser()):
            with self.assertRaises(PermissionDenied):
                submit_greeting(user, "hello")
        stale_user = get_user_model().objects.get(pk=self.user.pk)
        get_user_model().objects.filter(pk=self.user.pk).update(is_active=False)
        with self.assertRaises(PermissionDenied):
            submit_greeting(stale_user, "hello")

    def test_rolling_limit_survives_deletion_and_publishing(self):
        now = timezone.now()
        with patch("guestbook.services.timezone.now", return_value=now):
            for index in range(5):
                entry = submit_greeting(self.user, str(index))
                moderate_greeting(self.admin, entry.pk, "delete" if index % 2 else "publish")
            self.assert_code("submission_limit", submit_greeting, self.user, "sixth")
        # Exactly ten minutes old no longer counts; a fixed-window reset is not used.
        with patch("guestbook.services.timezone.now", return_value=now + timedelta(minutes=10)):
            submit_greeting(self.user, "new window")
        self.assertEqual(len(GuestbookUserLimit.objects.get(user=self.user).accepted_at), 1)

    def test_staggered_rolling_window(self):
        now = timezone.now()
        GuestbookUserLimit.objects.create(user=self.user, accepted_at=[
            now - timedelta(minutes=10), now - timedelta(minutes=9),
            now - timedelta(minutes=8), now - timedelta(minutes=7), now - timedelta(minutes=6)])
        with patch("guestbook.services.timezone.now", return_value=now):
            submit_greeting(self.user, "one free place")
            self.assert_code("submission_limit", submit_greeting, self.user, "still full")

    def test_pending_cap_rejection_does_not_consume_quota(self):
        for _ in range(10):
            self.entry()
        self.assert_code("pending_limit", submit_greeting, self.user, "eleventh")
        self.assertFalse(GuestbookUserLimit.objects.filter(user=self.user).exists())
        moderate_greeting(self.admin, GuestbookEntry.objects.first().pk, "publish")
        submit_greeting(self.user, "space released")
        self.assertEqual(GuestbookEntry.objects.filter(status="PENDING").count(), 10)

    def test_pending_cap_applies_to_unpublishing_too(self):
        published = self.entry(status="PUBLISHED")
        pin_greeting(self.admin, published.pk)
        for _ in range(10):
            self.entry()
        self.assert_code("pending_limit", moderate_greeting, self.admin, published.pk, "unpublish")
        published.refresh_from_db()
        self.assertEqual(published.status, "PUBLISHED")
        self.assertEqual(GuestbookPinSlot.objects.exclude(entry=None).count(), 1)

    def test_moderation_permission_and_invalid_action(self):
        entry = self.entry()
        for operation, args in ((moderate_greeting, (entry.pk, "publish")),
                                (pin_greeting, (entry.pk,)), (unpin_greeting, (entry.pk,))):
            for actor in (self.user, AnonymousUser(), None):
                with self.assertRaises(PermissionDenied):
                    operation(actor, *args)
        self.assert_code("invalid_action", moderate_greeting, self.admin, entry.pk, "edit")
        root = get_user_model().objects.create_superuser(username="root", password=None)
        self.assertEqual(moderate_greeting(root, entry.pk, "publish").status, "PUBLISHED")

    def test_publish_pending_unpublish_delete_and_idempotence(self):
        entry = self.entry()
        moderate_greeting(self.admin, entry.pk, "pending")
        published = moderate_greeting(self.admin, entry.pk, "publish")
        stamp = published.published_at
        self.assertEqual(moderate_greeting(self.admin, entry.pk, "publish").published_at, stamp)
        pin_greeting(self.admin, entry.pk)
        pending = moderate_greeting(self.admin, entry.pk, "unpublish")
        self.assertEqual((pending.status, pending.published_at), ("PENDING", None))
        self.assertFalse(GuestbookPinSlot.objects.exclude(entry=None).exists())
        self.assertEqual(list(published_greetings()), [])
        moderate_greeting(self.admin, entry.pk, "delete")
        self.assertFalse(GuestbookEntry.objects.exists())

    def test_three_pins_update_move_replace_and_unpin(self):
        entries = [self.entry(status="PUBLISHED") for _ in range(4)]
        for number, entry in enumerate(entries[:3], 1):
            self.assertEqual(pin_greeting(self.admin, entry.pk).number, number)
        self.assert_code("pin_limit", pin_greeting, self.admin, entries[3].pk)
        self.assertEqual(pin_greeting(self.admin, entries[0].pk).number, 1)
        pin_greeting(self.admin, entries[3].pk, slot_number=2)
        self.assertFalse(GuestbookPinSlot.objects.filter(entry=entries[1]).exists())
        pin_greeting(self.admin, entries[0].pk, slot_number=3)
        self.assertIsNone(GuestbookPinSlot.objects.get(number=1).entry_id)
        unpin_greeting(self.admin, str(entries[0].pk))
        unpin_greeting(self.admin, entries[0].pk)
        self.assertFalse(GuestbookPinSlot.objects.filter(entry=entries[0]).exists())

    def test_invalid_pins(self):
        pending = self.entry()
        self.assert_code("pin_requires_published", pin_greeting, self.admin, pending.pk)
        for number in (0, 4, True, "1"):
            self.assert_code("invalid_pin_slot", pin_greeting, self.admin, pending.pk, slot_number=number)
        for value in ("2099-01-01", timezone.now()):
            self.assert_code("invalid_pin_expiry", pin_greeting, self.admin, pending.pk, expires_on=value)
        entry = self.entry(status="PUBLISHED")
        self.assert_code("pin_expiry_past", pin_greeting, self.admin, entry.pk, expires_on=date(2000, 1, 1))

    def test_order_and_expiry_at_berlin_midnight_in_winter_and_summer(self):
        old = self.entry(status="PUBLISHED", created_at=timezone.now() - timedelta(days=1))
        new = self.entry(status="PUBLISHED")
        self.entry()  # Never included.
        for expiry, midnight_utc in ((date(2026, 1, 1), datetime(2026, 1, 1, 23, tzinfo=dt_timezone.utc)),
                                     (date(2026, 7, 1), datetime(2026, 7, 1, 22, tzinfo=dt_timezone.utc))):
            with patch("guestbook.services.timezone.now", return_value=midnight_utc - timedelta(seconds=1)):
                pin_greeting(self.admin, old.pk, expires_on=expiry)
                self.assertEqual(list(published_greetings()), [old, new])
            with patch("guestbook.services.timezone.now", return_value=midnight_utc):
                self.assertEqual(list(published_greetings()), [new, old])
                self.assertEqual(list(published_greetings().values_list("is_pinned", flat=True)), [False, False])
                pin_greeting(self.admin, new.pk)
                self.assertEqual(GuestbookPinSlot.objects.get(number=1).entry_id, new.pk)
            unpin_greeting(self.admin, new.pk)

    def test_missing_slots_fail_closed(self):
        GuestbookPinSlot.objects.filter(number=3).delete()
        self.assert_code("pin_slots_missing", pin_greeting, self.admin, self.entry(status="PUBLISHED").pk)

    def test_moderation_delete_and_account_protection_retained(self):
        entry = self.entry(status="PUBLISHED")
        with self.assertRaises(ProtectedError):
            self.user.delete()
        pin_greeting(self.admin, entry.pk, expires_on=date(2099, 1, 1))
        moderate_greeting(self.admin, entry.pk, "delete")
        self.assertFalse(GuestbookEntry.objects.filter(pk=entry.pk).exists())
        self.assertIsNone(GuestbookPinSlot.objects.get(number=1).expires_on)

    def test_database_constraints_reject_invalid_direct_writes(self):
        for changes in ({"text": ""}, {"text": "x" * (128 * 1024 + 1)}, {"status": "INVALID"},
                        {"status": "PUBLISHED"}, {"published_at": timezone.now()}):
            with self.subTest(changes=list(changes)), self.assertRaises(IntegrityError), transaction.atomic():
                GuestbookEntry.objects.create(author=self.user, **{"text": "hello", **changes})
        with self.assertRaises(IntegrityError), transaction.atomic():
            GuestbookPinSlot.objects.create(number=4)
        with self.assertRaises(IntegrityError), transaction.atomic():
            GuestbookPinSlot.objects.filter(number=1).update(expires_on=date(2099, 1, 1))
        first = self.entry(status="PUBLISHED")
        pin_greeting(self.admin, first.pk)
        with self.assertRaises(IntegrityError), transaction.atomic():
            GuestbookPinSlot.objects.filter(number=2).update(entry=first)
        with self.assertRaises(IntegrityError), transaction.atomic():
            GuestbookUserLimit.objects.create(user=self.user, accepted_at=[timezone.now()] * 6)

"""Real PostgreSQL contention tests; never claim SQLite exercises row locks."""
from concurrent.futures import ThreadPoolExecutor
from queue import Queue
from threading import Event
from time import monotonic, sleep
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import connection, connections, transaction
from django.test import TransactionTestCase
from django.utils import timezone

from .models import GuestbookEntry, GuestbookPinSlot, GuestbookUserLimit
from .services import moderate_greeting, pin_greeting, submit_greeting


@skipUnless(connection.vendor == "postgresql", "Requires real PostgreSQL row locks")
class GuestbookConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="visitor")
        self.admin = get_user_model().objects.create_user(username="webmaster")
        self.admin.groups.add(Group.objects.get_or_create(name="webmaster")[0])
        for number in (1, 2, 3):
            GuestbookPinSlot.objects.get_or_create(number=number)

    def entry(self, published=False):
        return GuestbookEntry.objects.create(
            author=self.user, text="greeting",
            status="PUBLISHED" if published else "PENDING",
            published_at=timezone.now() if published else None)

    @staticmethod
    def outcome(operation):
        try:
            return operation()
        except ValidationError as error:
            return error.code

    def contend(self, first, second):
        """Keep first transaction open until PostgreSQL confirms second waits."""
        held, release = Event(), Event()
        second_pid = Queue()

        def worker(operation, leader):
            try:
                with transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute("SET LOCAL lock_timeout = '15s'")
                        cursor.execute("SET LOCAL statement_timeout = '20s'")
                        if not leader:
                            cursor.execute("SELECT pg_backend_pid()")
                            second_pid.put(cursor.fetchone()[0])
                    result = self.outcome(operation)
                    if leader:
                        held.set()
                        if not release.wait(15):
                            raise TimeoutError("First writer not released")
                    return result
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first_future = pool.submit(worker, first, True)
            try:
                if not held.wait(10):
                    first_future.result(timeout=1)
                    self.fail("First writer failed before acquiring locks")
                second_future = pool.submit(worker, second, False)
                pid = second_pid.get(timeout=5)
                deadline = monotonic() + 10
                while monotonic() < deadline:
                    with connection.cursor() as cursor:
                        cursor.execute("SELECT wait_event_type FROM pg_stat_activity WHERE pid = %s", [pid])
                        row = cursor.fetchone()
                    if row and row[0] == "Lock":
                        break
                    if second_future.done():
                        self.fail(f"Second writer did not wait: {second_future.result()!r}")
                    sleep(0.02)
                else:
                    self.fail("PostgreSQL never reported lock contention")
            finally:
                release.set()
            return first_future.result(timeout=20), second_future.result(timeout=20)

    def test_simultaneous_first_submissions_bootstrap_one_limit_row(self):
        first, second = self.contend(lambda: submit_greeting(self.user, "first"),
                                     lambda: submit_greeting(self.user, "second"))
        self.assertNotEqual(first.pk, second.pk)
        self.assertEqual(GuestbookUserLimit.objects.count(), 1)
        self.assertEqual(len(GuestbookUserLimit.objects.get(user=self.user).accepted_at), 2)

    def test_competing_fifth_and_sixth_submission(self):
        for index in range(4):
            submit_greeting(self.user, str(index))
        _, second = self.contend(lambda: submit_greeting(self.user, "fifth"),
                                 lambda: submit_greeting(self.user, "sixth"))
        self.assertEqual(second, "submission_limit")
        self.assertEqual(GuestbookEntry.objects.count(), 5)
        self.assertEqual(len(GuestbookUserLimit.objects.get(user=self.user).accepted_at), 5)

    def test_competing_tenth_and_eleventh_pending_submission(self):
        for _ in range(9):
            self.entry()
        _, second = self.contend(lambda: submit_greeting(self.user, "tenth"),
                                 lambda: submit_greeting(self.user, "eleventh"))
        self.assertEqual(second, "pending_limit")
        self.assertEqual(GuestbookEntry.objects.count(), 10)
        self.assertEqual(len(GuestbookUserLimit.objects.get(user=self.user).accepted_at), 1)

    def test_competing_third_and_fourth_pin(self):
        entries = [self.entry(published=True) for _ in range(4)]
        for entry in entries[:2]:
            pin_greeting(self.admin, entry.pk)
        _, second = self.contend(lambda: pin_greeting(self.admin, entries[2].pk),
                                 lambda: pin_greeting(self.admin, entries[3].pk))
        self.assertEqual(second, "pin_limit")
        self.assertEqual(GuestbookPinSlot.objects.exclude(entry=None).count(), 3)

    def test_unpublishing_before_pin_prevents_pending_pin(self):
        entry = self.entry(published=True)
        _, second = self.contend(lambda: moderate_greeting(self.admin, entry.pk, "unpublish"),
                                 lambda: pin_greeting(self.admin, entry.pk))
        self.assertEqual(second, "pin_requires_published")
        self.assertFalse(GuestbookPinSlot.objects.exclude(entry=None).exists())

    def test_pin_before_unpublish_is_cleared(self):
        entry = self.entry(published=True)
        self.contend(lambda: pin_greeting(self.admin, entry.pk),
                     lambda: moderate_greeting(self.admin, entry.pk, "unpublish"))
        entry.refresh_from_db()
        self.assertEqual(entry.status, "PENDING")
        self.assertFalse(GuestbookPinSlot.objects.exclude(entry=None).exists())

    def test_moderation_and_submission_share_pending_cap_lock(self):
        for _ in range(9):
            self.entry()
        published = self.entry(published=True)
        _, second = self.contend(lambda: moderate_greeting(self.admin, published.pk, "unpublish"),
                                 lambda: submit_greeting(self.user, "eleventh"))
        self.assertEqual(second, "pending_limit")
        self.assertFalse(GuestbookUserLimit.objects.filter(user=self.user).exists())

    def test_submission_before_unpublish_preserves_pending_cap(self):
        for _ in range(9):
            self.entry()
        published = self.entry(published=True)
        _, second = self.contend(lambda: submit_greeting(self.user, "tenth"),
                                 lambda: moderate_greeting(self.admin, published.pk, "unpublish"))
        self.assertEqual(second, "pending_limit")
        published.refresh_from_db()
        self.assertEqual(published.status, "PUBLISHED")

    def test_pin_delete_race_preserves_slots(self):
        entry = self.entry(published=True)
        self.contend(lambda: pin_greeting(self.admin, entry.pk),
                     lambda: moderate_greeting(self.admin, entry.pk, "delete"))
        self.assertFalse(GuestbookEntry.objects.exists())
        self.assertFalse(GuestbookPinSlot.objects.exclude(entry=None).exists())

    def test_independent_users_do_not_share_submission_quota(self):
        other = get_user_model().objects.create_user(username="other")
        for _ in range(5):
            submit_greeting(self.user, "greeting")
        self.assertEqual(submit_greeting(other, "independent").author_id, other.pk)

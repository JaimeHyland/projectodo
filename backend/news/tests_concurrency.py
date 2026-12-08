from concurrent.futures import ThreadPoolExecutor
from queue import Queue
from threading import Event
from time import monotonic, sleep
from unittest import skipUnless

from django.core.exceptions import ValidationError
from django.db import connection, connections, transaction
from django.test import TransactionTestCase

from .models import NewsPinSlot
from .services import pin_article, save_article
from .tests import DAY, NewsFixture


@skipUnless(connection.vendor == "postgresql", "Requires real PostgreSQL locks")
class NewsConcurrencyTests(NewsFixture, TransactionTestCase):
    def setUp(self):
        super().setUp()
        for number in (1, 2, 3):
            NewsPinSlot.objects.get_or_create(number=number)

    def contend(self, first, second):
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
                    try:
                        result = operation()
                    except ValidationError as error:
                        result = error.code
                    if leader:
                        held.set()
                        if not release.wait(15):
                            raise TimeoutError("Writer not released")
                    return result
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first_future = pool.submit(worker, first, True)
            try:
                if not held.wait(10):
                    first_future.result(timeout=1)
                    self.fail("First writer did not acquire locks")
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

    def test_competing_third_and_fourth_pin(self):
        articles = [self.article() for _ in range(4)]
        for article in articles[:2]:
            pin_article(self.admin, article.pk)
        _, second = self.contend(lambda: pin_article(self.admin, articles[2].pk),
                                 lambda: pin_article(self.admin, articles[3].pk))
        self.assertEqual(second, "pin_limit")
        self.assertEqual(NewsPinSlot.objects.exclude(article=None).count(), 3)

    def test_pin_then_unpublish_clears_assignment(self):
        article = self.article()
        self.contend(lambda: pin_article(self.admin, article.pk),
                     lambda: save_article(self.admin, {"published": False}, article.pk))
        self.assertFalse(NewsPinSlot.objects.exclude(article=None).exists())

    def test_publication_change_then_pin_revalidates_containment(self):
        article = self.article()
        _, second = self.contend(lambda: save_article(self.admin, {"available_from": DAY}, article.pk),
                                 lambda: pin_article(self.admin, article.pk))
        self.assertEqual(second, "pin_outside_publication")

    def test_pin_then_publication_change_cannot_invalidate_assignment(self):
        article = self.article()
        _, second = self.contend(lambda: pin_article(self.admin, article.pk),
                                 lambda: save_article(self.admin, {"available_from": DAY}, article.pk))
        self.assertEqual(second, "pin_outside_publication")
        article.refresh_from_db()
        self.assertIsNone(article.available_from)

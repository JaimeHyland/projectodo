"""Exercise actual PostgreSQL row locks and visibility between connections."""
from concurrent.futures import ThreadPoolExecutor
from queue import Queue
from threading import Event
from time import monotonic, sleep
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.db import connection, connections, transaction
from django.test import TransactionTestCase

from .models import Video, VideoPinSlot, VideoVisibilityRule
from .services import delete_video, pin_video, save_video, visible_videos
from .tests import VideoFixture


@skipUnless(connection.vendor == "postgresql", "Requires real PostgreSQL row locks")
class VideoConcurrencyTests(VideoFixture, TransactionTestCase):
    def setUp(self):
        super().setUp()
        # TransactionTestCase flushes seeded rows between cases.
        for number in (1, 2, 3):
            VideoPinSlot.objects.get_or_create(number=number)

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
        videos = [self.video() for _ in range(4)]
        for video in videos[:2]:
            pin_video(self.admin, video.pk)
        _, second = self.contend(lambda: pin_video(self.admin, videos[2].pk),
                                 lambda: pin_video(self.admin, videos[3].pk))
        self.assertEqual(second, "pin_limit")
        self.assertEqual(VideoPinSlot.objects.exclude(video=None).count(), 3)

    def test_same_video_concurrent_pin_moves_keep_single_assignment(self):
        video = self.video()
        self.contend(lambda: pin_video(self.admin, video.pk, slot_number=1),
                     lambda: pin_video(self.admin, video.pk, slot_number=2))
        self.assertEqual(VideoPinSlot.objects.filter(video=video).count(), 1)
        self.assertEqual(VideoPinSlot.objects.get(video=video).number, 2)

    def test_unpublish_then_pin_rechecks_publication(self):
        video = self.video()
        pin_video(self.admin, video.pk)
        _, second = self.contend(lambda: save_video(self.admin, {"published": False}, video.pk),
                                 lambda: pin_video(self.admin, video.pk))
        self.assertEqual(second, "pin_requires_published")
        self.assertFalse(VideoPinSlot.objects.filter(video=video).exists())

    def test_pin_then_delete_clears_assignment(self):
        video = self.video()
        self.contend(lambda: pin_video(self.admin, video.pk), lambda: delete_video(self.admin, video.pk))
        self.assertFalse(Video.objects.filter(pk=video.pk).exists())
        self.assertFalse(VideoPinSlot.objects.exclude(video=None).exists())

    def test_reader_never_sees_intermediate_empty_restrictions(self):
        video = self.video(visibility_rules=[{"user_id": self.user.pk}])
        held, release = Event(), Event()
        original_bulk_create = VideoVisibilityRule.objects.bulk_create

        def paused_insert(rules):
            held.set()  # The writer has deleted old rules, but has not committed.
            if not release.wait(10):
                raise TimeoutError("Reader did not release writer")
            return original_bulk_create(rules)

        def writer():
            try:
                with patch("videos.services.VideoVisibilityRule.objects.bulk_create", side_effect=paused_insert):
                    save_video(self.admin, {
                        "title_translations": {"de": "Changed"},
                        "visibility_rules": [{"group_id": self.group.pk}],
                    }, video.pk)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(writer)
            try:
                self.assertTrue(held.wait(10))
                self.assertFalse(visible_videos(AnonymousUser()).filter(pk=video.pk).exists())
                self.assertEqual(visible_videos(self.user).get(pk=video.pk).title_translations, {"de": "Titel"})
            finally:
                release.set()
            future.result(timeout=15)
        self.assertFalse(visible_videos(self.user).filter(pk=video.pk).exists())
        self.assertFalse(visible_videos(AnonymousUser()).filter(pk=video.pk).exists())
        self.assertEqual(Video.objects.get(pk=video.pk).title_translations, {"de": "Changed"})

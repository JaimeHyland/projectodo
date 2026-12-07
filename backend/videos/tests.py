from datetime import date, datetime, timedelta, timezone as dt_timezone
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser, Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import SimpleTestCase, TestCase

from .models import Video, VideoPinSlot, VideoVisibilityRule
from .services import delete_video, pin_video, save_video, unpin_video, visible_videos
from .validation import youtube_id

NOW = datetime(2030, 6, 10, 12, tzinfo=dt_timezone.utc)
DAY = date(2030, 6, 10)
ID = "dQw4w9WgXcQ"


class YouTubeTests(SimpleTestCase):
    def test_supported_urls_and_raw_ids(self):
        for value in (ID, f"https://youtu.be/{ID}?t=30", f"https://www.youtube.com/watch?v={ID}&t=30",
                      f"https://m.youtube.com/watch?v={ID}", f"https://youtube.com/shorts/{ID}",
                      f"https://www.youtube.com/embed/{ID}", f"https://youtube.com/live/{ID}",
                      f"https://www.youtube-nocookie.com/embed/{ID}"):
            with self.subTest(value=value):
                self.assertEqual(youtube_id(value), ID)

    def test_rejects_html_bad_hosts_and_invalid_ids(self):
        for value in (None, 42, "short", "a" * 12, "a" * 10 + "!", f'<iframe src="https://youtube.com/embed/{ID}">',
                      f"https://evil.test/watch?v={ID}", f"https://youtube.com.evil.test/watch?v={ID}",
                      f"https://youtube.com@evil.test/watch?v={ID}", f"https://evil@youtube.com/watch?v={ID}",
                      f"http://youtube.com/watch?v={ID}", f"//youtube.com/embed/{ID}",
                      f"https://youtube.com:444/embed/{ID}", f"https://youtu.be/{ID}/extra",
                      f"https://youtube.com/watch?v={ID}&v={ID}", f"https://youtu.be/{ID}#bad",
                      "https://youtube.com/watch", "javascript:alert(1)"):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                youtube_id(value)


class VideoFixture:
    def setUp(self):
        super().setUp()
        self.user = get_user_model().objects.create_user(username="viewer")
        self.other = get_user_model().objects.create_user(username="other")
        self.admin = get_user_model().objects.create_user(username="manager")
        self.admin.groups.add(Group.objects.get_or_create(name="webmaster")[0])
        self.superuser = get_user_model().objects.create_user(username="root", is_superuser=True)
        self.group = Group.objects.create(name="future-audience")
        self.clock = patch("videos.services.timezone.now", return_value=NOW)
        self.clock.start()
        self.addCleanup(self.clock.stop)

    def video(self, **data):
        return save_video(self.admin, {"youtube_id": ID, "title_translations": {"de": "Titel"},
                                       "published": True, **data})

    def rule(self, video, **data):
        return VideoVisibilityRule.objects.create(video=video, **data)

    def ids(self, user=None):
        return list(visible_videos(user or AnonymousUser()).values_list("pk", flat=True))

    def assert_code(self, code, operation, *args, **kwargs):
        with self.assertRaises(ValidationError) as caught:
            operation(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)


class EligibilityTests(VideoFixture, TestCase):
    def test_drafts_hidden_and_public_available_to_anonymous(self):
        self.video(published=False)
        public = self.video()
        self.assertEqual(self.ids(), [public.pk])

    def test_availability_inclusive_and_unbounded_for_public_and_restricted(self):
        for restricted in (False, True):
            for start, end, expected in (
                (DAY, DAY, True), (None, None, True), (None, DAY, True), (DAY, None, True),
                (DAY + timedelta(days=1), None, False), (None, DAY - timedelta(days=1), False),
            ):
                with self.subTest(restricted=restricted, start=start, end=end):
                    video = self.video(available_from=start, available_until=end)
                    if restricted:
                        self.rule(video, user=self.user)
                    self.assertEqual(video.pk in self.ids(self.user), expected)
                    self.assertEqual(video.pk in self.ids(), expected and not restricted)

    def test_no_end_remains_available_until_explicit_unpublication(self):
        video = self.video(available_from=DAY)
        with patch("videos.services.timezone.now", return_value=NOW + timedelta(days=4000)):
            self.assertIn(video.pk, self.ids())
            video.refresh_from_db()
            self.assertTrue(video.published)
            save_video(self.admin, {"published": False}, video.pk)
            self.assertNotIn(video.pk, self.ids())

    def test_individual_group_or_and_nonmatching_access(self):
        video = self.video()
        self.rule(video, user=self.user)
        self.rule(video, group=self.group)
        self.assertEqual(self.ids(), [])
        self.assertEqual(self.ids(self.user), [video.pk])
        self.assertEqual(self.ids(self.other), [])
        self.other.groups.add(self.group)
        self.assertEqual(self.ids(self.other), [video.pk])
        self.other.groups.remove(self.group)
        self.assertEqual(self.ids(self.other), [])

    def test_future_and_expired_rules_never_make_video_public(self):
        video = self.video()
        self.rule(video, user=self.user, ends_on=DAY - timedelta(days=1))
        self.rule(video, group=self.group, starts_on=DAY + timedelta(days=1))
        self.user.groups.add(self.group)
        self.assertEqual(self.ids(self.user), [])
        self.assertEqual(self.ids(), [])
        self.rule(video, user=self.user, starts_on=DAY, ends_on=DAY)
        self.assertEqual(self.ids(self.user), [video.pk])

    def test_restrictions_cannot_override_publication(self):
        video = self.video(published=False)
        self.rule(video, user=self.user)
        self.assertEqual(self.ids(self.user), [])

    def test_overlapping_rules_are_unique_before_pagination(self):
        self.user.groups.add(self.group)
        videos = [self.video() for _ in range(21)]
        for video in videos:
            self.rule(video, user=self.user)
            self.rule(video, user=self.user)
            self.rule(video, group=self.group)
        queryset = visible_videos(self.user)
        with self.assertNumQueries(1):
            ids = list(queryset.values_list("pk", flat=True))
        self.assertEqual(len(ids), len(set(ids)))
        pages = Paginator(queryset, 20)
        self.assertEqual((pages.count, len(pages.page(1)), len(pages.page(2))), (21, 20, 1))

    def test_management_privilege_does_not_bypass_audience(self):
        video = self.video()
        self.rule(video, user=self.user)
        self.assertEqual(self.ids(self.admin), [])
        self.assertEqual(self.ids(self.superuser), [])

    def test_inactive_user_cannot_use_restrictions(self):
        video = self.video()
        self.rule(video, user=self.user)
        self.user.is_active = False
        self.assertEqual(self.ids(self.user), [])

    def test_berlin_midnight_and_dst_dates(self):
        video = self.video(available_from=DAY, available_until=DAY)
        self.rule(video, user=self.user, starts_on=DAY, ends_on=DAY)
        for instant, expected in (
            (datetime(2030, 6, 9, 21, 59, tzinfo=dt_timezone.utc), False),
            (datetime(2030, 6, 9, 22, tzinfo=dt_timezone.utc), True),
            (datetime(2030, 6, 10, 21, 59, tzinfo=dt_timezone.utc), True),
            (datetime(2030, 6, 10, 22, tzinfo=dt_timezone.utc), False),
        ):
            with self.subTest(instant=instant), patch("videos.services.timezone.now", return_value=instant):
                self.assertEqual(video.pk in self.ids(self.user), expected)
        dst = date(2030, 3, 31)
        video = self.video(available_from=dst, available_until=dst)
        for hour in (0, 1, 2, 20):
            instant = datetime(2030, 3, 31, hour, tzinfo=dt_timezone.utc)
            with patch("videos.services.timezone.now", return_value=instant):
                self.assertIn(video.pk, self.ids())


class ManagementTests(VideoFixture, TestCase):
    def test_initial_migration_seeds_exactly_three_empty_slots(self):
        self.assertEqual(list(VideoPinSlot.objects.order_by("number").values_list(
            "number", "video_id", "expires_on")), [(1, None, None), (2, None, None), (3, None, None)])

    def test_defaults_and_creator_and_youtube_normalization(self):
        video = save_video(self.admin, {"youtube_id": f"https://youtu.be/{ID}", "title_translations": {"es": "Hola"}})
        self.assertFalse(video.published)
        self.assertIsNone(video.published_at)
        self.assertEqual(video.created_by, self.admin)
        self.assertEqual(video.youtube_id, ID)
        self.assertEqual(video.title_translations, {"es": "Hola"})
        self.assertEqual(video.description_translations, {})

    def test_publication_idempotence_and_unpublication(self):
        video = self.video()
        stamp = video.published_at
        with patch("videos.services.timezone.now", return_value=NOW + timedelta(days=1)):
            video = save_video(self.admin, {"published": True}, video.pk)
            self.assertEqual(video.published_at, stamp)
            video = save_video(self.admin, {"published": False}, video.pk)
            self.assertIsNone(video.published_at)
            video = save_video(self.admin, {"published": True}, video.pk)
            self.assertGreater(video.published_at, stamp)

    def test_translations_optional_languages_no_fallback_or_merge(self):
        video = self.video(title_translations={"de": "Deutsch"})
        video = save_video(self.admin, {"title_translations": {"es": "Espanol"}}, video.pk)
        self.assertEqual(video.title_translations, {"es": "Espanol"})
        for invalid in ({}, {"de": ""}, {"de": " "}, {"fr": "Bonjour"}, {"en": 42}, {"de": "x" * 501}, None):
            with self.subTest(value=invalid), self.assertRaises(ValidationError):
                self.video(title_translations=invalid)
        for invalid in ({"de": "x" * 20001}, {"de": 42}, {"en": "\x00"}):
            with self.subTest(value=invalid), self.assertRaises(ValidationError):
                self.video(description_translations=invalid)

    def test_validate_periods_targets_and_payloads(self):
        for data in ({"available_from": DAY, "available_until": DAY - timedelta(days=1)},
                     {"available_from": "not-date"}, {"published": "false"}, {"created_by": self.other.pk},
                     {"visibility_rules": [{"user_id": self.user.pk, "group_id": self.group.pk}]},
                     {"visibility_rules": [{}]}, {"visibility_rules": [{"user_id": True}]},
                     {"visibility_rules": [{"group_id": 999999}]},
                     {"visibility_rules": [{"user_id": self.user.pk, "starts_on": DAY,
                                            "ends_on": DAY - timedelta(days=1)}]}):
            with self.subTest(data=data), self.assertRaises(ValidationError):
                self.video(**data)

    def test_db_constraints_reject_invalid_targets_dates_slots_and_duplicate_pins(self):
        video = self.video()
        operations = [
            lambda: VideoVisibilityRule.objects.create(video=video),
            lambda: VideoVisibilityRule.objects.create(video=video, user=self.user, group=self.group),
            lambda: VideoVisibilityRule.objects.create(video=video, user=self.user, starts_on=DAY,
                                                       ends_on=DAY - timedelta(days=1)),
            lambda: Video.objects.filter(pk=video.pk).update(
                available_from=DAY, available_until=DAY - timedelta(days=1)),
            lambda: Video.objects.filter(pk=video.pk).update(published=False),
            lambda: VideoPinSlot.objects.create(number=4),
            lambda: VideoPinSlot.objects.filter(number=1).update(expires_on=DAY),
        ]
        for operation in operations:
            with self.assertRaises(IntegrityError), transaction.atomic():
                operation()
        pin_video(self.admin, video.pk)
        with self.assertRaises(IntegrityError), transaction.atomic():
            VideoPinSlot.objects.filter(number=2).update(video=video)

    def test_target_deletion_is_protected(self):
        video = self.video()
        self.rule(video, user=self.user)
        self.rule(video, group=self.group)
        for target in (self.user, self.group):
            with self.assertRaises(ProtectedError):
                target.delete()
        self.assertEqual(video.visibility_rules.count(), 2)

    def test_atomic_update_restores_video_and_rules_after_failure(self):
        video = self.video(visibility_rules=[{"user_id": self.user.pk}])
        for changes in (
            {"title_translations": {"de": "Changed"}, "visibility_rules": [{}]},
            {"published": False, "visibility_rules": "bad"},
        ):
            with self.assertRaises(ValidationError):
                save_video(self.admin, changes, video.pk)
            video.refresh_from_db()
            self.assertTrue(video.published)
            self.assertEqual(video.title_translations, {"de": "Titel"})
            self.assertEqual(list(video.visibility_rules.values_list("user_id", flat=True)), [self.user.pk])
            self.assertEqual(self.ids(), [])
        with patch("videos.services.VideoVisibilityRule.objects.bulk_create", side_effect=ValidationError("failed")):
            with self.assertRaises(ValidationError):
                save_video(self.admin, {"visibility_rules": [{"group_id": self.group.pk}]}, video.pk)
        self.assertEqual(list(video.visibility_rules.values_list("user_id", flat=True)), [self.user.pk])

    def test_intentional_last_rule_removal_makes_published_video_public(self):
        video = self.video(visibility_rules=[{"user_id": self.user.pk}])
        save_video(self.admin, {"visibility_rules": []}, video.pk)
        self.assertEqual(self.ids(), [video.pk])

    def test_management_permissions_apply_to_all_services(self):
        video = self.video()
        operations = [lambda actor: save_video(actor, {}, video.pk), lambda actor: delete_video(actor, video.pk),
                      lambda actor: pin_video(actor, video.pk), lambda actor: unpin_video(actor, video.pk)]
        self.admin.is_active = False
        for actor in (None, AnonymousUser(), self.user, self.admin):
            for operation in operations:
                with self.subTest(actor=actor), self.assertRaises(PermissionDenied):
                    operation(actor)
        self.assertTrue(save_video(self.superuser, {"published": True}, video.pk).published)


class PinningTests(VideoFixture, TestCase):
    def test_three_pins_fourth_rejected_replacement_move_and_unpin(self):
        videos = [self.video() for _ in range(4)]
        for number, video in enumerate(videos[:3], 1):
            self.assertEqual(pin_video(self.admin, video.pk).number, number)
        self.assert_code("pin_limit", pin_video, self.admin, videos[3].pk)
        self.assertEqual(pin_video(self.admin, videos[0].pk).number, 1)
        pin_video(self.admin, videos[3].pk, slot_number=2)
        pin_video(self.admin, videos[0].pk, slot_number=3)
        self.assertIsNone(VideoPinSlot.objects.get(number=1).video_id)
        self.assertEqual(VideoPinSlot.objects.filter(video=videos[0]).count(), 1)
        unpin_video(self.admin, videos[0].pk)
        unpin_video(self.admin, videos[0].pk)
        self.assertFalse(VideoPinSlot.objects.filter(video=videos[0]).exists())

    def test_only_published_videos_can_be_pinned_and_invalid_arguments(self):
        video = self.video(published=False)
        self.assert_code("pin_requires_published", pin_video, self.admin, video.pk)
        for slot in (True, 0, 4, "1"):
            self.assert_code("invalid_pin_slot", pin_video, self.admin, video.pk, slot_number=slot)
        self.assert_code("pin_expiry_past", pin_video, self.admin, video.pk, expires_on=DAY - timedelta(days=1))
        self.assert_code("invalid_date", pin_video, self.admin, video.pk, expires_on=NOW)

    def test_expiry_inclusive_permanent_and_expired_slot_reuse(self):
        first, permanent, replacement = [self.video() for _ in range(3)]
        pin_video(self.admin, first.pk, expires_on=DAY)
        pin_video(self.admin, permanent.pk)
        self.assertTrue(visible_videos(AnonymousUser()).get(pk=first.pk).is_pinned)
        with patch("videos.services.timezone.now", return_value=NOW + timedelta(days=1)):
            self.assertFalse(visible_videos(AnonymousUser()).get(pk=first.pk).is_pinned)
            self.assertTrue(visible_videos(AnonymousUser()).get(pk=permanent.pk).is_pinned)
            self.assertEqual(pin_video(self.admin, replacement.pk).number, 1)

    def test_pin_expiry_uses_berlin_date_not_utc(self):
        video = self.video()
        pin_video(self.admin, video.pk, expires_on=DAY)
        for hour, expected in ((21, True), (22, False)):
            instant = datetime(2030, 6, 10, hour, tzinfo=dt_timezone.utc)
            with patch("videos.services.timezone.now", return_value=instant):
                self.assertEqual(visible_videos(AnonymousUser()).get(pk=video.pk).is_pinned, expected)

    def test_unpublish_and_delete_clear_video_and_expiry(self):
        for action in (lambda video: save_video(self.admin, {"published": False}, video.pk),
                       lambda video: delete_video(self.admin, video.pk)):
            video = self.video()
            pin_video(self.admin, video.pk, expires_on=DAY)
            action(video)
            self.assertEqual(list(VideoPinSlot.objects.values_list("video_id", "expires_on")), [(None, None)] * 3)

    def test_pins_never_override_audience_or_availability(self):
        restricted = self.video(visibility_rules=[{"user_id": self.user.pk}])
        future = self.video(available_from=DAY + timedelta(days=1))
        expired = self.video(available_until=DAY - timedelta(days=1))
        for video in (restricted, future, expired):
            pin_video(self.admin, video.pk)
        self.assertEqual(self.ids(), [])
        self.assertEqual(self.ids(self.user), [restricted.pk])

    def test_order_is_pinned_then_publication_then_id_not_slot(self):
        videos = [self.video() for _ in range(4)]
        videos.sort(key=lambda video: video.pk, reverse=True)
        pin_video(self.admin, videos[1].pk, slot_number=3)
        pin_video(self.admin, videos[2].pk, slot_number=1)
        self.assertEqual(self.ids(), [videos[1].pk, videos[2].pk, videos[0].pk, videos[3].pk])
        Video.objects.filter(pk=videos[3].pk).update(published_at=NOW + timedelta(seconds=1))
        self.assertEqual(self.ids(), [videos[1].pk, videos[2].pk, videos[3].pk, videos[0].pk])

    def test_permanent_slots_cannot_be_deleted(self):
        operations = (lambda: VideoPinSlot.objects.get(number=1).delete(), lambda: VideoPinSlot.objects.all().delete())
        for operation in operations:
            with self.assertRaises(ValidationError) as caught, transaction.atomic():
                operation()
            self.assertEqual(caught.exception.code, "permanent_pin_slots")
        self.assertEqual(VideoPinSlot.objects.count(), 3)

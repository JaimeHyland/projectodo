import json

from django.contrib.auth.models import AnonymousUser
from django.test import Client, TestCase

from .models import Video, VideoPinSlot
from .tests import DAY, ID, VideoFixture

BASE = "/api/videos/"


class VideoAPITests(VideoFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client(enforce_csrf_checks=True)
        self.client.get(BASE)

    def send(self, method, path, data=None, csrf=True):
        headers = {"HTTP_X_CSRFTOKEN": self.client.cookies["csrftoken"].value} if csrf else {}
        return getattr(self.client, method)(path, json.dumps(data), content_type="application/json", **headers)

    def action(self, video, action, **data):
        return self.send("post", f"{BASE}admin/{video.pk}/actions/", {"action": action, **data})

    def test_anonymous_list_and_detail_are_filtered_and_private(self):
        public = self.video()
        restricted = self.video(visibility_rules=[{"user_id": self.user.pk}])
        draft = self.video(published=False)
        result = self.client.get(BASE)
        self.assertEqual(result.status_code, 200)
        self.assertEqual([row["id"] for row in result.json()["videos"]], [str(public.pk)])
        self.assertEqual(self.client.get(f"{BASE}{public.pk}/").status_code, 200)
        for video in (restricted, draft):
            self.assertEqual(self.client.get(f"{BASE}{video.pk}/").status_code, 404)
        self.assertEqual(result["Cache-Control"], "private, no-store")
        self.assertIn("Cookie", result["Vary"])
        for key in ("visibility_rules", "created_by", "published", "available_until", "pin_slot"):
            self.assertNotIn(key, result.json()["videos"][0])

    def test_matching_session_and_unique_paginated_api_results(self):
        self.user.groups.add(self.group)
        for _ in range(21):
            self.video(visibility_rules=[{"user_id": self.user.pk}, {"group_id": self.group.pk}])
        self.client.force_login(self.user)
        first = self.client.get(BASE).json()
        second = self.client.get(BASE + "?page=2").json()
        ids = [row["id"] for row in first["videos"] + second["videos"]]
        self.assertEqual((first["count"], first["pages"], len(ids), len(set(ids))), (21, 2, 21, 21))

    def test_management_endpoints_deny_anonymous_and_ordinary_users(self):
        video = self.video()
        for actor in (AnonymousUser(), self.user):
            if actor.is_authenticated:
                self.client.force_login(actor)
            operations = [
                lambda: self.client.get(BASE + "admin/"),
                lambda: self.client.get(BASE + "admin/audience-options/"),
                lambda: self.client.get(f"{BASE}admin/{video.pk}/"),
                lambda: self.send("post", BASE + "admin/", {}),
                lambda: self.send("patch", f"{BASE}admin/{video.pk}/", {}),
                lambda: self.send("delete", f"{BASE}admin/{video.pk}/"),
                lambda: self.action(video, "pin"),
            ]
            for operation in operations:
                self.assertEqual(operation().status_code, 403)

    def test_webmaster_and_superuser_manage_drafts_without_public_bypass(self):
        video = self.video(visibility_rules=[{"user_id": self.user.pk}])
        draft = self.video(published=False)
        for actor in (self.admin, self.superuser):
            self.client.force_login(actor)
            self.assertEqual(self.client.get(BASE + "admin/").json()["count"], 2)
            self.assertEqual(self.client.get(f"{BASE}admin/{draft.pk}/").status_code, 200)
            self.assertEqual(self.client.get(BASE).json()["count"], 0)
            self.assertEqual(self.client.get(f"{BASE}{video.pk}/").status_code, 404)

    def test_create_update_publish_pin_unpublish_and_delete(self):
        self.client.force_login(self.admin)
        result = self.send("post", BASE + "admin/", {
            "youtube_id": f"https://youtu.be/{ID}", "title_translations": {"de": "Titel"},
            "visibility_rules": [{"group_id": self.group.pk, "starts_on": DAY.isoformat()}],
        })
        self.assertEqual(result.status_code, 201, result.content)
        video = Video.objects.get(pk=result.json()["id"])
        self.assertFalse(video.published)
        updated = self.send("patch", f"{BASE}admin/{video.pk}/", {
            "title_translations": {"de": "Neu", "es": "Nuevo"}, "visibility_rules": [],
        })
        self.assertEqual(updated.status_code, 200, updated.content)
        self.assertEqual(self.action(video, "publish").status_code, 200)
        self.assertEqual(self.action(video, "pin", expires_on=DAY.isoformat()).status_code, 200)
        self.assertTrue(self.client.get(BASE).json()["videos"][0]["is_pinned"])
        self.assertEqual(self.action(video, "unpin").status_code, 200)
        self.assertEqual(self.action(video, "pin").status_code, 200)
        self.assertEqual(self.action(video, "unpublish").status_code, 200)
        self.assertEqual(self.client.get(BASE).json()["count"], 0)
        self.assertFalse(VideoPinSlot.objects.filter(video=video).exists())
        self.assertEqual(self.send("delete", f"{BASE}admin/{video.pk}/").status_code, 200)
        self.assertFalse(Video.objects.filter(pk=video.pk).exists())

    def test_csrf_required_for_every_management_mutation(self):
        video = self.video()
        self.client.force_login(self.admin)
        for method, path, data in (
            ("post", BASE + "admin/", {}), ("patch", f"{BASE}admin/{video.pk}/", {}),
            ("delete", f"{BASE}admin/{video.pk}/", None),
            ("post", f"{BASE}admin/{video.pk}/actions/", {"action": "pin"}),
        ):
            self.assertEqual(self.send(method, path, data, csrf=False).status_code, 403)

    def test_translation_output_only_supplied_languages_and_german_first(self):
        video = self.video(title_translations={"es": "Hola", "de": "Hallo"},
                           description_translations={"de": "Beschreibung"})
        data = self.client.get(f"{BASE}{video.pk}/").json()
        self.assertEqual(data["languages"], ["de", "es"])
        self.assertEqual(list(data["title_translations"]), ["de", "es"])
        self.assertEqual(data["description_translations"], {"de": "Beschreibung"})
        video = self.video(title_translations={"de": "Allein"})
        data = self.client.get(f"{BASE}{video.pk}/").json()
        self.assertEqual(data["languages"], ["de"])
        self.assertEqual(data["title_translations"], {"de": "Allein"})

    def test_audience_options_dynamic_and_minimal(self):
        self.client.force_login(self.admin)
        data = self.client.get(BASE + "admin/audience-options/").json()
        self.assertIn({"id": self.group.pk, "name": self.group.name}, data["groups"])
        self.assertEqual(set(data["users"][0]), {"id", "username"})

    def test_invalid_update_preserves_restrictions_and_video(self):
        video = self.video(visibility_rules=[{"user_id": self.user.pk}])
        self.client.force_login(self.admin)
        result = self.send("patch", f"{BASE}admin/{video.pk}/", {
            "title_translations": {"de": "Changed"}, "visibility_rules": [{}],
        })
        self.assertEqual(result.status_code, 400)
        video.refresh_from_db()
        self.assertEqual(video.title_translations, {"de": "Titel"})
        self.assertEqual(video.visibility_rules.count(), 1)

    def test_bad_json_unknown_fields_actions_and_pagination(self):
        self.client.force_login(self.admin)
        video = self.video()
        for data in ({"iframe": "<iframe>"}, [], None, {"published": 1}):
            self.assertEqual(self.send("post", BASE + "admin/", data).status_code, 400)
        for data in ({"action": []}, {"action": {}}, {"action": "unknown"}, {"action": "pin", "slot": True}):
            self.assertEqual(self.send("post", f"{BASE}admin/{video.pk}/actions/", data).status_code, 400)
        for page, status in (("0", 400), ("bad", 400), ("2", 404)):
            self.assertEqual(self.client.get(BASE + "?page=" + page).status_code, status)
        result = self.client.post(BASE + "admin/", "{", content_type="application/json",
                                  HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value)
        self.assertEqual(result.status_code, 400)

    def test_unsupported_methods_and_no_slot_delete_endpoint(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.send("post", BASE, {}).status_code, 405)
        self.assertEqual(self.send("delete", BASE + "admin/slots/1/").status_code, 404)

import json
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core import mail
from django.test import Client, TransactionTestCase
from django.utils import timezone

from .models import GuestbookEntry, GuestbookPinSlot, GuestbookUserLimit
from .services import BERLIN, submit_greeting

BASE = "/api/guestbook/"


class GuestbookAPITests(TransactionTestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="visitor", email="never-public@example.test")
        self.other = get_user_model().objects.create_user(username="other")
        self.admin = get_user_model().objects.create_user(username="webmaster")
        self.admin.groups.add(Group.objects.get_or_create(name="webmaster")[0])
        for number in (1, 2, 3):
            GuestbookPinSlot.objects.get_or_create(number=number)
        self.client = Client(enforce_csrf_checks=True)
        self.client.get(BASE + "entries/")

    def csrf(self):
        return {"HTTP_X_CSRFTOKEN": self.client.cookies["csrftoken"].value}

    def action(self, entry, action, **data):
        return self.client.post(BASE + f"admin/{entry.pk}/", json.dumps({"action": action, **data}),
                                content_type="application/json", **self.csrf())

    def entry(self, *, status="PENDING", **values):
        return GuestbookEntry.objects.create(author=self.user, text="hello <script>alert(1)</script>", status=status,
                                             published_at=timezone.now() if status == "PUBLISHED" else None, **values)

    def submit(self, **data):
        return self.client.post(BASE + "entries/", json.dumps({"text": "Original greeting", **data}),
                                content_type="application/json", **self.csrf())

    def test_public_response_is_published_only_and_strictly_restricted(self):
        self.entry()
        published = self.entry(status="PUBLISHED")
        result = self.client.get(BASE + "entries/")
        self.assertEqual(result.status_code, 200)
        rows = result.json()["entries"]
        self.assertEqual([row["id"] for row in rows], [str(published.pk)])
        self.assertEqual(set(rows[0]), {"id", "username", "text", "created_at", "is_pinned"})
        self.assertIn("&lt;script&gt;", rows[0]["text"])  # Legacy text remains literal.
        self.assertNotIn(self.user.email, result.content.decode())
        self.assertIn("no-store", result["Cache-Control"])

    def test_submission_requires_session_and_csrf_and_starts_pending(self):
        self.assertEqual(self.submit().status_code, 403)
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(BASE + "entries/", '{"text":"no token"}',
                                          content_type="application/json").status_code, 403)
        result = self.submit()
        self.assertEqual((result.status_code, result.json()), (201, {"ok": True, "status": "PENDING"}))
        entry = GuestbookEntry.objects.get()
        self.assertEqual((entry.status, entry.text, entry.author), ("PENDING", "Original greeting", self.user))
        anonymous = Client()
        self.assertEqual(anonymous.get(BASE + "entries/").json()["entries"], [])
        self.client.force_login(self.admin)
        self.assertEqual(self.action(entry, "publish").status_code, 200)
        self.assertEqual(anonymous.get(BASE + "entries/").json()["entries"][0]["id"], str(entry.pk))
        self.assertEqual(self.action(entry, "unpublish").status_code, 200)
        self.assertEqual(anonymous.get(BASE + "entries/").json()["entries"], [])
        self.assertEqual(self.action(entry, "delete").status_code, 200)
        self.assertFalse(GuestbookEntry.objects.exists())

    def test_all_admin_actions_require_webmaster_and_csrf(self):
        entry = self.entry()
        for user in (None, self.user):
            if user:
                self.client.force_login(user)
            self.assertEqual(self.client.get(BASE + "admin/").status_code, 403)
            for action in ("publish", "pending", "unpublish", "delete", "pin", "unpin"):
                self.assertEqual(self.action(entry, action).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(BASE + "admin/").status_code, 200)
        self.assertEqual(self.client.post(BASE + f"admin/{entry.pk}/", '{"action":"publish"}',
                                          content_type="application/json").status_code, 403)
        entry.refresh_from_db()
        self.assertEqual(entry.status, "PENDING")

    def test_admin_responses_and_filters_include_moderation_metadata(self):
        entry = submit_greeting(self.user, "greeting")
        self.client.force_login(self.admin)
        result = self.client.get(BASE + "admin/?status=PENDING")
        self.assertEqual(result.status_code, 200)
        row = result.json()["entries"][0]
        self.assertEqual(row["status"], "PENDING")
        self.assertEqual(set(row), {"id", "username", "text", "created_at", "is_pinned", "status",
                                    "pin_slot", "pin_expires_on"})
        self.assertNotIn(self.user.email, result.content.decode())
        self.assertEqual(self.client.get(BASE + "admin/?status=PUBLISHED").json()["entries"], [])
        self.action(entry, "publish")
        self.assertEqual(self.client.get(BASE + "admin/?status=PUBLISHED").json()["entries"][0]["id"], str(entry.pk))

    def test_pins_expiry_replacement_and_public_order(self):
        old = self.entry(status="PUBLISHED", created_at=timezone.now() - timedelta(days=1))
        new = [self.entry(status="PUBLISHED") for _ in range(3)]
        self.client.force_login(self.admin)
        expiry = timezone.now().astimezone(BERLIN).date()
        self.assertEqual(self.action(old, "pin", expires_on=expiry.isoformat()).status_code, 200)
        self.assertEqual(self.action(new[0], "pin").status_code, 200)
        self.assertEqual(self.action(new[1], "pin").status_code, 200)
        result = self.action(new[2], "pin")
        self.assertEqual((result.status_code, result.json()["error"]), (400, "pin_limit"))
        rows = self.client.get(BASE + "entries/").json()["entries"]
        self.assertEqual([row["is_pinned"] for row in rows], [True, True, True, False])
        self.assertIn(str(old.pk), [row["id"] for row in rows[:3]])
        self.assertEqual(self.action(new[2], "pin", slot=1).status_code, 200)
        self.assertFalse(GuestbookPinSlot.objects.filter(entry=old).exists())
        self.assertEqual(self.action(new[2], "unpin").status_code, 200)
        self.assertEqual(self.action(old, "pin", expires_on=(expiry - timedelta(days=1)).isoformat()).json()["error"], "pin_expiry_past")
        self.assertEqual(self.action(old, "pin", slot=4).status_code, 400)
        self.assertEqual(self.action(old, "unpublish").status_code, 200)
        self.assertEqual(self.action(old, "pin").json()["error"], "pin_requires_published")

    def test_pagination_and_input_errors_are_bounded(self):
        for _ in range(21):
            self.entry(status="PUBLISHED")
        result = self.client.get(BASE + "entries/").json()
        self.assertEqual((len(result["entries"]), result["pages"]), (20, 2))
        self.assertEqual(len(self.client.get(BASE + "entries/?page=2").json()["entries"]), 1)
        for page in ("-1", "abc", "0"):
            self.assertEqual(self.client.get(BASE + "entries/?page=" + page).status_code, 400)
        self.assertEqual(self.client.get(BASE + "entries/?page=3").status_code, 404)
        self.client.force_login(self.user)
        self.assertEqual(self.submit(text="   ").json()["error"], "invalid_text")
        self.assertEqual(self.submit(text="a" * 2001).json()["error"], "invalid_text")
        for body in ("[]", "null", "{", "{}", '{"text":"ok","extra":true}', '"text"', '{"text":null}'):
            self.assertEqual(self.client.post(BASE + "entries/", body, content_type="application/json",
                                              **self.csrf()).status_code, 400)
        self.assertEqual(self.client.post(BASE + "entries/", {"text": "multipart"}, **self.csrf()).status_code, 400)
        self.assertEqual(self.client.post(BASE + "entries/", "x" * (128 * 1024 + 1), content_type="application/json",
                                          **self.csrf()).status_code, 400)
        self.assertEqual(self.submit(text="\U0001f600" * 2000).status_code, 201)
        self.client.force_login(self.admin)
        entry = GuestbookEntry.objects.first()
        for body in ("[]", "null", "{", '{"action":"unknown"}', '{"action":"pin","expires_on":123}'):
            self.assertEqual(self.client.post(BASE + f"admin/{entry.pk}/", body, content_type="application/json", **self.csrf()).status_code, 400)
        self.assertEqual(self.client.get(BASE + "admin/?status=UNKNOWN").status_code, 400)

    def test_submission_quota_has_stable_code(self):
        self.client.force_login(self.user)
        GuestbookUserLimit.objects.create(user=self.user, accepted_at=[timezone.now()] * 5)
        result = self.submit()
        self.assertEqual((result.status_code, result.json()["error"]), (429, "submission_limit"))


    def test_html_is_cleaned_before_storage_and_in_public_and_admin_responses(self):
        self.client.force_login(self.user)
        result = self.submit(text='<p><strong>Greeting</strong><script>alert(1)</script>'
                             '<a href="javascript:alert(1)" onclick="bad()">link</a></p>')
        self.assertEqual(result.status_code, 201)
        entry = GuestbookEntry.objects.get()
        self.assertTrue(entry.text_is_html)
        self.assertIn('<strong>Greeting</strong>', entry.text)
        for value in ('script', 'onclick', 'javascript:', 'alert(1)'):
            self.assertNotIn(value, entry.text)
        # A direct database write must not bypass either display boundary.
        GuestbookEntry.objects.filter(pk=entry.pk).update(text='<p onclick=x>Review<strong>safely</strong></p>')
        self.client.force_login(self.admin)
        admin_html = self.client.get(BASE + 'admin/').json()['entries'][0]['text']
        self.assertEqual(admin_html, '<p>Review<strong>safely</strong></p>')
        self.assertEqual(self.action(entry, 'publish').status_code, 200)
        public_html = Client().get(BASE + 'entries/').json()['entries'][0]['text']
        self.assertEqual(public_html, admin_html)

    def test_legacy_markup_is_escaped_in_moderation_too(self):
        entry = self.entry()
        self.assertFalse(entry.text_is_html)
        self.client.force_login(self.admin)
        html = self.client.get(BASE + 'admin/').json()['entries'][0]['text']
        self.assertIn('&lt;script&gt;', html)
        self.assertNotIn('<script>', html)

    def test_submit_publish_and_delete_send_no_email(self):
        self.client.force_login(self.user)
        self.assertEqual(self.submit().status_code, 201)
        self.assertEqual(mail.outbox, [])
        entry = GuestbookEntry.objects.get()
        self.client.force_login(self.admin)
        self.assertEqual(self.action(entry, 'publish').status_code, 200)
        self.assertEqual(mail.outbox, [])
        self.assertEqual(self.action(entry, 'delete').status_code, 200)
        self.assertEqual(mail.outbox, [])

    def test_pending_count_is_global_and_updates_with_moderation(self):
        self.client.force_login(self.admin)
        url = BASE + 'admin/pending-count/'
        self.assertEqual(self.client.get(url).json(), {'pending_count': 0})
        first = self.entry()
        self.assertEqual(self.client.get(url).json(), {'pending_count': 1})
        second = self.entry()
        self.entry(status='PUBLISHED')
        self.assertEqual(self.client.get(url).json(), {'pending_count': 2})
        # A filter/page must not turn the global pending total into a row count.
        self.assertEqual(self.client.get(BASE + 'admin/?status=PUBLISHED').json()['pending_count'], 2)
        self.assertEqual(self.action(first, 'publish').json()['pending_count'], 1)
        self.assertEqual(self.action(second, 'delete').json()['pending_count'], 0)
        self.assertEqual(self.action(first, 'unpublish').json()['pending_count'], 1)
        self.assertEqual(self.action(first, 'pending').json()['pending_count'], 1)
        self.assertEqual(self.client.get(url).json(), {'pending_count': 1})

    def test_pending_count_is_private_and_never_part_of_public_responses(self):
        self.entry()
        self.entry(status='PUBLISHED')
        for actor in (None, self.user):
            if actor:
                self.client.force_login(actor)
            result = self.client.get(BASE + 'admin/pending-count/')
            self.assertEqual(result.status_code, 403)
            self.assertNotIn('pending_count', result.json())
            self.assertEqual(self.client.get(BASE + 'admin/').status_code, 403)
            public = self.client.get(BASE + 'entries/').json()
            self.assertEqual(set(public), {'entries', 'page', 'pages'})
            self.assertEqual(len(public['entries']), 1)
        self.assertEqual(set(self.submit().json()), {'ok', 'status'})

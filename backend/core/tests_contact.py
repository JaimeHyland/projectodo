import json
import smtplib
import ssl
from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from backend_project.email_backend.strato_email_backend import StratoEmailBackend
from user_accounts.views import send_verification_email
from .contact import client_key
from .models import ContactRateLimit

PAYLOAD = {"name": "A Visitor", "email": "visitor@example.com", "subject": "Lessons", "message": "Please send details."}


@override_settings(CONTACT_EMAIL_HOST_USER="contact@example.com", CONTACT_EMAIL_HOST_PASSWORD="test-only",
                   CONTACT_EMAIL_RECIPIENT="info@projectodo.de", CONTACT_TRUSTED_PROXY_HOPS=0)
class ContactTests(TestCase):
    def setUp(self):
        # All SMTP activity is intercepted. No real emails can be sent.
        self.smtp = patch("core.contact.StratoEmailBackend", autospec=True).start()
        self.addCleanup(patch.stopall)
        self.connection = self.smtp.return_value.__enter__.return_value
        self.connection.send_messages.return_value = 1

    def post(self, **changes):
        return self.client.post("/api/contact/", json.dumps({**PAYLOAD, **changes}), content_type="application/json")

    def test_success_uses_separate_smtp_and_authorized_sender(self):
        self.assertEqual(self.post().json(), {"ok": True})
        options = self.smtp.call_args.kwargs
        self.assertEqual(options["username"], "contact@example.com")
        self.assertEqual(options["password"], "test-only")
        self.assertTrue(options["strict_tls"])
        self.assertTrue(options["use_tls"])
        self.assertFalse(options["use_ssl"])
        self.assertEqual(options["timeout"], 5)
        message = self.connection.send_messages.call_args.args[0][0]
        self.assertEqual(message.from_email, "contact@example.com")
        self.assertEqual(message.to, ["info@projectodo.de"])
        self.assertEqual(message.reply_to, [PAYLOAD["email"]])
        self.assertIn(PAYLOAD["name"], message.body)

    def test_validation(self):
        for field in PAYLOAD:
            for value in ("", "   ", None, [], "x" * 5001):
                with self.subTest(field=field, value_type=type(value).__name__):
                    self.assertEqual(self.post(**{field: value}).status_code, 400)
        for field in ("name", "email", "subject"):
            for value in ("\r\nInjected: header", "ends-with-newline\n", "bad\x00value"):
                self.assertEqual(self.post(**{field: value}).status_code, 400)
        self.assertEqual(self.post(email="invalid").status_code, 400)
        self.assertEqual(self.post(name="a" * 101).status_code, 400)
        self.assertEqual(self.post(subject="a" * 201).status_code, 400)
        for body in ("[]", "null", "{", "x" * 40001):
            self.assertEqual(self.client.post("/api/contact/", body, content_type="application/json").status_code, 400)
        self.smtp.assert_not_called()

    def test_honeypot_is_silent_and_logs_no_contents(self):
        with self.assertLogs("core.contact", level="WARNING") as logs:
            result = self.post(hp_field="private-bot-content")
        self.assertEqual(result.json(), {"ok": True})
        self.assertNotIn("private-bot-content", str(logs.output))
        self.smtp.assert_not_called()
        self.assertFalse(ContactRateLimit.objects.exists())

    def test_rate_limit_shared_across_clients_and_expires(self):
        for _ in range(5):
            self.assertEqual(self.post().status_code, 200)
        other_client = Client()
        result = other_client.post("/api/contact/", json.dumps(PAYLOAD), content_type="application/json")
        self.assertEqual(result.status_code, 429)
        self.assertEqual(result["Retry-After"], "600")
        self.assertEqual(self.smtp.call_count, 5)
        row = ContactRateLimit.objects.get()
        self.assertNotIn("127.0.0.1", row.key)
        row.started_at = timezone.now() - timedelta(minutes=11)
        row.save()
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(ContactRateLimit.objects.get().count, 1)

    def test_proxy_headers_are_only_used_when_configured(self):
        from django.test import RequestFactory
        factory = RequestFactory()
        first = factory.post("/", REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR="198.51.100.1, 198.51.100.2")
        second = factory.post("/", REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR="198.51.100.3, 198.51.100.2")
        self.assertEqual(client_key(first), client_key(second))
        with override_settings(CONTACT_TRUSTED_PROXY_HOPS=1):
            self.assertEqual(client_key(first), client_key(second))
        with override_settings(CONTACT_TRUSTED_PROXY_HOPS=2):
            self.assertNotEqual(client_key(first), client_key(second))

    def test_smtp_failure_and_nonacceptance_are_generic(self):
        self.connection.send_messages.side_effect = smtplib.SMTPException("private-smtp-detail")
        with self.assertLogs("core.contact", level="ERROR") as logs:
            result = self.post()
        self.assertEqual(result.status_code, 503)
        self.assertEqual(result.json(), {"error": "unavailable"})
        self.assertNotIn("private-smtp-detail", str(logs.output))
        self.connection.send_messages.side_effect = None
        self.connection.send_messages.return_value = 0
        with self.assertLogs("core.contact", level="ERROR"):
            self.assertEqual(self.post().status_code, 503)

    @override_settings(CONTACT_EMAIL_HOST_PASSWORD="")
    def test_missing_contact_credentials_never_fall_back(self):
        with self.assertLogs("core.contact", level="ERROR"):
            self.assertEqual(self.post().status_code, 503)
        self.smtp.assert_not_called()

    def test_csrf_required(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post("/api/contact/", json.dumps(PAYLOAD), content_type="application/json").status_code, 403)
        token = client.get("/api/auth/csrf/").json()["csrfToken"]
        result = client.post("/api/contact/", json.dumps(PAYLOAD), content_type="application/json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(result.status_code, 200)


class ContactTLSTests(TestCase):
    @override_settings(DEBUG=True, PLATFORM_WINDOWS=True)
    @patch("backend_project.email_backend.strato_email_backend.smtplib.SMTP")
    def test_strict_tls_on_windows(self, smtp):
        backend = StratoEmailBackend(username="test@example.com", password="test-only", use_tls=True, use_ssl=False, timeout=5, strict_tls=True)
        backend.open()
        context = smtp.return_value.starttls.call_args.kwargs["context"]
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual(smtp.call_args.kwargs["timeout"], 5)
        backend.close()


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                   DEFAULT_FROM_EMAIL="Projectodo <noreply@example.com>")
class AuthenticationMailRegressionTests(TestCase):
    def test_verification_and_password_reset_keep_default_mail_backend(self):
        send_verification_email("signup@example.com", "new-user", "en")
        user = get_user_model().objects.create_user("existing", email="existing@example.com")
        self.client.post("/api/auth/request_password_reset/", json.dumps({"email": user.email, "locale": "en"}), content_type="application/json")
        self.assertEqual(len(mail.outbox), 2)
        self.assertTrue(all(message.from_email == settings.DEFAULT_FROM_EMAIL for message in mail.outbox))
        self.assertEqual(mail.outbox[0].to, ["signup@example.com"])
        self.assertEqual(mail.outbox[1].to, [user.email])

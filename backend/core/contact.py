"""Public contact endpoint; independent of authentication email configuration."""
import json
import logging
from datetime import timedelta
from ipaddress import ip_address

from django import forms
from django.conf import settings
from django.core.mail import EmailMessage
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.http import require_POST

from backend_project.email_backend.strato_email_backend import StratoEmailBackend
from .models import ContactRateLimit
from .contact_diagnostics import trace, exception_details  # TEMPORARY diagnostics

logger = logging.getLogger(__name__)
FIELDS = ("name", "email", "subject", "message")


class ContactForm(forms.Form):
    name = forms.CharField(max_length=100)
    email = forms.EmailField(max_length=254)
    subject = forms.CharField(max_length=200)
    message = forms.CharField(max_length=5000)

    def clean(self):
        cleaned = super().clean()
        for field in ("name", "email", "subject"):
            # Inspect original input: stripping must not conceal header injection.
            value = self.data.get(field, "")
            if any(ord(char) < 32 or ord(char) == 127 for char in value):
                self.add_error(field, "invalid")
        return cleaned


def client_key(request):
    address = request.META.get("REMOTE_ADDR", "")
    hops = settings.CONTACT_TRUSTED_PROXY_HOPS
    if hops > 0:
        chain = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")
        # Fail closed to a shared bucket if the configured chain is missing.
        address = chain[-hops].strip() if len(chain) >= hops else ""
    try:
        address = str(ip_address(address))
    except ValueError:
        address = "unknown"
    return salted_hmac("contact-rate-limit", address, algorithm="sha256").hexdigest()


def allow_submission(request):
    now = timezone.now()
    cutoff = now - timedelta(minutes=10)
    key = client_key(request)
    # Opportunistic cleanup; no long-term IP digest history.
    ContactRateLimit.objects.filter(started_at__lt=cutoff).exclude(key=key).delete()
    with transaction.atomic():
        row, _ = ContactRateLimit.objects.select_for_update().get_or_create(
            key=key, defaults={"started_at": now},
        )
        if row.started_at <= cutoff:
            row.started_at, row.count = now, 0
        if row.count >= 5:
            return False
        row.count += 1
        row.save(update_fields=["started_at", "count"])
    return True


def response(data, status=200):
    result = JsonResponse(data, status=status)
    result["Cache-Control"] = "no-store"
    if status == 429:
        result["Retry-After"] = "600"
    return result


@require_POST
def contact(request):
    request.contact_debug_view_entered = True
    trace(request, "csrf_passed_view_entered")
    if request.content_type != "application/json":
        trace(request, "content_type_rejected")
        return response({"error": "invalid"}, 400)
    if len(request.body) > 40000:
        trace(request, "body_size_rejected")
        return response({"error": "invalid"}, 400)
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        trace(request, "json_rejected")
        return response({"error": "invalid"}, 400)
    if not isinstance(data, dict):
        trace(request, "json_object_rejected")
        return response({"error": "invalid"}, 400)
    trace(request, "json_parsed", hp_present="hp_field" in data,
          hp_nonempty=bool(data.get("hp_field")))
    if data.get("hp_field"):
        trace(request, "honeypot_discard_apparent_success_no_email")
        logger.warning("Contact honeypot triggered; submission discarded")
        return response({"ok": True})
    if any(not isinstance(data.get(field), str) for field in FIELDS):
        trace(request, "field_types_rejected")
        return response({"error": "invalid"}, 400)
    form = ContactForm({field: data[field] for field in FIELDS})
    if not form.is_valid():
        trace(request, "validation_rejected", fields=list(form.errors))
        return response({"error": "invalid", "fields": list(form.errors)}, 400)
    trace(request, "validation_passed")
    try:
        trace(request, "rate_limit_check_started")
        if not allow_submission(request):
            trace(request, "rate_limit_rejected")
            return response({"error": "rate_limited"}, 429)
        trace(request, "rate_limit_passed")
        trace(request, "smtp_config", username_present=bool(settings.CONTACT_EMAIL_HOST_USER),
              password_present=bool(settings.CONTACT_EMAIL_HOST_PASSWORD),
              expected_host=settings.CONTACT_EMAIL_HOST == "smtp.strato.de",
              expected_port=settings.CONTACT_EMAIL_PORT == 587,
              starttls=settings.CONTACT_EMAIL_USE_TLS,
              timeout_valid=0 < settings.CONTACT_EMAIL_TIMEOUT <= 10)
        # Explicit empty credentials must never resolve to EMAIL_HOST_* defaults.
        if (not settings.CONTACT_EMAIL_HOST_USER or not settings.CONTACT_EMAIL_HOST_PASSWORD
                or not settings.CONTACT_EMAIL_USE_TLS
                or not 0 < settings.CONTACT_EMAIL_TIMEOUT <= 10):
            raise ValueError("Contact SMTP configuration missing or invalid")
        with StratoEmailBackend(
            host=settings.CONTACT_EMAIL_HOST, port=settings.CONTACT_EMAIL_PORT,
            username=settings.CONTACT_EMAIL_HOST_USER,
            password=settings.CONTACT_EMAIL_HOST_PASSWORD,
            use_tls=True, use_ssl=False, timeout=settings.CONTACT_EMAIL_TIMEOUT,
            strict_tls=True, fail_silently=False,
            diagnostic=lambda stage: trace(request, stage),  # TEMPORARY
        ) as connection:
            trace(request, "smtp_connection_ready")
            values = form.cleaned_data
            message = EmailMessage(
                subject=values["subject"],
                body=f"Name: {values['name']}\nEmail: {values['email']}\n\n{values['message']}",
                from_email=settings.CONTACT_EMAIL_HOST_USER,
                to=[settings.CONTACT_EMAIL_RECIPIENT], reply_to=[values["email"]],
                connection=connection,
            )
            trace(request, "message_constructed")
            trace(request, "smtp_send_started")
            accepted = message.send(fail_silently=False)
            trace(request, "smtp_send_result", accepted=accepted == 1)
            if accepted != 1:
                raise RuntimeError("Contact SMTP did not accept message")
    except Exception as exc:
        trace(request, "exception", **exception_details(exc))
        # Exception messages can contain credentials, addresses and message text.
        logger.error("Contact submission failed (%s)", type(exc).__name__)
        return response({"error": "unavailable"}, 503)
    trace(request, "smtp_accepted_success")
    return response({"ok": True})

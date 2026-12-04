"""TEMPORARY contact diagnostics. Remove this module after investigation."""
import logging
import smtplib
import ssl
import traceback
from uuid import uuid4

from django.conf import settings

logger = logging.getLogger("projectodo.contact_diagnostics")


def trace(request, stage, **details):
    if settings.DEBUG:
        # Callers supply only fixed labels, booleans, numeric codes and field names.
        logger.warning("[contact-debug %s] %s %s",
                       getattr(request, "contact_debug_id", "local"), stage, details)


def exception_details(exc):
    # Never log str(exc), SMTP reply text, traceback locals or submitted values.
    category = "internal"
    if isinstance(exc, ssl.SSLCertVerificationError):
        category = "tls_certificate_verification"
    elif isinstance(exc, ssl.SSLError):
        category = "tls"
    elif isinstance(exc, smtplib.SMTPAuthenticationError):
        category = "smtp_authentication"
    elif isinstance(exc, smtplib.SMTPRecipientsRefused):
        category = "smtp_recipient_rejected"
    elif isinstance(exc, smtplib.SMTPSenderRefused):
        category = "smtp_sender_rejected"
    elif isinstance(exc, smtplib.SMTPException):
        category = "smtp"
    elif isinstance(exc, TimeoutError):
        category = "timeout"
    elif isinstance(exc, ConnectionError):
        category = "connection"
    details = {"category": category, "exception_type": type(exc).__name__}
    for key in ("smtp_code", "errno", "winerror", "verify_code"):
        value = getattr(exc, key, None)
        if isinstance(value, int):
            details[key] = value
    details["frames"] = [f"{frame.name}:{frame.lineno}" for frame in traceback.extract_tb(exc.__traceback__)]
    return details


class ContactDiagnosticsMiddleware:
    """Observe contact requests before CSRF middleware without changing its checks."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not settings.DEBUG or request.path != "/api/contact/":
            return self.get_response(request)
        request.contact_debug_id = uuid4().hex[:12]
        trace(request, "request_received", post=request.method == "POST",
              csrf_cookie_present=bool(request.COOKIES.get(settings.CSRF_COOKIE_NAME)),
              csrf_header_present=bool(request.META.get(settings.CSRF_HEADER_NAME)))
        result = self.get_response(request)
        entered = getattr(request, "contact_debug_view_entered", False)
        trace(request, "response", status=result.status_code, view_entered=entered,
              csrf_rejected=result.status_code == 403 and not entered)
        return result

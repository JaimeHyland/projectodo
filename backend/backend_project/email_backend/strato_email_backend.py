import ssl
import certifi
from django.conf import settings
from django.core.mail.backends.smtp import EmailBackend

import smtplib


class StratoEmailBackend(EmailBackend):
    """
    Custom email backend for Strato (Windows-friendly SSL/TLS).
    """

    def __init__(self, *args, strict_tls=False, diagnostic=None, **kwargs):
        self.strict_tls = strict_tls
        self.diagnostic = diagnostic  # TEMPORARY; only contact supplies a callback.
        super().__init__(*args, **kwargs)

    def _trace(self, stage):
        if self.diagnostic and settings.DEBUG:
            self.diagnostic(stage)

    def open(self):
        """Override to inject custom SSL context."""
        if self.connection:
            return False
        try:
            self.connection = self._get_connection()
            return True
        except Exception:
            self.connection = None
            raise

    def _get_connection(self):
        self._trace("smtp_connect_started")
        if self.use_ssl:
            # SSL on port 465
            context = ssl.create_default_context(cafile=certifi.where())
            if not self.strict_tls and settings.DEBUG and getattr(settings, "PLATFORM_WINDOWS", False):
                context.check_hostname = False
                context.verify_mode = ssl.CERT_NONE
            server = smtplib.SMTP_SSL(
                host=self.host,
                port=self.port,
                timeout=self.timeout,
                context=context
            )
        else:
            server = smtplib.SMTP(
                host=self.host,
                port=self.port,
                timeout=self.timeout
            )
            self._trace("smtp_connected")
            server.ehlo()

            context = ssl.create_default_context(cafile=certifi.where())
            # Dev workaround
            if not self.strict_tls and settings.DEBUG and getattr(settings, "PLATFORM_WINDOWS", False):
                context.check_hostname = False
                context.verify_mode = ssl.CERT_NONE
            self._trace("smtp_starttls_started")
            server.starttls(context=context)
            self._trace("smtp_starttls_completed")
            server.ehlo()

        if self.username and self.password:
            self._trace("smtp_authentication_started")
            server.login(self.username, self.password)
            self._trace("smtp_authentication_completed")

        return server

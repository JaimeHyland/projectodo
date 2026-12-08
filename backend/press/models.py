import uuid

from django.db import models


LOCALES = [("en", "EN"), ("de", "DE"), ("es", "ES")]


class Boilerplate(models.Model):
    locale = models.CharField(max_length=2, choices=LOCALES, primary_key=True)
    body = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class PressRelease(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    release_group = models.UUIDField(default=uuid.uuid4)
    locale = models.CharField(max_length=2, choices=LOCALES)
    headline = models.CharField(max_length=500)
    subheadline = models.CharField(max_length=2000, blank=True)
    issue_date = models.DateField()
    dateline = models.CharField(max_length=250, blank=True)
    category = models.CharField(max_length=150, blank=True)
    embargo_at = models.DateTimeField()
    available_from = models.DateField(null=True, blank=True)
    available_until = models.DateField(null=True, blank=True)
    published = models.BooleanField(default=False)
    body = models.TextField()
    contact = models.TextField(blank=True)
    include_boilerplate = models.BooleanField(default=True)
    # NULL means never published; an empty string is a deliberately empty snapshot.
    boilerplate_snapshot = models.TextField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-issue_date", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["release_group", "locale"], name="press_group_locale"),
            models.CheckConstraint(condition=models.Q(available_from__isnull=True)
                                   | models.Q(available_until__isnull=True)
                                   | models.Q(available_until__gte=models.F("available_from")),
                                   name="press_display_period"),
            models.CheckConstraint(condition=models.Q(locale__in=["en", "de", "es"]), name="press_locale"),
        ]
        indexes = [models.Index(fields=["published", "-issue_date"], name="press_issue_order")]


class Photograph(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    release = models.ForeignKey(PressRelease, on_delete=models.CASCADE, related_name="photographs")
    label = models.CharField(max_length=250, blank=True)
    external_url = models.URLField(max_length=2000, blank=True)
    storage_key = models.CharField(max_length=200, blank=True, editable=False)
    original_name = models.CharField(max_length=250, blank=True, editable=False)
    content_type = models.CharField(max_length=30, blank=True, editable=False)

    class Meta:
        ordering = ["id"]
        constraints = [models.CheckConstraint(
            condition=(models.Q(external_url="") & ~models.Q(storage_key=""))
            | (~models.Q(external_url="") & models.Q(storage_key="")), name="press_photo_source")]

from django.db import models


class ContactRateLimit(models.Model):
    # Keyed digest, never the raw IP. No message content is persisted here.
    key = models.CharField(max_length=64, primary_key=True)
    started_at = models.DateTimeField(db_index=True)
    count = models.PositiveSmallIntegerField(default=0)

# Create your models here.


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class PageContent(TimeStampedModel):
    identifier = models.CharField(max_length=200)
    locale = models.CharField(max_length=10)
    value = models.TextField(blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["identifier", "locale"], name="unique_page_content_locale"
        )]

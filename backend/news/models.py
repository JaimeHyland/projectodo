import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.signals import pre_delete
from django.dispatch import receiver

from . import validation as validate


def valid_period(start, end):
    return models.Q(**{f"{start}__isnull": True}) | models.Q(**{f"{end}__isnull": True}) | models.Q(
        **{f"{end}__gte": models.F(start)})


class NewsArticle(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    headline_translations = models.JSONField(validators=[validate.headlines])
    subheadline_translations = models.JSONField(default=dict, blank=True, validators=[validate.subheadlines])
    body_translations = models.JSONField(default=dict, blank=True, validators=[validate.bodies])
    published = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True, editable=False)
    available_from = models.DateField(null=True, blank=True)
    available_until = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_news")

    class Meta:
        constraints = [
            models.CheckConstraint(condition=valid_period("available_from", "available_until"), name="news_publication_period"),
            models.CheckConstraint(condition=(models.Q(published=True, published_at__isnull=False)
                                              | models.Q(published=False, published_at__isnull=True)), name="news_publication_state"),
        ]
        indexes = [models.Index(fields=["published", "-created_at", "-id"], name="news_public_order")]

    def clean(self):
        validate.period(self.available_from, self.available_until)


class NewsImage(models.Model):
    article = models.ForeignKey(NewsArticle, on_delete=models.CASCADE, related_name="images")
    number = models.PositiveSmallIntegerField()
    url = models.URLField(max_length=2000, validators=[validate.image_url])
    alt_translations = models.JSONField(default=dict, blank=True, validators=[validate.alt_text])
    position = models.CharField(max_length=6, choices=[("top", "Top"), ("middle", "Middle"), ("bottom", "Bottom")], default="top")
    alignment = models.CharField(max_length=5, choices=[("left", "Left"), ("right", "Right")], default="left")
    collapsed = models.BooleanField(default=False)

    class Meta:
        ordering = ["number"]
        constraints = [
            models.CheckConstraint(condition=models.Q(number__in=[1, 2, 3]), name="news_three_image_numbers"),
            models.UniqueConstraint(fields=["article", "number"], name="news_three_images"),
            models.UniqueConstraint(fields=["article"], condition=models.Q(collapsed=True), name="news_one_collapsed_image"),
            models.CheckConstraint(condition=models.Q(position__in=["top", "middle", "bottom"]), name="news_image_position"),
            models.CheckConstraint(condition=models.Q(alignment__in=["left", "right"]), name="news_image_alignment"),
        ]


class NewsPinSlot(models.Model):
    number = models.PositiveSmallIntegerField(primary_key=True)
    article = models.OneToOneField(NewsArticle, null=True, blank=True, on_delete=models.SET_NULL, related_name="pin_slot")
    starts_on = models.DateField(null=True, blank=True)
    ends_on = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(number__in=[1, 2, 3]), name="news_three_pin_slots"),
            models.CheckConstraint(condition=valid_period("starts_on", "ends_on"), name="news_pin_period"),
            models.CheckConstraint(condition=(models.Q(article__isnull=False)
                                              | models.Q(starts_on__isnull=True, ends_on__isnull=True)), name="news_empty_pin_dates"),
        ]

    def clean(self):
        if self.article_id:
            if not self.article.published:
                validate.fail("pin_requires_published")
            validate.pin_period(self.article, self.starts_on, self.ends_on)


@receiver(pre_delete, sender=NewsPinSlot)
def permanent_slots(sender, instance, **kwargs):
    raise ValidationError("permanent_pin_slots", code="permanent_pin_slots")

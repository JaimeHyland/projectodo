import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.signals import pre_delete
from django.dispatch import receiver

from .validation import validate_descriptions, validate_period, validate_titles, validate_youtube_id


def valid_period(start, end):
    return models.Q(**{f"{start}__isnull": True}) | models.Q(**{f"{end}__isnull": True}) | models.Q(
        **{f"{end}__gte": models.F(start)})


class Video(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    youtube_id = models.CharField(max_length=11, validators=[validate_youtube_id])
    title_translations = models.JSONField(validators=[validate_titles])
    description_translations = models.JSONField(default=dict, blank=True, validators=[validate_descriptions])
    published = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True, editable=False)
    available_from = models.DateField(null=True, blank=True)
    available_until = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name="created_videos")

    class Meta:
        constraints = [
            models.CheckConstraint(condition=valid_period("available_from", "available_until"),
                                   name="video_valid_availability"),
            models.CheckConstraint(condition=(models.Q(published=True, published_at__isnull=False)
                                              | models.Q(published=False, published_at__isnull=True)),
                                   name="video_publication_state"),
        ]
        indexes = [models.Index(fields=["published", "-published_at", "-id"], name="video_public_order")]

    def clean(self):
        validate_period(self.available_from, self.available_until)


class VideoVisibilityRule(models.Model):
    video = models.ForeignKey(Video, on_delete=models.CASCADE, related_name="visibility_rules")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                             on_delete=models.PROTECT, related_name="video_visibility_rules")
    group = models.ForeignKey("auth.Group", null=True, blank=True,
                              on_delete=models.PROTECT, related_name="video_visibility_rules")
    starts_on = models.DateField(null=True, blank=True)
    ends_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["pk"]
        constraints = [
            models.CheckConstraint(condition=(models.Q(user__isnull=False, group__isnull=True)
                                              | models.Q(user__isnull=True, group__isnull=False)),
                                   name="video_rule_one_target"),
            models.CheckConstraint(condition=valid_period("starts_on", "ends_on"),
                                   name="video_rule_valid_period"),
        ]

    def clean(self):
        if (self.user_id is None) == (self.group_id is None):
            raise ValidationError("exactly_one_target", code="exactly_one_target")
        validate_period(self.starts_on, self.ends_on)


class VideoPinSlot(models.Model):
    number = models.PositiveSmallIntegerField(primary_key=True)
    video = models.OneToOneField(Video, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="pin_slot")
    expires_on = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(number__in=[1, 2, 3]), name="video_three_slots"),
            models.CheckConstraint(condition=(models.Q(video__isnull=False) | models.Q(expires_on__isnull=True)),
                                   name="video_empty_slot_no_expiry"),
        ]


@receiver(pre_delete, sender=VideoPinSlot)
def protect_pin_slots(sender, instance, **kwargs):
    # Also covers QuerySet.delete(); slots are permanent and have no admin registration.
    raise ValidationError("permanent_pin_slots", code="permanent_pin_slots")

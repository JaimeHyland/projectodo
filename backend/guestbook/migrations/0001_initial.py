import django.contrib.postgres.fields
import django.core.validators
import django.db.models.deletion
import django.db.models.functions.text
import django.db.models.lookups
import django.utils.timezone
import uuid
from django.conf import settings
from django.db import migrations, models


def seed_pin_slots(apps, schema_editor):
    slots = apps.get_model("guestbook", "GuestbookPinSlot")
    for number in (1, 2, 3):
        slots.objects.using(schema_editor.connection.alias).get_or_create(number=number)


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('auth', '0012_alter_user_first_name_max_length'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='GuestbookEntry',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('text', models.TextField(validators=[django.core.validators.MaxLengthValidator(2000)])),
                ('status', models.CharField(choices=[('PENDING', 'Pending'), ('PUBLISHED', 'Published')], default='PENDING', max_length=9)),
                ('created_at', models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('published_at', models.DateTimeField(blank=True, null=True)),
                ('notification_status', models.CharField(choices=[('PENDING', 'Pending'), ('SENT', 'Sent'), ('FAILED', 'Failed')], default='PENDING', max_length=7)),
                ('notification_attempts', models.PositiveIntegerField(default=0)),
                ('notification_attempted_at', models.DateTimeField(blank=True, null=True)),
                ('notification_error', models.CharField(blank=True, max_length=32)),
                ('author', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='guestbook_entries', to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name='GuestbookPinSlot',
            fields=[
                ('number', models.PositiveSmallIntegerField(primary_key=True, serialize=False)),
                ('expires_on', models.DateField(blank=True, null=True)),
                ('entry', models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='pin_slot', to='guestbook.guestbookentry')),
            ],
        ),
        migrations.CreateModel(
            name='GuestbookUserLimit',
            fields=[
                ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, primary_key=True, related_name='guestbook_limit', serialize=False, to=settings.AUTH_USER_MODEL)),
                ('accepted_at', django.contrib.postgres.fields.ArrayField(base_field=models.DateTimeField(), blank=True, default=list, size=5)),
            ],
            options={
                'constraints': [models.CheckConstraint(condition=models.Q(('accepted_at__len__lte', 5)), name='gb_five_timestamps')],
            },
        ),
        migrations.AddIndex(
            model_name='guestbookentry',
            index=models.Index(fields=['status', '-created_at', '-id'], name='gb_public_order'),
        ),
        migrations.AddIndex(
            model_name='guestbookentry',
            index=models.Index(fields=['author', 'status'], name='gb_author_pending'),
        ),
        migrations.AddConstraint(
            model_name='guestbookentry',
            constraint=models.CheckConstraint(condition=models.Q(django.db.models.lookups.GreaterThanOrEqual(django.db.models.functions.text.Length('text'), 1), django.db.models.lookups.LessThanOrEqual(django.db.models.functions.text.Length('text'), 2000)), name='gb_text_length'),
        ),
        migrations.AddConstraint(
            model_name='guestbookentry',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('published_at__isnull', True), ('status', 'PENDING')), models.Q(('published_at__isnull', False), ('status', 'PUBLISHED')), _connector='OR'), name='gb_publication_state'),
        ),
        migrations.AddConstraint(
            model_name='guestbookentry',
            constraint=models.CheckConstraint(condition=models.Q(('notification_status__in', ['PENDING', 'SENT', 'FAILED'])), name='gb_notification_status'),
        ),
        migrations.AddConstraint(
            model_name='guestbookpinslot',
            constraint=models.CheckConstraint(condition=models.Q(('number__in', [1, 2, 3])), name='gb_three_slots'),
        ),
        migrations.AddConstraint(
            model_name='guestbookpinslot',
            constraint=models.CheckConstraint(condition=models.Q(('entry__isnull', False), ('expires_on__isnull', True), _connector='OR'), name='gb_empty_slot_no_expiry'),
        ),
        migrations.RunPython(seed_pin_slots, migrations.RunPython.noop),
    ]

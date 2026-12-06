from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('guestbook', '0002_rich_text'),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='guestbookentry',
            name='gb_notification_status',
        ),
        migrations.RemoveField(
            model_name='guestbookentry',
            name='notification_attempted_at',
        ),
        migrations.RemoveField(
            model_name='guestbookentry',
            name='notification_attempts',
        ),
        migrations.RemoveField(
            model_name='guestbookentry',
            name='notification_error',
        ),
        migrations.RemoveField(
            model_name='guestbookentry',
            name='notification_status',
        ),
    ]

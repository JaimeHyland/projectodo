import django.db.models.functions.text
import django.db.models.lookups
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('guestbook', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='guestbookentry',
            name='gb_text_length',
        ),
        migrations.AddField(
            model_name='guestbookentry',
            name='text_is_html',
            field=models.BooleanField(default=False),
        ),
        migrations.AlterField(
            model_name='guestbookentry',
            name='text',
            field=models.TextField(),
        ),
        migrations.AddConstraint(
            model_name='guestbookentry',
            constraint=models.CheckConstraint(condition=models.Q(django.db.models.lookups.GreaterThanOrEqual(django.db.models.functions.text.Length('text'), 1), django.db.models.lookups.LessThanOrEqual(django.db.models.functions.text.Length('text'), 131072)), name='gb_text_length'),
        ),
    ]

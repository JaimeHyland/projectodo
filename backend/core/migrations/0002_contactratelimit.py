from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0001_pagecontent")]
    operations = [migrations.CreateModel(
        name="ContactRateLimit",
        fields=[
            ("key", models.CharField(max_length=64, primary_key=True, serialize=False)),
            ("started_at", models.DateTimeField(db_index=True)),
            ("count", models.PositiveSmallIntegerField(default=0)),
        ],
    )]

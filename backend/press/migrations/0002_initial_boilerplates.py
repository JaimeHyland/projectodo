"""Initial descriptions based on existing home/lessons content in core/cms_seed.json."""
from html import unescape

from django.db import migrations
from django.utils import timezone
from django.utils.html import strip_tags


TEXTS = {
    "en": "<p>Projectodo brings together live music for events, sound equipment rental, and recording and music production services. It also offers guitar and ukulele lessons in Berlin for beginners and advanced players, with individual and small-group tuition.</p>",
    "de": "<p>Projectodo bietet Live-Musik für Veranstaltungen, den Verleih von Tontechnik sowie Leistungen für Tonaufnahmen und Musikproduktionen. Zum Angebot gehören außerdem Gitarren- und Ukulelenunterricht in Berlin für Anfänger und Fortgeschrittene, im Einzelunterricht oder in kleinen Gruppen.</p>",
    "es": "<p>Projectodo ofrece música en directo para eventos, alquiler de equipos de sonido y servicios de grabación y producción musical. Su oferta incluye también clases de guitarra y ukelele en Berlín para principiantes y estudiantes avanzados, de forma individual o en grupos reducidos.</p>",
}


def initialise_empty(apps, schema_editor):
    boilerplates = apps.get_model("press", "Boilerplate").objects.using(schema_editor.connection.alias)
    for locale, text in TEXTS.items():
        record, created = boilerplates.get_or_create(locale=locale, defaults={"body": text})
        if not created and not unescape(strip_tags(record.body)).strip():
            # Compare the original value as well: never replace a concurrent edit.
            boilerplates.filter(locale=locale, body=record.body).update(body=text, updated_at=timezone.now())


class Migration(migrations.Migration):
    dependencies = [("press", "0001_initial")]
    # Reversal deliberately leaves editable text intact.
    operations = [migrations.RunPython(initialise_empty, migrations.RunPython.noop)]

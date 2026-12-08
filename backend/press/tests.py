import io
import json
import uuid
from importlib import import_module
from types import SimpleNamespace
from datetime import date, datetime, timedelta, timezone as dt_timezone
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.apps import apps
from django.contrib.auth.models import AnonymousUser, Group
from django.core.exceptions import PermissionDenied, ValidationError, ImproperlyConfigured
from django.core.files.storage import storages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, SimpleTestCase, TestCase, override_settings
from PIL import Image
from pypdf import PdfReader

from .content import sanitize_html
from .models import Boilerplate, Photograph, PressRelease
from .pdf import release_pdf
from .services import (boilerplate_for, delete_photo, delete_release, is_manager, original_image,
                       save_boilerplate, save_photo, save_release, visible_releases)
from .storage import PrivateFileStorage, PrivateS3Storage
from .validation import embargo_value

NOW = datetime(2030, 6, 10, 12, tzinfo=dt_timezone.utc)
DAY = date(2030, 6, 10)


class PressContentTests(SimpleTestCase):
    def test_sanitization_and_limits(self):
        value = '<h2>Heading</h2><p onclick="bad()"><strong>Text</strong><img src="https://example.test/x"><script>secret()</script><a href="javascript:bad()">bad</a></p>'
        clean = sanitize_html(value)
        self.assertIn('<h2>Heading</h2>', clean)
        for unsafe in ('onclick', '<img', 'script', 'secret()', 'javascript:'):
            self.assertNotIn(unsafe, clean)
        self.assertEqual(sanitize_html(clean), clean)
        for invalid in (None, '\x00', 'x' * 100001):
            with self.assertRaises(ValidationError):
                sanitize_html(invalid)

    def test_berlin_timestamp_and_dst_validation(self):
        self.assertEqual(embargo_value('2030-06-10T14:00').astimezone(dt_timezone.utc), NOW)
        for value in ('2030-03-31T02:30', '2030-10-27T02:30', '2030-06-10T14:00+01:00', 'invalid', None):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                embargo_value(value)
        early = embargo_value('2030-10-27T02:30+02:00')
        late = embargo_value('2030-10-27T02:30+01:00')
        self.assertEqual(late.astimezone(dt_timezone.utc) - early.astimezone(dt_timezone.utc), timedelta(hours=1))

    def test_storage_never_offers_public_urls_and_requires_separate_bucket(self):
        with self.assertRaises(NotImplementedError):
            PrivateFileStorage().url('photo.jpg')
        for bucket in ('', 'public-bucket'):
            with override_settings(PRESS_PRIVATE_BUCKET_NAME=bucket, AWS_STORAGE_BUCKET_NAME='public-bucket'):
                with self.assertRaises(ImproperlyConfigured):
                    PrivateS3Storage()

    def test_original_photo_validation(self):
        for invalid in (None, SimpleUploadedFile('bad.jpg', b'not an image'),
                        SimpleUploadedFile('large.jpg', b'x' * (5 * 1024 * 1024 + 1))):
            with self.subTest(upload=invalid), self.assertRaises(ValidationError):
                original_image(invalid)


class InitialBoilerplateTests(TestCase):
    def test_initial_text_and_safe_repeat_initialisation(self):
        migration = import_module("press.migrations.0002_initial_boilerplates")
        for locale, text in migration.TEXTS.items():
            self.assertEqual(Boilerplate.objects.get(locale=locale).body, text)
        Boilerplate.objects.filter(locale="en").update(body="<p>Custom company description</p>")
        Boilerplate.objects.filter(locale="de").update(body="")
        Boilerplate.objects.filter(locale="es").update(body="<p>&nbsp;</p>")
        editor = SimpleNamespace(connection=SimpleNamespace(alias="default"))
        migration.initialise_empty(apps, editor)
        migration.initialise_empty(apps, editor)
        self.assertEqual(Boilerplate.objects.get(locale="en").body, "<p>Custom company description</p>")
        for locale in ("de", "es"):
            self.assertEqual(Boilerplate.objects.get(locale=locale).body, migration.TEXTS[locale])


class PressFixture:
    def setUp(self):
        super().setUp()
        # Most release tests explicitly exercise empty or customized standards.
        Boilerplate.objects.update(body="")
        users = get_user_model()
        self.reader = users.objects.create_user(username='press-reader')
        self.reader.groups.add(Group.objects.get(name='press'))
        self.ordinary = users.objects.create_user(username='ordinary')
        self.manager = users.objects.create_user(username='manager')
        self.manager.groups.add(Group.objects.get_or_create(name='webmaster')[0])
        self.superuser = users.objects.create_user(username='root', is_superuser=True)
        self.inactive = users.objects.create_user(username='inactive', is_active=False, is_superuser=True)
        self.clock = patch('press.services.timezone.now', return_value=NOW)
        self.clock.start()
        self.addCleanup(self.clock.stop)
        self.client.force_login(self.manager)

    def release(self, **values):
        return save_release(self.manager, {'locale': 'en', 'headline': 'Release headline', 'body': '<p>Release body</p>',
            'issue_date': '2030-06-10', 'embargo_at': '2030-06-11T12:00', 'published': True, **values})

    def ids(self, user=None):
        return list(visible_releases(user or self.reader).values_list('pk', flat=True))

    def image(self):
        output = io.BytesIO()
        Image.new('RGB', (12, 8), 'red').save(output, format='PNG', pnginfo=None)
        return SimpleUploadedFile('original.png', output.getvalue(), content_type='image/png')

    def json(self, method, url, data):
        return getattr(self.client, method)(url, json.dumps(data), content_type='application/json')

    def file_bytes(self, response):
        # Django's test client closes streaming responses after iteration.
        return b''.join(response.streaming_content)


class PressReleaseTests(PressFixture, TestCase):
    def test_migration_seeds_membership_group_and_languages(self):
        self.assertTrue(Group.objects.filter(name='press').exists())
        self.assertEqual(set(Boilerplate.objects.values_list('locale', flat=True)), {'en', 'de', 'es'})

    def test_access_requires_active_press_membership_or_manager(self):
        release = self.release(published=False)
        for user in (AnonymousUser(), self.ordinary, self.inactive):
            with self.subTest(user=user), self.assertRaises(PermissionDenied):
                visible_releases(user)
        self.assertEqual(self.ids(), [])
        for user in (self.manager, self.superuser):
            self.assertTrue(is_manager(user))
            self.assertIn(release.pk, self.ids(user))
        for user in (self.reader, self.ordinary, self.inactive):
            with self.assertRaises(PermissionDenied):
                save_release(user, {})

    def test_display_boundaries_and_publication_are_independent(self):
        expected = []
        for start, end in ((None, None), ('2030-06-10', None), (None, '2030-06-10'), ('2030-06-10', '2030-06-10')):
            expected.append(self.release(available_from=start, available_until=end).pk)
        draft = self.release(published=False)
        future = self.release(available_from='2030-06-11')
        expired = self.release(available_until='2030-06-09')
        self.assertCountEqual(self.ids(), expected)
        self.assertCountEqual(self.ids(self.manager), [*expected, draft.pk, future.pk, expired.pk])
        with self.assertRaises(ValidationError):
            self.release(available_from='2030-06-11', available_until='2030-06-10')

    def test_berlin_midnight_not_utc_controls_display(self):
        release = self.release(available_from='2030-06-11', available_until='2030-06-11')
        with patch('press.services.timezone.now', return_value=datetime(2030, 6, 10, 22, tzinfo=dt_timezone.utc)):
            self.assertIn(release.pk, self.ids())
        with patch('press.services.timezone.now', return_value=datetime(2030, 6, 11, 22, tzinfo=dt_timezone.utc)):
            self.assertNotIn(release.pk, self.ids())
        release.refresh_from_db()
        self.assertTrue(release.published)

    def test_embargo_is_notice_only_and_expiry_does_not_publish(self):
        release = self.release()
        draft = self.release(published=False)
        self.client.force_login(self.reader)
        before = self.client.get(f'/api/press/{release.pk}/').json()
        self.assertTrue(before['embargo_active'])
        self.assertTrue(before['embargo_at'].endswith('+02:00'))
        with patch('press.services.timezone.now', return_value=release.embargo_at):
            after = self.client.get(f'/api/press/{release.pk}/').json()
            self.assertFalse(after['embargo_active'])
            self.assertEqual(self.client.get(f'/api/press/{draft.pk}/').status_code, 404)
        draft.refresh_from_db()
        self.assertFalse(draft.published)

    def test_translation_groups_single_language_and_unique_locale(self):
        first = self.release()
        german = self.release(locale='de', headline='Deutsch', release_group=str(first.release_group))
        hidden = self.release(locale='es', published=False, release_group=str(first.release_group))
        with self.assertRaises(ValidationError):
            self.release(release_group=str(first.release_group))
        self.client.force_login(self.reader)
        data = self.client.get(f'/api/press/{first.pk}/').json()
        self.assertEqual(data['equivalents'], [{'id': str(german.pk), 'locale': 'de'}])
        listing = self.client.get('/api/press/?locale=es').json()
        self.assertEqual(listing['releases'], [])
        self.assertNotIn(str(hidden.pk), json.dumps(data))

    def test_boilerplate_snapshot_survives_standard_edits_and_republication(self):
        save_boilerplate(self.manager, 'en', '<p>Original company</p>')
        draft = self.release(published=False)
        self.assertEqual(boilerplate_for(draft), '<p>Original company</p>')
        published = save_release(self.manager, {'published': True}, draft.pk)
        save_boilerplate(self.manager, 'en', '<p>New company</p>')
        self.assertEqual(boilerplate_for(published), '<p>Original company</p>')
        save_release(self.manager, {'published': False}, published.pk)
        republished = save_release(self.manager, {'published': True}, published.pk)
        self.assertEqual(boilerplate_for(republished), '<p>Original company</p>')
        with self.assertRaises(ValidationError):
            save_release(self.manager, {'locale': 'de'}, published.pk)

    def test_omitted_and_empty_snapshots_are_preserved(self):
        release = self.release(include_boilerplate=False)
        self.assertEqual(release.boilerplate_snapshot, '')
        save_boilerplate(self.manager, 'en', '<p>New standard</p>')
        shown = save_release(self.manager, {'include_boilerplate': True}, release.pk)
        self.assertEqual(boilerplate_for(shown), '')
        other = self.release(include_boilerplate=False)
        self.assertEqual(other.boilerplate_snapshot, '<p>New standard</p>')
        self.assertEqual(boilerplate_for(other), '')
        shown = save_release(self.manager, {'include_boilerplate': True}, other.pk)
        self.assertEqual(boilerplate_for(shown), '<p>New standard</p>')

    def test_blank_rich_text_is_not_a_release_and_empty_boilerplate_has_no_heading(self):
        for body in ('', '<p></p>', '<p>&nbsp;</p>'):
            with self.subTest(body=body), self.assertRaises(ValidationError):
                self.release(body=body)
        save_boilerplate(self.manager, 'en', '<p></p>')
        self.assertEqual(boilerplate_for(self.release()), '')

    def test_search_category_locale_and_issue_order(self):
        older = self.release(headline='Alpha launch', category='Company', issue_date='2030-06-01')
        newer = self.release(headline='Other', subheadline='Alpha detail', category='Product', issue_date='2030-07-01')
        self.release(headline='Unrelated', body='<p>Alpha launch</p>', locale='de')
        self.release(headline='Secret', category='Secret category', published=False)
        self.client.force_login(self.reader)
        listing = self.client.get('/api/press/?q=alpha').json()
        self.assertEqual([item['id'] for item in listing['releases']], [str(newer.pk), str(older.pk)])
        self.assertNotIn('Secret category', listing['categories'])
        filtered = self.client.get('/api/press/?q=ALPHA&category=Company&locale=en').json()
        self.assertEqual([item['id'] for item in filtered['releases']], [str(older.pk)])

    def test_pagination_and_invalid_filters(self):
        for index in range(21):
            self.release(headline=f'Release {index}')
        self.client.force_login(self.reader)
        first = self.client.get('/api/press/').json()
        second = self.client.get('/api/press/?page=2').json()
        self.assertEqual((len(first['releases']), len(second['releases']), first['count']), (20, 1, 21))
        self.assertEqual(self.client.get('/api/press/?page=0').status_code, 404)
        self.assertEqual(self.client.get('/api/press/?locale=fr').status_code, 400)

    def test_management_csrf_and_field_validation(self):
        release = self.release()
        secure = Client(enforce_csrf_checks=True)
        secure.force_login(self.manager)
        url = f'/api/press/admin/{release.pk}/'
        self.assertEqual(secure.patch(url, '{}', content_type='application/json').status_code, 403)
        secure.get('/api/press/')
        token = secure.cookies['csrftoken'].value
        self.assertEqual(secure.patch(url, '{"headline":"Changed"}', content_type='application/json', HTTP_X_CSRFTOKEN=token).status_code, 200)
        for data in ({'boilerplate_snapshot': 'spoof'}, {'published': 'true'}, {'release_group': 'bad'},
                     {'embargo_at': '2030-03-31T02:30'}, {'available_from': '2030-02-31'}, {'headline': ''}):
            with self.subTest(data=data):
                self.assertEqual(self.json('patch', url, data).status_code, 400)
        self.client.force_login(self.reader)
        self.assertEqual(self.json('patch', url, {'headline': 'No'}).status_code, 403)
        self.assertEqual(self.client.get('/api/press/admin/boilerplates/').status_code, 403)

    def test_boilerplate_api_validates_locale_and_sanitizes_text(self):
        url = '/api/press/admin/boilerplates/'
        for locale in ('fr', None, [], {}):
            self.assertEqual(self.json('put', url, {'locale': locale, 'body': '<p>Text</p>'}).status_code, 400)
        result = self.json('put', url, {'locale': 'es', 'body': '<p>Empresa<script>bad()</script></p>'})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()['boilerplates']['es'], '<p>Empresa</p>')

    def test_backend_sanitizes_on_write_and_read_and_errors_are_private(self):
        release = self.release(body='<p onclick="bad()">Safe<script>bad()</script></p>')
        self.assertEqual(release.body, '<p>Safe</p>')
        PressRelease.objects.filter(pk=release.pk).update(body='<p>Legacy<img src="x"></p>')
        response = self.client.get(f'/api/press/{release.pk}/')
        self.assertEqual(response.json()['body'], '<p>Legacy</p>')
        for result in (response, self.client.get(f'/api/press/{uuid.uuid4()}/')):
            self.assertEqual(result['Cache-Control'], 'private, no-store')
            self.assertEqual(result['Vary'], 'Cookie')


class PressFileTests(PressFixture, TestCase):
    def test_upload_and_boilerplate_mutations_require_csrf(self):
        release = self.release()
        secure = Client(enforce_csrf_checks=True)
        secure.force_login(self.manager)
        photos = f'/api/press/admin/{release.pk}/photos/'
        self.assertEqual(secure.post(photos, {'image': self.image()}).status_code, 403)
        self.assertEqual(secure.put('/api/press/admin/boilerplates/', '{"locale":"en","body":"text"}', content_type='application/json').status_code, 403)
        secure.get('/api/press/')
        response = secure.post(photos, {'image': self.image()}, HTTP_X_CSRFTOKEN=secure.cookies['csrftoken'].value)
        self.assertEqual(response.status_code, 201)

    def test_failed_replacement_preserves_existing_photo(self):
        release = self.release()
        photo = save_photo(self.manager, release.pk, {'label': 'Original credit'}, self.image())
        old_key = photo.storage_key
        with patch.object(storages['press_private'], 'save', side_effect=OSError('unavailable')):
            with self.assertRaises(OSError):
                save_photo(self.manager, release.pk, {'label': 'New credit'}, self.image(), photo.pk)
        photo.refresh_from_db()
        self.assertEqual(photo.storage_key, old_key)
        self.assertEqual(photo.label, 'Original credit')
        self.assertTrue(storages['press_private'].exists(old_key))

    def test_original_bytes_protected_downloads_and_no_storage_keys_in_api(self):
        release = self.release()
        upload = self.image()
        original = upload.read(); upload.seek(0)
        photo = save_photo(self.manager, release.pk, {'label': 'Photo credit'}, upload)
        url = f'/api/press/{release.pk}/photos/{photo.pk}/'
        data = self.client.get(f'/api/press/{release.pk}/').json()
        self.assertNotIn(photo.storage_key, json.dumps(data))
        self.assertNotIn('storage_key', json.dumps(data))
        for user, code in ((self.manager, 200), (self.superuser, 200), (self.reader, 200), (self.ordinary, 403), (self.inactive, 403)):
            self.client.force_login(user)
            response = self.client.get(url)
            self.assertEqual(response.status_code, code)
            if code == 200:
                self.assertEqual(response['Cache-Control'], 'private, no-store')
                self.assertIn('attachment;', response['Content-Disposition'])
                self.assertEqual(self.file_bytes(response), original)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.reader)
        inline = self.client.get(url + '?inline=1')
        self.assertIn('inline;', inline['Content-Disposition'])
        self.file_bytes(inline)
        other = self.release()
        self.assertEqual(self.client.get(f'/api/press/{other.pk}/photos/{photo.pk}/').status_code, 404)

    def test_draft_and_expired_files_are_hidden_even_with_known_urls(self):
        for values in ({'published': False}, {'available_until': '2030-06-09'}, {'available_from': '2030-06-11'}):
            release = self.release(**values)
            photo = save_photo(self.manager, release.pk, {}, self.image())
            self.client.force_login(self.reader)
            for suffix in ('', 'pdf/', f'photos/{photo.pk}/'):
                self.assertEqual(self.client.get(f'/api/press/{release.pk}/{suffix}').status_code, 404)
            self.client.force_login(self.manager)
            self.assertEqual(self.client.get(f'/api/press/{release.pk}/').status_code, 200)

    def test_upload_api_replacement_cleanup_and_external_links(self):
        release = self.release()
        base = f'/api/press/admin/{release.pk}/photos/'
        response = self.client.post(base, {'image': self.image(), 'label': 'Credit'})
        self.assertEqual(response.status_code, 201)
        photo = Photograph.objects.get(pk=response.json()['id'])
        old_key = photo.storage_key
        with self.captureOnCommitCallbacks(execute=True):
            replacement = self.json('post', base + f'{photo.pk}/', {'external_url': 'https://example.test/photo.jpg', 'label': 'External'})
        self.assertEqual(replacement.status_code, 200)
        self.assertFalse(storages['press_private'].exists(old_key))
        photo.refresh_from_db()
        self.assertEqual(photo.external_url, 'https://example.test/photo.jpg')
        self.assertEqual(photo.storage_key, '')
        self.assertEqual(self.client.get(f'/api/press/{release.pk}/photos/{photo.pk}/').status_code, 404)
        for url in ('http://example.test/x', 'https://user:pass@example.test/x', 'javascript:bad()'):
            self.assertEqual(self.json('post', base, {'external_url': url}).status_code, 400)
        self.assertEqual(self.client.post(base, {'image': SimpleUploadedFile('bad.jpg', b'bad')}).status_code, 400)
        self.client.force_login(self.reader)
        self.assertEqual(self.client.post(base, {'image': self.image()}).status_code, 403)

    def test_photo_and_release_deletion_clean_private_objects(self):
        release = self.release()
        photo = save_photo(self.manager, release.pk, {}, self.image())
        key = photo.storage_key
        with self.captureOnCommitCallbacks(execute=True):
            delete_photo(self.manager, release.pk, photo.pk)
        self.assertFalse(storages['press_private'].exists(key))
        second = save_photo(self.manager, release.pk, {}, self.image())
        with self.captureOnCommitCallbacks(execute=True):
            delete_release(self.manager, release.pk)
        self.assertFalse(storages['press_private'].exists(second.storage_key))

    def test_pdf_text_matches_release_snapshot_and_omits_expired_embargo(self):
        save_boilerplate(self.manager, 'de', '<p>Über Projectodo ursprünglich.</p>')
        release = self.release(locale='de', headline='Neue Veröffentlichung', subheadline='Unterüberschrift',
                               dateline='Berlin', contact='Pressebüro\npress@example.test',
                               body='<h2>Überblick</h2><p><strong>Inhalt</strong> &amp; Text.</p><ul><li>Erster Punkt</li><li>Zweiter Punkt</li></ul><blockquote><p>Zitat</p></blockquote>')
        save_boilerplate(self.manager, 'de', '<p>NEUER STANDARD</p>')
        pdf = release_pdf(release, NOW)
        reader = PdfReader(io.BytesIO(pdf))
        text = '\n'.join(page.extract_text() for page in reader.pages)
        for expected in ('Neue Veröffentlichung', 'Unterüberschrift', 'Berlin', 'Inhalt', 'Erster Punkt',
                         'Pressebüro', 'ursprünglich', 'Sperrfrist', 'Projectodo'):
            self.assertIn(expected, text)
        self.assertNotIn('NEUER STANDARD', text)
        expired = PdfReader(io.BytesIO(release_pdf(release, release.embargo_at)))
        self.assertNotIn('Sperrfrist', '\n'.join(page.extract_text() for page in expired.pages))
        release.include_boilerplate = False
        omitted = PdfReader(io.BytesIO(release_pdf(release, NOW)))
        self.assertNotIn('ursprünglich', '\n'.join(page.extract_text() for page in omitted.pages))

    def test_pdf_download_access_and_edit_consistency(self):
        release = self.release()
        url = f'/api/press/{release.pk}/pdf/'
        self.client.force_login(self.ordinary)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.reader)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertEqual(response['Cache-Control'], 'private, no-store')
        self.assertTrue(self.file_bytes(response).startswith(b'%PDF-'))
        save_release(self.manager, {'headline': 'Updated headline'}, release.pk)
        updated = PdfReader(io.BytesIO(self.file_bytes(self.client.get(url))))
        self.assertIn('Updated headline', updated.pages[0].extract_text())

    def test_long_pdf_paginates_with_lists_and_safe_links(self):
        release = self.release(headline='Long headline ' * 35, subheadline='Long subheadline ' * 115,
                               body=('<h2>Section</h2><p>Long content ' + 'word ' * 100 + '</p>') * 50
                               + '<ol><li><p>Nested paragraph</p><ul><li>Child</li></ul></li></ol><p><a href="https://example.test">Link</a></p>')
        reader = PdfReader(io.BytesIO(release_pdf(release, NOW)))
        self.assertGreater(len(reader.pages), 2)
        self.assertIn('Child', '\n'.join(page.extract_text() for page in reader.pages))

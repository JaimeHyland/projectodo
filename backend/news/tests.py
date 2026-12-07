import json
import io
import tempfile
from pathlib import Path
from datetime import date, datetime, timedelta, timezone as dt_timezone
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser, Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import Client, SimpleTestCase, TestCase, override_settings
from PIL import Image

from .content import body_sections, sanitize_html
from .models import NewsArticle, NewsImage, NewsPinSlot
from .services import delete_article, pin_article, public_articles, save_article, unpin_article

NOW = datetime(2030, 6, 10, 12, tzinfo=dt_timezone.utc)
DAY = date(2030, 6, 10)


class NewsContentTests(SimpleTestCase):
    def test_practical_rich_text_retained(self):
        text = '<h2>Heading</h2><p><strong>Bold</strong> <em>Italic</em> <u>Underlined</u><br>line</p><blockquote>Quote</blockquote><ul><li>List</li></ul>'
        self.assertEqual(sanitize_html(text), text)

    def test_scripts_images_handlers_styles_and_unsafe_links_removed(self):
        text = '<p onclick="bad()" style="color:red">Text<img src="https://example.test/x.jpg"><script>secret()</script><iframe src="https://example.test"></iframe><a href="javascript:bad()">bad</a></p>'
        clean = sanitize_html(text)
        for unsafe in ("onclick", "style", "img", "script", "secret()", "iframe", "javascript"):
            self.assertNotIn(unsafe, clean)
        safe = sanitize_html('<a href="https://example.test">Link</a>')
        self.assertIn('rel="noopener noreferrer nofollow"', safe)
        self.assertEqual(sanitize_html(clean), clean)

    def test_news_limit_is_independent_from_guestbook(self):
        self.assertIn("x" * 5000, sanitize_html('<p>' + 'x' * 5000 + '</p>'))
        for text in (None, 'x' * 100001, '\x00'):
            with self.assertRaises(ValidationError):
                sanitize_html(text)
        with self.assertRaises(ValidationError):
            sanitize_html('<a href="https://example.test">x</a>' * 2500)

    def test_balanced_midpoint_preserves_markup_entities_and_lists(self):
        text = sanitize_html('<p>First &amp; second</p><ul><li>One</li><li>Two</li></ul><p>Last paragraph</p>')
        first, second = body_sections(text)
        self.assertEqual(first + second, text)
        self.assertEqual(sanitize_html(first), first)
        self.assertEqual(sanitize_html(second), second)
        self.assertEqual(body_sections(''), ['', ''])


class NewsFixture:
    def setUp(self):
        super().setUp()
        self.user = get_user_model().objects.create_user(username="reader")
        self.admin = get_user_model().objects.create_user(username="manager")
        self.admin.groups.add(Group.objects.get_or_create(name="webmaster")[0])
        self.superuser = get_user_model().objects.create_user(username="root", is_superuser=True)
        self.clock = patch("news.services.timezone.now", return_value=NOW)
        self.clock.start()
        self.addCleanup(self.clock.stop)

    def article(self, **values):
        return save_article(self.admin, {"headline_translations": {"de": "Titel"},
                                         "body_translations": {"de": "<p>Text</p>"}, "published": True, **values})

    def image(self, **values):
        return {"url": "https://example.test/photo.jpg", "alt_translations": {"de": "Bild"},
                "position": "middle", "alignment": "right", "collapsed": False, **values}

    def ids(self):
        return list(public_articles().values_list("pk", flat=True))

    def assert_code(self, code, function, *args, **kwargs):
        with self.assertRaises(ValidationError) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)


class NewsTests(NewsFixture, TestCase):
    def test_migration_seeds_exactly_three_empty_slots(self):
        self.assertEqual(list(NewsPinSlot.objects.order_by("number").values_list(
            "number", "article_id", "starts_on", "ends_on")), [(1, None, None, None), (2, None, None, None), (3, None, None, None)])

    def test_publication_requires_flag_and_active_period(self):
        self.article(published=False)
        current = self.article(available_from=DAY, available_until=DAY)
        self.article(available_from=DAY + timedelta(days=1))
        self.article(available_until=DAY - timedelta(days=1))
        self.assertEqual(self.ids(), [current.pk])

    def test_all_open_boundary_combinations_are_inclusive(self):
        for start, end in ((None, None), (DAY, None), (None, DAY), (DAY, DAY)):
            article = self.article(available_from=start, available_until=end)
            self.assertIn(article.pk, self.ids())
        with patch("news.services.timezone.now", return_value=NOW + timedelta(days=1000)):
            self.assertEqual(public_articles().count(), 2)
            self.assertEqual(NewsArticle.objects.filter(published=True).count(), 4)

    def test_berlin_day_boundaries_and_dst(self):
        article = self.article(available_from=DAY, available_until=DAY)
        for instant, expected in (
            (datetime(2030, 6, 9, 21, 59, tzinfo=dt_timezone.utc), False),
            (datetime(2030, 6, 9, 22, tzinfo=dt_timezone.utc), True),
            (datetime(2030, 6, 10, 21, 59, tzinfo=dt_timezone.utc), True),
            (datetime(2030, 6, 10, 22, tzinfo=dt_timezone.utc), False),
        ):
            with patch("news.services.timezone.now", return_value=instant):
                self.assertEqual(article.pk in self.ids(), expected)
        dst = date(2030, 3, 31)
        article = self.article(available_from=dst, available_until=dst)
        for hour in (0, 1, 2):
            with patch("news.services.timezone.now", return_value=datetime(2030, 3, 31, hour, tzinfo=dt_timezone.utc)):
                self.assertIn(article.pk, self.ids())

    def test_invalid_publication_and_pin_ranges_rejected(self):
        with self.assertRaises(ValidationError):
            self.article(available_from=DAY, available_until=DAY - timedelta(days=1))
        article = self.article(available_from=DAY, available_until=DAY + timedelta(days=3))
        for start, end in ((None, None), (None, DAY), (DAY, None),
                           (DAY - timedelta(days=1), DAY), (DAY, DAY + timedelta(days=4))):
            self.assert_code("pin_outside_publication", pin_article, self.admin, article.pk, starts_on=start, ends_on=end)
        self.assert_code("invalid_period", pin_article, self.admin, article.pk, starts_on=DAY + timedelta(days=1), ends_on=DAY)

    def test_open_pin_boundaries_only_match_open_publication_boundaries(self):
        for start, end in ((None, None), (DAY, None), (None, DAY), (DAY, DAY)):
            article = self.article(available_from=start, available_until=end)
            pin_article(self.admin, article.pk, starts_on=start, ends_on=end, slot=1)
            self.assertTrue(public_articles().get(pk=article.pk).is_pinned)

    def test_pin_future_start_and_inclusive_end_and_no_publication_override(self):
        article = self.article(available_from=DAY, available_until=DAY + timedelta(days=3))
        pin_article(self.admin, article.pk, starts_on=DAY + timedelta(days=1), ends_on=DAY + timedelta(days=2))
        self.assertFalse(public_articles().get(pk=article.pk).is_pinned)
        for days, expected in ((1, True), (2, True), (3, False)):
            with patch("news.services.timezone.now", return_value=NOW + timedelta(days=days)):
                self.assertEqual(public_articles().get(pk=article.pk).is_pinned, expected)
        with patch("news.services.timezone.now", return_value=NOW + timedelta(days=4)):
            self.assertNotIn(article.pk, self.ids())

    def test_three_slots_limit_explicit_replacement_and_future_reservation(self):
        articles = [self.article() for _ in range(4)]
        for article in articles[:3]:
            pin_article(self.admin, article.pk, starts_on=DAY + timedelta(days=1))
        self.assert_code("pin_limit", pin_article, self.admin, articles[3].pk)
        pin_article(self.admin, articles[3].pk, slot=2)
        self.assertEqual(NewsPinSlot.objects.get(number=2).article_id, articles[3].pk)
        pin_article(self.admin, articles[0].pk, slot=3)
        self.assertEqual(NewsPinSlot.objects.filter(article=articles[0]).count(), 1)
        self.assertIsNone(NewsPinSlot.objects.get(number=1).article_id)

    def test_expired_slot_reused_and_existing_expired_assignment_can_be_preserved(self):
        first, second = self.article(), self.article()
        pin_article(self.admin, first.pk, ends_on=DAY)
        with patch("news.services.timezone.now", return_value=NOW + timedelta(days=1)):
            save_article(self.admin, {"headline_translations": {"de": "Neu"}, "pin": {
                "enabled": True, "ends_on": DAY}}, first.pk)
            pin_article(self.admin, second.pk)
            self.assertEqual(NewsPinSlot.objects.get(number=1).article_id, second.pk)

    def test_publication_change_cannot_invalidate_pin_and_can_update_both_atomically(self):
        article = self.article()
        pin_article(self.admin, article.pk)
        self.assert_code("pin_outside_publication", save_article, self.admin, {"available_from": DAY}, article.pk)
        article.refresh_from_db()
        self.assertIsNone(article.available_from)
        save_article(self.admin, {"available_from": DAY, "pin": {"enabled": True, "starts_on": DAY}}, article.pk)
        self.assertEqual(NewsPinSlot.objects.get(article=article).starts_on, DAY)

    def test_drafts_cannot_be_pinned_and_invalid_arguments_rejected(self):
        article = self.article(published=False)
        self.assert_code("pin_requires_published", pin_article, self.admin, article.pk)
        for value in (None, [], {"enabled": "true"}):
            self.assert_code("invalid_pin", save_article, self.admin, {"pin": value}, article.pk)
        article = self.article()
        self.assert_code("invalid_pin_slot", pin_article, self.admin, article.pk, slot=True)
        self.assert_code("pin_expiry_past", pin_article, self.admin, article.pk, ends_on=DAY - timedelta(days=1))

    def test_unpublish_delete_and_unpin_clear_assignment_dates(self):
        for operation in (lambda article: save_article(self.admin, {"published": False}, article.pk),
                          lambda article: delete_article(self.admin, article.pk),
                          lambda article: unpin_article(self.admin, article.pk)):
            article = self.article()
            pin_article(self.admin, article.pk, starts_on=DAY, ends_on=DAY)
            operation(article)
            self.assertFalse(NewsPinSlot.objects.exclude(article=None).exists())
            self.assertFalse(NewsPinSlot.objects.exclude(starts_on=None, ends_on=None).exists())

    def test_order_is_pinned_then_creation_then_id_not_slot(self):
        articles = sorted([self.article() for _ in range(4)], key=lambda article: article.pk, reverse=True)
        pin_article(self.admin, articles[1].pk, slot=3)
        pin_article(self.admin, articles[2].pk, slot=1)
        self.assertEqual(self.ids(), [articles[1].pk, articles[2].pk, articles[0].pk, articles[3].pk])
        NewsArticle.objects.filter(pk=articles[3].pk).update(created_at=NOW + timedelta(seconds=1))
        self.assertEqual(self.ids(), [articles[1].pk, articles[2].pk, articles[3].pk, articles[0].pk])

    def test_images_limit_selected_image_and_atomic_replacement(self):
        article = self.article(images=[self.image(collapsed=True), self.image(), self.image()])
        for images, code in (([self.image()] * 4, "image_limit"),
                             ([self.image(collapsed=True)] * 2, "collapsed_image_limit")):
            self.assert_code(code, save_article, self.admin, {"headline_translations": {"de": "Changed"}, "images": images}, article.pk)
            article.refresh_from_db()
            self.assertEqual(article.headline_translations, {"de": "Titel"})
            self.assertEqual(article.images.count(), 3)
        save_article(self.admin, {"images": [self.image(collapsed=True)]}, article.pk)
        self.assertEqual(article.images.count(), 1)

    def test_invalid_image_urls_metadata_and_languages(self):
        for image in (self.image(url="javascript:bad()"), self.image(url="http://example.test/x.jpg"),
                      self.image(position="sideways"), self.image(alignment="center"), self.image(collapsed=1),
                      self.image(alt_translations={"fr": "Photo"}), self.image(extra=True)):
            with self.assertRaises(ValidationError):
                self.article(images=[image])

    def test_image_and_pin_db_constraints(self):
        article = self.article(images=[self.image(collapsed=True)])
        for values in ({"number": 4}, {"number": 1}, {"number": 2, "collapsed": True}, {"number": 2, "position": "side"}):
            with self.assertRaises(IntegrityError), transaction.atomic():
                NewsImage.objects.create(article=article, url="https://example.test/x.jpg", **values)
        pin_article(self.admin, article.pk)
        for operation in (lambda: NewsPinSlot.objects.filter(number=2).update(article=article),
                          lambda: NewsPinSlot.objects.create(number=4)):
            with self.assertRaises(IntegrityError), transaction.atomic():
                operation()
        with self.assertRaises(ValidationError), transaction.atomic():
            NewsPinSlot.objects.all().delete()

    def test_translations_optional_variants_and_sanitized_storage(self):
        article = self.article(headline_translations={"es": "Hola"}, body_translations={"es": '<p onclick="bad()">Hola</p>'})
        self.assertEqual(article.headline_translations, {"es": "Hola"})
        self.assertEqual(article.body_translations, {"es": '<p>Hola</p>'})
        with self.assertRaises(ValidationError):
            self.article(headline_translations={})

    def test_management_permissions_all_services(self):
        article = self.article()
        self.admin.is_active = False
        for user in (None, AnonymousUser(), self.user, self.admin):
            for operation in (lambda: save_article(user, {}, article.pk), lambda: delete_article(user, article.pk),
                              lambda: pin_article(user, article.pk), lambda: unpin_article(user, article.pk)):
                with self.assertRaises(PermissionDenied):
                    operation()
        self.assertTrue(save_article(self.superuser, {"published": True}, article.pk).published)


class NewsAPITests(NewsFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client(enforce_csrf_checks=True)
        self.client.get('/api/news/')

    def send(self, method, url, data=None, csrf=True):
        return getattr(self.client, method)(url, json.dumps(data), content_type="application/json",
                                           **({"HTTP_X_CSRFTOKEN": self.client.cookies['csrftoken'].value} if csrf else {}))

    def test_anonymous_list_and_detail_only_include_current_published_articles(self):
        article = self.article()
        hidden = [self.article(published=False), self.article(available_from=DAY + timedelta(days=1))]
        result = self.client.get('/api/news/')
        self.assertEqual(result.status_code, 200)
        self.assertEqual([row['id'] for row in result.json()['articles']], [str(article.pk)])
        self.assertEqual(result['Cache-Control'], 'private, no-store')
        for item in hidden:
            self.assertEqual(self.client.get(f'/api/news/{item.pk}/').status_code, 404)

    def test_read_serialization_resanitizes_direct_db_changes_and_provides_balanced_sections(self):
        article = self.article(images=[self.image(collapsed=True)])
        NewsArticle.objects.filter(pk=article.pk).update(body_translations={"de": '<p onclick="bad()">Text</p><script>bad()</script>'})
        data = self.client.get(f'/api/news/{article.pk}/').json()
        self.assertEqual(data['body_translations'], {"de": '<p>Text</p>'})
        self.assertEqual(''.join(data['body_sections']['de']), '<p>Text</p>')
        self.assertNotIn('published', data)
        self.assertTrue(data['images'][0]['collapsed'])

    def test_admin_endpoints_reject_anonymous_and_ordinary_users(self):
        article = self.article()
        for user in (None, self.user):
            if user:
                self.client.force_login(user)
            for method, url, data in (
                ('get', '/api/news/admin/', None), ('get', f'/api/news/admin/{article.pk}/', None),
                ('get', '/api/news/admin/unpublished-count/', None),
                ('post', '/api/news/admin/image/', {}),
                ('post', '/api/news/admin/', {}), ('patch', f'/api/news/admin/{article.pk}/', {}),
                ('delete', f'/api/news/admin/{article.pk}/', None),
                ('post', f'/api/news/admin/{article.pk}/actions/', {"action": "publish"}),
            ):
                result = self.client.get(url) if method == 'get' else self.send(method, url, data)
                self.assertEqual(result.status_code, 403)

    def test_unpublished_count_is_global_and_admin_only(self):
        self.article(published=False)
        self.article(published=False, available_from=DAY + timedelta(days=1))
        self.article(available_from=DAY + timedelta(days=1))
        self.assertNotIn('unpublished_count', self.client.get('/api/news/').json())
        for manager in (self.admin, self.superuser):
            self.client.force_login(manager)
            result = self.client.get('/api/news/admin/unpublished-count/')
            self.assertEqual(result.json(), {'unpublished_count': 2})
            self.assertEqual(result['Cache-Control'], 'private, no-store')
            for status in ('all', 'draft', 'published'):
                self.assertEqual(self.client.get('/api/news/admin/?status=' + status).json()['unpublished_count'], 2)

    def test_unpublished_count_updates_after_management_mutations(self):
        self.client.force_login(self.admin)
        result = self.send('post', '/api/news/admin/', {'headline_translations': {'en': 'Draft'}})
        self.assertEqual(result.json()['unpublished_count'], 1)
        url = f"/api/news/admin/{result.json()['id']}/"
        self.assertEqual(self.send('patch', url, {'published': True}).json()['unpublished_count'], 0)
        for action, expected in (('unpublish', 1), ('publish', 0), ('unpublish', 1)):
            self.assertEqual(self.send('post', url + 'actions/', {'action': action}).json()['unpublished_count'], expected)
        self.assertEqual(self.send('delete', url).json()['unpublished_count'], 0)

    def test_manager_create_update_publish_pin_unpin_and_delete(self):
        self.client.force_login(self.admin)
        result = self.send('post', '/api/news/admin/', {"headline_translations": {"en": "News"}, "images": [self.image()]})
        self.assertEqual(result.status_code, 201, result.content)
        article_id = result.json()['id']
        url = f'/api/news/admin/{article_id}/'
        result = self.send('patch', url, {"published": True, "available_from": DAY.isoformat(),
                                        "pin": {"enabled": True, "starts_on": DAY.isoformat()}})
        self.assertEqual(result.status_code, 200, result.content)
        self.assertEqual(self.client.get('/api/news/').json()['count'], 1)
        for action in ('unpin', 'unpublish', 'publish'):
            self.assertEqual(self.send('post', url + 'actions/', {"action": action}).status_code, 200)
        self.assertEqual(self.send('delete', url).status_code, 200)
        self.assertFalse(NewsArticle.objects.filter(pk=article_id).exists())

    def test_csrf_required_for_mutations(self):
        article = self.article()
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post('/api/news/admin/image/').status_code, 403)
        for method, url, data in (('post', '/api/news/admin/', {}), ('patch', f'/api/news/admin/{article.pk}/', {}),
                                  ('delete', f'/api/news/admin/{article.pk}/', None),
                                  ('post', f'/api/news/admin/{article.pk}/actions/', {"action": "unpublish"})):
            self.assertEqual(self.send(method, url, data, csrf=False).status_code, 403)

    def test_image_upload_uses_cms_storage_and_can_be_saved_replaced_and_removed(self):
        self.client.force_login(self.admin)
        for manager in (self.admin, self.superuser):
            self.client.force_login(manager)
            with tempfile.TemporaryDirectory() as directory, override_settings(
                DEBUG=True, ALLOWED_HOSTS=['localhost'], STORAGES={'cms': {
                    'BACKEND': 'django.core.files.storage.FileSystemStorage',
                    'OPTIONS': {'location': directory, 'base_url': '/cms-media/'},
                }}
            ):
                for image_format in ('JPEG', 'PNG', 'WEBP'):
                    source = io.BytesIO()
                    Image.new('RGB', (12, 8), 'red').save(source, format=image_format)
                    result = self.client.post('/api/news/admin/image/',
                        {'image': SimpleUploadedFile('photo.' + image_format.lower(), source.getvalue())},
                        HTTP_HOST='localhost', HTTP_X_CSRFTOKEN=self.client.cookies['csrftoken'].value)
                    self.assertEqual(result.status_code, 200, result.content)
                    url = result.json()['url']
                    self.assertRegex(url, r'^http://localhost/cms-media/news/[0-9a-f]{32}\.jpg$')
                    with Image.open(Path(directory) / 'news' / url.rsplit('/', 1)[1]) as stored:
                        self.assertEqual(stored.format, 'JPEG')
                    article = save_article(manager, {'headline_translations': {'en': 'Uploaded'},
                                                   'images': [self.image(url=url)]})
                    self.assertEqual(article.images.get().url, url)
                    save_article(manager, {'images': [self.image()]}, article.pk)
                    save_article(manager, {'images': []}, article.pk)
                    self.assertFalse(article.images.exists())
                    with override_settings(DEBUG=False):
                        self.assertRaises(ValidationError, save_article, manager, {'images': [self.image(url=url)]}, article.pk)

    def test_image_upload_rejects_invalid_and_oversized_files(self):
        self.client.force_login(self.admin)
        for content, expected in ((b'<svg></svg>', 'image_format'), (b'x' * (5 * 1024 * 1024 + 1), 'image_size')):
            with patch('news.views.storages') as storage:
                result = self.client.post('/api/news/admin/image/',
                    {'image': SimpleUploadedFile('image.png', content, content_type='image/png')},
                    HTTP_X_CSRFTOKEN=self.client.cookies['csrftoken'].value)
                self.assertEqual(result.status_code, 400)
                self.assertEqual(result.json()['error'], expected)
                storage.__getitem__.assert_not_called()

    def test_superuser_can_inspect_drafts_without_public_visibility_bypass(self):
        article = self.article(published=False)
        self.client.force_login(self.superuser)
        self.assertEqual(self.client.get(f'/api/news/admin/{article.pk}/').status_code, 200)
        self.assertEqual(self.client.get('/api/news/').json()['count'], 0)

    def test_bad_requests_and_pagination(self):
        self.client.force_login(self.admin)
        article = self.article()
        for data in ([], None, {"pin": []}, {"published": "yes"}, {"unknown": True}):
            self.assertEqual(self.send('patch', f'/api/news/admin/{article.pk}/', data).status_code, 400)
        for data in ({"action": []}, {"action": "other"}, {"action": "publish", "extra": True}):
            self.assertEqual(self.send('post', f'/api/news/admin/{article.pk}/actions/', data).status_code, 400)
        for page, status in (('0', 400), ('bad', 400), ('2', 404)):
            self.assertEqual(self.client.get('/api/news/?page=' + page).status_code, status)

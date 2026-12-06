from types import SimpleNamespace

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from .content import character_count, display_html, plain_text, prepare_greeting, sanitize_html


class GreetingContentTests(SimpleTestCase):
    def test_supported_elements(self):
        for html in ("<p>Hello<br>world</p>", "<strong>Bold</strong>", "<em>Italic</em>",
                     "<u>Underline</u>", "<ul><li><p>Bullet</p></li></ul>",
                     "<ol><li><p>Number</p></li></ol>"):
            with self.subTest(html=html):
                self.assertEqual(prepare_greeting(html), html)
        link = prepare_greeting('<p><a href="https://example.com/">Link</a></p>')
        self.assertIn('href="https://example.com/"', link)
        self.assertIn('rel="noopener noreferrer nofollow"', link)

    def test_removes_unsupported_content_and_attributes(self):
        html = ('<p style="color:red" onclick="alert(1)" id="bad">Hello '
                '<strong class="bad">world</strong><script>alert(1)</script>'
                '<style>body{display:none}</style><iframe src="https://evil.test">hidden</iframe>'
                '<img src=x onerror=alert(1)><svg onload="alert(1)"><text>hidden</text></svg>'
                '<video src=x></video></p><h1>Heading text</h1><!-- comment -->')
        cleaned = prepare_greeting(html)
        for unwanted in ("style=", "onclick", "class=", "id=", "script", "alert", "iframe", "<img",
                         "<svg", "<video", "<h1", "hidden", "<!--"):
            self.assertNotIn(unwanted, cleaned)
        self.assertIn("Hello <strong>world</strong>", cleaned)
        self.assertIn("Heading text", cleaned)

    def test_links_allow_only_absolute_http_and_https(self):
        for url in ("javascript:alert(1)", "data:text/html,test", "vbscript:test", "mailto:a@example.com",
                    "//evil.test", "/relative", "#anchor", "https:example.com", "java&#x09;script:alert(1)"):
            with self.subTest(url=url):
                self.assertNotIn("href=", sanitize_html(f'<a href="{url}">Link</a>'))
        self.assertIn('href="http://example.com"', prepare_greeting('<a href="http://example.com">Link</a>'))

    def test_idempotence_including_malformed_and_adversarial_markup(self):
        for html in ('<p><strong>Hello</strong><br><u>world</u></p>',
                     '<a href="https://example.com" target="_blank" rel="opener">Link</a>',
                     '<p onclick=x>hello<script>bad</script><img src=x></p>',
                     '<math><mtext><table><mglyph><style><!--</style><img title="--><img src=x onerror=alert(1)>">',
                     '<ul><li>one<li><em>two</ul>', '<p>&lt;script&gt; &amp; text</p>'):
            with self.subTest(html=html):
                cleaned = sanitize_html(html)
                self.assertEqual(sanitize_html(cleaned), cleaned)

    def test_limit_counts_text_after_sanitizing_not_markup_or_attributes(self):
        html = '<p><strong>' + 'x' * 2000 + '</strong></p>'
        self.assertEqual(prepare_greeting(html), html)
        self.assertEqual(character_count(plain_text(html)), 2000)
        with self.assertRaises(ValidationError):
            prepare_greeting('<p>' + 'x' * 2001 + '</p>')
        with self.assertRaises(ValidationError):
            prepare_greeting('x' * 2000 + '<span style="display:none">x</span>')
        self.assertEqual(prepare_greeting('<a href="https://example.com/' + 'a' * 3000 + '">Hi</a>').count('Hi'), 1)

    def test_unicode_graphemes_are_not_code_points_or_utf16_units(self):
        for character in ('\U0001f600', 'e\u0301', '\U0001f1e9\U0001f1ea',
                          '\U0001f44d\U0001f3fd', '\U0001f468\u200d\U0001f469\u200d\U0001f467\u200d\U0001f466'):
            with self.subTest(character=ascii(character)):
                self.assertEqual(character_count(character), 1)
                self.assertEqual(prepare_greeting('<p>' + character * 2000 + '</p>'), '<p>' + character * 2000 + '</p>')
                with self.assertRaises(ValidationError):
                    prepare_greeting('<p>' + character * 2001 + '</p>')

    def test_empty_and_formatting_only_are_rejected_after_sanitizing(self):
        for html in ('', ' ', '<p></p>', '<p><br></p>', '<strong> </strong>', '<p>&nbsp;</p>',
                     '<script>visible only in a script</script>', '<img src=x>', '<p>\u200b</p>'):
            with self.subTest(html=html), self.assertRaises(ValidationError):
                prepare_greeting(html)

    def test_legacy_is_literal_and_rich_display_is_sanitized_again(self):
        legacy = SimpleNamespace(text='<strong>literal</strong>\n<script>literal too</script>', text_is_html=False)
        rendered = display_html(legacy)
        self.assertIn('&lt;strong&gt;literal&lt;/strong&gt;<br>', rendered)
        self.assertNotIn('<script>', rendered)
        self.assertEqual(plain_text(rendered), legacy.text)
        rich = SimpleNamespace(text='<p onclick=x>Hi<script>bad</script></p>', text_is_html=True)
        self.assertEqual(display_html(rich), '<p>Hi</p>')

    def test_visible_block_and_line_break_rules(self):
        self.assertEqual(plain_text('<p>a<br>b</p><p>c</p>'), 'a\nb\nc')
        self.assertEqual(plain_text('<ul><li><p>a</p></li><li><p>b</p></li></ul>'), 'a\nb')

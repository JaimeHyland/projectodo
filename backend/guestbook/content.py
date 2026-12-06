"""Guestbook's fixed HTML policy and independently counted visible characters."""
from html import escape
from html.parser import HTMLParser
from urllib.parse import urlsplit

import nh3
import regex
from django.core.exceptions import ValidationError

MAX_TEXT_LENGTH = 2000
MAX_CONTENT_BYTES = 128 * 1024


def _link_attribute(tag, name, value):
    if tag == "a" and name == "rel":
        return "noopener noreferrer nofollow"
    if tag != "a" or name != "href":
        return None
    value = value.strip()
    if any(ord(char) <= 32 or ord(char) == 127 for char in value):
        return None
    try:
        url = urlsplit(value)
        return value if url.scheme.lower() in {"http", "https"} and url.netloc else None
    except ValueError:
        return None


_CLEANER = nh3.Cleaner(
    tags={"p", "br", "strong", "em", "u", "ul", "ol", "li", "a"},
    attributes={"a": {"href"}},
    attribute_filter=_link_attribute,
    url_schemes={"http", "https"},
    url_relative="deny",
    link_rel="noopener noreferrer nofollow",
    clean_content_tags={"script", "style", "iframe", "object", "embed", "svg", "math",
                        "template", "video", "audio", "canvas", "head", "noscript",
                        "textarea", "select", "form"},
    strip_comments=True,
)


def sanitize_html(value):
    return _CLEANER.clean(value)


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag == "br":
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"p", "li"} and self.parts and not self.parts[-1].endswith("\n"):
            self.parts.append("\n")


def plain_text(safe_html):
    parser = _Text()
    parser.feed(safe_html)
    parser.close()
    # Paragraph/list boundaries count as one newline; trailing structural breaks do not.
    return "".join(parser.parts).rstrip("\n")


def character_count(text):
    return len(regex.findall(r"\X", text))


def prepare_greeting(value):
    if not isinstance(value, str) or "\x00" in value:
        raise ValidationError("invalid_text", code="invalid_text")
    try:
        if len(value.encode("utf-8")) > MAX_CONTENT_BYTES:
            raise ValueError
        cleaned = sanitize_html(value)
        if len(cleaned.encode("utf-8")) > MAX_CONTENT_BYTES:
            raise ValueError
    except (ValueError, UnicodeError) as error:
        raise ValidationError("invalid_text", code="invalid_text") from error
    text = plain_text(cleaned)
    meaningful = regex.sub(r"\p{Default_Ignorable_Code_Point}", "", text).strip()
    if not meaningful or character_count(text) > MAX_TEXT_LENGTH:
        raise ValidationError("invalid_text", code="invalid_text")
    return cleaned


def display_html(entry):
    # Legacy text is escaped, never guessed to be HTML. Re-clean rich records on
    # every API read, including moderation, to protect against direct DB writes.
    if not entry.text_is_html:
        return "<p>" + escape(entry.text).replace("\n", "<br>") + "</p>"
    return sanitize_html(entry.text)

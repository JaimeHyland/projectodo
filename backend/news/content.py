"""News-only HTML policy. Images are separate assets, never body markup."""
from html.parser import HTMLParser
from itertools import accumulate
from urllib.parse import urlsplit

import nh3
from django.core.exceptions import ValidationError

MAX_BODY_BYTES = 100000


def link_attribute(tag, name, value):
    if tag == "a" and name == "rel":
        return "noopener noreferrer nofollow"
    if tag != "a" or name != "href":
        return None
    try:
        url = urlsplit(value)
        if (url.scheme.lower() in {"http", "https"} and url.netloc and not url.username
                and not url.password and not any(ord(char) <= 32 for char in value)):
            return value
    except ValueError:
        pass
    return None


CLEANER = nh3.Cleaner(
    tags={"p", "br", "strong", "em", "u", "s", "ul", "ol", "li", "a", "h2", "h3", "blockquote", "hr"},
    attributes={"a": {"href"}}, attribute_filter=link_attribute,
    url_schemes={"https", "http"}, url_relative="deny", link_rel="noopener noreferrer nofollow",
    clean_content_tags={"script", "style", "iframe", "object", "embed", "svg", "math", "template",
                        "video", "audio", "canvas", "head", "noscript", "textarea", "form", "select"},
    strip_comments=True,
)


def sanitize_html(value):
    if not isinstance(value, str) or "\x00" in value:
        raise ValidationError("invalid_body", code="invalid_body")
    try:
        if len(value.encode("utf-8")) > MAX_BODY_BYTES:
            raise ValueError
        cleaned = CLEANER.clean(value)
        if len(cleaned.encode("utf-8")) > MAX_BODY_BYTES:
            raise ValueError
        return cleaned
    except (ValueError, UnicodeError):
        raise ValidationError("invalid_body", code="invalid_body") from None


class BodyBlocks(HTMLParser):
    """Keep whole top-level HTML blocks; never split a tag or a nested list."""
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.depth = 0
        self.blocks = []
        self.current = []

    def append(self, value):
        self.current.append(value)

    def flush(self):
        if self.current:
            self.blocks.append("".join(self.current))
            self.current = []

    def handle_starttag(self, tag, attrs):
        self.append(self.get_starttag_text())
        if tag not in {"br", "hr"}:
            self.depth += 1
        if self.depth == 0:
            self.flush()

    def handle_endtag(self, tag):
        self.append(f"</{tag}>")
        self.depth = max(0, self.depth - 1)
        if self.depth == 0:
            self.flush()

    def handle_data(self, data):
        self.append(data)

    def handle_entityref(self, name):
        self.append(f"&{name};")

    def handle_charref(self, name):
        self.append(f"&#{name};")


def body_sections(safe_html):
    parser = BodyBlocks()
    parser.feed(safe_html)
    parser.flush()
    # Middle images sit at the nearest complete block boundary to half the HTML.
    blocks = parser.blocks
    sizes = list(accumulate(len(block) for block in blocks))
    boundary = min(range(len(blocks)), key=lambda index: abs(sizes[index] - sizes[-1] / 2)) + 1 if blocks else 0
    return ["".join(blocks[:boundary]), "".join(blocks[boundary:])]

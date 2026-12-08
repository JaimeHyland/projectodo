"""Small, adjustable electronic-paper template. No browser or remote asset fetching."""
import io
from html import escape
from html.parser import HTMLParser
from pathlib import Path

import reportlab
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import HRFlowable, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer

from .content import sanitize_html
from .services import boilerplate_for
from .validation import BERLIN

LABELS = {
    "en": {"press": "Press release", "contact": "Press contact", "about": "About Projectodo",
           "embargo": "Embargo — publication permitted after"},
    "de": {"press": "Pressemitteilung", "contact": "Pressekontakt", "about": "Über Projectodo",
           "embargo": "Sperrfrist — Veröffentlichung erlaubt ab"},
    "es": {"press": "Comunicado de prensa", "contact": "Contacto de prensa", "about": "Acerca de Projectodo",
           "embargo": "Embargo — publicación permitida a partir de"},
}


class HtmlTree(HTMLParser):
    def __init__(self, value):
        super().__init__(convert_charrefs=True)
        self.root = ["root", {}, []]
        self.stack = [self.root]
        self.feed(sanitize_html(value))

    def handle_starttag(self, tag, attrs):
        node = [tag, dict(attrs), []]
        self.stack[-1][2].append(node)
        if tag not in {"br", "hr"}:
            self.stack.append(node)

    def handle_endtag(self, tag):
        if len(self.stack) > 1:
            self.stack.pop()

    def handle_data(self, data):
        self.stack[-1][2].append(data)


def inline(node):
    if isinstance(node, str):
        return escape(node)
    tag, attrs, children = node
    text = "".join(inline(child) for child in children)
    if tag == "br":
        return "<br/>"
    if tag in {"strong", "em", "u", "s"}:
        mapped = {"strong": "b", "em": "i", "u": "u", "s": "strike"}[tag]
        return f"<{mapped}>{text}</{mapped}>"
    if tag == "a" and attrs.get("href"):
        return f'<a href="{escape(attrs["href"], quote=True)}" color="#453657"><u>{text}</u></a>'
    return text


def flowables(nodes, styles):
    result = []
    pending = []

    def flush():
        if pending:
            text = "".join(inline(node) for node in pending)
            if text.strip():
                result.append(Paragraph(text, styles["body"]))
            pending.clear()

    for node in nodes:
        if isinstance(node, str) or node[0] not in {"p", "h2", "h3", "blockquote", "ul", "ol", "hr"}:
            pending.append(node)
            continue
        flush()
        tag, _, children = node
        if tag in {"ul", "ol"}:
            items = [ListItem(flowables(child[2], styles) or [Paragraph(" ", styles["body"])])
                     for child in children if not isinstance(child, str) and child[0] == "li"]
            if items:
                result.append(ListFlowable(items, bulletType="1" if tag == "ol" else "bullet",
                                           leftIndent=16, bulletFontName="Press", bulletFontSize=8))
        elif tag == "blockquote":
            result.extend(flowables(children, {**styles, "body": styles["quote"]}))
        elif tag == "hr":
            result.append(HRFlowable(width="100%", color=colors.HexColor("#c6b5dc")))
        else:
            result.append(Paragraph("".join(inline(child) for child in children) or " ", styles.get(tag, styles["body"])))
    flush()
    return result


def release_pdf(release, now):
    font_dir = Path(reportlab.__file__).parent / "fonts"
    # ReportLab ships these fonts; no OS-specific paths or downloaded assets.
    for name, file in [("Press", "Vera.ttf"), ("PressBold", "VeraBd.ttf"),
                       ("PressItalic", "VeraIt.ttf"), ("PressBoldItalic", "VeraBI.ttf")]:
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(font_dir / file)))
    pdfmetrics.registerFontFamily("Press", normal="Press", bold="PressBold", italic="PressItalic", boldItalic="PressBoldItalic")
    body = ParagraphStyle("body", fontName="Press", fontSize=10, leading=15, spaceAfter=8, splitLongWords=True)
    styles = {"body": body,
              "h2": ParagraphStyle("h2", parent=body, fontName="PressBold", fontSize=14, leading=19, keepWithNext=True),
              "h3": ParagraphStyle("h3", parent=body, fontName="PressBold", fontSize=12, leading=17, keepWithNext=True),
              "quote": ParagraphStyle("quote", parent=body, leftIndent=16, textColor=colors.HexColor("#50475a"))}
    title = ParagraphStyle("title", parent=styles["h2"], fontSize=20, leading=25, spaceAfter=12)
    labels = LABELS[release.locale]
    output = io.BytesIO()
    document = SimpleDocTemplate(output, pagesize=A4, rightMargin=22*mm, leftMargin=22*mm,
                                 topMargin=27*mm, bottomMargin=22*mm,
                                 title=release.headline, author="Projectodo")
    story = [Paragraph(escape(labels["press"]), styles["h3"]), Paragraph(escape(release.headline), title)]
    if release.subheadline:
        story.append(Paragraph(escape(release.subheadline), styles["h3"]))
    date = release.issue_date.strftime("%d.%m.%Y" if release.locale == "de" else "%d/%m/%Y")
    story.append(Paragraph(escape(" · ".join(filter(None, [release.dateline, date, release.category]))), body))
    if now < release.embargo_at:
        stamp = release.embargo_at.astimezone(BERLIN).strftime("%d.%m.%Y %H:%M:%S %Z (UTC%z)")
        story.append(Paragraph(f'<b>{escape(labels["embargo"])} {escape(stamp)}</b>', styles["quote"]))
    story += flowables(HtmlTree(release.body).root[2], styles)
    boilerplate = boilerplate_for(release)
    if boilerplate:
        story += [Spacer(1, 8), Paragraph(escape(labels["about"]), styles["h3"])]
        story += flowables(HtmlTree(boilerplate).root[2], styles)
    if release.contact:
        story += [Spacer(1, 8), Paragraph(escape(labels["contact"]), styles["h3"]),
                  Paragraph(escape(release.contact).replace("\n", "<br/>"), body)]

    def paper(canvas, doc):
        canvas.saveState()
        canvas.setFont("PressBold", 12)
        canvas.setFillColor(colors.HexColor("#453657"))
        canvas.drawString(22*mm, A4[1]-17*mm, "Projectodo")
        canvas.setStrokeColor(colors.HexColor("#c6b5dc"))
        canvas.line(22*mm, A4[1]-20*mm, A4[0]-22*mm, A4[1]-20*mm)
        canvas.setFont("Press", 8)
        canvas.drawRightString(A4[0]-22*mm, 13*mm, str(doc.page))
        canvas.restoreState()

    document.build(story, onFirstPage=paper, onLaterPages=paper)
    return output.getvalue()

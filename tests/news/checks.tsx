import assert from "node:assert/strict";
import { test } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import NewsArticleCard from "../../src/components/news/NewsArticleCard";
import NewsForm from "../../src/components/news/NewsForm";
import NewsModeration from "../../src/components/news/NewsModeration";
import { constrainNewsPin, newsExpansion, newsRequest, newsTeaser, newsText, type ManagedNews } from "../../src/lib/news";
import en from "../../src/messages/news/en.json";
import de from "../../src/messages/news/de.json";
import es from "../../src/messages/news/es.json";
import guestbook from "../../src/messages/guestbook/en.json";

const article: ManagedNews = {
  id: "00000000-0000-0000-0000-000000000001", created_at: "2030-06-10T12:00:00Z", published_at: "2030-06-10T12:00:00Z",
  headline_translations: { de: "Deutsch", en: "English", es: "Espanol" },
  subheadline_translations: { de: "Vorschau Deutsch", en: "English teaser", es: "Avance" },
  body_translations: { de: "<p>Text Deutsch</p>", en: "<p>English body</p>" },
  body_sections: { de: ["<p>Erste Haelfte</p>", "<p>Zweite Haelfte</p>"], en: ["<p>English body</p>", ""] },
  images: [
    { id: 1, url: "https://example.test/top.jpg", alt_translations: { de: "Bild DE", en: "Image EN" }, position: "top", alignment: "right", collapsed: false },
    { id: 2, url: "https://example.test/middle.jpg", alt_translations: {}, position: "middle", alignment: "left", collapsed: true },
    { id: 3, url: "https://example.test/bottom.jpg", alt_translations: {}, position: "bottom", alignment: "right", collapsed: false },
  ], published: true, available_from: null, available_until: null, is_pinned: false,
  pin_slot: null, pin_starts_on: null, pin_ends_on: null,
};

test("management heading shows the unpublished count, including zero, without inventing unknown counts", () => {
  for (const [count, title] of [[3, "News (3)"], [0, "News (0)"], [null, "News"]] as const) {
    const html = renderToStaticMarkup(<NewsModeration locale="en" messages={en.news} editorMessages={guestbook.guestbook}
      initialUnpublishedCount={count} />);
    assert.ok(html.includes(title));
    if (count === null) assert.ok(!html.includes("News ("));
  }
});

test("teaser and full article expansion are independent in both directions", () => {
  let state = { teaser: false, article: false };
  state = newsExpansion(state, "teaser");
  assert.deepEqual(state, { teaser: true, article: false });
  state = newsExpansion(state, "article");
  assert.deepEqual(state, { teaser: true, article: true });
  state = newsExpansion(state, "teaser");
  assert.deepEqual(state, { teaser: false, article: true });
  state = newsExpansion(state, "article");
  assert.deepEqual(state, { teaser: false, article: false });
});

test("teaser is derived from the subheadline, bounded without breaking emoji", () => {
  assert.equal(newsTeaser("  A\n subheadline  "), "A subheadline");
  assert.equal(newsTeaser("😀".repeat(150)), "😀".repeat(140) + "…");
});

test("collapsed article shows one chosen image, headline and teaser but no full body or original links", () => {
  const html = renderToStaticMarkup(<NewsArticleCard article={article} locale="de" messages={en.news} />);
  assert.equal((html.match(/<img /g) ?? []).length, 1);
  assert.ok(html.includes('src="https://example.test/middle.jpg"'));
  assert.doesNotMatch(html, /top\.jpg|bottom\.jpg|Erste Haelfte|Zweite Haelfte|<a /);
  assert.ok(html.includes("Vorschau Deutsch"));
  assert.equal((html.match(/aria-expanded="false"/g) ?? []).length, 2);
  assert.equal((html.match(/aria-controls=/g) ?? []).length, 2);
});

test("expanded article displays all images exactly once in the specified body positions", () => {
  const html = renderToStaticMarkup(<NewsArticleCard article={article} locale="de" messages={en.news} preview />);
  assert.equal((html.match(/<img /g) ?? []).length, 3);
  assert.equal((html.match(/src="https:\/\/example.test\/middle.jpg"/g) ?? []).length, 1);
  assert.ok(html.indexOf('src="https://example.test/top.jpg"') < html.indexOf("Erste Haelfte"));
  assert.ok(html.indexOf('src="https://example.test/middle.jpg"') > html.indexOf("Erste Haelfte"));
  assert.ok(html.indexOf('src="https://example.test/middle.jpg"') < html.indexOf("Zweite Haelfte"));
  assert.ok(html.indexOf('src="https://example.test/bottom.jpg"') > html.indexOf("Zweite Haelfte"));
  assert.match(html, /aria-expanded="true"/);
  assert.match(html, /aria-expanded="false"/);
});

test("image originals are separate new-tab links at the end, not clickable images or URL text", () => {
  const html = renderToStaticMarkup(<NewsArticleCard article={article} locale="en" messages={en.news} preview />);
  assert.equal((html.match(/target="_blank"/g) ?? []).length, 3);
  assert.equal((html.match(/rel="noopener noreferrer"/g) ?? []).length, 3);
  assert.doesNotMatch(html, /<a[^>]*>\s*<img|>https:\/\/example/);
  assert.ok(html.indexOf(en.news.originalImages) > html.indexOf('src="https://example.test/bottom.jpg"'));
});

test("images preserve aspect ratio and have no minimum width that would overflow narrow screens", () => {
  const html = renderToStaticMarkup(<NewsArticleCard article={article} locale="de" messages={en.news} preview />);
  assert.match(html, /h-auto w-auto max-w-full/);
  assert.match(html, /justify-end/);
  assert.match(html, /justify-start/);
  assert.doesNotMatch(html, /min-w-\[|height="|width="/);
});

test("only the selected text and alt variants render, with no fallback", () => {
  const html = renderToStaticMarkup(<NewsArticleCard article={article} locale="en" messages={en.news} preview />);
  assert.ok(html.includes("English body"));
  assert.ok(html.includes('alt="Image EN"'));
  assert.doesNotMatch(html, /Deutsch|Espanol|Vorschau|Avance|Bild DE/);
  const absent = renderToStaticMarkup(<NewsArticleCard article={{ ...article, headline_translations: { de: "Deutsch" },
    subheadline_translations: {}, body_translations: {}, body_sections: {} }} locale="es" messages={es.news} />);
  assert.doesNotMatch(absent, /Deutsch|Image EN|Bild DE/);
  assert.ok(absent.includes(es.news.missingTranslation));
});

test("unselected collapsed image can be omitted entirely and headlines remain escaped", () => {
  const html = renderToStaticMarkup(<NewsArticleCard article={{ ...article, headline_translations: { en: '<img src="evil">' },
    images: article.images.map(image => ({ ...image, collapsed: false })) }} locale="en" messages={en.news} />);
  assert.doesNotMatch(html, /<img /);
  assert.match(html, /&lt;img/);
});

test("pin date edits clamp both boundaries immediately to the publication period", () => {
  const pin = { enabled: true, slot: null, starts_on: "2029-01-01", ends_on: "2031-01-01" };
  assert.deepEqual(constrainNewsPin("2030-01-01", "2030-12-31", pin), {
    ...pin, starts_on: "2030-01-01", ends_on: "2030-12-31",
  });
  assert.deepEqual(constrainNewsPin("2030-01-01", "2030-12-31", { ...pin, starts_on: "", ends_on: "" }), {
    ...pin, starts_on: "2030-01-01", ends_on: "2030-12-31",
  });
});

test("open pin boundaries are retained only at unbounded publication ends and remain ordered", () => {
  const pin = { enabled: true, slot: null, starts_on: "", ends_on: "" };
  assert.deepEqual(constrainNewsPin("", "", pin), pin);
  assert.equal(constrainNewsPin("2030-01-01", "", pin).starts_on, "2030-01-01");
  assert.equal(constrainNewsPin("", "2030-12-31", pin).ends_on, "2030-12-31");
  const ordered = constrainNewsPin("2030-01-01", "2030-12-31", { ...pin, starts_on: "2030-10-01", ends_on: "2030-02-01" });
  assert.ok(ordered.starts_on <= ordered.ends_on);
});

test("News form presents publication before pinning and exactly one collapsed image radio group", () => {
  const html = renderToStaticMarkup(<NewsForm article={article} locale="de" messages={en.news}
    editorMessages={guestbook.guestbook} busy={false} onSave={async () => {}} onCancel={() => {}} />);
  assert.ok(html.indexOf(en.news.publication) < html.indexOf(en.news.pinning));
  assert.equal((html.match(/type="radio"/g) ?? []).length, 4);
  assert.equal((html.match(/type="radio"[^>]*checked=""/g) ?? []).length, 1);
  assert.ok(html.includes(en.news.imagesHelp));
  assert.equal((html.match(/type="file"/g) ?? []).length, 3);
  assert.equal((html.match(/accept="image\/jpeg,image\/png,image\/webp"/g) ?? []).length, 3);
});

test("blank unused translation fields are omitted without generating language variants", () => {
  assert.deepEqual(newsText({ de: "Hallo", en: "", es: " " }), { de: "Hallo" });
});

test("News requests retain CSRF, sessions and no-store and surface backend validation codes", async t => {
  const fetch = t.mock.method(globalThis, "fetch", async (url: string, init?: RequestInit) => {
    assert.equal(url, "/api/news/admin/");
    assert.equal(init?.credentials, "include");
    assert.equal(init?.cache, "no-store");
    assert.deepEqual(init?.headers, { "X-CSRFToken": "test-only-token" });
    return new Response('{"error":"pin_outside_publication"}', { status: 400 });
  });
  await assert.rejects(newsRequest("/api/news/admin/", { headers: { "X-CSRFToken": "test-only-token" } }), { code: "pin_outside_publication" });
  fetch.mock.mockImplementation(async () => new Response("Forbidden", { status: 403 }));
  await assert.rejects(newsRequest("/api/news/admin/"), { code: "forbidden" });
});

test("EN/DE/ES interface keys match", () => {
  const keys = (value: object): string[] => Object.entries(value).flatMap(([key, text]) =>
    typeof text === "object" ? keys(text).map(child => `${key}.${child}`) : [key]).sort();
  assert.deepEqual(keys(de), keys(en));
  assert.deepEqual(keys(es), keys(en));
});

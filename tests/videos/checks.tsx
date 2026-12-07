import assert from "node:assert/strict";
import { test } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import VideoCard from "../../src/components/videos/VideoCard";
import VideoEditor from "../../src/components/videos/VideoEditor";
import VideoPinControls from "../../src/components/videos/VideoPinControls";
import VideoPagination from "../../src/components/videos/VideoPagination";
import { suppliedVideoText, videoEmbedUrl, videoPayload, videoRequest,
  videoWatchUrl, type ManagedVideo } from "../../src/lib/videos";
import en from "../../src/messages/videos/en.json";
import de from "../../src/messages/videos/de.json";
import es from "../../src/messages/videos/es.json";
import guestbook from "../../src/messages/guestbook/en.json";

const video: ManagedVideo = {
  id: "00000000-0000-0000-0000-000000000001", youtube_id: "dQw4w9WgXcQ", title_translations: { de: "Nur Deutsch" },
  description_translations: {}, languages: ["de"], published_at: "2030-01-01T12:00:00Z", is_pinned: false,
  published: true, available_from: null, available_until: null, created_at: "2030-01-01T12:00:00Z",
  updated_at: "2030-01-01T12:00:00Z", created_by: 1, visibility_rules: [], pin_slot: null, pin_expires_on: null,
};

test("blank unused translation fields are omitted without manufacturing or altering supplied text", () => {
  assert.deepEqual(suppliedVideoText({ de: "  Original\n", en: " ", es: "" }), { de: "  Original\n" });
  assert.deepEqual(suppliedVideoText({}), {});
});

test("editing serializes the whole video and audience as one atomic API payload with independent dates", () => {
  const data = videoPayload({ youtube: "https://youtu.be/dQw4w9WgXcQ", titles: { de: "Titel", en: "" },
    descriptions: { es: "Descripcion" }, published: true, from: "2030-01-01", until: "",
    rules: [{ key: "local-a", kind: "user", target: "7", starts_on: "", ends_on: "2030-02-01" },
      { key: "local-b", kind: "group", target: "99", starts_on: "2030-01-02", ends_on: "" }],
  });
  assert.deepEqual(data, {
    youtube_id: "https://youtu.be/dQw4w9WgXcQ", title_translations: { de: "Titel" },
    description_translations: { es: "Descripcion" }, published: true, available_from: "2030-01-01", available_until: null,
    visibility_rules: [{ user_id: 7, group_id: null, starts_on: null, ends_on: "2030-02-01" },
      { user_id: null, group_id: 99, starts_on: "2030-01-02", ends_on: null }],
  });
  assert.equal("expires_on" in data, false);
});

test("intentional public audience serializes as an empty rule list and blank viewing boundaries as null", () => {
  const data = videoPayload({ youtube: video.youtube_id, titles: { es: "Hola" }, descriptions: {},
    published: false, from: "", until: "", rules: [] });
  assert.deepEqual(data.visibility_rules, []);
  assert.equal(data.available_from, null);
  assert.equal(data.available_until, null);
  assert.equal(data.published, false);
});

test("embed construction uses the privacy-enhanced domain without autoplay and encodes the ID", () => {
  assert.equal(videoEmbedUrl(video.youtube_id), "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?autoplay=0");
  assert.equal(videoWatchUrl(video.youtube_id), "https://www.youtube.com/watch?v=dQw4w9WgXcQ");
  assert.equal(new URL(videoEmbedUrl('../bad?"')).hostname, "www.youtube-nocookie.com");
});

test("video players render immediately without load or close buttons, keeping the direct YouTube link", () => {
  for (const messages of [en, de, es]) {
    const html = renderToStaticMarkup(<VideoCard video={video} locale="de" messages={messages} />);
    assert.equal((html.match(/<iframe\b/g) ?? []).length, 1);
    assert.ok(html.includes("https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?autoplay=0"));
    assert.doesNotMatch(html, /<(button|img)\b/i);
    assert.ok(!html.includes(messages.privacy));
    assert.ok(html.includes(videoWatchUrl(video.youtube_id)));
    assert.match(html, /rel="noopener noreferrer"/);
  }
});

test("only the selected locale's title and description appear, beneath the video window", () => {
  const translated = { ...video, title_translations: { de: "Titel DE", en: "Title EN", es: "Titulo ES" },
    description_translations: { de: "Beschreibung DE", en: "Description EN", es: "Descripcion ES" } };
  for (const locale of ["de", "en", "es"] as const) {
    const html = renderToStaticMarkup(<VideoCard video={translated} locale={locale} messages={en} />);
    assert.match(html, new RegExp(`lang="${locale}"`));
    const caption = html.indexOf("<h3");
    assert.ok(caption > html.indexOf("</iframe>"));
    assert.ok(html.indexOf(translated.description_translations[locale]) > caption);
    assert.ok(html.includes(translated.title_translations[locale]));
    for (const other of ["de", "en", "es"] as const) {
      if (other !== locale) {
        assert.ok(!html.includes(translated.title_translations[other]));
        assert.ok(!html.includes(translated.description_translations[other]));
      }
    }
  }
});

test("a missing selected translation displays no alternate language, even in the player title", () => {
  const html = renderToStaticMarkup(<VideoCard video={{ ...video, description_translations: { de: "Beschreibung" } }} locale="es" messages={es} />);
  assert.doesNotMatch(html, /Nur Deutsch|Beschreibung|<h3|lang="de"/);
  assert.match(html, /<iframe/);
  assert.ok(html.includes(`title="${es.player}"`));
});

test("a selected description can appear without borrowing another language's title", () => {
  const html = renderToStaticMarkup(<VideoCard video={{ ...video, description_translations: { es: "Descripcion" } }} locale="es" messages={es} />);
  assert.doesNotMatch(html, /Nur Deutsch|<h3/);
  assert.ok(html.indexOf("Descripcion") > html.indexOf("</iframe>"));
});

test("video metadata is rendered as escaped plain text", () => {
  const html = renderToStaticMarkup(<VideoCard video={{ ...video,
    title_translations: { de: '<img src="evil" onerror="alert(1)">' },
    description_translations: { de: "<script>alert(1)</script>\nZeile" } }} locale="de" messages={de} />);
  assert.doesNotMatch(html, /<img|<script/);
  assert.match(html, /&lt;img/);
  assert.match(html, /&lt;script/);
});

test("pin controls expose exactly three explicit replacement choices and a separate expiry field", () => {
  const html = renderToStaticMarkup(<VideoPinControls video={video} messages={en} busy={false} onAction={() => {}} />);
  for (const slot of [1, 2, 3]) assert.ok(html.includes(`<option value="${slot}">${slot}</option>`));
  assert.match(html, /name="expires_on"/);
  assert.doesNotMatch(html, /available_from|available_until/);
  assert.ok(html.includes(en.slotHelp));
  assert.ok(html.includes(en.pinHelp));
});

test("draft pin controls explain publication requirement and show no allocation form", () => {
  const html = renderToStaticMarkup(<VideoPinControls video={{ ...video, published: false }} messages={en} busy={false} onAction={() => {}} />);
  assert.doesNotMatch(html, /<form/);
  assert.ok(html.includes(en.publishBeforePin));
});

test("occupied expired slots remain visible and removable in management", () => {
  const html = renderToStaticMarkup(<VideoPinControls video={{ ...video, pin_slot: 2, pin_expires_on: "2030-01-02" }} messages={en} busy={false} onAction={() => {}} />);
  assert.ok(html.includes(en.pinExpired));
  assert.ok(html.includes(en.unpin));
  assert.ok(html.includes("2030-01-02"));
});

test("editor retains existing audience/dates and dynamically supplied groups without creating fallbacks", () => {
  const html = renderToStaticMarkup(<VideoEditor video={{ ...video, available_from: "2030-01-02",
    visibility_rules: [{ id: 8, user_id: null, group_id: 99, starts_on: "2030-02-03", ends_on: null }] }}
    audience={{ users: [], groups: [{ id: 99, name: "Future audience" }] }} locale="en" messages={en}
    editorMessages={guestbook.guestbook.editor} busy={false} onSave={async () => {}} onCancel={() => {}} />);
  assert.match(html, /value="99" selected=""/);
  assert.ok(html.includes("Future audience"));
  assert.ok(html.includes("2030-01-02"));
  assert.ok(html.includes("2030-02-03"));
  assert.ok(html.includes("Nur Deutsch"));
  assert.ok(html.includes(en.availabilityHelp));
  assert.ok(html.includes(en.audienceHelp));
});

test("pagination hides for one page and disables unavailable movement", () => {
  assert.equal(renderToStaticMarkup(<VideoPagination page={1} pages={1} messages={en} onChange={() => {}} />), "");
  const html = renderToStaticMarkup(<VideoPagination page={1} pages={2} messages={en} onChange={() => {}} />);
  assert.match(html, /disabled="">Previous/);
  assert.doesNotMatch(html, /disabled="">Next/);
});

test("API requests include sessions, disable caching and preserve CSRF headers and the complete payload", async t => {
  const mock = t.mock.method(globalThis, "fetch", async () => new Response('{"ok":true}', { status: 200 }));
  const controller = new AbortController();
  const body = JSON.stringify({ published: true, visibility_rules: [] });
  assert.deepEqual(await videoRequest("/api/videos/admin/", { method: "POST", body,
    headers: { "X-CSRFToken": "test-only-token" }, signal: controller.signal }), { ok: true });
  const options = mock.mock.calls[0].arguments[1] as RequestInit;
  assert.equal(options.credentials, "include");
  assert.equal(options.cache, "no-store");
  assert.equal(options.body, body);
  assert.equal(options.signal, controller.signal);
  assert.deepEqual(options.headers, { "X-CSRFToken": "test-only-token" });
});

test("API failures preserve backend codes and handle HTML CSRF failures without false success", async t => {
  const mock = t.mock.method(globalThis, "fetch", async () => new Response('{"error":"pin_limit"}', { status: 400 }));
  await assert.rejects(videoRequest("/api/videos/admin/"), { code: "pin_limit" });
  mock.mock.mockImplementation(async () => new Response("<h1>Forbidden</h1>", { status: 403 }));
  await assert.rejects(videoRequest("/api/videos/admin/"), { code: "forbidden" });
  mock.mock.mockImplementation(async () => new Response("invalid", { status: 200 }));
  await assert.rejects(videoRequest("/api/videos/"), { code: "load" });
});

test("all interface languages supply the same nonempty message keys", () => {
  function keys(value: object, prefix = ""): string[] {
    return Object.entries(value).flatMap(([key, text]) => typeof text === "object" ? keys(text, `${prefix}${key}.`) : [`${prefix}${key}`]).sort();
  }
  assert.deepEqual(keys(de), keys(en));
  assert.deepEqual(keys(es), keys(en));
  for (const messages of [en, de, es]) assert.doesNotMatch(JSON.stringify(messages), /:""/);
});

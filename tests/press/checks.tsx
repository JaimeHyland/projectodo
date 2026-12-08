import assert from "node:assert/strict";
import { test } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import PressArticle, { EmbargoNotice } from "../../src/components/press/PressArticle";
import PressForm from "../../src/components/press/PressForm";
import PressPhotos from "../../src/components/press/PressPhotos";
import PressManagement, { PressSettings } from "../../src/components/press/PressManagement";
import Press, { PressPagination, pressError } from "../../src/components/press/Press";
import { canViewPress } from "../../src/lib/permissions";
import { berlinInput, berlinToday, embargoRemaining, embargoText, newRelease, PressApiError, pressListUrl,
  pressRequest, releasePayload, type PressRelease } from "../../src/lib/press";
import en from "../../src/messages/press/en.json";
import de from "../../src/messages/press/de.json";
import es from "../../src/messages/press/es.json";

const id = "00000000-0000-0000-0000-000000000001";
const release: PressRelease = {
  id, release_group: id, locale: "de", headline: "Deutsche Mitteilung", subheadline: "Deutscher Untertitel",
  issue_date: "2030-06-10", dateline: "Berlin", category: "Company", embargo_at: "2030-06-11T12:00:00+02:00",
  available_from: "2030-06-10", available_until: "2030-06-15", published: false, body: "<p>Deutscher Inhalt</p>",
  contact: "Pressekontakt\npress@example.test", include_boilerplate: true, boilerplate: "<p>Erhaltene Firmenbeschreibung</p>",
  boilerplate_frozen: true, embargo_active: true, server_now: "2030-06-10T12:00:00Z", pdf_url: `/api/press/${id}/pdf/`,
  equivalents: [{ id: "00000000-0000-0000-0000-000000000002", locale: "es" }],
  photographs: [{ id, label: "Bildnachweis", external_url: "", original_name: "original.png",
    view_url: `/api/press/${id}/photos/${id}/?inline=1`, download_url: `/api/press/${id}/photos/${id}/` },
  { id: "external", label: "Extern", external_url: "https://example.test/photo.jpg", original_name: "",
    view_url: "https://example.test/photo.jpg", download_url: "https://example.test/photo.jpg" }],
};

test("Press navigation permissions include press, webmaster and superuser only", () => {
  assert.equal(canViewPress(null), false);
  for (const [groups, expected] of [[[], false], [["press"], true], [["webmaster"], true], [["student"], false]] as const) {
    assert.equal(canViewPress({ username: "user", groups: [...groups], isSuperuser: false }), expected);
  }
  assert.equal(canViewPress({ username: "root", groups: [], isSuperuser: true }), true);
});

test("release heading is renamed and secondary settings do not mount editors by default", () => {
  for (const [locale, messages] of [["en", en], ["de", de], ["es", es]] as const) {
    const heading = renderToStaticMarkup(<PressManagement locale={locale} />);
    assert.ok(heading.includes(messages.management));
    assert.ok(!heading.includes("Press administration"));
    const settings = renderToStaticMarkup(<PressSettings locale={locale} />);
    assert.ok(settings.includes(messages.settings));
    assert.ok(settings.includes('aria-expanded="false"'));
    assert.ok(!settings.includes(messages.boilerplateHelp));
    assert.ok(!settings.includes("<form"));
    assert.ok(!settings.includes('role="textbox"'));
  }
});

test("embargo notice uses precise Berlin time, disappearing at the exact deadline", () => {
  assert.ok(embargoRemaining(release) > 0);
  assert.equal(embargoRemaining(release, embargoRemaining(release)), 0);
  for (const [locale, messages] of [["en", en], ["de", de], ["es", es]] as const) {
    const markup = renderToStaticMarkup(<EmbargoNotice release={release} locale={locale} />);
    assert.ok(markup.includes(messages.embargoNotice));
    assert.ok(markup.includes(release.embargo_at));
    assert.ok(markup.includes("Europe/Berlin"));
    assert.ok(embargoText(release.embargo_at, locale).includes("12:00:00"));
    const expired = { ...release, server_now: "2030-06-11T10:00:00Z" };
    assert.equal(renderToStaticMarkup(<EmbargoNotice release={expired} locale={locale} />), "");
  }
});

test("release keeps its own language, snapshot and protected PDF/photo URLs", () => {
  const markup = renderToStaticMarkup(<PressArticle release={release} locale="en" />);
  assert.ok(markup.includes('lang="de"'));
  for (const text of [release.headline, release.subheadline, "Deutscher Inhalt", "Erhaltene Firmenbeschreibung", "Pressekontakt", "Bildnachweis"]) assert.ok(markup.includes(text));
  assert.ok(markup.includes(`href="${release.pdf_url}"`));
  assert.ok(markup.includes(`href="${release.photographs[0].download_url}"`));
  assert.ok(markup.includes('href="/es/press?release='));
  assert.ok(markup.includes('referrerPolicy="no-referrer"') || markup.includes('referrerpolicy="no-referrer"'));
  assert.doesNotMatch(markup, /<img|cms-media|amazonaws\.com/);
});

test("blank optional metadata and omitted boilerplate do not fabricate content", () => {
  const markup = renderToStaticMarkup(<PressArticle release={{ ...release, boilerplate: "", contact: "", dateline: "", subheadline: "", photographs: [], equivalents: [] }} locale="en" />);
  assert.ok(!markup.includes(en.about));
  assert.ok(!markup.includes(en.pressContact));
  assert.ok(!markup.includes(en.photos));
  assert.ok(!markup.includes(en.equivalents));
});

test("release form exposes independent dates, publication, group and snapshot controls", () => {
  const markup = renderToStaticMarkup(<PressForm initial={release} locale="de" onSaved={() => {}} onCancel={() => {}} />);
  for (const label of [de.documentLanguage, de.release_group, de.periodHelp, de.embargoHelp, de.snapshotHelp, de.savedOnly]) assert.ok(markup.includes(label));
  assert.ok(markup.includes('type="datetime-local"'));
  assert.ok(markup.includes('value="2030-06-11T12:00:00"'));
  assert.ok(markup.includes('min="2030-06-10"'));
  assert.ok(markup.includes('max="2030-06-15"'));
  assert.ok(markup.includes('type="checkbox"'));
  assert.ok(markup.includes('accept="image/jpeg,image/png,image/webp"'));
  assert.ok(!markup.includes(`value="${release.release_group}"`));
  assert.ok(!/UUID|Kennung|identifier/i.test(markup.replace(/<[^>]*>/g, "")));
});

test("photograph controls allow adding originals/external links and replacing/removing", () => {
  for (const [locale, messages] of [["en", en], ["de", de], ["es", es]] as const) {
    const markup = renderToStaticMarkup(<PressPhotos release={release} locale={locale} onChange={() => {}} />);
    for (const text of [messages.upload, messages.externalUrl, messages.replace, messages.remove, messages.externalHelp, messages.photoHelp]) assert.ok(markup.includes(text));
    assert.ok(markup.includes('type="file"'));
  }
});

test("list search filters are encoded independently and never silently substitute a language", () => {
  const url = new URL(pressListUrl("es", 2, "Headline & subheadline", "Company / Product"), "https://example.test");
  assert.equal(url.pathname, "/api/press/");
  assert.equal(url.searchParams.get("locale"), "es");
  assert.equal(url.searchParams.get("q"), "Headline & subheadline");
  assert.equal(url.searchParams.get("category"), "Company / Product");
  assert.equal(url.searchParams.get("page"), "2");
  const markup = renderToStaticMarkup(<Press locale="es" />);
  assert.ok(markup.includes(es.search));
  assert.ok(markup.includes(es.allCategories));
});

test("pagination disables unavailable directions", () => {
  const markup = renderToStaticMarkup(<PressPagination page={1} pages={1} locale="en" onChange={() => {}} />);
  assert.equal((markup.match(/disabled=""/g) ?? []).length, 2);
});

test("Berlin input preserves seconds while the payload retains an untouched DST offset", () => {
  const ambiguous = { ...release, embargo_at: "2030-10-27T02:30:45+01:00" };
  assert.equal(berlinInput(ambiguous.embargo_at), "2030-10-27T02:30:45");
  const payload = releasePayload(ambiguous);
  assert.equal(payload.embargo_at, ambiguous.embargo_at);
  assert.ok(!("boilerplate_snapshot" in payload));
  assert.ok(!("boilerplate" in payload));
  assert.ok(!("photographs" in payload));
  assert.equal(berlinToday(new Date("2030-06-10T22:00:00Z")), "2030-06-11");
  assert.equal(newRelease("es").locale, "es");
  assert.equal(newRelease("en").published, false);
});

test("every Press interface and error key is translated", () => {
  for (const messages of [de, es]) {
    assert.deepEqual(Object.keys(messages).sort(), Object.keys(en).sort());
    assert.deepEqual(Object.keys(messages.errors).sort(), Object.keys(en.errors).sort());
    for (const text of Object.values(messages.errors)) assert.ok(text.length > 0);
  }
  assert.equal(pressError(new PressApiError("file_storage"), es), es.errors.file_storage);
  assert.equal(pressError(new PressApiError("unknown"), de), de.errors.load);
});

test("Press requests keep session credentials, disable caching and surface denial", async () => {
  const original = global.fetch;
  let init: RequestInit | undefined;
  try {
    global.fetch = async (_url, options) => { init = options; return new Response('{"error":"forbidden"}', { status: 403 }); };
    await assert.rejects(pressRequest("/api/press/"), (error: unknown) => error instanceof PressApiError && error.code === "forbidden");
    assert.equal(init?.credentials, "include");
    assert.equal(init?.cache, "no-store");
    global.fetch = async () => new Response('{"releases":[]}', { status: 200 });
    assert.deepEqual(await pressRequest("/api/press/"), { releases: [] });
  } finally { global.fetch = original; }
});

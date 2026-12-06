import { test, expect } from "@playwright/test";
import en from "../src/messages/guestbook/en.json";
import de from "../src/messages/guestbook/de.json";
import es from "../src/messages/guestbook/es.json";

const fixture = "http://127.0.0.1:8205";
test.beforeEach(async ({ request }) => { await request.post(`${fixture}/__reset/`, { data: {} }); });

for (const [locale, { guestbook: m }] of Object.entries({ en, de, es })) {
  test(`${locale}: link modal insertion, editing, validation, cancellation and keyboard focus`, async ({ page }) => {
    if (locale === "es") await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`/${locale}/guestbook/`);
    await page.locator("summary").click();
    const editor = page.getByRole("textbox", { name: m.text, exact: true });
    const add = page.getByRole("button", { name: m.editor.link, exact: true }).first();
    const modal = page.getByRole("dialog");
    const marker = modal.getByRole("textbox", { name: m.editor.markerText, exact: true });
    const url = modal.getByRole("textbox", { name: m.editor.linkUrl, exact: true });
    await editor.fill("before after");
    await editor.evaluate(element => {
      const range = document.createRange();
      range.setStart(element.querySelector("p")!.firstChild!, 7);
      range.collapse(true);
      window.getSelection()!.removeAllRanges();
      window.getSelection()!.addRange(range);
      document.dispatchEvent(new Event("selectionchange"));
    });
    await add.click();
    await expect(marker).toBeFocused();
    await expect(marker).toHaveValue("");
    const box = await modal.boundingBox();
    expect(box!.x).toBeGreaterThanOrEqual(0);
    expect(box!.x + box!.width).toBeLessThanOrEqual(page.viewportSize()!.width);
    await modal.getByRole("button", { name: m.editor.applyLink, exact: true }).click();
    await expect(modal.getByText(m.editor.markerRequired)).toBeVisible();
    await expect(modal.getByText(m.editor.urlRequired)).toBeVisible();
    await marker.fill("Site");
    await url.fill("javascript:alert(1)");
    await url.press("Enter");
    await expect(modal.getByRole("alert")).toHaveText(m.editor.invalidLink);
    await url.fill("example.com");
    await url.press("Enter");
    await expect(modal).toHaveCount(0);
    await expect(editor).toBeFocused();
    await expect(editor).toHaveText("before Siteafter");
    await expect(editor.locator("a")).toHaveAttribute("href", "https://example.com");
    await page.keyboard.type("!");
    await expect(editor).toHaveText("before Site!after");
    await editor.evaluate(element => {
      const range = document.createRange();
      range.setStart(element.querySelector("a")!.firstChild!, 2);
      range.collapse(true);
      window.getSelection()!.removeAllRanges();
      window.getSelection()!.addRange(range);
      document.dispatchEvent(new Event("selectionchange"));
    });
    await add.click();
    await expect(modal).toHaveAccessibleName(m.editor.editLink);
    await expect(marker).toHaveValue("Site");
    await expect(url).toHaveValue("https://example.com");
    await marker.fill("Changed");
    await url.fill("HTTP://example.org");
    const save = modal.getByRole("button", { name: m.editor.saveLink, exact: true });
    await save.focus();
    await page.keyboard.press("Tab");
    await expect(marker).toBeFocused();
    await save.click();
    await expect(editor).toBeFocused();
    await expect(editor.locator("a")).toHaveText("Changed");
    await expect(editor.locator("a")).toHaveAttribute("href", "HTTP://example.org");
    const before = await editor.innerHTML();
    await add.click();
    await marker.fill("Discard this");
    await marker.press("Escape");
    await expect(modal).toHaveCount(0);
    await expect(editor).toBeFocused();
    await expect(editor).toHaveJSProperty("innerHTML", before);
    await add.click();
    await modal.getByRole("button", { name: m.editor.cancel, exact: true }).click();
    await expect(editor).toBeFocused();
    await expect(editor).toHaveJSProperty("innerHTML", before);
    await expect(page.getByRole("status")).toHaveCount(0); // Modal submit never submits the greeting.
  });
}

for (const [locale, { guestbook: m }] of Object.entries({ en, de, es })) {
  test(`${locale}: accessible editor, formatting, links, history and submission`, async ({ page }) => {
    if (locale === "es") await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`/${locale}/guestbook/`);
    const form = page.locator("details");
    await expect(form).not.toHaveAttribute("open");
    await form.locator("summary").focus();
    await form.locator("summary").press("Enter");
    const editor = page.getByRole("textbox", { name: m.text, exact: true });
    await expect(editor).toHaveAttribute("contenteditable", "true");
    await expect(page.getByRole("button", { name: m.editor.undo, exact: true })).toBeDisabled();
    await editor.fill("Hello");
    await editor.press("ControlOrMeta+a");
    for (const [name, tag] of [[m.editor.bold, "strong"], [m.editor.italic, "em"], [m.editor.underline, "u"]]) {
      await page.getByRole("button", { name, exact: true }).click();
      await expect(editor.locator(tag)).toContainText("Hello");
    }
    await page.getByRole("button", { name: m.editor.bulletList, exact: true }).click();
    await expect(editor.locator("ul li")).toHaveCount(1);
    await page.getByRole("button", { name: m.editor.orderedList, exact: true }).click();
    await expect(editor.locator("ol li")).toHaveCount(1);
    await page.getByRole("button", { name: m.editor.link, exact: true }).click();
    await page.getByRole("textbox", { name: m.editor.linkUrl, exact: true }).fill("javascript:alert(1)");
    await page.getByRole("dialog").getByRole("button", { name: m.editor.applyLink, exact: true }).click();
    await expect(page.getByRole("dialog").getByRole("alert")).toContainText(m.editor.invalidLink);
    await page.getByRole("textbox", { name: m.editor.linkUrl, exact: true }).fill("https://example.com/");
    await page.getByRole("dialog").getByRole("button", { name: m.editor.applyLink, exact: true }).click();
    await expect(editor.locator("a")).toHaveAttribute("href", "https://example.com/");
    await page.getByRole("button", { name: m.editor.link, exact: true }).click();
    await page.getByRole("textbox", { name: m.editor.linkUrl, exact: true }).fill("https://example.org/");
    await page.getByRole("button", { name: m.editor.saveLink, exact: true }).click();
    await expect(editor.locator("a")).toHaveAttribute("href", "https://example.org/");
    await expect(page.getByRole("button", { name: m.editor.removeLink, exact: true })).toHaveCount(0);
    await editor.focus();
    await page.keyboard.press("ControlOrMeta+a");
    await page.keyboard.press("Backspace");
    await expect(editor.locator("a")).toHaveCount(0);
    await page.getByRole("button", { name: m.editor.undo, exact: true }).click();
    await expect(editor.locator("a")).toHaveCount(1);
    await page.getByRole("button", { name: m.editor.redo, exact: true }).click();
    await expect(editor.locator("a")).toHaveCount(0);
    await page.getByRole("button", { name: m.editor.undo, exact: true }).click();
    await editor.focus();
    await page.keyboard.press("ControlOrMeta+a");
    await page.keyboard.press("Delete");
    await expect(editor.locator("a")).toHaveCount(0);
    await page.getByRole("button", { name: m.editor.undo, exact: true }).click();
    await expect(page.getByText(m.editor.counter.replace("{count}", "5").replace("{limit}", "2000"))).toBeVisible();
    const sent = page.waitForRequest(request => request.url().includes("/api/guestbook/entries/") && request.method() === "POST");
    await page.getByRole("button", { name: m.submit, exact: true }).click();
    const body = (await sent).postDataJSON();
    expect(body.text).toContain("<strong>");
    expect(body.text).toContain("<em>");
    expect(body.text).toContain("<u>");
    expect(body.text).toContain("<ol>");
    await expect(page.getByRole("status")).toContainText(m.submitted);
    await expect(editor).toHaveText("");
  });
}

test("grapheme counter, empty validation and the 2000-character boundary", async ({ page }) => {
  const m = en.guestbook;
  await page.goto("/en/guestbook/");
  await page.locator("summary").click();
  const editor = page.getByRole("textbox", { name: m.text, exact: true });
  await expect(editor).toHaveAttribute("contenteditable", "true");
  await page.getByRole("button", { name: m.submit, exact: true }).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText(m.errors.invalid_text);
  for (const grapheme of ["e\u0301", "\u{1f1e9}\u{1f1ea}", "\u{1f44d}\u{1f3fd}", "\u{1f468}\u200d\u{1f469}\u200d\u{1f467}\u200d\u{1f466}"]) {
    await editor.fill(grapheme.repeat(2000));
    await expect(page.getByText("2000 / 2000 characters", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: m.submit, exact: true })).toBeEnabled();
    await editor.fill(grapheme.repeat(2001));
    await expect(page.getByRole("button", { name: m.submit, exact: true })).toBeDisabled();
    await expect(editor).toHaveAttribute("aria-invalid", "true");
  }
  await editor.fill("one");
  await editor.press("Enter");
  await editor.pressSequentially("two");
  await expect(page.getByText("7 / 2000 characters", { exact: true })).toBeVisible();
  await editor.press("ControlOrMeta+a");
  await page.getByRole("button", { name: m.editor.bulletList, exact: true }).click();
  await expect(editor.locator("ul li")).toHaveCount(2);
  await expect(page.getByText("7 / 2000 characters", { exact: true })).toBeVisible();
});

for (const [locale, { guestbook: m }] of Object.entries({ en, de, es })) {
  test(`${locale}: emoji picker preserves cursor, focus and Unicode submission`, async ({ page }) => {
    if (locale === "es") await page.setViewportSize({ width: 390, height: 844 });
    let submissions = 0;
    page.on("request", req => { if (req.method() === "POST" && req.url().includes("/api/guestbook/entries/")) submissions++; });
    await page.goto(`/${locale}/guestbook/`);
    await page.locator("summary").click();
    const editor = page.getByRole("textbox", { name: m.text, exact: true });
    const button = page.getByRole("button", { name: m.editor.emoji, exact: true });
    const picker = page.getByRole("dialog", { name: m.editor.emojiPicker });
    await editor.fill("before after");
    await editor.evaluate(element => {
      element.focus();
      const range = document.createRange();
      range.setStart(element.querySelector("p")!.firstChild!, 7);
      range.collapse(true);
      const selection = window.getSelection()!;
      selection.removeAllRanges();
      selection.addRange(range);
      document.dispatchEvent(new Event("selectionchange"));
    });
    expect(await editor.evaluate(() => window.getSelection()?.anchorOffset)).toBe(7);
    await button.focus();
    await button.press("Enter");
    await expect(picker).toBeVisible();
    const search = picker.getByRole("textbox", { name: m.editor.emojiLabels.searchLabel });
    await expect(search).toBeFocused();
    await expect(picker.getByRole("tablist", { name: m.editor.emojiLabels.categoryNavigation })).toBeVisible();
    await expect(picker.getByRole("tab")).toHaveCount(9); // Recents plus all eight standard categories.
    const bounds = await picker.boundingBox();
    expect(bounds!.x).toBeGreaterThanOrEqual(0);
    expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(page.viewportSize()!.width);
    expect(bounds!.y).toBeGreaterThanOrEqual(0);
    expect(bounds!.y + bounds!.height).toBeLessThanOrEqual(page.viewportSize()!.height);
    await expect(picker.locator("img")).toHaveCount(0);
    await search.fill({ en: "grinning face", de: "grinsendes Gesicht", es: "cara sonriendo" }[locale]!);
    await picker.getByRole("gridcell", { name: { en: "grinning face", de: "grinsendes Gesicht", es: "cara sonriendo" }[locale], exact: true }).click();
    await expect(picker).toHaveCount(0);
    await expect(editor).toBeFocused();
    await expect(editor).toHaveText("before \u{1f600}after");
    await page.keyboard.type("!");
    await expect(editor).toHaveText("before \u{1f600}!after");

    await button.click();
    await expect(picker).toBeVisible();
    await expect(picker.getByRole("gridcell", { name: { en: "grinning face", de: "grinsendes Gesicht", es: "cara sonriendo" }[locale], exact: true }).first()).toBeVisible();
    await search.fill({ en: "thumbs up", de: "Daumen hoch", es: "pulgar hacia arriba" }[locale]!);
    await picker.getByRole("button", { name: m.editor.emojiLabels.skinToneNeutral, exact: true }).click();
    await picker.getByRole("button", { name: m.editor.emojiLabels.skinToneMedium, exact: true }).click();
    await picker.getByRole("gridcell").filter({ hasText: "\u{1f44d}\u{1f3fd}" }).first().click();
    await expect(editor).toBeFocused();
    await expect(editor).toHaveText("before \u{1f600}!\u{1f44d}\u{1f3fd}after");

    await button.click();
    await search.press("Escape");
    await expect(picker).toHaveCount(0);
    await expect(button).toBeFocused();
    await button.click();
    await expect(picker).toBeVisible();
    await page.getByRole("heading", { level: 1 }).click();
    await expect(picker).toHaveCount(0);
    expect(submissions).toBe(0);

    // Select a combined ZWJ emoji through the same insertion path.
    await button.click();
    await search.fill({ en: "family", de: "Familie", es: "familia" }[locale]!);
    await picker.getByRole("gridcell", { name: {
      en: "family: man, woman, girl, boy",
      de: "Familie: Mann, Frau, M\u00e4dchen und Junge",
      es: "familia: hombre, mujer, ni\u00f1a, ni\u00f1o",
    }[locale], exact: true }).click();
    await expect(editor).toBeFocused();
    await expect(page.getByText(m.editor.counter.replace("{count}", "16").replace("{limit}", "2000"), { exact: true })).toBeVisible();
    const sent = page.waitForRequest(req => req.method() === "POST" && req.url().includes("/api/guestbook/entries/"));
    await page.getByRole("button", { name: m.submit, exact: true }).click();
    const html = (await sent).postDataJSON().text;
    expect(html).toContain("\u{1f600}!\u{1f44d}\u{1f3fd}");
    expect(html).toContain("\u{1f468}\u200d\u{1f469}\u200d\u{1f467}\u200d\u{1f466}");
    await expect(page.getByRole("status")).toContainText(m.submitted);
    expect(submissions).toBe(1);
  });
}

test("public rendering escapes legacy text and removes executable HTML", async ({ page, request }) => {
  await request.post(`${fixture}/__reset/`, { data: { entries: [
    { text: '<strong>literal</strong>\n<script>window.guestbookExecuted=true</script>', text_is_html: false },
    { text: '<p onclick="window.guestbookExecuted=true"><strong>Formatted</strong><script>window.guestbookExecuted=true</script><img src=x onerror="window.guestbookExecuted=true"></p>', text_is_html: true },
  ] } });
  await page.goto("/en/guestbook/");
  await expect(page.locator("article")).toHaveCount(2);
  await expect(page.locator("article").first()).toContainText("<strong>literal</strong>");
  await expect(page.locator("article").first().locator("strong")).toHaveCount(1); // Username only.
  await expect(page.locator("article").nth(1).locator("strong").last()).toHaveText("Formatted");
  await expect(page.locator("article script, article img, article [onclick]")).toHaveCount(0);
  expect(await page.evaluate(() => (window as Window & { guestbookExecuted?: boolean }).guestbookExecuted)).toBeUndefined();
});

for (const [locale, { guestbook: m }] of Object.entries({ en, de, es })) {
  test(`${locale}: dashboard pending count loads, refreshes and follows moderation`, async ({ page, request }) => {
    await request.post(`${fixture}/__reset/`, { data: { admin: true, entries: [
      { text: "<p>First pending</p>", text_is_html: true, status: "PENDING" },
      { text: "<p>Second pending</p>", text_is_html: true, status: "PENDING" },
      { text: "<p>Already published</p>", text_is_html: true, status: "PUBLISHED" },
    ] } });
    await page.goto(`/${locale}/admin-dashboard/`);
    const heading = (count: number) => page.getByRole("button", { name: `${m.moderation} (${count})`, exact: true });
    await expect(heading(2)).toBeVisible(); // Count is available while the tab is collapsed.
    await heading(2).click();
    const first = page.locator("article").filter({ hasText: "First pending" });
    await first.getByRole("button", { name: m.publish, exact: true }).click();
    await expect(heading(1)).toBeVisible();
    await page.reload();
    await expect(heading(1)).toBeVisible();
    await heading(1).click();
    page.once("dialog", dialog => dialog.accept());
    await page.locator("article").filter({ hasText: "Second pending" }).getByRole("button", { name: m.delete, exact: true }).click();
    await expect(heading(0)).toBeVisible();
    await first.getByRole("button", { name: m.unpublish, exact: true }).click();
    await expect(heading(1)).toBeVisible();
    await page.getByLabel(m.filter, { exact: true }).selectOption("PUBLISHED");
    await expect(heading(1)).toBeVisible(); // Filter does not change the global pending total.
    await expect(page.locator("article")).toHaveCount(1);
  });
}

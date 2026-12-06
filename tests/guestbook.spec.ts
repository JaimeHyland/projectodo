import { test, expect } from "@playwright/test";
import en from "../src/messages/guestbook/en.json";
import de from "../src/messages/guestbook/de.json";
import es from "../src/messages/guestbook/es.json";

const fixture = "http://127.0.0.1:8205";
test.beforeEach(async ({ request }) => { await request.post(`${fixture}/__reset/`, { data: {} }); });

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
    await page.getByRole("button", { name: m.editor.applyLink, exact: true }).click();
    await expect(form.getByRole("alert")).toContainText(m.editor.invalidLink);
    await page.getByRole("textbox", { name: m.editor.linkUrl, exact: true }).fill("https://example.com/");
    await page.getByRole("button", { name: m.editor.applyLink, exact: true }).click();
    await expect(editor.locator("a")).toHaveAttribute("href", "https://example.com/");
    await page.getByRole("button", { name: m.editor.link, exact: true }).click();
    await page.getByRole("textbox", { name: m.editor.linkUrl, exact: true }).fill("https://example.org/");
    await page.getByRole("button", { name: m.editor.applyLink, exact: true }).click();
    await expect(editor.locator("a")).toHaveAttribute("href", "https://example.org/");
    await page.getByRole("button", { name: m.editor.removeLink, exact: true }).click();
    await expect(editor.locator("a")).toHaveCount(0);
    await page.getByRole("button", { name: m.editor.undo, exact: true }).click();
    await expect(editor.locator("a")).toHaveCount(1);
    await page.getByRole("button", { name: m.editor.redo, exact: true }).click();
    await expect(editor.locator("a")).toHaveCount(0);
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
  for (const grapheme of ["e\u0301", "\u{1f1e9}\u{1f1ea}", "\u{1f468}\u200d\u{1f469}\u200d\u{1f467}\u200d\u{1f466}"]) {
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

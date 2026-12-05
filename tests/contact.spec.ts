import { test, expect } from "@playwright/test";
import en from "../src/messages/contact/en.json";
import de from "../src/messages/contact/de.json";
import es from "../src/messages/contact/es.json";

test.beforeEach(async ({ page }) => {
  await page.route("**/api/auth/status/", route => route.fulfill({ json: { user: null } }));
  // Intercept all contact POSTs in every test: never send actual email.
  await page.route("**/api/contact/", route => route.fulfill({ json: { ok: true } }));
  await page.route("**/api/auth/csrf/", route => route.fulfill({ json: { csrfToken: "test" } }));
});

async function fill(page: import("@playwright/test").Page) {
  await page.locator("#contact-name").fill("A Visitor");
  await page.locator("#contact-email").fill("visitor@example.com");
  await page.locator("#contact-subject").fill("Lessons");
  await page.locator("#contact-message").fill("Please send details.");
}

for (const [locale, { form: m }] of Object.entries({ en, de, es })) {
  test(`${locale}: labels, privacy, success and refresh`, async ({ page }) => {
    await page.goto(`/${locale}/contact/`);
    await expect(page.locator("#contact-name")).toBeHidden();
    await expect(page.getByText("Fidel Conde", { exact: true })).toBeVisible();
    await page.locator("main summary").focus();
    await page.locator("main summary").press("Enter");
    for (const field of ["name", "email", "subject", "message"] as const)
      await expect(page.getByLabel(m[field], { exact: true })).toBeVisible();
    await expect(page.getByRole("link", { name: m.privacyLink })).toHaveAttribute("href", `/${locale}/privacy/`);
    await expect(page.locator('[name="hp_field"]')).toBeHidden();
    await fill(page);
    await page.getByRole("button", { name: m.send, exact: true }).click();
    await expect(page.getByRole("status")).toContainText(m.success);
    await expect(page.locator("main form")).toHaveCount(0);
    await page.reload();
    await expect(page.locator("#contact-email")).toBeHidden();
    await page.locator("main summary").click();
    await expect(page.locator("#contact-email")).toHaveValue("");
    await expect(page.getByRole("button", { name: m.send, exact: true })).toBeEnabled();
  });
}

test("native validation and whitespace validation keep Send enabled", async ({ page }) => {
  let submissions = 0;
  await page.route("**/api/contact/", route => { submissions++; return route.fulfill({ json: { ok: true } }); });
  await page.goto("/en/contact/");
  await page.locator("main summary").click();
  const send = page.getByRole("button", { name: en.form.send, exact: true });
  await expect(send).toBeEnabled();
  await send.click();
  await expect(page.locator("#contact-name")).toHaveAttribute("aria-invalid", "true");
  await fill(page);
  await page.locator("#contact-email").fill("invalid");
  await expect(send).toBeEnabled();
  await send.click();
  expect(await page.locator("#contact-email").evaluate((el: HTMLInputElement) => el.validity.typeMismatch)).toBe(true);
  await page.locator("#contact-email").fill("visitor@example.com");
  await page.locator("#contact-name").fill("   ");
  await send.click();
  await expect(page.locator("#contact-name-error")).toBeVisible();
  expect(submissions).toBe(0);
});

test("pending prevents duplicates; SMTP error preserves values and permits retry", async ({ page }) => {
  let release!: () => void;
  const wait = new Promise<void>(resolve => { release = resolve; });
  let submissions = 0;
  await page.route("**/api/contact/", async route => {
    submissions++;
    await wait;
    await route.fulfill({ status: 503, json: { error: "unavailable" } });
  });
  await page.goto("/en/contact/");
  await page.locator("main summary").click();
  await fill(page);
  await page.getByRole("button", { name: en.form.send, exact: true }).click();
  await expect(page.getByRole("button", { name: en.form.submitting, exact: true })).toBeDisabled();
  await expect.poll(() => submissions).toBe(1);
  release();
  await expect(page.getByRole("main").getByRole("alert")).toContainText(en.form.error);
  for (const [field, value] of Object.entries({ name: "A Visitor", email: "visitor@example.com", subject: "Lessons", message: "Please send details." }))
    await expect(page.locator(`#contact-${field}`)).toHaveValue(value);
  await page.route("**/api/contact/", route => route.fulfill({ json: { ok: true } }));
  await page.getByRole("button", { name: en.form.send, exact: true }).click();
  await expect(page.getByRole("status")).toContainText(en.form.success);
});

test("rate limit and backend field errors are accessible and preserve the form", async ({ page }) => {
  await page.goto("/en/contact/");
  await page.locator("main summary").click();
  await fill(page);
  await page.route("**/api/contact/", route => route.fulfill({ status: 429, json: { error: "rate_limited" } }));
  await page.getByRole("button", { name: en.form.send, exact: true }).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText(en.form.rateLimited);
  await page.route("**/api/contact/", route => route.fulfill({ status: 400, json: { error: "invalid", fields: ["email"] } }));
  await page.getByRole("button", { name: en.form.send, exact: true }).click();
  await expect(page.locator("#contact-email")).toHaveAttribute("aria-describedby", "contact-email-error");
  await expect(page.locator("#contact-email-error")).toBeVisible();
  await expect(page.locator("#contact-email")).toHaveValue("visitor@example.com");
});

import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./tests", testMatch: "contact.spec.ts", workers: 1, reporter: "list",
  use: { baseURL: "http://127.0.0.1:3104" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    reuseExistingServer: !process.env.CI,
    command: "node node_modules/next/dist/bin/next dev --hostname 127.0.0.1 --port 3104",
    url: "http://127.0.0.1:3104/en/contact/", timeout: 120000,
    env: { API_BASE_URL: "http://127.0.0.1:8199", NEXT_PUBLIC_API_BASE_URL: "http://127.0.0.1:8199", NEXT_TEST_DIST_DIR: ".next/contact-tests" },
  },
});

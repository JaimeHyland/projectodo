import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./tests", testMatch: "guestbook.spec.ts", workers: 1, reporter: "list",
  use: { baseURL: "http://127.0.0.1:3105" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: process.platform === "win32"
        ? '"backend\\.venv\\Scripts\\python.exe" -B tests/fixtures/guestbook-backend.py'
        : "backend/.venv/bin/python -B tests/fixtures/guestbook-backend.py",
      url: "http://127.0.0.1:8205/api/auth/status/", reuseExistingServer: false,
    },
    {
      command: "node node_modules/next/dist/bin/next dev --hostname 127.0.0.1 --port 3105",
      url: "http://127.0.0.1:3105/en/guestbook/", timeout: 120000, reuseExistingServer: false,
      env: { API_BASE_URL: "http://127.0.0.1:8205", NEXT_PUBLIC_API_BASE_URL: "http://127.0.0.1:8205", NEXT_TEST_DIST_DIR: ".next/guestbook-tests" },
    },
  ],
});

import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests/e2e",
  timeout: 60_000,
  retries: 0,
  use: {
    baseURL: "http://127.0.0.1:5173",
    headless: true,
    viewport: { width: 1280, height: 800 },
  },
  webServer: [
    {
      command: "python -m uvicorn app.main:app --workers 1 --host 127.0.0.1 --port 8000",
      cwd: "../backend",
      port: 8000,
      reuseExistingServer: true,
      env: {
        EDXSO_E2E_TEST_AI_DOUBLES: "true",
        EDXSO_DATABASE_URL: "sqlite:///./e2e_test.db",
      },
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 5173",
      cwd: ".",
      port: 5173,
      reuseExistingServer: true,
    },
  ],
});

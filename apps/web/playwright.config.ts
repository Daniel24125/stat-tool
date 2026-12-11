import { defineConfig } from "@playwright/test";

const port = Number(process.env.E2E_PORT ?? 3000);

export default defineConfig({
  testDir: "./e2e",
  timeout: 30_000,
  use: { baseURL: process.env.E2E_BASE_URL ?? `http://localhost:${port}` },
  // Reuse a running server (docker compose) if E2E_BASE_URL is set; otherwise start one.
  webServer: process.env.E2E_BASE_URL ? undefined : { command: "npm run start", port, reuseExistingServer: true, timeout: 120_000 },
});

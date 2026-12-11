import { expect, test } from "@playwright/test";

// Auth0 needs a real tenant, so E2E covers the public surface and the auth gate.

test("citations page is public and lists libraries", async ({ page }) => {
  await page.goto("/citations");
  await expect(page.getByText(/SciPy/i).first()).toBeVisible();
});

test("protected pages redirect to login", async ({ page }) => {
  const res = await page.request.get("/projects", { maxRedirects: 0 });
  expect([302, 307]).toContain(res.status());
  expect(res.headers()["location"]).toContain("/auth/login");
});

test("protected API returns 401 without a session", async ({ request }) => {
  const res = await request.get("/api/notifications");
  expect(res.status()).toBe(401);
});

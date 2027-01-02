import { expect, test } from "@playwright/test";
import { dashboardFixture, officeSessionFixture, sosFixture, summarySectionResponse } from "./fixtures/dashboard";

test.beforeEach(async ({ page }) => {
  await page.route("**/api/auth/session", (route) =>
    route.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ error: "No active session" }) }),
  );
});

test("redirects unauthenticated visitors to the sign-in page", async ({ page }) => {
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login\?next=%2Fdashboard/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});

test("validates credentials before calling the backend", async ({ page }) => {
  const loginRequests: string[] = [];
  await page.route("**/api/auth/login", (route) => {
    loginRequests.push(route.request().url());
    return route.fulfill({ status: 400, contentType: "application/json", body: JSON.stringify({ error: "bad" }) });
  });
  await page.goto("/login");
  await page.waitForLoadState("networkidle");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Enter a valid email address")).toBeVisible();
  await expect(page.getByText("Password is required")).toBeVisible();
  expect(loginRequests).toHaveLength(0);
});

test("uses the verified login session without fetching it again after OTP", async ({ page }) => {
  let verified = false;
  let sessionReads = 0;
  await page.route("**/api/auth/session", (route) => {
    if (!verified) return route.fallback();
    sessionReads++;
    return route.fulfill({ json: officeSessionFixture });
  });
  await page.route("**/api/auth/login", async (route) => {
    if (!route.request().postDataJSON().otp) {
      return route.fulfill({ status: 202, json: { action: "totp" } });
    }
    verified = true;
    await page.context().addCookies([
      { name: "sa_access", value: "test", url: new URL(page.url()).origin },
    ]);
    await route.fulfill({ json: officeSessionFixture });
  });
  await page.route("**/api/backend/**", (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/admin/dashboard/services")) return route.fulfill({ json: [] });
    if (url.pathname.endsWith("/admin/dashboard/sos")) return route.fulfill({ json: sosFixture });
    return route.fulfill({
      json: url.pathname.endsWith("/admin/dashboard/summary")
        ? summarySectionResponse(dashboardFixture, url.searchParams.get("sections"))
        : { items: [], total: 0 },
    });
  });
  await page.goto("/login");
  await page.waitForLoadState("networkidle");
  await page.locator("#email").fill(officeSessionFixture.user.email);
  await page.locator("#password").fill("test-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.locator("#otp")).toBeVisible();
  await expect(page).toHaveURL(/\/login$/);
  await page.locator("#otp").fill("123456");
  await page.getByRole("button", { name: "Verifikasi kode" }).click();
  await expect(page.getByRole("heading", { name: "Peringatan" })).toBeVisible();
  expect(sessionReads).toBe(0);
});

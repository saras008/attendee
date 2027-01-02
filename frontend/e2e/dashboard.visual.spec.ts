import { expect, test, type Page } from "@playwright/test";

import {
  dashboardFixture,
  officeSessionFixture,
  superAdminDashboardFixture,
  superAdminSessionFixture,
  sosFixture,
  summarySectionResponse,
} from "./fixtures/dashboard";

async function prepare(page: Page, superAdmin: boolean) {
  await page.clock.setFixedTime(new Date(dashboardFixture.generated_at));
  await page.context().addCookies([
    { name: "sa_access", value: "visual-token", domain: "127.0.0.1", path: "/" },
  ]);
  const session = superAdmin ? superAdminSessionFixture : officeSessionFixture;
  const dashboard = superAdmin ? superAdminDashboardFixture : dashboardFixture;
  await page.addInitScript((userId: string) => {
    window.localStorage.setItem(`smart-attendance:onboarding:${userId}:dashboard-onboarding-v1`, "done");
  }, session.user.id);
  await page.route("**/api/auth/session", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(session) }),
  );
  await page.route("**/api/backend/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/admin/dashboard/services")) return route.fulfill({ json: [] });
    if (path.endsWith("/admin/dashboard/sos")) return route.fulfill({ json: sosFixture });
    if (path.endsWith("/admin/dashboard/summary")) {
      const sections = new URL(route.request().url()).searchParams.get("sections");
      return route.fulfill({
        status: 200, contentType: "application/json",
        body: JSON.stringify(summarySectionResponse(dashboard, sections)),
      });
    }
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ items: [], total: 0, page: 1, page_size: 20, pages: 0 }),
    });
  });
  await page.emulateMedia({ reducedMotion: "reduce" });
}

async function waitForSidebarLogo(page: Page) {
  const logo = page.locator('img[src*="grm.png"]:visible').first();
  await expect(logo).toBeVisible();
  await logo.evaluate((image: HTMLImageElement) => image.decode());
}

test("office dashboard desktop visual regression", async ({ page }) => {
  await prepare(page, false);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { level: 1, name: "Ringkasan" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Peringatan" })).toBeVisible();
  await waitForSidebarLogo(page);
  await expect(page).toHaveScreenshot("production-dashboard-office-desktop.png", {
    // Chromium alternates one antialiased pixel at (33, 49) on the round logo.
    maxDiffPixels: 1,
    animations: "disabled",
    caret: "hide",
  });
});

test("office dashboard mobile visual regression", async ({ page }) => {
  await prepare(page, false);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: /Hari ini/ })).toBeVisible();
  await expect(page).toHaveScreenshot("production-dashboard-office-mobile.png", {
    animations: "disabled",
    caret: "hide",
  });
});

test("super admin dashboard desktop visual regression", async ({ page }) => {
  await prepare(page, true);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { level: 1, name: "Ringkasan" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Peta lokasi" })).toBeVisible();
  await waitForSidebarLogo(page);
  await expect(page).toHaveScreenshot("production-dashboard-super-admin-desktop.png", {
    // Chromium alternates one antialiased pixel at (33, 49) on the round logo.
    maxDiffPixels: 1,
    animations: "disabled",
    caret: "hide",
  });
});

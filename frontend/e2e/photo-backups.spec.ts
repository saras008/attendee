import { expect, test } from "@playwright/test";
import { officeSessionFixture } from "./fixtures/dashboard";
for (const width of [1440, 390]) {
  test("Backup Foto " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 940 });
    await page.context().addCookies([
      {
        name: "sa_access",
        value: "backup-test",
        domain: "127.0.0.1",
        path: "/",
      },
    ]);
    await page.addInitScript(() =>
      localStorage.setItem(
        "smart-attendance:onboarding:visual-office:dashboard-onboarding-v1",
        "done",
      ),
    );
    const permissions = {
      ...officeSessionFixture.permissions,
      roles: ["hr_admin"],
      permissions: {
        ...officeSessionFixture.permissions.permissions,
        "reports.photo_backup": true,
      },
    };
    await page.route("**/api/auth/session", (route) =>
      route.fulfill({ json: { ...officeSessionFixture, permissions } }),
    );
    let created = false;
    const summary = {
      client: "Klien",
      site: "Semua Lokasi",
      count: 2,
      size: 30000,
      stats: { attendance: { count: 2, size: 30000 } },
      expired: 0,
      part_bytes: 250000000,
    };
    await page.route("**/api/backend/**", (route) => {
      const url = new URL(route.request().url()).pathname;
      if (url.endsWith("/backups/options"))
        return route.fulfill({
          json: {
            days: 7,
            sites: [
              {
                org: "a",
                organization: "Org",
                client: "b",
                customer: "Klien",
                office: "c",
                site: "Site",
              },
            ],
          },
        });
      if (url.endsWith("/backups/preview"))
        return route.fulfill({ json: { ...summary, token: "test" } });
      if (url.endsWith("/backups") && route.request().method() === "POST") {
        created = true;
        return route.fulfill({ json: { id: "job" } });
      }
      return route.fulfill({
        json: created
          ? [
              {
                id: "job",
                created: "2026-01-01",
                state: "ready",
                summary,
                selection: { start: "2026-01-01", end: "2026-01-01" },
                parts: [
                  {
                    name: "Klien_Semua-Lokasi_20260101-20260101_00000000_001.zip",
                    size: 35000,
                  },
                ],
              },
            ]
          : [],
      });
    });
    await page.goto("/photo-backups");
    await page.getByRole("combobox", { name: "Organisasi" }).selectOption("a");
    await page.getByRole("combobox", { name: "Klien" }).selectOption("b");
    await page.getByLabel("Semua kategori").uncheck();
    await page.getByLabel("Absensi masuk dan pulang").check();
    await page.getByRole("button", { name: "Periksa Data" }).click();
    await expect(page.getByText("2 foto", { exact: true })).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    await page.getByLabel(/Saya memastikan/).check();
    await page.getByRole("button", { name: "Buat Backup" }).last().click();
    await expect(page.getByText("Unduh Semua")).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
  });
}

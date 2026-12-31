import { expect, test } from "@playwright/test";
import { dashboardFixture, officeSessionFixture } from "./fixtures/dashboard";

for (const width of [1440, 390]) {
  test("Laporan Monitoring " + width, async ({ page }, info) => {
    await page.setViewportSize({ width, height: 960 });
    await page.context().addCookies([
      {
        name: "sa_access",
        value: "reports-test",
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
      permissions: {
        ...officeSessionFixture.permissions.permissions,
        "reports.personal_detail": true,
      },
      reports_modes: ["monitoring", "rekap"],
      reports_monitoring_source: "summary",
    };
    await page.route("**/api/auth/session", (route) =>
      route.fulfill({ json: { ...officeSessionFixture, permissions } }),
    );
    const data = {
      ...dashboardFixture,
      attendance: dashboardFixture.attendance.map((row, i) => ({
        ...row,
        coverage_pct: [null, 55.6, 5.6, 61.1, 50, 44.4, 66.7][i],
      })),
    };
    await page.route("**/api/backend/**", (route) =>
      route.fulfill({
        json: route.request().url().includes("/admin/dashboard/summary")
          ? data
          : { items: [], total: 0, page: 1, page_size: 100 },
      }),
    );
    await page.goto("/reports");
    await expect(page.getByText("Tren pemenuhan harian")).toBeVisible();
    await expect(page.locator(".recharts-line-curve")).toBeVisible();
    await expect(
      page.getByText("Kritis", { exact: true }).filter({ visible: true }),
    ).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    await page.screenshot({
      path: info.outputPath("monitoring.png"),
      fullPage: true,
    });
    await page
      .getByRole("button", { name: "Rincian Kekurangan personel" })
      .click();
    await page
      .getByRole("button", {
        name: width < 640 ? "Buka lokasi Kantor Pusat" : "Detail Kantor Pusat",
      })
      .click();
    await expect(page.getByRole("dialog")).toContainText("Personel dan jadwal");
    await page.getByText(/Riwayat pemenuhan/).click();
    await expect(page.getByRole("dialog")).toContainText("7 Desember 2026");
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.route("**/api/backend/**/summary**", (route) =>
      route.fulfill({
        json: {
          ...data,
          is_historical: true,
          snapshot_date: "2026-12-12",
          running_shift: null,
          kpis: null,
          alerts: [],
          final_day: {
            scheduled: 18,
            filled: 12,
            coverage_pct: 66.7,
            shortfall: 6,
            pending_review: 1,
            on_leave: 1,
            absent: 1,
          },
        },
      }),
    );
    await page.getByLabel("Tanggal ringkasan").fill("2026-12-12");
    await expect(
      page.getByText("Pemenuhan harian", { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByText("Pemenuhan shift berjalan", { exact: true }),
    ).toHaveCount(0);
    await page.getByRole("button", { name: "Reset filter" }).click();
    await expect(page).toHaveURL(/reports[?]mode=monitoring$/);
  });
}

for (const width of [1440, 390]) {
  test("Rekap interaktif " + width, async ({ page }, info) => {
    await page.setViewportSize({ width, height: 960 });
    await page.context().addCookies([
      {
        name: "sa_access",
        value: "reports-test",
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
    await page.route("**/api/auth/session", (route) =>
      route.fulfill({
        json: {
          ...officeSessionFixture,
          permissions: {
            ...officeSessionFixture.permissions,
            permissions: {
              ...officeSessionFixture.permissions.permissions,
              "reports.personal_detail": true,
              "reports.export": true,
            },
            reports_modes: ["monitoring", "rekap"],
            reports_monitoring_source: "summary",
          },
        },
      }),
    );
    const days = Array.from({ length: 7 }, (_, i) => "2026-12-0" + (i + 1));
    const names = ["Arif Nugraha", "Dina Putri", "Rizki Utama", "Sari Dewi"];
    const codes = ["HTHHHLL", "HHCHTLL", "THTHTLL", "HHASHLL"];
    const entries = codes.flatMap((line, i) =>
      line.split("").map((code, j) => ({
        person: String(i),
        date: days[j],
        code,
        office: "Kantor Pusat",
        zone: "Asia/Jakarta",
        shift: "Pagi",
        start: days[j] + "T08:00",
        end: days[j] + "T16:00",
        check_in:
          code === "T"
            ? days[j] + "T08:15"
            : code === "H"
              ? days[j] + "T08:00"
              : null,
        check_out: ["T", "H"].includes(code) ? days[j] + "T16:00" : null,
        work: code === "T" ? 465 : code === "H" ? 480 : null,
        approval: "not_required",
        early: 0,
        late: code === "T" ? 15 : 0,
        overtime: i === 0 && j === 0 ? 30 : 0,
        extra: i === 0 && j === 0 ? 35 : 0,
        record_id: i + "-" + j,
        eligible: true,
        can_request: i === 0 && j === 0,
      })),
    );
    const people = names.map((name, i) => {
      const rows = entries.filter((e) => e.person === String(i));
      const present = rows.filter((r) => ["H", "T"].includes(r.code)).length;
      const leave = rows.filter((r) => ["C", "S"].includes(r.code)).length;
      return {
        id: String(i),
        name,
        number: "EMP-00" + (i + 1),
        organization: "Organisasi Uji",
        division: "Operasional",
        position: "Petugas",
        service: "Security",
        cells: Object.fromEntries(days.map((day, j) => [day, [i * 7 + j]])),
        present,
        late: rows.filter((r) => r.code === "T").length,
        early: 0,
        absent: 5 - leave - present,
        leave,
        expected: 5 - leave,
        rate: (100 * present) / (5 - leave),
        repeated: i === 2,
      };
    });
    const data = {
      group_by: "day",
      date_from: days[0],
      date_to: days[6],
      generated_at: "2026-12-08T01:00:00Z",
      summary: {
        expected: 18,
        total: 17,
        present: 12,
        total_present: 17,
        late: 5,
        absent: 1,
        on_leave: 2,
        attendance_rate: 94.4,
        punctuality_rate: 70.6,
        average_late_minutes: 15,
        pending_review: 0,
        early_departures: 0,
      },
      rows: days.slice(0, 5).map((day) => {
        const matches = entries.filter((e) => e.date === day);
        const present = matches.filter((e) => e.code === "H").length;
        const late = matches.filter((e) => e.code === "T").length;
        return {
          key: day,
          label: day,
          metrics: {
            present,
            late,
            total_present: present + late,
            total: present + late,
          },
        };
      }),
      detail: {
        people,
        entries,
        days,
        legend: {
          H: "Tepat waktu",
          T: "Terlambat",
          A: "Alpa",
          C: "Cuti",
          S: "Sakit",
          L: "Libur",
        },
        late_people: 3,
        repeated: 1,
      },
    };
    let editionState = "draft";
    let queued = false;
    let requested = false;
    await page.route("**/api/backend/**", (route) => {
      const url = new URL(route.request().url());
      if (url.pathname.endsWith("/reports/photos/options"))
        return route.fulfill({ json: { contracts: [], manage: false, final: false } });
      if (url.pathname.endsWith("/reports/photos"))
        return route.fulfill({ json: [] });
      if (url.pathname.endsWith("/offices"))
        return route.fulfill({
          json: {
            items: [{ id: "office-1", name: "Kantor Pusat" }],
            total: 1,
            pages: 1,
          },
        });
      if (url.pathname.endsWith("/reports/editions/ed1/checks"))
        return route.fulfill({
          json: {
            blockers: [],
            warnings: [],
            summary: { total_present: 17, expected: 18 },
          },
        });
      if (url.pathname.endsWith("/reports/editions/ed1")) {
        expect(route.request().postDataJSON().action).toBe("validate");
        editionState = "validated";
        return route.fulfill({
          json: { id: "ed1", state: editionState, number: "LAP-202612-01/R1" },
        });
      }
      if (url.pathname.endsWith("/reports/editions"))
        return route.fulfill({
          json: {
            create: true,
            export: true,
            payroll: false,
            items: [
              {
                id: "ed1",
                number: "LAP-202612-01/R1",
                start: days[0],
                end: days[6],
                state: editionState,
                payroll: false,
                export: true,
                version: 1,
                history: [
                  {
                    name: "Admin Lokasi",
                    at: days[6] + "T09:00:00+07:00",
                    note: "Pemeriksaan mingguan",
                    action: "create",
                  },
                ],
                actions: [editionState === "draft" ? "validate" : "submit"],
              },
            ],
          },
        });
      if (url.pathname.endsWith("/reports/files")) {
        if (route.request().method() === "POST") {
          queued = true;
          return route.fulfill({ json: { state: "queued" } });
        }
        return route.fulfill({
          json: queued
            ? [
                {
                  id: "file1",
                  edition_id: "ed1",
                  start: days[0],
                  end: days[6],
                  kind: "pdf",
                  state: "ready",
                  created: days[6] + "T10:00:00+07:00",
                },
              ]
            : [],
        });
      }
      if (url.pathname.endsWith("/reports/overtime/0-0")) {
        expect(route.request().postDataJSON()).toEqual({
          action: "request",
          minutes: 25,
        });
        requested = true;
        return route.fulfill({ json: { status: "pending", minutes: 25 } });
      }
      if (url.pathname.endsWith("/reports/operations"))
        return route.fulfill({
          json: {
            services: [
              {
                office: "Kantor Pusat",
                line: "security",
                scheduled: 12,
                people: 10,
                present: 11,
                coverage: 91.7,
                late: 2,
                replacements: 1,
                additions: 0,
                routes: 3,
                finalized: 2,
                scans: 16,
                incidents: 1,
                sos: 0,
              },
            ],
            bko: [
              {
                kind: "Pengganti",
                name: "Arif",
                office: "Kantor Pusat",
                reason: "Cuti mendadak",
                status: "active",
                duty: "assigned",
              },
            ],
          },
        });
      if (url.pathname.endsWith("/reports/attendance/export")) {
        expect(url.searchParams.get("format")).toBe("xlsx");
        expect(url.searchParams.get("date_from")).toBe(days[0]);
        return route.fulfill({ body: "mock download" });
      }
      if (url.pathname.endsWith("/reports/attendance")) {
        expect(url.searchParams.get("include_detail")).toBe("true");
        return route.fulfill({
          json: requested
            ? {
                ...data,
                detail: {
                  ...data.detail,
                  entries: entries.map((e, i) =>
                    i === 0 ? { ...e, decision: "pending", requested: 25, requested_by_me: true, can_request: false } : e,
                  ),
                },
              }
            : data,
        });
      }
      return route.fulfill({ json: { items: [], total: 0, pages: 0 } });
    });
    await page.goto(
      "/reports?mode=rekap&office_id=office-1&date_from=" +
        days[0] +
        "&date_to=" +
        days[6],
    );
    await page.getByRole("button", { name: "Matriks", exact: true }).click();
    const cell = page.getByRole("button", {
      name: "Arif Nugraha 02/12/2026 T",
    });
    await expect(cell).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    await page.screenshot({
      path: info.outputPath("rekap.png"),
      fullPage: true,
    });
    await cell.click();
    await expect(page.getByRole("dialog")).toContainText("08:15");
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "Kedisiplinan" }).click();
    await expect(page.getByText(/3 personel terlambat/)).toBeVisible();
    await page.getByLabel("Cari personel").fill("Rizki");
    await expect(
      page.getByRole("button", { name: "Buka", exact: true }),
    ).toHaveCount(3);
    await page.getByRole("button", { name: "Lembur", exact: true }).click();
    await expect(page.getByLabel("Menit lembur")).toHaveValue("30");
    await page.getByLabel("Menit lembur").fill("25");
    await page.getByRole("button", { name: "Ajukan", exact: true }).click();
    await expect(
      page.getByRole("cell", { name: "Menunggu", exact: true }),
    ).toBeVisible();
    await page.getByRole("button", { name: "BKO", exact: true }).click();
    await expect(page.getByText("Cuti mendadak")).toBeVisible();
    await page.getByRole("button", { name: "Layanan & SLA" }).click();
    await expect(page.getByText("91,7%")).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
    await page.screenshot({
      path: info.outputPath("layanan.png"),
      fullPage: true,
    });
    const download = page.waitForEvent("download");
    await page.getByRole("button", { name: "Ekspor Excel" }).click();
    expect((await download).suggestedFilename()).toContain(".xlsx");
    await page.getByRole("button", { name: "Dokumen resmi & unduhan" }).click();
    await page.getByRole("button", { name: "Validasi", exact: true }).click();
    await page.getByRole("button", { name: "Konfirmasi validasi" }).click();
    await expect(
      page.getByRole("button", { name: "Ajukan", exact: true }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Buat PDF" }).click();
    await expect(page.getByRole("button", { name: "Unduh PDF" })).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
    await page.screenshot({
      path: info.outputPath("editions.png"),
      fullPage: true,
    });
  });
}

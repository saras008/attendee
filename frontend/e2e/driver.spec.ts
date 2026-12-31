import { expect, test } from "@playwright/test";
import { officeSessionFixture } from "./fixtures/dashboard";

for (const width of [390, 1366]) {
  test("Driver registry and settings fit " + width, async ({page}) => {
    await page.setViewportSize({width, height:844});
    await page.context().addCookies([{name:"sa_access", value:"local-test", domain:"127.0.0.1", path:"/"}]);
    const permissions = officeSessionFixture.permissions;
    await page.route("**/api/auth/session", route => route.fulfill({json:{
      ...officeSessionFixture, permissions:{...permissions, roles:["hr_admin"], driver_admin:true,
        permissions:{...permissions.permissions, "employees.write":true}},
    }}));
    await page.route("**/api/backend/**", route => {
      const url = new URL(route.request().url());
      if (url.pathname.endsWith("/driver/organizations")) return route.fulfill({json:[{id:"org", name:"Organisasi Uji", driver_enabled:true}]});
      if (url.pathname.endsWith("/registry")) return route.fulfill({json:{
        vehicles:[{id:"v",plate:"B123XX",kind:"Mobil",model:"Uji",brand:"Contoh",status:"active"}],
        drivers:[], offices:[], clients:[], settings:{version:1, location:{mode:"free"},categories:["Operasional"],
          accepted_classes:{Mobil:["A"]}, normal_minutes:480, overtime_minutes:30, trip_minutes:300, max_distance_km:500},
      }});
      return route.fulfill({json:{items:[]}});
    });
    await page.goto("/driver");
    await expect(page.getByText("B123XX")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1);
    await page.getByRole("button",{name:"Pengaturan HR"}).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog.getByLabel("Jenis kendaraan 1")).toHaveValue("Mobil");
    expect(await dialog.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
    await page.keyboard.press("Escape");
    await page.getByRole("button",{name:"Tambah kendaraan"}).click();
    await expect(dialog.getByLabel("Nomor polisi")).toBeVisible();
  });
}

test("Driver-only client reaches a restricted report from the portal", async ({page}) => {
  await page.setViewportSize({width:390, height:844});
  await page.context().addCookies([{name:"sa_access", value:"local-test", domain:"127.0.0.1", path:"/"}]);
  await page.route("**/api/auth/session", route => route.fulfill({json:{
    ...officeSessionFixture, permissions:{...officeSessionFixture.permissions, roles:["client_viewer"],release_features:{client_portal:true},
      permissions:{"client_portal.read":true, "driver.reports":true, "driver.portal_only":true}},
  }}));
  await page.route("**/api/backend/**", route => {
    if (route.request().url().endsWith("/driver/portal")) return route.fulfill({json:{
      role:"viewer", drivers:[], vehicles:[], trips:[], overtime:[],
    }});
    if (!route.request().url().includes("/driver/reports/")) return route.fulfill({json:{items:[]}});
    return route.fulfill({json:{
      client:true, can_export:true, reports:{attendance:"Kehadiran Driver",logbook:"Ringkasan perjalanan"},
      title:"Kehadiran Driver", columns:["Tanggal","Lokasi","Hadir","Sedang bertugas","Tugas selesai"],
      rows:[["2026-03-01","Pool Uji",3,1,2]], totals:{Hadir:3}, options:{office_id:{pool:"Pool Uji"}},
    }});
  });
  await page.goto("/client-portal");
  await expect(page).toHaveURL(/\/driver\/portal$/);
  await expect(page.getByRole("button",{name:"Kirim order"})).toHaveCount(0);
  await page.getByRole("link",{name:"Buka laporan Driver"}).click();
  await expect(page).toHaveURL(/\/driver\/reports$/);
  await expect(page.getByRole("cell",{name:"Pool Uji"})).toBeVisible();
  await expect(page.getByRole("option",{name:"Lembur"})).toHaveCount(0);
  await expect(page.getByRole("button",{name:"Excel"})).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1);
});

test("HR assigns a reserve driver to one client and its locations", async ({page}) => {
  await page.setViewportSize({width:390,height:844});
  await page.context().addCookies([{name:"sa_access",value:"local-test",domain:"127.0.0.1",path:"/"}]);
  const permissions=officeSessionFixture.permissions;
  await page.route("**/api/auth/session",route=>route.fulfill({json:{...officeSessionFixture,
    permissions:{...permissions,roles:["hr_admin"],driver_admin:true,permissions:{...permissions.permissions,"employees.write":true}}}}));
  await page.route("**/api/backend/**",route=>{
    const path=new URL(route.request().url()).pathname;
    if(path.endsWith("/organizations"))return route.fulfill({json:[{id:"org",name:"Uji",driver_enabled:true}]});
    if(path.endsWith("/registry"))return route.fulfill({json:{drivers:[{id:"emp",full_name:"Driver uji",employee_number:"01"}],
      vehicles:[],clients:[{id:"A",name:"Klien A"},{id:"B",name:"Klien B"}],settings:{accepted_classes:{}},today:"2030-01-01"}});
    if(path.endsWith("/placements"))return route.fulfill({json:{members:[],history:[],contracts:[
      {id:"a",client:"A",name:"Pool Utama",start:"2029-01-01"},{id:"b",client:"B",name:"Pool Lain",start:"2029-01-01"}]}});
    return route.fulfill({json:{items:[]}});
  });
  await page.goto("/driver/placements");
  await page.getByRole("combobox",{name:"Pengemudi",exact:true}).selectOption("emp");
  await page.getByRole("combobox",{name:"Klien",exact:true}).selectOption("A");
  await expect(page.getByText("Pool Lain",{exact:false})).toHaveCount(0);
  await page.getByLabel(/Pool Utama/).check();
  await page.getByLabel("Driver cadangan").check();
  const sent=page.waitForRequest(req=>req.url().endsWith("/placements")&&req.method()==="POST");
  await page.getByRole("button",{name:"Setujui penempatan"}).click();
  expect((await sent).postDataJSON()).toMatchObject({employee_id:"emp",contract_ids:["a"],reserve:true});
  await expect(page.getByText("Perubahan tersimpan.")).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth)).toBeLessThanOrEqual(1);
});

test("PIC must explain overtime returns and use the current revision",async({page})=>{
  await page.context().addCookies([{name:"sa_access",value:"local-test",domain:"127.0.0.1",path:"/"}]);
  await page.route("**/api/auth/session",route=>route.fulfill({json:{...officeSessionFixture,
    permissions:{...officeSessionFixture.permissions,roles:["client_viewer"],release_features:{client_portal:true},permissions:{"driver.reports":true,"client_portal.read":true}}}}));
  await page.route("**/api/backend/**",route=>route.fulfill({json:{role:"main",vehicles:[],trips:[],drivers:[],
    overtime:[{id:"ot",driver:"Uji",date:"2030-01-01",minutes:50,version:3}]}}));
  await page.goto("/driver/portal");
  const reject=page.getByRole("button",{name:"Tolak",exact:true});
  await reject.click();
  await expect(page.getByText("Isi alasan penolakan.")).toBeVisible();
  await page.getByPlaceholder("Alasan jika ditolak").fill("Periksa waktu");
  const sent=page.waitForRequest(req=>req.url().endsWith("/overtime/ot")&&req.method()==="POST");
  await reject.click();
  expect((await sent).postDataJSON()).toEqual({action:"reject",version:3,reason:"Periksa waktu"});
});

test("HR uses shared placement, employee and report navigation for Driver", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.context().addCookies([{ name: "sa_access", value: "local-test", domain: "127.0.0.1", path: "/" }]);
  await page.route("**/api/auth/session", route => route.fulfill({ json: {
    ...officeSessionFixture, permissions: {
      ...officeSessionFixture.permissions, roles: ["hr_admin"], driver_admin: true, driver_outsourcing: true,
      permissions: { "employees.read": true, "employees.write": true, "offices.read": true,
        "driver.monitor": true, "driver.reports": true, "reports.read": true },
    },
  } }));
  await page.route("**/api/backend/**", route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/driver/organizations")) return route.fulfill({ json: [{ id: "org", name: "Organisasi Uji", driver_enabled: true }] });
    if (path.endsWith("/registry")) return route.fulfill({ json: {
      outsourcing: true, today: "2030-01-01", clients: [{ id: "c", name: "Klien Uji" }],
      drivers: [{ id: "d", full_name: "Pengemudi Uji", employee_number: "001", category: "Direksi", license_class: "A", expires_on: "2030-05-01" }],
      vehicles: [], settings: { accepted_classes: {} },
    } });
    if (path.endsWith("/placements")) return route.fulfill({ json: { history: [], members: [],
      contracts: [{ id: "k", name: "Lokasi Uji", client: "c", start: "2030-01-01" }] } });
    if (path.includes("/driver/reports/")) return route.fulfill({ json: {
      client: false, can_export: false, reports: { attendance: "Kehadiran Driver" },
      title: "Kehadiran Driver", columns: ["Tanggal"], rows: [], totals: {}, options: {},
    } });
    if (path.endsWith("/monitor")) return route.fulfill({ json: { outsourcing: true, drivers: [], orders: [],
      issues: [], overtime: [], sos: [], as_of: "2030-01-01T02:00:00Z" } });
    return route.fulfill({ json: { items: [], contracts: [], files: [] } });
  });
  await page.goto("/offices/placements");
  await expect(page.getByRole("link", { name: "Lokasi operasional" })).toBeVisible();
  await page.getByLabel("Jenis jasa").selectOption("driver");
  await page.locator('select[name="driver"]').selectOption("d");
  await expect(page.getByText(/SIM A · Berlaku/)).toBeVisible();
  await page.getByRole("combobox", { name: "Klien", exact: true }).first().selectOption("c");
  await expect(page.getByText(/Lokasi Uji/)).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1);
  await page.getByLabel("Jenis jasa").selectOption("cleaning");
  await expect(page.getByText("Pilih karyawan", { exact: true })).toBeVisible();
  await expect(page.getByText(/SIM A · Berlaku/)).toHaveCount(0);
  await page.goto("/driver");
  await expect(page.getByRole("link", { name: "Karyawan", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /Kendaraan/ })).toHaveCount(0);
  await page.goto("/driver/reports");
  await expect(page.getByRole("link", { name: "Laporan", exact: true })).toBeVisible();
  await page.goto("/driver/dashboard");
  await expect(page).toHaveURL(/\/driver\/monitor$/);
  await expect(page.getByLabel("Status pengemudi")).toBeVisible();
  await page.getByRole("button", { name: "Buka navigasi" }).click();
  const driverLinks = page.getByRole("dialog").locator('a[href^="/driver"]');
  await expect(driverLinks).toHaveCount(1);
  await expect(driverLinks).toHaveAttribute("href", "/driver/monitor");
  await expect(page.getByRole("button", { name: /Order/ })).toHaveCount(0);
});

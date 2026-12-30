import {expect, test} from "@playwright/test";
import {officeSessionFixture} from "./fixtures/dashboard";

const session = {...officeSessionFixture,permissions:{...officeSessionFixture.permissions,
  roles:["hr_admin"],permissions:{...officeSessionFixture.permissions.permissions,"employees.write":true}}};
const defaults = {geofence_required:true, outside_geofence_action:"reject",geofence_radius_meters:100,
  max_gps_age_seconds:30,max_gps_accuracy_meters:50,detect_mock_location:true,biometric_required:true,liveness_required:true};
const effective = {rules:defaults,sources:{}};
const items = ["Kebijakan dasar perusahaan","Petugas keamanan","Operasional gedung utama","Tim lapangan"].map((name,i)=>({
  name,id:String(i),code:["PUSAT","SECURITY","GD-01","OPS"][i],version:i+1,series_id:String(i),office_id:i?"office-1":null,
  state:["active","scheduled","active","draft"][i],approval_status:i===3?"pending":"approved",
  rules:defaults,effective_from:i===1?"2027-01-01":"2026-01-01",last_day:i===2?"2026-12-30":null,
}));
for (const width of [360,1440]) {
  test("policy list and editor fit "+width, async ({page})=>{
    await page.setViewportSize({width,height:900});
    await page.context().addCookies([{name:"sa_access",value:"e2e-token",domain:"127.0.0.1",path:"/"}]);
    await page.route("**/api/auth/session",r=>r.fulfill({json:session}));
    await page.route("**/api/backend/**",r=>{
      const path=new URL(r.request().url()).pathname;
      return r.fulfill({json:path.endsWith("/catalog")?{manage:true,viewer_id:"reviewer",items,defaults,today:"2026-12-20",offices:[{id:"office-1",name:"Gedung Utama"}],positions:[]}:
        path.endsWith("/notices")?[]:path.endsWith("/impact")||path.endsWith("/review")?{before:effective,after:effective,parent:effective,conflicts:[],risks:["Radius diperbesar"],review_id:"review",offices:[],employees:0,shifts:0}:{items:[]}});
    });
    await page.goto("/attendance-policies");
    await expect(page.getByText("Kebijakan dasar perusahaan")).toBeVisible();
    const overflow=()=>page.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth);
    expect(await overflow()).toBeLessThanOrEqual(1);
    await page.screenshot({path:test.info().outputPath("list.png")});
    await page.getByRole("button",{name:"Aksi OPS v4"}).click();
    await page.getByText("Tinjau penerbitan",{exact:true}).click();
    const approve=page.getByRole("button",{name:"Setujui dan terbitkan"});
    await expect(approve).toBeDisabled();
    await page.getByLabel(/Saya sudah meninjau/).check();
    await expect(approve).toBeEnabled();
    expect(await overflow()).toBeLessThanOrEqual(1);
    await page.keyboard.press("Escape");
    await page.getByRole("link",{name:"Buat Kebijakan"}).click();
    await page.getByLabel("Kode",{exact:true}).fill("BARU");
    await page.getByLabel("Nama",{exact:true}).fill("Pusat");
    await page.getByLabel("Alasan perubahan").fill("Kebijakan awal");
    await page.getByRole("button",{name:"Lanjut"}).click();
    await expect(page.getByLabel("Radius absensi")).toHaveValue("100");
    expect(await overflow()).toBeLessThanOrEqual(1);
    await page.screenshot({path:test.info().outputPath("editor.png")});
  });
}

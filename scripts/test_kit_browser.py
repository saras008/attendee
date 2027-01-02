"""Optional local Chromium smoke test. Requires frontend Playwright, no server."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.mobile_test_kit import ROOT, offline_form, tasks
from scripts.mobile_uat import DEVICES, evaluate, template

BROWSER = r"""
const {chromium} = require('playwright');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {pathToFileURL} = require('node:url');
(async () => {
 const browser = await chromium.launch();
 try {
  const dir = process.argv[1];
  const page = await browser.newPage({offline:true,viewport:{width:360,height:800}});
  page.setDefaultTimeout(6000);
  const errors=[];
  page.on('pageerror',e=>errors.push(e.name));
  page.on('request',r=>{if(/^https?:/.test(r.url()))errors.push('external request')});
  const url=pathToFileURL(dir+'/MULAI.html').href;
  await page.goto(url);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  assert.equal(await page.isDisabled('#export'),true);
  for(const [name,value] of Object.entries({device:'entry-3',result:'pass',help:'no',blocker:'no'}))
   await page.selectOption('#'+name,value);
  await page.fill('#seconds','12');
  await page.fill('#evidence','EV-0001');
  await page.click('#save');
  assert.match(await page.textContent('#count'),/^1 \/ 63/);
  const download=async (selector,path)=>{
   const event=page.waitForEvent('download');
   await page.click(selector);
   const download=await event;
   await download.saveAs(dir+path);
  };
  await download('#draft','/draft.json');
  await page.reload();
  const load=async (path)=>{
   await page.setInputFiles('#file',dir+path);
   await page.waitForFunction(()=>document.querySelector('#status').textContent.length>0);
  };
  await load('/invalid.json');
  assert.match(await page.textContent('#status'),/tidak sesuai/);
  await page.reload();
  await load('/duplicate.json');
  assert.match(await page.textContent('#status'),/tidak sesuai/);
  await page.reload();
  await load('/draft.json');
  assert.match(await page.textContent('#count'),/^1 \/ 63/);
  await page.evaluate(()=>{
   for(let i=2;i<=63;i++){
    const control=id=>document.getElementById(id);
    const choices=Array.from(control('device').options).filter(o=>o.value);
    control('device').value=choices[i%choices.length].value;
    control('result').value=i===63?'fail':'pass';
    control('help').value='no';
    control('blocker').value=i===63?'yes':'no';
    control('seconds').value='12';
    control('evidence').value='EV-'+String(i).padStart(4,'0');
    control('entry').requestSubmit();
    if(!control('count').textContent.startsWith(i+' /'))throw Error('Entry '+i);
   }
  });
  assert.match(await page.textContent('#stats'),/Penghambat 1/);
  await download('#export','/blocked.csv');
  await page.reload();
  await load('/full.json');
  assert.equal(await page.isDisabled('#export'),false);
  assert.match(await page.textContent('#stats'),/28\/28/);
  await download('#export','/results.csv');
  assert.deepEqual(errors,[]);
 } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
"""


class OfflineBrowser(unittest.TestCase):
    def test_export_from_local_page(self):
        import csv

        digest = "a" * 64
        candidate = "staging:" + digest
        api = "b" * 40
        report = {"candidate": candidate, "api_revision": api, "build": 7001}
        rows = template(candidate)
        profiles = sorted(DEVICES)
        for i, row in enumerate(rows):
            row.update(
                device=profiles[i % len(profiles)],
                result="pass",
                seconds="12",
                help="no",
                blocker="no",
                evidence=f"EV-{i + 1:04}",
            )
        rows.append(rows[0] | {"attempt": "2", "evidence": "EV-0999"})
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch)
            (folder / "MULAI.html").write_text(offline_form(report, tasks(digest, api)))
            for name, revision, records in [
                ("full", api, rows),
                ("invalid", "c" * 40, rows),
                ("duplicate", api, rows + [rows[-1]]),
            ]:
                (folder / f"{name}.json").write_text(
                    json.dumps({"candidate": candidate, "api": revision, "rows": records})
                )
            subprocess.run(
                ["node", "-e", BROWSER, scratch], cwd=ROOT / "frontend", check=True, timeout=60
            )
            with (folder / "results.csv").open(encoding="utf-8-sig", newline="") as stream:
                saved = list(csv.DictReader(stream))
            with (folder / "blocked.csv").open(encoding="utf-8-sig", newline="") as stream:
                blocked = list(csv.DictReader(stream))
            self.assertEqual(len(blocked), 63)
            self.assertEqual(blocked[-1]["blocker"], "yes")
            self.assertFalse(evaluate(candidate, blocked)["criteria_met"])
            self.assertEqual(saved, rows)
            self.assertTrue(evaluate(candidate, saved)["criteria_met"])

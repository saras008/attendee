"""Optional local integration with Chromium's virtual authenticator, no network or real credentials."""
import json
import os
import subprocess
from pathlib import Path

import pytest

from tests.test_web_security import account

pytestmark = pytest.mark.skipif(os.getenv("RUN_PASSKEY_BROWSER") != "1",
                                reason="requires frontend dependencies and local Playwright Chromium")

BROWSER = r"""
const {chromium} = require('playwright');
const ts = require('typescript');
const source = require('fs').readFileSync('src/lib/auth/passkeys.ts','utf8');
(async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    const cdp = await page.context().newCDPSession(page);
    await cdp.send('WebAuthn.enable');
    await cdp.send('WebAuthn.addVirtualAuthenticator', {options: {
      protocol: 'ctap2', transport: 'internal', hasResidentKey: true,
      hasUserVerification: true, isUserVerified: true, automaticPresenceSimulation: true
    }});
    await page.route('**/*', route => route.fulfill({body:'<html></html>',contentType:'text/html'}));
    await page.goto('https://portal.example.test');
    const code = ts.transpileModule(source, {compilerOptions:{
      target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS
    }}).outputText;
    await page.addScriptTag({content:'const exports = {}; const require = () => ({});\n'+code});
    const input = require('readline').createInterface({input: process.stdin});
    for await (const line of input) {
      const reply = await page.evaluate(data => exports.answerPasskey(data), JSON.parse(line));
      console.log(JSON.stringify(reply));
    }
  } finally { await browser.close(); }
})().catch(error => { console.error(error.name); process.exit(1); });
"""


def test_browser_enrollment_and_sign_in(account):
    login, code, _ = account
    with subprocess.Popen(["node", "-e", BROWSER], cwd=Path(__file__).parents[1] / "frontend",
                          text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as node:
        def respond(prompt):
            print(json.dumps(prompt), file=node.stdin, flush=True)
            return json.loads(node.stdout.readline())

        try:
            prompt = login(onboarding_code=code).json()
            assert login(onboarding_code=code, proof=respond(prompt)).json()["action"] == "registered"
            assert "access_token" in login(proof=respond(login().json())).json()
        finally:
            node.stdin.close()
            node.wait(timeout=10)

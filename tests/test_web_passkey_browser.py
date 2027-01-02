"""Optional local integration with Chromium's virtual authenticator, no network or real credentials."""

import asyncio
import json
import os
import secrets
import subprocess
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app import bootstrap
from app.core.config import get_settings
from app.models.entities import User
from scripts import provision_security
from tests.conftest import _reset_database, engine

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_PASSKEY_BROWSER") != "1",
    reason="requires frontend dependencies and local Playwright Chromium",
)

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
    await page.goto(process.env.PASSKEY_TEST_ORIGIN || 'https://portal.example.test');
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


@pytest.fixture
def seed(monkeypatch):
    # Exercise first boot instead of injecting an existing super admin.
    factory = async_sessionmaker(engine, expire_on_commit=False)
    settings = get_settings()
    password = secrets.token_urlsafe(32)
    monkeypatch.setattr(settings, "bootstrap_admin_password", password)
    monkeypatch.setattr(settings, "bootstrap_admin_email", "admin@dashboard-staging.example.org")
    if os.getenv("PASSKEY_RESTORE_CID"):
        from tests.passkey_restore import migrate

        factory = migrate(monkeypatch)
    else:
        asyncio.run(_reset_database())
    monkeypatch.setattr(bootstrap, "AsyncSessionLocal", factory)

    async def first_boot():
        await bootstrap.bootstrap()
        async with factory() as db:
            user = (await db.scalars(select(User))).one()
            assert user.email == settings.bootstrap_admin_email
            return {"admin": user, "admin_password": password}

    return asyncio.run(first_boot())


def test_browser_enrollment_and_sign_in(client, seed, monkeypatch):
    if os.getenv("PASSKEY_RESTORE_CID"):
        from tests.passkey_restore import grant_api

        grant_api(monkeypatch)
    origin = os.getenv("PASSKEY_TEST_ORIGIN", "https://portal.example.test")
    settings = get_settings()
    bff = secrets.token_urlsafe(32)
    monkeypatch.setattr(settings, "web_mfa_enabled", True)
    monkeypatch.setattr(settings, "web_mfa_origin", origin)
    monkeypatch.setattr(settings, "device_web_bff_key", bff)
    monkeypatch.setattr(
        provision_security, "AsyncSessionLocal", async_sessionmaker(engine, expire_on_commit=False)
    )
    user = seed["admin"]
    body = {
        "email": user.email,
        "password": seed["admin_password"],
        "device_id": str(uuid4()),
        "web_origin": origin,
        "device_platform": "web",
    }

    def login(**kwargs):
        return client.post(
            "/api/v1/auth/login", json={**body, **kwargs}, headers={"X-Device-BFF-Key": bff}
        )

    initial = login().json()
    assert initial["action"] == "onboarding" and not initial["allow_totp"]
    code = secrets.token_urlsafe(32)
    asyncio.run(
        provision_security.provision(
            user.organization_id, user.id, "verified@example.org", code, origin
        )
    )
    assert login(onboarding_code=code, use_totp=True).status_code == 403
    with subprocess.Popen(
        ["node", "-e", BROWSER],
        cwd=Path(__file__).parents[1] / "frontend",
        text=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as node:

        def respond(prompt):
            print(json.dumps(prompt), file=node.stdin, flush=True)
            return json.loads(node.stdout.readline())

        try:
            prompt = login(onboarding_code=code).json()
            assert (
                login(onboarding_code=code, proof=respond(prompt)).json()["action"] == "registered"
            )
            # A subsequent startup must retain the original admin and passkey.
            monkeypatch.setattr(settings, "bootstrap_admin_password", secrets.token_urlsafe(32))
            asyncio.run(bootstrap.bootstrap())
            challenge = login().json()
            assert "access_token" not in challenge
            proof = respond(challenge)
            tokens = login(proof=proof).json()
            assert "access_token" in tokens
            assert login(proof=proof).status_code == 409
            profile = client.get(
                "/api/v1/auth/me", headers={"Authorization": "Bearer " + tokens["access_token"]}
            )
            assert profile.status_code == 200
            assert profile.json()["id"] == str(user.id)
            if os.getenv("PASSKEY_RESTORE_CID"):
                from tests.passkey_restore import restore_and_verify

                restore_and_verify(client, login, respond, user.id, monkeypatch)
        finally:
            node.stdin.close()
            node.wait(timeout=10)

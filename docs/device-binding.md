# Device binding implementation specification

All 34 policy decisions are accepted. This document describes target behavior. Schema names, routes, payloads and implementation sequencing within each phase are proposals. No deployment is implied.

| Decisions | Scope | Record |
| --- | --- | --- |
| Q1–5 | Account sharing, stolen credentials, web and mobile boundaries | [ADR 0007](adr/0007-perangkat-kehadiran-dan-akses-web.md) |
| Q6–10 | Installation identity and Android compatibility | [ADR 0008](adr/0008-bukti-kepemilikan-kunci-instalasi.md) |
| Q11–16 | Registration, transfer and recovery | [ADR 0009](adr/0009-pendaftaran-dan-pemulihan-perangkat.md) |
| Q17–22 | Revocation, offline evidence and emergency attendance | [ADR 0010](adr/0010-pencabutan-akses-dan-kehadiran-luring.md) |
| Q23–26 | Tenant policy, permissions, dashboard and kiosks | [ADR 0011](adr/0011-kebijakan-perangkat-dan-mode-kios.md) |
| Q27–28 | Migration and outage handling | [ADR 0012](adr/0012-migrasi-perangkat-dan-gangguan-layanan.md) |
| Q29–34 | Delivery, retention, step-up, constraints, tests and rollback | Sections below |

See the [operational glossary](../GLOSSARY.md). The [project context](multi-model-vibe-coding-context.md) describes the current UUID-based flow.

## Phase 1 implementation and rollout boundary

[Migration 0060](../migrations/versions/0060_device_sessions.py) adds installation keys, personal bindings, a persistent account migration timestamp and nullable refresh scope. Apply it before deploying the updated API. No account is migrated automatically. Existing flags govern legacy accounts only. A null audience identifies legacy sessions. The first verified activation invalidates all unscoped credentials, including older browser sessions whose origin cannot be established. Subsequent mobile suspension and revocation preserve scoped web sessions.

The [internal lifecycle service](../app/services/personal_bindings.py) requires an authorized caller and verified inputs. Lock the owner before starting a session. Keep proof checks, enrollment or transition, audit, and session issuance in one transaction. The authenticated server selects the audience. Phase 1 alone provides no public enrollment. Phase 2 adds the gated path below. Do not mark real users migrated or manually seed installation keys.

Before any pilot, configure the same dedicated random DEVICE_WEB_BFF_KEY (at least 32 characters) on FastAPI and the Next.js server only. Keep it out of browser configuration, logs and forwarded client headers. Use a protected backend connection. Without it, migrated account password login is denied. This credential identifies the BFF only. See Phase 4 for WebAuthn enrollment and independent contact provisioning.

With that key configured, the dashboard issues independent web sessions to unmigrated users with a current super_admin, hr_admin, office_admin, bujp_admin or squad_leader grant in their organization or a global grant. A browser login leaves the existing legacy device binding unchanged. Each request and refresh rechecks eligibility. WebAuthn requirements still take priority. These web sessions cannot be used for personal mobile attendance. Direct password login retains device checks even if the caller declares a web platform.

The migration warns about duplicate active legacy rows. Inventory conflicts without returning identifiers or modifying data using the following read-only query.

```sql
SELECT organization_id, 'account' AS conflict, count(*) AS groups
FROM (
  SELECT organization_id, user_id FROM user_devices WHERE status = 'active'
  GROUP BY organization_id, user_id HAVING count(*) > 1
) AS accounts GROUP BY organization_id
UNION ALL
SELECT organization_id, 'installation', count(*)
FROM (
  SELECT organization_id, device_id_hash FROM user_devices WHERE status = 'active'
  GROUP BY organization_id, device_id_hash HAVING count(*) > 1
) AS installations GROUP BY organization_id;
```

For rollback before enrollment, revert the application and leave additive columns in place. Downgrade to 0059 only if there are no keys, migration markers or scoped refresh records. After enrollment, roll back only to a build that understands verified sessions and preserves revocation.

## Phase 2 implementation

Staging also requires a scheduled organization and primary office for first
registration, transfer and recovery activation. See the [staging migration
runbook](mobile-staging.md#migrasi-perangkat-per-kelompok). Unscoped legacy
sessions expire at the cohort deadline or upon verified activation, whichever
comes first. Production registration and replacement remain disabled.

Apply migration 0061 after 0060. For a synthetic Android test build, use
`--dart-define=DEVICE_PROOFS_ENABLED=true`. Set `DEVICE_PROOFS_ENABLED=true`
on FastAPI for signed login and refresh. First activation also needs
`DEVICE_REGISTRATION_ENABLED=true` and a non-production environment. Both
flags default off. Use isolated synthetic accounts with one active employee
and an approved active face template. Never enable this for real users before
the remaining release gates. Phase 3 adds replacement for accounts with an approved face template. Assisted enrollment remains unavailable.

The Android client posts credentials and an installation object containing
`installation_id` (UUID v4) and `public_key` (base64 DER SPKI P-256) to
`/api/v1/auth/device-login`. Refresh uses the same installation object at
`/api/v1/auth/refresh` with the current refresh token. The first response
contains a challenge ID, expiry and base64 signing bytes. A registration
challenge also contains a restricted verification session. It grants no
bearer authority. The client repeats the request with `installation.proof`
containing the challenge ID, base64 DER SHA256withECDSA signature over the
decoded bytes and, for registration only, a fresh verification capture.
The server rechecks credentials and scope on both requests. Challenge
lifetime is at most two minutes. Issuance prunes expired tenant challenges.
Legacy login remains separate. A migrated account cannot claim a replacement
key by password or UUID.

To pause new activations, disable registration and leave proofs enabled for
existing bindings. Disabling proofs denies migrated mobile login and refresh.
Downgrading 0061 discards pending challenges. Keep verified bindings and
revocation state intact. Physical Keystore, camera compatibility, hardware
assurance, scheduled cleanup and per-attendance signatures remain release gates.

## Phase 3 implementation

Apply [0062](../migrations/versions/0062_device_replacements.py) after 0061.
For synthetic tests, enable `DEVICE_REPLACEMENT_ENABLED=true` alongside
`DEVICE_PROOFS_ENABLED=true` on FastAPI and pass both as Flutter
`--dart-define` values. First registration still has a separate flag.
Replacement defaults off and is blocked in production. Suspension remains
available independently. Disable replacement to stop pending approvals
and activations. Preserve the schema and existing binding history.

### Employee steps

1. On the new phone, enter credentials and choose **Ganti perangkat atau laporkan kehilangan**.
   Choose transfer, recovery or loss. Each submission needs the candidate
   signature and a fresh match with liveness. Verified loss immediately
   suspends the prior active binding. It grants no right to activate.
2. For a transfer, match the request code on the old phone under
   **Profil → Akses perangkat** before signing. Suspended or revoked
   devices, recovery and repeat requests within 30 days require HR review.
   A fresh submission cancels earlier pending or approved requests.
3. Use **Periksa status** on the new phone to check the latest candidate
   request without resubmitting it. Pending requests expire after 24 hours.
   Once approved, sign in within 10 minutes or before the original expiry,
   whichever comes first. Activation requires a new signature and face check.
   Old mobile sessions end in the same transaction. Scoped web sessions survive.

### Administration and assurance

Open **Akun & Hak Akses → Manajemen Pengguna → Manajemen Perangkat**.
The dashboard shows active devices, requests, suspensions, invalid signatures
and ended bindings. Shared devices remain disabled. Model, OS and app version
are optional client-reported labels. Last activity records signed access,
including refresh. Supervisors can query active and suspended status within
their team scope. They cannot decide requests.

An independent HR reviewer signs in on their verified Android installation
with a password and key proof, then opens **Profil → Akses perangkat**.
Review the candidate code and provide a reason. The suspended-device list
also allows revocation. Administrative suspension requires a reason and is
available on web. Recovery decisions and revocation require server-recorded
MFA within five minutes. Refresh preserves the authentication time.
Phase 4 adds WebAuthn for browser sessions. Super Admin requires
WebAuthn. Never supply assurance from request headers or issue it manually.

### Routes under /api/v1

- `POST /auth/device-replacement` uses the two-step device login envelope
  with intent `transfer`, `recovery`, `lost` or `status`. Returns a challenge
  or request status only. Successful activation uses `POST /auth/device-login`.
- `GET /devices/me` lists own status and open requests. `POST /devices/me/lost`
  suspends the authenticated mobile binding. The separate lost intent works
  when the old phone is unavailable.
- `POST /devices/registrations/{id}/transfer` takes a signed installation
  proof from the active old mobile session. The signed bytes include the
  request ID and a digest covering the candidate and prior binding.
- `GET /admin/devices` takes a view and optional cursor. Decisions use
  `POST /admin/device-requests/{id}/decision` with approve and reason.
  `POST /admin/devices/{id}/suspend` and `/revoke` take a reason.

## Phase 4 implementation

Apply migrations through [0086](../migrations/versions/0086_passkey_origins.py) and install the
updated Python requirements before deploying the API and BFF together.
The mobile registration and replacement production restrictions still apply.
Use synthetic accounts until compatibility, integrity and rollout gates pass.

### Onboarding

1. Configure the shared private BFF credential described above. Set
   `WEB_MFA_ORIGIN` to the exact HTTPS portal origin without a path or trailing
   slash. The host is also the WebAuthn relying party ID. Local testing may
   use `http://localhost:3000`. Do not change the host after enrollment without
   arranging a separate credential migration.
2. An authorized operator verifies the person and ownership of a separate
   email channel through an established process independent of the candidate
   phone. The operator records this verification with
   `python -m scripts.provision_security --organization ORG_UUID --account USER_UUID`.
   The address is entered privately. The tool cannot change an existing address.
   This is an operator attestation, with no automated mailbox verification.
3. For web MFA add `--passkey` to the command. Generate a random single-use
   code of at least 32 characters in a password manager and enter it at the
   hidden prompt. Give it to the verified owner through the independent channel.
   Only a hash is stored. The code expires after 15 minutes. The same command
   can renew an unused code for the same address. It cannot reset a passkey.
4. For local Compose, an authorized operator can instead perform steps 2–3
   in a private terminal with `docker compose exec api python -m scripts.provision_security --interactive`.
   Enter the account login, confirm independent verification with `YA`, then
   enter the verified address. The terminal displays the generated ticket once.
   The operator can reissue an expired unused ticket for the same verified address.
   Never send the code in chat or save it in a log.
5. With `WEB_MFA_ENABLED=true`, all [dashboard and portal roles](adr/0024-autentikasi-dua-faktor-web.md)
   require a second factor. Employee alone cannot log into the web application.
   Have an operator available during rollout. Old password-only dashboard
   sessions will stop working. Unmigrated Android and iOS users can sign in
   again with their bound device. Signed mobile login remains separate.
6. Sign in with the password and setup ticket. Register a Passkey, save
   recovery codes privately and complete a fresh assertion. Super Admin must
   use a Passkey. Other roles can scan the browser-generated QR code with Google
   Authenticator or enter the setup key manually. Keep both private. Select TOTP
   (time-based, six digits, 30 seconds), confirm the first
   code and sign in with the next one. A used code cannot be replayed.
   The encrypted seeds depend on SECRET_KEY. Plan re-enrollment or re-encryption
   before rotating it. Passkeys require the exact origin and user verification.
7. A password plus one recovery code revokes all web sessions and invalidates
   the old factor and the entire previous code set. Finish replacement within
   15 minutes or request a new operator ticket. Recovery alone cannot issue
   session cookies. The provisioning command cannot overwrite a registered factor.
8. Each client attendance report, Driver report or Driver timesheet download
   requires a new verification. Authorization is single-use, tied to the web
   session and expires after one minute. Contract and export permissions still apply.

### Dashboard enrollment and recovery

After the first administrator enrolls using the operator procedure above and
`WEB_MFA_ENABLED=true`, use **Manajemen Pengguna → 2FA** on the account row.
Super Admins and organization-wide HR Admins can manage other active web users.
HR access is limited to authorized organizations and excludes Super Admin targets.
Employee-only accounts and self-service admin changes are excluded.

1. Independently verify identity and email ownership. Enter the verified email,
   confirm the check and select **Buat kode aktivasi**. An existing verified
   address cannot be replaced here.
2. Complete a new administrator Passkey or Authenticator check for each action.
   Deliver the 15-minute ticket privately to the verified owner. Closing the
   dialog hides the ticket permanently. No email is sent automatically.
3. For pending or expired tickets, **Terbitkan ulang** invalidates the old
   ticket and pending Authenticator setup. The user should scan the new QR code.
4. For an active factor, prefer the user's own recovery code when available.
   If unavailable, confirm identity again, record the reason without secrets
   and select **Reset 2FA dan buat kode**. This revokes all web sessions,
   linked Passkeys, TOTP and recovery codes before issuing a replacement ticket.
   Mobile device bindings are unaffected.

The API records the administrator, target, organization and operation under
`security.mfa_issue`, `security.mfa_reissue` or `security.mfa_reset`.
The operator commands remain available for initial provisioning and portal linking.

### Super Admin handover

1. Sign in as the current Super Admin. Under **Manajemen Pengguna → Tambah
   Pengguna**, select **Super Admin**, enter a unique login email and confirm
   full access. The company owns the account record. Access is global and no
   employee record is required.
2. With web MFA enabled, issue a ticket using **2FA**. Sign in separately with
   the new account, register its own Passkey and store recovery codes privately.
   Verify access to Manajemen Pengguna before changing the original account.
3. From the new account, choose **Edit email** on the original account to
   change its login address and revoke its sessions. The existing Passkey and
   independently verified security contact remain unchanged. Alternatively,
   **Hapus** retires the account, removes grants, detaches the employee and
   keeps historical audit references. It cannot be reactivated via the UI.
4. Startup creates the bootstrap login only on an empty users table. Changing
   the bootstrap email in deployment settings does not rename an existing login.

### Additional web portal

Keep WEB_MFA_ORIGIN stable for existing credentials. Configure WEB_MFA_EXTRA_ORIGIN
only for an exact HTTPS origin under your control. Remove the setting before
releasing a temporary hostname. Never authorize a shared parent domain.
After independent identity verification, use
`docker compose exec api python -m scripts.provision_security --interactive --extra-origin`
to enroll an additional Passkey on that portal. Use `--primary-origin` to add
the primary portal when the first key was registered on the additional one.
A new ticket replaces any unused ticket. Linking preserves previous keys and
recovery codes. Recovery invalidates all linked keys.

### Sessions and approvals

The user menu opens **Peramban dan sesi**. A verified user can name the
current browser and trust it for 30 days, terminate one session, or remove a
browser and revoke all its sessions. Trust never skips MFA. Refresh requires
the original browser cookie and preserves the server's authentication time.
The BFF retains the browser identifier and both credentials in HttpOnly cookies.

In **Manajemen Perangkat**, use **Verifikasi dengan kunci akses** to renew
the current web session's assurance. Decisions and revocation check the
five-minute window again on the server. A challenge for a different session
cannot renew the current one. Kiosk, tenant policy and outage actions remain
future phases and must use the same server check when introduced.

### Independent alerts

Configure `DEVICE_SMTP_HOST`, `DEVICE_SMTP_PORT` (465 by default),
`DEVICE_SMTP_FROM` and, when required, `DEVICE_SMTP_USERNAME` and
`DEVICE_SMTP_PASSWORD` in the API environment. Enable
`DEVICE_NOTIFICATIONS_ENABLED=true` after provisioning verified recipients.
The API lifespan starts a worker using SMTP over TLS. Each registration,
replacement or loss challenge and successful activation, suspension or
revocation queues an event in the corresponding transaction. Ordinary
registration and replacement require a previously verified contact when
alerts are enabled. Loss reports and access restrictions remain available
without one. A later address cannot receive earlier events.

Check **Manajemen Perangkat → Pemberitahuan** for queued, retrying and
sent events. Dispatch uses row locks, a unique event/recipient/action key
and retry delays from 30 seconds to one hour. Delivery is at least once.
A crash after SMTP acceptance but before commit can repeat a message.
Investigate repeated failures or missing channels with the operator.
Recipients, raw identifiers and signing material are omitted from this view.

Downgrade to 0062 is blocked once profiles, browser history or notices exist.
Keep a compatible build and preserve security state. The optional browser
integration test uses `RUN_PASSKEY_BROWSER=1` and locally installed frontend
dependencies and Playwright Chromium on a disposable test database only.

## Phase 5A implementation

[Independent Android APK security](apk-security.md) adds per-challenge
Android Key Attestation, release signer and artifact checks, runtime
risk signals and server policy for standalone distribution. The default
is off. Play Integrity remains a separate integration.

## Phase 6 implementation

Apply [migration 0069](../migrations/versions/0069_offline_grants.py) before the API release. It adds a one-use grant table and permits emergency events. Roll out the matching Android build to the pilot cohort before enabling offline policy. Older verified clients cannot submit unsigned batches. Unmigrated accounts keep the legacy sync path. Downgrade refuses to discard grants or emergency events.

### Offline capture

Start a check-in or check-out while connected. POST /attendance/sessions issues the separate grant in the same response, avoiding another round trip. The authenticated binding comes from the mobile session. When offline submission is disabled, a verified session has offline_grant_required set to true with no grant ID and the app must stay online.

The grant points to the employee, tenant, office and action through the attendance session, and records the binding, assignment, workday, policy and capture bounds. Starting a replacement session for the same action cancels the previous session. Capture before the earlier of the session and challenge deadlines. The device timestamp is a signed claim bounded by server issuance and receipt times. It cannot independently prove physical presence.

On retryable failure the Android app signs the original evidence including inline frames and stores the signed envelope in the encrypted queue. The queue filters by account and binding. The server verifies the active binding independently. A sync item has grant_id, signed_capture (exact UTF-8 JSON string) and signature (base64 DER ECDSA with SHA-256). The signed message is `smart-attendance/v1/offline/{grant_id}/{sha256_hex(signed_capture)}`. Preserve those bytes on retry. Never log the envelope. Scope limits, face checks, location rules, assignment and policy checks still apply. The maximum delay is 24 hours or a shorter configured limit. Verified retries cannot change the evidence. Every valid offline event goes to manual review.

### Emergency attendance

In the mobile **Review Absensi** screen, authorized supervisors, HR Admins and Super Admins can select **Ajukan absensi darurat**. GET /attendance/emergencies/assignments lists eligible roster assignments around the current shift. The form records the time when opened. Verify the employee badge, select Masuk or Pulang, enter a reason and supporting witness details or a logbook reference, then submit. Do not enter identification numbers or biometric data in free text.

FastAPI checks grants in the current organization for assignment lists, submissions, evidence and approval decisions. Only Super Admin has platform-wide authority. HR needs an organization-wide grant for that organization. Supervisors can submit for direct reports at their explicitly granted supervisor sites, falling back to their employee placements when there are no explicit supervisor sites. Grants from other roles do not expand those sites.

POST /attendance/emergencies creates a pending action only. A second authorized person reviews the evidence in the pending list. Review uses the existing record review route. Rejecting checkout preserves the original check-in. Scope, handover and locked reporting periods remain enforced. The app does not create emergency attendance automatically after a failed sync.

For controlled recovery, HR or Super Admin may attach an independently obtained signed envelope as recovered_capture to the emergency request. The capture must precede suspension or revocation, match the employee, assignment, event and time, and remain within the original window. This corroborates the manual request and never reactivates the old session. There is no client-side export of raw face evidence. If no signed evidence is available use the witnessed emergency workflow.

### Pilot verification

Use synthetic accounts and a disposable database. Test network loss after receiving a session, reconnect after the capture deadline, confirm one pending record, then repeat after changing the phone binding. Verify a second reviewer can see the evidence, the submitter cannot approve, and no rejected checkout closes a shift. Test actual Android Keystore behavior on physical hardware before rollout.

## Boundaries

FastAPI derives the actor, employee, organization, office grants and effective policy on every operation. Resolve the employee separately from the user account. Reject missing or ambiguous mappings for attendance. Web uses the Next.js BFF and HttpOnly cookies. Mobile uses bearer credentials. Issue distinct server-controlled session audiences. Never let a platform header select a less restrictive authentication path. Web sessions cannot submit personal mobile attendance.

Web requires MFA for every dashboard and client portal role. Require phishing-resistant MFA for Super Admins, trusted-browser management for HR and session management for clients. Mobile attendance requires an active binding, valid session, fresh facial verification with liveness and any required location check. Reject conflicting weaker office policies at enforcement readiness. Keep scheduling, evidence, idempotency and approval rules intact.

## Android and registration lifecycle

Extend mobile/lib/core/device/device_identity.dart with an Android platform bridge. Generate a random installation UUID and non-exportable signing key in [Android Keystore](https://developer.android.com/privacy-and-security/keystore). Keep the key on the device. Prefer hardware protection, permit software-backed keys with risk monitoring and test Android API 24 where feasible. Do not infer hardware assurance from client claims. Preserve keys on updates. Reinstall or key loss enters recovery. Avoid permanent hardware identifiers. Exclusivity applies to an installation, with no guarantee across factory resets.

1. After credential validation, return a restricted registration session for an unknown installation. Permit only registration-specific identity checks, challenge completion, submission and own status. Deny ordinary business APIs and refresh. An approved face template allows fresh match and liveness. Otherwise require HR-assisted proofing and approved enrollment through a scoped workflow. Never grant ordinary enrollment access to a restricted session.
2. Bind each server challenge to the actor, organization, candidate key, operation, request digest and expiry. Have the client sign the exact server-issued bytes after checking the intended action. Verify with an established library against the expected key and recompute the operation context. Consume once atomically. Existing installations prove possession at login, refresh and sensitive operations including attendance. A copied UUID cannot authorize access.
3. Verify the new key before activation. For transfer, also require the active old key to approve this specific candidate and fresh facial verification on the new device. Allow one self-service transfer per rolling 30 days. Repeated requests trigger HR review. Additional transfers need HR approval. Authorized emergency overrides require an audited reason.
4. For loss, breakage, reinstall or reset, require independent identity verification by face or assisted recovery plus scoped HR Admin or Super Admin approval tied to the candidate and a mandatory reason. Never allow self-approval. Require a fresh candidate signature to redeem approval. Invalidate competing requests when the binding changes.
5. Notify the employee on attempts and successful registrations or replacements through a previously verified independent channel. Surface events to scoped HR. Queue notifications transactionally and retry delivery. Establish that channel during onboarding before rollout. Never use a destination supplied by the candidate alone.
6. Allow verified loss reporting even without the old phone through an independent verification path or authorized administrator. Immediately suspend the binding regardless of cooldown. Keep the slot reserved until verified replacement. Suspension grants no replacement rights.

Use [Play Integrity](https://developer.android.com/google/play/integrity/overview) with server validation tied to the operation. Observe first, flag suspicious results next, then block confirmed tampering and unauthorized emulators for sensitive operations. Measure compatibility before raising requirements. Distinguish service outages from failed checks. Rate-limit attempts, apply temporary cooldowns for repeated face failures, reject and audit invalid signatures and avoid permanent lockout from one signal. Follow [NIST authenticator lifecycle guidance](https://pages.nist.gov/800-63-4/sp800-63b.html) when implementing recovery and notifications.

## PostgreSQL and transaction boundaries

Add Alembic migrations alongside [the current models](../app/models/entities.py). Prefer separate tables for verified bindings so legacy rows cannot accidentally become trusted.

| Proposed storage | Required fields and invariants |
| --- | --- |
| installation_keys | Organization, installation UUID hash, public key, key fingerprint, assurance, personal or kiosk purpose. Unique organization plus fingerprint and organization plus installation hash. Prevent simultaneous personal and kiosk use. |
| personal_bindings | Organization, employee, user, key, state, activated/suspended/ended timestamps, reason and actor. Composite tenant-scoped references. Partial unique indexes on (organization, employee) and (organization, key) for active or suspended rows. |
| registration_requests | Actor, employee, organization, candidate key, expected prior binding, kind, proof references, status, expiry, approver, reason and redemption timestamp. Enforce separation of duties. |
| device_challenges | Random challenge ID, scope, operation digest and expiry. Delete with a conditional returning operation on successful consumption. Expire abandoned rows. |
| mobile sessions | Add nullable binding reference to refresh_tokens alongside legacy user_device_id. Bind mobile access tokens to server session and binding IDs. Preserve token_version for account-wide invalidation. |
| offline_grants | Unique grant ID, binding, tenant, employee, shift, action, policy version, validity interval and consumed submission ID. |
| kiosk registrations and policy | Organization, site, authorized key, activation status and actor. Version tenant overrides, rollout cohort and outage exceptions with start, expiry and reason. |
| security events and outbox | Event ID, tenant, actor, subject, action, result, timestamp and minimal reason. Deduplicate notification delivery by event and recipient. |

Lock the employee and candidate key in consistent order. Recheck authorization, cooldown, expected prior binding, proof freshness and unconsumed approval in one transaction. End the old binding, cancel its refresh families, activate the new binding, consume approval and record audit/outbox together. Roll back all mutations on conflict. Return a conflict for the losing request. Never delete existing registrations during migration.

Check mobile session and binding state on every authenticated request, including refresh. Recheck at sensitive writes to avoid a revocation race. Revoke only affected sessions on suspension or replacement. For confirmed compromise invalidate all sessions including web using the account-wide version. Replace the current [reset behavior](../app/services/device_binding_service.py) for migrated users. A reset cannot leave a slot claimable by password alone.

## Proposed API contracts

Paths below use /api/v1. Keep existing responses for legacy cohorts. Negotiate the new login response explicitly, with eligibility decided by the server. A migrated account cannot downgrade by omitting a version header.

| Method and route | Input → result |
| --- | --- |
| POST /auth/login | Credentials and installation reference → proof_required with challenge, registration_required with restricted session, or web MFA challenge. Issue full credentials only after the required proofs. |
| POST /devices/challenges | Operation, target ID and request digest → challenge_id, signing_bytes, expires_at. Restrict operations by session purpose. |
| POST /devices/proofs | Challenge ID and signature → scoped one-use proof or completed login. POST /auth/refresh requires matching proof and rotates the refresh token. |
| POST /devices/registrations | Installation UUID, public key, key proof, integrity result and identity verification reference → request_id, state and next_action. Server selects first registration, transfer or recovery. |
| GET /devices/registrations/{id} | Own request → state, next_action and expiry only. |
| POST /devices/registrations/{id}/transfer | Old-device approval proof → approved for the named candidate. |
| POST /devices/registrations/{id}/activate | Candidate proof and request ID → active binding and new session after final checks. |
| GET /devices/me and POST /devices/me/lost | Own summary or verified loss report with reason → suspended status and session revocation. |
| GET /admin/devices | Scoped filters and cursor → redacted page. Retain existing GET /admin/users/{user_id}/device as a compatibility view. |
| POST /admin/device-requests/{id}/decision | Approve or deny, reason, verified identity reference → audited decision. |
| POST /admin/devices/{id}/revoke | Reason → revoked. Restrict legacy POST /admin/users/{user_id}/device/reset to unmigrated accounts. |
| POST /attendance/sessions | An authenticated mobile session and eligible policy return offline_grant_id with the capture challenge. |
| POST /attendance/sync/batches | Existing item plus grant ID, evidence digest, capture time and signature → per-item review status or rejection. |
| POST /attendance/emergencies | Employee, shift, event time, identity check, evidence and reason → pending independent approval. |
| POST /admin/kiosks, PATCH /admin/device-policy, POST /admin/device-outages | Authorized site and key, validated tenant overrides, or service, scope, expiry and reason → audited resource. |

Return 401 for expired authentication, 403 for prohibited operations, 404 for inaccessible object IDs, 409 for stale state or replay, 422 for invalid input and 429 for cooldowns. Provide stable reason codes and retry guidance without disclosing face scores or other tenants' data. Keep attendance retries idempotent. An identical retry returns the original outcome without applying an action twice.

## Attendance and operations

Extend mobile/lib/features/auth/data/ and core/network/api_endpoints.dart under mobile/lib/. Render restricted registration separately from the authenticated app. On revocation clear session credentials, stop automatic sync and isolate pending evidence by employee and binding. Never expose one employee's queue to another.

Keep online POST /attendance/sessions, /attendance/check-in and /attendance/check-out. Extend the [attendance engine](../app/attendance/services/attendance_engine.py) and Flutter attendance_sync_queue.dart and attendance_sync_service.dart for these paths.

- **Offline** requires a pre-issued authorization separate from the regular ten-minute session. Sign the grant, operation, evidence digests, time and location together. Encrypt queued evidence. Validate grant validity at capture, server time bounds, replay, identity, location, assignment and binding at sync. Do not trust the device clock alone. Require submission within 24 hours of capture or the shorter tenant limit. Every valid offline event requires review. The existing seven-day local queue lifetime does not extend eligibility.
- **After revocation** reject ordinary sync. Route independently verifiable evidence through authorized manual recovery without restoring device access. If evidence is unavailable, use the emergency workflow. Never silently convert rejected evidence to attendance.
- **Emergency attendance** requires a scoped supervisor, HR Admin or Super Admin to verify identity and submit evidence and a reason. Require a different authorized approver, record every action and prohibit automatic acceptance.
- **Kiosk** is disabled by default. Require separate approval for company hardware scoped to one organization and work site. Initially allow online attendance only, with face and liveness for every event. Clear transient identity after each event. Deny persistent employee login, profiles, payroll and other employee records. Maintain separate kiosk audit history.

## Administration

Extend Akun & Hak Akses → Manajemen Pengguna with Manajemen Perangkat. Provide Perangkat Aktif, Menunggu Persetujuan, Perangkat Ditangguhkan, Perangkat Bersama, Aktivitas Mencurigakan and Riwayat Perangkat. Show model, OS, app version, registration date, last activity and status. Never expose raw identifiers or keys.

Employees manage their own loss reports and replacement requests. Supervisors additionally see scoped team status and can submit emergencies. HR Admin and Super Admin also manage recovery, revocation and kiosks within authorized scope. Only Super Admin changes the platform baseline or activates outage fallback. Enforce every permission in FastAPI.

Require fresh MFA within five minutes for recovery approval, administrative revocation, kiosk registration, policy changes and fallback activation. Verify server-recorded authentication time and assurance at execution. Require phishing-resistant MFA for Super Admin. Keep verified self-service loss reporting available.

Tenant settings may extend the 30-day transfer cooldown, shorten or disable offline submission, strengthen integrity or request kiosks. Reject any attempt to weaken binding, exclusivity, auditing or platform minimums. During an external outage exempt only the unavailable check for at most four hours per activation. Require reason, audit, automatic expiry and review of affected events. Preserve signatures, identity and applicable location checks.

## Retention defaults

Apply applicable retention obligations before deployment. Run scheduled cleanup with tenant-scoped deletion, retry monitoring and a dry run. Verify the job actually executes. Reuse existing audit cleanup where compatible.

| Record | Expiration |
| --- | --- |
| Active binding | While active. Preserve minimal suspension state until resolved. |
| Revoked or replaced metadata | 90 days after termination |
| Device security audit | 90 days from event |
| Failed attempts and integrity verdicts | 30 days from event |
| Expired registration requests | 7 days after expiry |
| Challenges | On use or expiry |
| Raw integrity tokens | Process in memory only. Exclude from logs, traces and queues. |

Separate detailed failure data from minimal audit events. Avoid duplicating short-lived data into longer-lived records. Retain only necessary references for unresolved evidence review. Existing attendance evidence and biometric retention remain separate.

## Delivery and rollback

1. Add nullable schema and constraints, session audiences, device states and independent revocation. Inventory duplicate legacy records without deleting them.
2. Ship Android signing, challenges and verified registration behind flags.
3. Deliver transfer, recovery, suspension and the HR dashboard.
4. Complete web MFA, independent notifications and step-up checks before enabling registration for real users.
5. Observe Play Integrity and test compatibility before blocking.
6. Deliver offline grants, controlled evidence recovery and emergency approval.
7. Configure tenant limits and separately authorized kiosk mode.
8. Pilot selected organizations and offices. Record a cohort start and deadline. Allow 14 days for verified migration. After the deadline refuse unregistered personal installations and retire UUID-only authentication after all cohorts migrate.

Keep old clients functional under the grace policy. Never backfill verified status from a UUID. Monitor registration failures, device compatibility, rejected attendance, pending reviews and notification failures by cohort. Halt expansion on regressions. Roll back to the last compatible build with flags for affected features, preserving schema, revoked states and verified bindings. Never restore password-only claiming or disable all checks. Route blocked shifts through audited emergency attendance. Rehearse rollback before enforcement.

## Release gates

Use synthetic fixtures only. Backend integration tests require a dedicated disposable DATABASE_URL because fixtures drop tables. Run migration and rollback rehearsals there. Run Flutter unit and device tests, web tests and type checks. Record evidence for every gate before production enforcement.

| Scenario | Required result |
| --- | --- |
| Copied UUID, invalid signature, reused challenge or approval | Reject without session or duplicate mutation |
| Concurrent registrations for same employee or installation | Exactly one winner, coherent audit and no orphan sessions |
| Valid transfer and injected transaction failure | Success revokes old binding atomically. Failure preserves previous state. |
| Revoked access token, refresh or queued evidence | Deny access and ordinary sync immediately. Preserve independent review path. |
| Mobile and web concurrently | Both work. Mobile suspension preserves web. Confirmed compromise ends both. |
| Cross-tenant object or out-of-scope team, self-approval, stale MFA | Deny with no disclosure or mutation |
| Restricted session, legacy reset or client downgrade | Cannot access business data or bypass verified registration |
| Expired grant, duplicate sync, late evidence, valid offline event | Reject expired or late items, deduplicate retries, require review for valid items |
| Kiosk at wrong site or previous employee data requested | Deny and clear transient identity |
| Integrity outage and expiry | Only authorized scoped fallback works. All affected events require review. |
| Old client before and after deadline | Apply cohort grace policy, then reject legacy authentication |
| Software-backed key and app update | Compatibility path works with monitoring. Update preserves key. |
| Cleanup at retention boundaries | Remove expired details, preserve active state and verify no raw integrity tokens persisted |
| Attendance, face enrollment, cleaning and patrol regression suites | Existing authorized workflows continue within applicable policy |

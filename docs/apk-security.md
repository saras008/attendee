# Phase 5A — Independent Android APK security

The signed mobile flow checks standalone APKs without a Play Integrity token.
The FastAPI decision is independent of the install source. Legacy UUID-only
clients, browser sessions and previously issued access tokens are outside
this check. Existing registration and replacement production gates still apply.

## Proof and limits

The server requests APK evidence on one-use challenges for registration,
login, token rotation, transfer, recovery, old-phone approval, activation,
loss and status. The Android bridge checks the installed package, signing
certificates, version, base APK bytes, additional splits, debugger state,
build tags, common root indicators and emulator build characteristics.
Only booleans and release metadata go into the report. File paths, build
fingerprints, IMEI and hardware serial numbers stay out of the request.

The installation key signs the original challenge as before. It also signs
a digest covering the server bytes, its own public key and the exact UTF-8
report. The app creates a separate temporary P-256 key with that digest as
the Keystore attestation challenge, signs the digest with that key and
deletes the temporary alias. This proves possession of the attested
challenge key. It does not establish that the pre-existing installation key
is hardware-backed. Its stored assurance is unchanged.

FastAPI verifies the path with OpenSSL against operator-approved Android
roots, checks certificate status throughout the verified path, and requires
the first attestation extension from the root to certify the challenge key.
It checks hardware security levels, generated signing purpose, locked
verified boot, package, version and attested signing certificate digests.
The digest of the installed APK and root, debug and emulator signals are
client observations. Compromised clients can misreport local observations.
Successful verification cannot rule out runtime compromise or relay.
See [Android key attestation](https://developer.android.com/privacy-and-security/security-key-attestation)
and the [Android Keystore attestation schema](https://source.android.com/docs/security/features/keystore/attestation).

## Prepare a synthetic rollout

1. Install the updated Python requirements and migrate to 0064. Build the
   standalone app with `--dart-define=DEVICE_PROOFS_ENABLED=true` and the
   existing release signing process. No signing keys or Play credentials
   belong on the API server.
2. Run the release helper on each independently approved final APK. It uses
   [apksigner](https://developer.android.com/tools/apksigner) and aapt2.
   Confirm the reported signing certificate against the independently
   recorded release certificate before configuring either digest.
   Never learn the allowlist from client requests.

```sh
python scripts/apk_release.py --build-tools "$ANDROID_HOME/build-tools/37.0.0" path/to/release.apk
python scripts/android_trust.py storage/apk-trust --stage-roots
```

3. Compare the staged root bundle with the [published Android roots](https://android.googleapis.com/attestation/root).
   After review, install it as `storage/apk-trust/roots.pem`. Root promotion
   is deliberately manual. Schedule `python scripts/android_trust.py storage/apk-trust`
   on the host hourly to refresh the [certificate status list](https://android.googleapis.com/attestation/status).
   A failed refresh preserves the previous file. Monitor failures. Keep both
   files readable by the API and writable only by the operator. Compose
   mounts this directory read-only at `/app/apk-trust`.
4. Set `DEVICE_PROOFS_ENABLED=true`, `APK_SECURITY_MODE=observe`,
   `APK_ATTESTATION_ROOTS_FILE=/app/apk-trust/roots.pem` and
   `APK_REVOCATIONS_FILE=/app/apk-trust/status.json` for Compose.
   Set `APK_SIGNER_SHA256` and `APK_ARTIFACT_SHA256` to the approved
   comma-separated lowercase hex digests. Include every supported ABI and
   release before deploying updates. `APK_MIN_VERSION_CODE` defaults to 1.
   ABI-specific version codes may differ. Check compatibility before raising it.
5. Inspect **Manajemen Perangkat → Keamanan APK**. HR sees only authorized
   organizations. Events include the operation, verdict, reason codes and
   whether APK policy blocked it. No certificate chains, signatures, raw
   signals or APK hashes are retained in events. Records leave the view at
   30 days and the hourly API task deletes expired rows.

## Policy

| Mode | Behavior |
| --- | --- |
| off | Default. No evidence requested or risk events written. |
| observe | Evaluate and record evidence. Existing signature, face, authorization and session rules still apply. |
| enforce | Require configured pins and trust paths. Refuse high and unknown verdicts. Keep verified loss and own-status paths available. Activation still requires fresh acceptable evidence. |

A single local root or emulator indication with otherwise valid evidence
requires review. Both together, a debug runtime, an unexpected split,
package or release mismatch, invalid signatures, revoked keys or unverified
boot raise high risk. Missing evidence or unavailable anchors and status
data produce an unknown result in the absence of stronger findings.
Stale trust data returns HTTP 503 in enforcement when verification needs it.
Other blocked proofs return 403. Status files older than
`APK_REVOCATIONS_MAX_AGE_SECONDS` (default and maximum 86400) are stale.

Use observation on representative devices before enforcement. Test Android
API 24 compatibility, non-GMS devices, hardware provisioning availability,
release signer rotation, login and refresh latency, battery impact and
hardware attestation quotas. Some devices lack supported evidence. For
rollback, return to observation and keep the existing bindings and audit
history. Avoid downgrading 0064 since doing so drops risk history.

For the disposable emulator check only, build the debug entry point
`mobile/tool/apk_security_smoke.dart`. It exercises the native channel and
checks emulator detection, debug state, digest collection and preservation
of the installation key. Rebuild the normal application using `lib/main.dart`
afterward. Never distribute the test entry point.

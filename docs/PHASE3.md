# Phase 3 — Biometric Identity Verification

Phase 3 adds server-side face enrollment and **strictly 1:1** biometric verification to the existing
Phase 1/2 backend. It does **not** add attendance check-in/check-out, geofence enforcement, or any
Phase 4 workflow. Phase 1/2 route contracts and applied migrations were left unchanged.

## Architecture

```mermaid
flowchart LR
    Mobile[Employee / HR client] -->|JWT + base64 frames| API[FastAPI /api/v1]
    API --> Auth[TenantContext + RBAC]
    Auth --> Rate[Redis rate limits]
    Auth --> Svc[Biometric services]
    Svc --> Pipe[Bounded inference executor]
    Pipe --> Det[YuNet ONNX detector]
    Pipe --> Qual[Quality + active-challenge liveness]
    Pipe --> Emb[ArcFace int8 ONNX embedding]
    Svc --> Crypto[AES-256-GCM + key versions]
    Crypto --> DB[(PostgreSQL 16 + PostGIS)]
    Svc --> Audit[(Biometric audit logs)]
    Svc --> Cat[(Model catalog)]
    Det -.ONNX weights mounted read-only.-> Models[/app/models]
    Emb -.ONNX weights mounted read-only.-> Models
```

- All face processing happens server-side. Embeddings/templates are never returned to mobile.
- Model sessions are created once per worker and inference runs off the FastAPI event loop through
  `BoundedInferenceExecutor` with configurable concurrency (`BIOMETRIC_INFERENCE_CONCURRENCY`).
- Redis is used only for rate limiting and refresh tokens. No face images, embeddings, templates,
  nonces, or challenge tokens are stored in Redis.
- Face images exist only in request memory during validation/inference and are not persisted.
- Tenant isolation and RBAC are application-layer; PostgreSQL RLS is not implemented.

## Model and license assessment

| Component | Selected | License assessment |
| --- | --- | --- |
| Face detector | OpenCV Zoo YuNet `face_detection_yunet_2023mar.onnx` | Model repository is Apache-2.0; CPU-compatible. Verify upstream license/NOTICE before production distribution. |
| Recognizer | ONNX Model Zoo ArcFace `LResNet100E-IR-int8`, 512-d normalized embedding | Model repository is Apache-2.0; verify upstream license/NOTICE and your jurisdiction's rules before commercial use. |
| Detection runtime | OpenCV `opencv-python-headless` | Apache-2.0. |
| Inference runtime | ONNX Runtime | MIT. |
| Image/array handling | Pillow, NumPy | Pillow HPND; NumPy BSD-3-Clause. |
| Encryption | `cryptography` AESGCM | Dual Apache-2.0 / BSD-3-Clause. |
| Fallback detector | Local OpenCV Haar cascade | Apache-2.0 project code; only used when YuNet is absent and `BIOMETRIC_REQUIRE_ONNX_MODELS=false`. It is an availability fallback, not an accuracy-equivalent detector. |
| Not used | InsightFace library / `buffalo_l` and similar pretrained packs | The InsightFace **library** is MIT, but common pretrained packs are research/non-commercial. Do not assume they are commercially usable. None are bundled or used here. |

Model weights are **not** included in the Docker image or source ZIP. See
[`models/README.md`](../models/README.md) for upstream URLs and SHA-256 checksums:

- YuNet: `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4`
- ArcFace int8: `c625ca68a422418c48aa84f73341337e0a92b111f327909005d1eec07c95f936`

### Default runtime profile

CPU-only, ONNX Runtime `CPUExecutionProvider`, 2 vCPU / 2 GiB Compose limit, model files mounted
read-only from `./models`. GPU deployment is not bundled because host CUDA/driver combinations vary;
for a GPU profile use a CUDA-enabled base image and replace `onnxruntime` with `onnxruntime-gpu`,
then re-run the benchmark and accuracy validation on that hardware.

## Database schema

`migrations/versions/0003_biometrics.py` (`down_revision = 0002_organization_employee`) adds eight
tables. The SQLAlchemy metadata in `app/models/entities.py` remains the source of truth.

| Table | Purpose / key fields |
| --- | --- |
| `biometric_profiles` | One row per employee/org; `status`, `enrollment_status`, `active_template_id`, unique `(organization_id, employee_id)`. |
| `biometric_templates` | `encrypted_embedding`, `embedding_nonce`, `encryption_key_version`, model name/version, dimension, `template_status`, quality score. Partial unique index allows at most one `active` template per employee. |
| `face_enrollment_sessions` | Hashed session token and nonce/challenge, challenge type/expiry/consumption, status, expiry, submitted template, initiating user. |
| `face_enrollment_attempts` | Per-attempt detection/quality/liveness statuses, scores, rejection reason, model version. |
| `biometric_verification_sessions` | Hashed token/nonce/challenge, bound template, atomic one-time `consumed_at`, expiry/status. |
| `biometric_verification_attempts` | Verification status, similarity score, liveness status/score, model version, rejection reason. |
| `biometric_audit_logs` | Org/actor/employee/resource, action, result, redacted metadata. |
| `biometric_model_catalog` | Seeded detector, recognizer, and liveness rows with license, dimension, status, and calibration status. |

Security properties in the schema:

- Only SHA-256 hashes of session tokens and nonces are stored; raw values are returned once.
- `encrypted_embedding` is AES-256-GCM ciphertext. AAD binds organization, employee, template ID,
  model name/version, and key version, so ciphertext cannot be moved between contexts.
- No plaintext embedding, face image, encryption key, nonce, or session token is stored in the DB.
- Check constraints restrict all lifecycle/status values.

## Endpoints

All paths are under `/api/v1` and require a bearer token. There are 18 biometric OpenAPI paths;
total OpenAPI paths are 51.

### Enrollment

| Method | Path | Access |
| --- | --- | --- |
| POST | `/biometrics/enrollment-sessions` | super_admin or hr_admin; target employee must be managed and active |
| GET | `/biometrics/enrollment-sessions/{session_id}` | same |
| POST | `/biometrics/enrollment-sessions/{session_id}/capture` | same |
| POST | `/biometrics/enrollment-sessions/{session_id}/submit` | same |

### Verification

| Method | Path | Access |
| --- | --- | --- |
| POST | `/biometrics/verification-sessions` | authenticated employee account; identity comes from JWT, never from the client body |
| POST | `/biometrics/verification-sessions/{session_id}/verify` | same employee only |
| GET | `/biometrics/verification-attempts` | employee sees own; super_admin/hr_admin/auditor may filter by employee |

### Administration

| Method | Path | Access |
| --- | --- | --- |
| GET | `/admin/biometrics/enrollments` | super_admin or hr_admin |
| GET | `/admin/biometrics/enrollments/{enrollment_id}` | super_admin or hr_admin |
| POST | `/admin/biometrics/enrollments/{enrollment_id}/approve` | super_admin or hr_admin |
| POST | `/admin/biometrics/enrollments/{enrollment_id}/reject` | super_admin or hr_admin |
| GET | `/admin/biometrics/employees/{employee_id}/status` | super_admin or hr_admin |
| POST | `/admin/biometrics/employees/{employee_id}/reenroll` | super_admin or hr_admin |
| POST | `/admin/biometrics/employees/{employee_id}/revoke` | super_admin or hr_admin |
| DELETE | `/admin/biometrics/employees/{employee_id}/template` | super_admin or hr_admin |
| GET | `/admin/biometrics/model-info` | super_admin, hr_admin, auditor |
| GET | `/admin/biometrics/health` | super_admin, hr_admin, auditor |
| GET | `/admin/biometrics/audit-logs` | super_admin, auditor |

Office admins and supervisors cannot create, approve, revoke, or delete biometric templates.
Cross-organization employee IDs are denied through `TenantContext.assert_org_access`.

## Enrollment flow

1. HR/admin calls `POST /biometrics/enrollment-sessions` with `employee_id`. The server validates
   active employee status and management scope, creates a random active challenge (turn left/right,
   blink, or smile), stores only hashes, and returns `session_token` and `nonce` once.
2. Client collects 2–3 frames (3 for blink) and calls `/capture` with base64 images, token, nonce,
   and the action performed. The server validates token/nonce/challenge with expiry and one-time
   consumption, decodes images with format/size/dimension limits, detects exactly one face, checks
   image quality and challenge-response movement plus passive texture heuristics, aligns the face,
   computes a 512-d ArcFace embedding, encrypts it, and stores a `pending` template with an attempt.
3. If any gate fails, the session is consumed and a failure attempt/audit entry is written; no
   template is created. Invalid images raise a 422 but still consume the one-time session.
4. `/submit` moves the session to `pending_approval` when `BIOMETRIC_APPROVAL_REQUIRED=true`
   (default), or directly to `active` when disabled.
5. Admin `/approve` activates the template and revokes any previous active template; `/reject`
   revokes the candidate. `/reenroll` revokes the active template and starts a new session.
   `/revoke` marks the active template revoked; `/template` deletes non-active templates only.

## Verification flow

1. The employee's own authenticated account calls `POST /biometrics/verification-sessions`. No
   `employee_id` is accepted from the client. The server requires an active template and issues a
   fresh token/nonce/challenge.
2. `/verify` atomically consumes the session and challenge (expiry + one-time semantics), runs the
   same image/detection/quality/liveness gates, decrypts the enrolled template, and computes cosine
   similarity against the single claimed identity. There is no 1:N search.
3. Result is `verified` only when similarity meets the threshold **and**
   `BIOMETRIC_THRESHOLD_CALIBRATED=true`. Otherwise the result is `review_required` or `rejected`.
   The default is `false` with threshold `0.30`, so high uncalibrated scores are never reported as
   verified. The similarity score is omitted from responses by default
   (`BIOMETRIC_EXPOSE_SIMILARITY_SCORE=false`).
4. Verification records an attempt and a redacted audit event. It performs no attendance write.

## Security controls

- JWT authentication, existing token-version invalidation, and RBAC/tenant checks on every route.
- Per-user biometric rate limits via Redis (`BIOMETRIC_RATE_LIMIT_MAX`, window).
- Base64 format sniffing, decoded-byte cap, image dimension cap, frame-count cap, and Pillow decode.
- Server-issued random challenge nonce with short TTL, hash-at-rest, and atomic one-time consumption.
- Single-face requirement, quality gates, randomized active movement/blink check, and passive texture heuristic.
- AES-256-GCM templates with 32-byte versioned keys from environment/secret manager; AAD binds
  tenant/employee/template/model/key version; tampering or context substitution fails decryption.
- Bounded off-event-loop inference; model sessions loaded once per worker.
- Sensitive audit keys expanded to cover tokens, nonces, frames, images, landmarks, and templates.
- No image, embedding, key, token, nonce, or challenge value is written to audit metadata.
- Model paths, checksums, threshold calibration flag, and score exposure are explicit configuration.

## Actual validation results

Command used for tests (dedicated test database, not Compose's live `DATABASE_URL`):

```bash
DATABASE_URL="postgresql+asyncpg://attendance:local-dev-password@localhost:5432/attendance_test" \
  python -m pytest -q
```

Result: **71 passed, 1 warning in 89.08s** (final run). The warning is a Starlette/httpx TestClient deprecation
notice, not a test failure. Tests cover image validation, detection/quality/liveness gates,
encryption round-trip and AAD binding, embedding determinism/dimension, threshold policy,
enroll/approve/reject, RBAC and cross-org denial, inactive employee, duplicate/conflicting sessions,
replay/expired challenges, liveness failure, 1:1 success/non-match, revocation, re-enrollment,
deletion, model info/health, and audit logs.

Other executed checks:

| Check | Result |
| --- | --- |
| `python -m compileall -q app tests migrations benchmarks` | passed |
| `alembic downgrade base` on `attendance_migtest` | passed through `0003 -> 0002 -> 0001 -> base` |
| `alembic upgrade head` on `attendance_migtest` | passed through `base -> 0001 -> 0002 -> 0003` |
| `alembic check` | Still reports **pre-existing Phase 1/2 metadata drift** (table/index/constraint/nullability differences such as `employee_offices` vs `employees_offices`, PostGIS reflection, and timestamps). No biometric table appears in the diff. Applied migrations `0001`/`0002` were intentionally not edited. |
| OpenAPI generation | 51 paths total, 18 biometric paths |
| `docker compose config -q` | passed |
| `docker compose up --build -d` | built and started all three services |
| `docker compose ps` | `attendance-api` healthy; postgres/redis healthy |
| `GET /health/live` | `{"status":"alive"}` |
| `GET /health/ready` | `{"status":"ready"}` |
| In-container model load | `YuNetFaceDetectionService 2023mar` + `ArcFace-LResNet100E-IR-int8 512` |
| `GET /api/v1/admin/biometrics/health` | HTTP 200; `detector_available=true`, `recognizer_available=true`; `degraded` only because the local `.env` has no biometric encryption key configured yet |

## Actual performance benchmark

Reproduce with:

```bash
python benchmarks/benchmark_biometrics.py
```

Raw machine-readable output: [`docs/PHASE3_BENCHMARK.json`](PHASE3_BENCHMARK.json).

Environment: macOS 27.2.1 arm64, Apple M1 Pro, 8 logical CPUs, Python 3.12.9, ONNX Runtime 1.32.0,
OpenCV 4.14.0, NumPy 2.5.5, CPUExecutionProvider, single-threaded component benchmark, generated
2026-11-26T08:36:15Z.

| Component | Iterations | Mean | Median | p95 | Throughput |
| --- | ---: | ---: | ---: | ---: | ---: |
| YuNet detection on 320×240 RGB | 30 | 3.189 ms | 3.226 ms | 3.573 ms | 313.58 ops/s |
| ArcFace int8 embedding on 112×112 RGB | 30 | 32.801 ms | 32.465 ms | 34.963 ms | 30.49 ops/s |
| AES-256-GCM encrypt + decrypt of 512 floats | 500 | 0.017 ms | 0.017 ms | 0.018 ms | 58,524.67 ops/s |

The benchmark uses random images and measures latency only. It is **not** an accuracy, FAR/FRR,
PAD, concurrency, or end-to-end HTTP benchmark. Real frames, multi-frame capture, DB commits, and
network overhead add latency.

## Limitations

- Similarity threshold `0.30` is a starting configuration, not a calibrated operating point. No
  FAR/FRR, demographic bias, or cross-device evaluation was performed.
- Active-challenge liveness plus texture heuristics is a baseline PAD layer, not ISO/IEC 30107
  certified and not sufficient against sophisticated masks, replay, or deepfakes.
- Haar cascade fallback is lower quality than YuNet; production should set
  `BIOMETRIC_REQUIRE_ONNX_MODELS=true`.
- Tenant isolation is application-layer only; no PostgreSQL RLS.
- Biometric cancellation is limited to revocation/re-enrollment; it is not cryptographic template
  cancellation or renewable biometrics.
- Key rotation requires keeping prior key versions available for existing templates; old versions
  must not be deleted while referenced.
- Model catalog calibration status is `not_calibrated`; no model retraining pipeline is included.
- No production secrets, SIEM shipping, backup/restore drill, or legally reviewed consent workflow
  is included in this code delivery.

## Production-readiness checklist

- [ ] Load AES-256 keys from a KMS/secret manager; never from source or image; document rotation and revocation.
- [ ] Calibrate the 1:1 threshold on target cameras/population; record FAR/FRR; set `BIOMETRIC_THRESHOLD_CALIBRATED=true` only after approval.
- [ ] Independently evaluate PAD/liveness; add certified vendor or additional sensors if required.
- [ ] Verify model checksums, upstream license/NOTICE, redistribution rights, and vulnerable-dependency scans.
- [ ] Enforce TLS, gateway rate limits, device attestation, and bot/replay protections.
- [ ] Add DB encryption at rest, tested backups, retention/erasure/DSAR workflows, and key-destruction procedures.
- [ ] Add PostgreSQL RLS or another DB-enforced tenant boundary for direct-access threat models.
- [ ] Ship redacted audit events to SIEM; alert on failures, health degradation, and key-version changes.
- [ ] Run a target-concurrency load test (multi-worker, bounded executor, real camera frames), including GPU profile if adopted.
- [ ] Complete legal review, consent notices, DPIA, accessibility, and alternative verification path.
- [ ] Resolve pre-existing `alembic check` drift before using autogeneration for future migrations.
- [ ] Perform penetration testing and an independent code/security review.

**This phase is not claimed to be production ready.**

## Source ZIP

The ZIP contains all Phase 1, Phase 2, and Phase 3 source files (application, tests, migrations,
benchmarks, Docker/Compose, environment template, and documentation). It excludes `.env`, bytecode,
caches, `.DS_Store`, and large ONNX weights.

[Download smart-attendance-phase3.zip](../smart-attendance-phase3.zip)

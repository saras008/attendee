# Performance testing

Run the load probe only against a disposable staging database and with a
dedicated test account. It uses `httpx` (already an API dependency) and does not
write test records.

```bash
export LOAD_TEST_EMAIL='staging@example.test'
export LOAD_TEST_PASSWORD='<staging password>'
export LOAD_TEST_BASE_URL='https://staging.example.com/api/v1'

python scripts/load_test.py --duration 60 --concurrency 10 \
  --p95-max-ms 1000 --error-rate-max 1.0
```

The script logs in, then repeatedly calls dashboard, system health,
announcements, and client portal overview concurrently. It prints p50/p95/p99
and error rate, and exits non-zero when the configured thresholds are exceeded.

Suggested production gates:

- p95 < 1000 ms for authenticated reads under expected peak concurrency
- error rate < 1% (excluding expected 403 for roles without client access — use
  an account with the permissions you intend to measure)

For deeper analysis, capture API metrics from `GET /api/v1/health/metrics`,
database slow queries, and the structured `X-Request-ID` logs.

The API also publishes indexes for retention and monitoring queries through
migration `0026_performance_indexes`.

## Disposable mixed-workload regression

Run `scripts/test-isolated.sh tests/test_mixed_capacity.py -s` with a local
PostGIS 16-3.5 image. The launcher creates its own database, verifies its
disposable marker and never takes a staging password. The scenario uses 500
registered employees, eight active writers and one client contract at one
location. Three bursts include dashboard, portal and full CSV reads alongside
signed offline sync, online attendance, storage failures and idempotent replay.

The `MIXED_CAPACITY` result reports request p95 and the SQL statement count
and cumulative cursor latency per read. Cursor times include waits for the
local driver and event loop. They exclude connection setup, ORM conversion,
response serialization and queueing before dispatch. Timing is measured on
the test NullPool. Review actual pool wait times and PostgreSQL query plans
on a representative isolated staging host before tuning indexes, pool size
or partitions. Do not infer capacity from three reads per route. Compare a
candidate to a baseline using identical hardware, seeded workload, background
traffic and network conditions. Keep parameter values and employee data out
of performance logs.

When validating the dashboard and portal, also run
`scripts/test-isolated.sh tests/test_dashboard_isolation.py tests/test_client_portal.py tests/test_release_features.py`.
These verify organization switching, active contract scope, removal of role
grants and aggregate totals beyond the internal detail limit. Authenticated
responses must remain private and uncached. Do not cache authorization
decisions or share summaries across scopes.

## Extended pooled API drill

Run `bash scripts/test-isolated.sh --mixed-capacity` on a dedicated test
host with the same disposable PostGIS image. This opt-in profile uses the
application's SQLAlchemy pool for requests on one TestClient event loop.
Setup and reconciliation use separate unpooled connections. The drill checks
that all pooled connections are returned after the last cycle.

The 20 cycles alternate two and four writers alongside three reads. There
are 500 registered accounts, 60 distinct writers, 60 retries, four intentional
503 responses and 20 samples per read route. Concurrency peaks at seven.
The runner checks unique receipts after each cycle. Unexpected responses,
a connection leak, or p95 above 1000 ms for dashboard, portal or CSV, or
5000 ms for online or offline attendance fail this profile. Retry timing is
reported separately. The JSON line includes query counts, per-route maximums,
and routes above target. Use the same profile when comparing revisions.

This measures in-process HTTP with synthetic evidence and a local database.
Staging still needs the actual HTTPS path, both API nodes, PostgreSQL replay,
Redis, object storage, representative histories and production peak concurrency.

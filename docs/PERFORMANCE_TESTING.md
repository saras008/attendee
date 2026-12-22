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

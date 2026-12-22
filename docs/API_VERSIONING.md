# API versioning & deprecation

The public contract is `/api/v1`, generated automatically at `/openapi.json`.
Every response carries `X-API-Version` from `app/core/versioning.py`.

## Versioning policy

- Additive fields and new endpoints are non-breaking and stay on `v1`.
- Removing/renaming a field, changing a status code, or changing semantics is
  breaking and requires a new prefix (`/api/v2`) with a transition period.
- Consumers must not depend on undocumented fields or error text; use the
  stable `code` field in error responses.

## Deprecation

`DEPRECATED_ROUTES` in `app/core/versioning.py` maps a route prefix to an RFC
8594 `Sunset` date. When a prefix is listed, matching responses include:

```text
Deprecation: true
Sunset: <HTTP date>
```

A deprecated endpoint keeps working until its Sunset date. Update
`docs/PRODUCTION_HARDENING.md` and the release notes whenever an entry changes.
No endpoint is currently deprecated.
